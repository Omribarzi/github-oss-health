from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, and_
from typing import List, Optional
from datetime import datetime, timedelta

from app.database import get_db
from app.models.repo import Repo
from app.models.discovery_snapshot import DiscoverySnapshot
from app.models.job_run import JobRun
from app.config import settings

router = APIRouter()


@router.get("/stats")
def get_universe_stats(db: Session = Depends(get_db)):
    """
    Get universe overview statistics.

    Returns:
    - Total repos in universe
    - Eligible vs ineligible count
    - Breakdown by language
    - Last update timestamp
    - Universe criteria
    """
    total_repos = db.query(Repo).count()
    eligible_repos = db.query(Repo).filter(Repo.eligible == True).count()
    ineligible_repos = total_repos - eligible_repos

    # Language breakdown (top 10)
    language_counts = (
        db.query(Repo.language, func.count(Repo.id))
        .filter(Repo.eligible == True, Repo.language.isnot(None))
        .group_by(Repo.language)
        .order_by(func.count(Repo.id).desc())
        .limit(10)
        .all()
    )

    # Last discovery run
    last_discovery = (
        db.query(JobRun)
        .filter(JobRun.job_type == "discovery", JobRun.status == "completed")
        .order_by(JobRun.completed_at.desc())
        .first()
    )

    # Last deep analysis run
    last_deep = (
        db.query(JobRun)
        .filter(JobRun.job_type == "deep_analysis", JobRun.status == "completed")
        .order_by(JobRun.completed_at.desc())
        .first()
    )

    return {
        "universe_criteria": {
            "min_stars": settings.min_stars,
            "max_age_months": settings.max_age_months,
            "max_days_since_push": settings.max_days_since_push,
            "archived": False,
            "fork": False,
        },
        "counts": {
            "total_repos": total_repos,
            "eligible_repos": eligible_repos,
            "ineligible_repos": ineligible_repos,
        },
        "language_breakdown": [
            {"language": lang or "Unknown", "count": count}
            for lang, count in language_counts
        ],
        "last_update": {
            "discovery": last_discovery.completed_at.isoformat() if last_discovery else None,
            "deep_analysis": last_deep.completed_at.isoformat() if last_deep else None,
        },
    }


@router.get("/repos")
def list_repos(
    language: Optional[str] = None,
    min_stars: Optional[int] = None,
    max_stars: Optional[int] = None,
    eligible_only: bool = True,
    sort_by: str = "stars",
    order: str = "desc",
    limit: int = Query(100, le=1000),
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """
    List repos with filtering and pagination.

    Query params:
    - language: Filter by programming language
    - min_stars, max_stars: Star range filter
    - eligible_only: Only show eligible repos (default: true)
    - sort_by: Field to sort by (stars, created_at, pushed_at)
    - order: Sort order (asc, desc)
    - limit: Max results (default 100, max 1000)
    - offset: Pagination offset
    """
    query = db.query(Repo)

    if eligible_only:
        query = query.filter(Repo.eligible == True)

    if language:
        query = query.filter(Repo.language == language)

    if min_stars:
        query = query.filter(Repo.stars >= min_stars)

    if max_stars:
        query = query.filter(Repo.stars <= max_stars)

    # Sorting
    sort_field = getattr(Repo, sort_by, Repo.stars)
    if order == "desc":
        query = query.order_by(sort_field.desc())
    else:
        query = query.order_by(sort_field.asc())

    total = query.count()
    repos = query.offset(offset).limit(limit).all()

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "repos": [
            {
                "id": repo.id,
                "github_id": repo.github_id,
                "full_name": repo.full_name,
                "owner": repo.owner,
                "name": repo.name,
                "language": repo.language,
                "stars": repo.stars,
                "forks": repo.forks,
                "created_at": repo.created_at.isoformat(),
                "pushed_at": repo.pushed_at.isoformat(),
                "eligible": repo.eligible,
                "first_discovered_at": repo.first_discovered_at.isoformat(),
            }
            for repo in repos
        ],
    }


@router.get("/top-velocity")
def get_top_velocity_repos(
    days: int = Query(7, ge=1, le=30),
    limit: int = Query(20, le=100),
    db: Session = Depends(get_db),
):
    """
    Get repos with highest star velocity (stars gained per day).

    This is the key metric for finding fast-growing projects before VCs.

    Query params:
    - days: Time window to calculate velocity (default: 7, max: 30)
    - limit: Max results (default: 20, max: 100)
    """
    cutoff_date = datetime.utcnow() - timedelta(days=days)

    # Get repos with at least 2 snapshots in the time window
    repos_with_velocity = []

    eligible_repos = db.query(Repo).filter(Repo.eligible == True).all()

    for repo in eligible_repos:
        # Get oldest and newest snapshots in window
        oldest_snapshot = (
            db.query(DiscoverySnapshot)
            .filter(
                DiscoverySnapshot.repo_id == repo.id,
                DiscoverySnapshot.snapshot_date >= cutoff_date
            )
            .order_by(DiscoverySnapshot.snapshot_date.asc())
            .first()
        )

        newest_snapshot = (
            db.query(DiscoverySnapshot)
            .filter(DiscoverySnapshot.repo_id == repo.id,
                    DiscoverySnapshot.snapshot_date >= cutoff_date)
            .order_by(DiscoverySnapshot.snapshot_date.desc())
            .first()
        )

        if oldest_snapshot and newest_snapshot and oldest_snapshot.id != newest_snapshot.id:
            star_diff = newest_snapshot.stars - oldest_snapshot.stars
            time_diff = (newest_snapshot.snapshot_date - oldest_snapshot.snapshot_date).total_seconds() / 86400

            if time_diff > 0:
                velocity = star_diff / time_diff
                growth_pct = (star_diff / oldest_snapshot.stars * 100) if oldest_snapshot.stars > 0 else 0

                repos_with_velocity.append({
                    "repo": repo,
                    "velocity": velocity,
                    "star_diff": star_diff,
                    "growth_pct": growth_pct,
                    "oldest_stars": oldest_snapshot.stars,
                    "newest_stars": newest_snapshot.stars,
                    "days_measured": time_diff,
                })

    # Sort by velocity descending
    repos_with_velocity.sort(key=lambda x: x["velocity"], reverse=True)
    top_repos = repos_with_velocity[:limit]

    return {
        "time_window_days": days,
        "repos_analyzed": len(eligible_repos),
        "repos_with_data": len(repos_with_velocity),
        "top_velocity": [
            {
                "rank": i + 1,
                "full_name": r["repo"].full_name,
                "owner": r["repo"].owner,
                "name": r["repo"].name,
                "language": r["repo"].language,
                "velocity_stars_per_day": round(r["velocity"], 2),
                "stars_gained": r["star_diff"],
                "growth_percent": round(r["growth_pct"], 1),
                "current_stars": r["newest_stars"],
                "days_measured": round(r["days_measured"], 1),
                "github_url": f"https://github.com/{r['repo'].full_name}",
            }
            for i, r in enumerate(top_repos)
        ],
    }
