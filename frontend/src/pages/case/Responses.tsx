import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type RSVP } from '../../api'
import type { CaseCtx } from '../CaseView'

const LABEL = { yes: 'Coming', maybe: 'Maybe', no: "Can't come" } as const

export default function Responses({ c, summary }: CaseCtx) {
  const [rows, setRows] = useState<RSVP[]>([])
  useEffect(() => {
    api.rsvps(c.id).then(setRows)
  }, [c.id])

  if (!summary?.has_event)
    return <p className="muted">Responses appear here once you've <Link to="../visitation">added the visitation</Link> and invited people.</p>

  const notes = rows.filter((r) => r.note)
  const count = (a: RSVP['attending']) => rows.filter((r) => r.attending === a).reduce((n, r) => n + (a === 'no' ? 1 : r.party_size), 0)

  return (
    <div className="stack">
      <div className="grid two">
        <div className="card"><div className="stat">{count('yes')}</div><div className="muted small">people coming</div></div>
        <div className="card"><div className="stat">{count('maybe')}</div><div className="muted small">maybe</div></div>
        <div className="card"><div className="stat">{count('no')}</div><div className="muted small">can't make it</div></div>
      </div>

      {notes.length > 0 && (
        <div className="card">
          <h3>Messages for the family</h3>
          {notes.map((r) => (
            <div key={r.id} style={{ padding: '.6rem 0', borderBottom: '1px solid var(--line)' }}>
              <p style={{ whiteSpace: 'pre-wrap', marginBottom: '.25rem' }}>{r.note}</p>
              <span className="muted small">{r.name}</span>
            </div>
          ))}
        </div>
      )}

      <div className="card">
        <h3>Everyone who responded</h3>
        {rows.length === 0 ? (
          <p className="muted small">No responses yet.</p>
        ) : (
          <table>
            <thead><tr><th>Name</th><th>Response</th><th>Party</th><th>When</th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td>{r.name}{!r.contact_id && <span className="muted small"> · via shared link</span>}</td>
                  <td>{LABEL[r.attending]}</td>
                  <td>{r.attending === 'no' ? '' : r.party_size}</td>
                  <td className="muted small">{new Date(r.created_at + (r.created_at.endsWith('Z') ? '' : 'Z')).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
