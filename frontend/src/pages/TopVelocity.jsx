import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import axios from 'axios'

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'

export default function TopVelocity() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [days, setDays] = useState(7)

  useEffect(() => {
    setLoading(true)
    axios.get(`${API_BASE}/api/universe/top-velocity?days=${days}&limit=30`)
      .then(res => {
        setData(res.data)
        setLoading(false)
      })
      .catch(err => {
        console.error(err)
        setLoading(false)
      })
  }, [days])

  if (loading) return <div className="loading">Loading...</div>

  return (
    <div className="top-velocity">
      <section className="hero">
        <h1>Top Velocity</h1>
        <p className="subtitle">Fastest growing projects - find them before VCs do</p>
      </section>

      <section className="controls">
        <label>
          Time window:
          <select value={days} onChange={e => setDays(Number(e.target.value))}>
            <option value={7}>Last 7 days</option>
            <option value={14}>Last 14 days</option>
            <option value={30}>Last 30 days</option>
          </select>
        </label>
        {data && (
          <span className="stats-badge">
            {data.repos_with_data} repos with velocity data
          </span>
        )}
      </section>

      {data?.top_velocity?.length > 0 ? (
        <section className="velocity-table">
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Repository</th>
                <th>Language</th>
                <th>Velocity</th>
                <th>Stars Gained</th>
                <th>Growth %</th>
                <th>Current Stars</th>
              </tr>
            </thead>
            <tbody>
              {data.top_velocity.map(repo => (
                <tr key={repo.full_name} className={repo.rank <= 3 ? 'top-rank' : ''}>
                  <td className="rank">
                    {repo.rank <= 3 ? ['🥇', '🥈', '🥉'][repo.rank - 1] : repo.rank}
                  </td>
                  <td>
                    <Link to={`/repos/${repo.owner}/${repo.name}`} className="repo-link">
                      {repo.full_name}
                    </Link>
                  </td>
                  <td>{repo.language || 'N/A'}</td>
                  <td className="velocity">
                    <span className="velocity-value">+{repo.velocity_stars_per_day}</span>
                    <span className="velocity-unit">/day</span>
                  </td>
                  <td className="stars-gained">+{repo.stars_gained.toLocaleString()}</td>
                  <td className="growth-pct">
                    <span className={repo.growth_percent > 10 ? 'high-growth' : ''}>
                      +{repo.growth_percent}%
                    </span>
                  </td>
                  <td>{repo.current_stars.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : (
        <section className="no-data">
          <p>No velocity data available. Run the discovery pipeline to collect snapshots.</p>
        </section>
      )}

      <section className="info-box">
        <h3>How Velocity is Calculated</h3>
        <p>
          Star velocity measures how many stars a repository gains per day.
          We compare snapshots from the beginning and end of the selected time window.
          High velocity projects are often indicators of emerging technologies or viral adoption.
        </p>
      </section>
    </div>
  )
}
