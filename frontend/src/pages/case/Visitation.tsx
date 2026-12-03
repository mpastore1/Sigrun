import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, type EventDetails } from '../../api'
import type { CaseCtx } from '../CaseView'

const EMPTY: EventDetails = {
  title: 'Visitation',
  starts_at: '',
  ends_at: '',
  venue_name: '',
  address: '',
  livestream_url: '',
  obituary_url: '',
  details: '',
}

export default function Visitation({ c, refresh }: CaseCtx) {
  const [ev, setEv] = useState<EventDetails>(EMPTY)
  const [slug, setSlug] = useState<string | undefined>()
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api.event(c.id).then((e) => {
      if (e) {
        setEv({ ...EMPTY, ...Object.fromEntries(Object.entries(e).map(([k, v]) => [k, v ?? ''])) })
        setSlug(e.slug)
      }
    })
  }, [c.id])

  const set = (k: keyof EventDetails) => (e: { target: { value: string } }) => {
    setSaved(false)
    setEv({ ...ev, [k]: e.target.value })
  }

  async function save(e: FormEvent) {
    e.preventDefault()
    setError('')
    try {
      const clean = Object.fromEntries(
        Object.entries(ev).filter(([k]) => k !== 'id' && k !== 'slug').map(([k, v]) => [k, typeof v === 'string' ? v.trim() || null : v]),
      ) as EventDetails
      const out = await api.saveEvent(c.id, { ...clean, title: clean.title || 'Visitation' })
      setSlug(out.slug)
      setSaved(true)
      refresh()
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <div className="grid two" style={{ alignItems: 'start' }}>
      <form className="card stack" onSubmit={save}>
        <h3>Visitation details</h3>
        <div>
          <label>What is it called?</label>
          <input value={ev.title} onChange={set('title')} placeholder="Visitation, Funeral Mass, Celebration of Life…" />
        </div>
        <div className="row" style={{ flexWrap: 'nowrap' }}>
          <div style={{ flex: 1 }}>
            <label>Starts</label>
            <input type="datetime-local" value={ev.starts_at ?? ''} onChange={set('starts_at')} />
          </div>
          <div style={{ flex: 1 }}>
            <label>Ends</label>
            <input type="datetime-local" value={ev.ends_at ?? ''} onChange={set('ends_at')} />
          </div>
        </div>
        <div>
          <label>Place</label>
          <input value={ev.venue_name ?? ''} onChange={set('venue_name')} placeholder="Highland Funeral Home" />
        </div>
        <div>
          <label>Address</label>
          <input value={ev.address ?? ''} onChange={set('address')} />
        </div>
        <div>
          <label>Anything else guests should know <span className="muted">(optional)</span></label>
          <textarea value={ev.details ?? ''} onChange={set('details')} placeholder="In lieu of flowers, donations to… Parking is behind the building." />
        </div>
        <div>
          <label>Livestream link <span className="muted">(optional)</span></label>
          <input value={ev.livestream_url ?? ''} onChange={set('livestream_url')} />
        </div>
        <div>
          <label>Obituary link <span className="muted">(optional)</span></label>
          <input value={ev.obituary_url ?? ''} onChange={set('obituary_url')} />
        </div>
        {error && <p className="error">{error}</p>}
        <div className="row">
          <button className="primary">Save</button>
          {saved && <span className="muted small">Saved.</span>}
        </div>
      </form>

      <div className="card">
        <h3>The event page</h3>
        {slug ? (
          <>
            <p className="muted small">
              Everyone you invite gets their own link to this page, so their RSVP is matched to them. You can also share the general link anywhere.
            </p>
            <p><a href={`/e/${slug}`} target="_blank" rel="noreferrer">{window.location.origin}/e/{slug}</a></p>
            <Link to="../messages" className="btn primary">Send invitations →</Link>
          </>
        ) : (
          <p className="muted small">Save the details and we'll create a simple page where people can see the time and place, RSVP, and leave a message for the family.</p>
        )}
      </div>
    </div>
  )
}
