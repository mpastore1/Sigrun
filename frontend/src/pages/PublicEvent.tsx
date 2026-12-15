import { useEffect, useState, type FormEvent } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'
import { api, displayName, formatWhen, type Attending, type PublicEvent as PE } from '../api'

export default function PublicEvent() {
  const { slug = '' } = useParams()
  const [params] = useSearchParams()
  const token = params.get('t')
  const [data, setData] = useState<PE | null>(null)
  const [error, setError] = useState('')
  const [done, setDone] = useState(false)
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState({ name: '', attending: 'yes' as Attending, party_size: 1, note: '' })

  useEffect(() => {
    api
      .publicEvent(slug, token)
      .then((d) => {
        setData(d)
        if (d.guest) setForm((f) => ({ ...f, name: d.guest!.name }))
      })
      .catch(() => setError("We couldn't find this event. Please check the link."))
  }, [slug, token])

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    try {
      await api.rsvp(slug, { ...form, note: form.note || undefined, token })
      setDone(true)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  if (error && !data) return <div className="memorial"><p>{error}</p></div>
  if (!data) return <div className="memorial" />
  const ev = data.event
  const mapUrl = ev.address ? `https://maps.google.com/?q=${encodeURIComponent(ev.address)}` : null

  return (
    <>
    <header className="memorial">
      <img className="wing" src="/brand/sigrun-wing-white.svg" alt="" />
      <p className="eyebrow">In loving memory of</p>
      <h1>{data.deceased_name}</h1>
      {data.preferred_name && <p className="aka">“{data.preferred_name}”</p>}
    </header>
    <div className="public">

      <div className="card stack">
        <h2>{ev.title}</h2>
        {ev.starts_at && <p><strong>{formatWhen(ev.starts_at, ev.ends_at)}</strong></p>}
        {(ev.venue_name || ev.address) && (
          <p>
            {ev.venue_name}
            {ev.venue_name && ev.address && <br />}
            {ev.address}
            {mapUrl && <> · <a href={mapUrl} target="_blank" rel="noreferrer">Map</a></>}
          </p>
        )}
        {ev.details && <p style={{ whiteSpace: 'pre-wrap' }}>{ev.details}</p>}
        <div className="row">
          {ev.livestream_url && <a href={ev.livestream_url} target="_blank" rel="noreferrer">Watch the livestream</a>}
          {ev.obituary_url && <a href={ev.obituary_url} target="_blank" rel="noreferrer">Read the obituary</a>}
        </div>
      </div>

      <div className="card">
        {done ? (
          <>
            <h3>Thank you.</h3>
            <p className="muted">The family has received your response{form.note ? ' and your message' : ''}.</p>
          </>
        ) : (
          <form className="stack" onSubmit={submit}>
            <h3>{data.guest?.responded ? 'Update your response' : 'Will you be able to come?'}</h3>
            <div className="choice">
              {(['yes', 'maybe', 'no'] as Attending[]).map((a) => (
                <button
                  type="button"
                  key={a}
                  className={form.attending === a ? 'primary' : 'secondary'}
                  onClick={() => setForm({ ...form, attending: a })}
                >
                  {a === 'yes' ? "I'll be there" : a === 'maybe' ? 'Not sure yet' : "Can't make it"}
                </button>
              ))}
            </div>
            <div>
              <label>Your name</label>
              <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </div>
            {form.attending !== 'no' && (
              <div>
                <label>How many people, including you?</label>
                <input
                  type="number" min={1} max={20} value={form.party_size}
                  onChange={(e) => setForm({ ...form, party_size: Number(e.target.value) || 1 })}
                />
              </div>
            )}
            <div>
              <label>A message for the family <span className="muted">(optional)</span></label>
              <textarea
                value={form.note}
                onChange={(e) => setForm({ ...form, note: e.target.value })}
                placeholder={`A memory of ${displayName(data)}, or a few words of support`}
              />
            </div>
            {error && <p className="error">{error}</p>}
            <button className="primary" disabled={busy}>Send</button>
          </form>
        )}
      </div>
      <p className="muted small" style={{ textAlign: 'center' }}>Shared by {data.family_contact} on behalf of the family.</p>
      <div className="footer-mark"><img src="/brand/sigrun-wing-logo-color.svg" alt="Sigrun" /></div>
    </div>
    </>
  )
}
