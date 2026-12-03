import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, TIER_LABEL, type DraftResult, type Message, type MessageKind, type Tier } from '../../api'
import type { CaseCtx } from '../CaseView'

const KIND_LABEL: Record<MessageKind, string> = {
  death_notice: 'Letting people know',
  invitation: 'Visitation invitations',
}

export default function Messages({ c, summary, refresh }: CaseCtx) {
  const [kind, setKind] = useState<MessageKind>('death_notice')
  const [all, setAll] = useState<Message[]>([])
  const [tiers, setTiers] = useState<Tier[]>([2, 3])
  const [instructions, setInstructions] = useState('')
  const [busy, setBusy] = useState('')
  const [result, setResult] = useState<DraftResult | null>(null)
  const [confirming, setConfirming] = useState(false)
  const [note, setNote] = useState('')
  const [error, setError] = useState('')

  const load = useCallback(() => {
    api.messages(c.id).then(setAll)
    refresh()
  }, [c.id, refresh])
  useEffect(load, [load])

  useEffect(() => {
    // Sensible defaults: immediate family get a call, not a text, for the news itself.
    setTiers(kind === 'death_notice' ? [2, 3] : [1, 2, 3])
    setResult(null)
    setConfirming(false)
    setNote('')
  }, [kind])

  const msgs = all.filter((m) => m.kind === kind)
  const by = (s: Message['status']) => msgs.filter((m) => m.status === s)
  const drafts = by('draft'), approved = by('approved'), sent = by('sent'), failed = by('failed'), skipped = by('skipped')
  const needsEvent = kind === 'invitation' && !summary?.has_event

  async function run<T>(label: string, fn: () => Promise<T>) {
    setBusy(label)
    setError('')
    try {
      return await fn()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy('')
    }
  }

  async function draft() {
    const r = await run('draft', () => api.draft(c.id, kind, tiers, instructions || undefined))
    if (r) {
      setResult(r)
      load()
    }
  }

  async function send() {
    const r = await run('send', () => api.send(c.id, kind))
    if (r) {
      setNote(
        `${r.sent} sent${r.failed ? `, ${r.failed} failed` : ''}.` +
          (r.mode === 'dry_run' ? ' (Test mode: nothing actually left the server.)' : ''),
      )
      setConfirming(false)
      load()
    }
  }

  async function update(m: Message, patch: { body?: string; status?: Message['status'] }) {
    await run('msg', () => api.updateMessage(m.id, patch))
    load()
  }

  return (
    <div className="stack">
      <div className="seg">
        {(Object.keys(KIND_LABEL) as MessageKind[]).map((k) => (
          <button key={k} className={k === kind ? 'on' : ''} onClick={() => setKind(k)}>{KIND_LABEL[k]}</button>
        ))}
      </div>

      {needsEvent ? (
        <div className="card"><p>First, <Link to="../visitation">add the visitation details</Link>. Each invitation will include a personal link to RSVP.</p></div>
      ) : (
        <div className="card stack">
          <h3>1. Draft</h3>
          <p className="muted small">
            We'll write one message per group and personalize it with each person's name
            {kind === 'invitation' ? ' and their own RSVP link' : ''}. Nothing is sent until you approve it.
          </p>
          <div>
            <label>Who should get this?</label>
            {([1, 2, 3] as Tier[]).map((t) => (
              <label key={t} className="check" style={{ fontWeight: 400 }}>
                <input
                  type="checkbox"
                  checked={tiers.includes(t)}
                  onChange={() => setTiers(tiers.includes(t) ? tiers.filter((x) => x !== t) : [...tiers, t].sort())}
                />
                <span>
                  {TIER_LABEL[t]} <span className="muted">({summary?.by_tier[t] ?? 0})</span>
                  {t === 1 && kind === 'death_notice' && <span className="muted small"> · usually better as a phone call</span>}
                </span>
              </label>
            ))}
          </div>
          <div>
            <label>Anything we should say or avoid? <span className="muted">(optional)</span></label>
            <input value={instructions} onChange={(e) => setInstructions(e.target.value)} placeholder="Keep it short. Mention she loved her garden. Don't mention the hospital." />
          </div>
          <div className="row">
            <button className="primary" onClick={draft} disabled={!tiers.length || !!busy}>
              {busy === 'draft' ? 'Writing…' : msgs.some((m) => m.status !== 'sent') ? 'Redraft unsent messages' : 'Draft messages'}
            </button>
          </div>
          {result && (
            <p className="muted small">
              Drafted {result.created}.
              {result.skipped.length > 0 && ` Skipped ${result.skipped.map((s) => `${s.name} (${s.reason})`).join(', ')}.`}
            </p>
          )}
        </div>
      )}

      {(drafts.length > 0 || approved.length > 0) && (
        <div className="card stack">
          <div className="row spread">
            <h3>2. Review</h3>
            {drafts.length > 0 && (
              <button className="secondary" onClick={() => run('approve', () => api.approveAll(c.id, kind)).then(load)} disabled={!!busy}>
                Approve all {drafts.length}
              </button>
            )}
          </div>
          <p className="muted small">Read each one. Edit anything that doesn't sound like you, or skip people who should hear another way.</p>
          {[...drafts, ...approved].map((m) => <MessageRow key={m.id} m={m} onUpdate={update} />)}
        </div>
      )}

      {approved.length > 0 && (
        <div className="card stack">
          <h3>3. Send</h3>
          {!confirming ? (
            <button className="primary" onClick={() => setConfirming(true)}>Send {approved.length} approved message{approved.length > 1 ? 's' : ''}…</button>
          ) : (
            <div className="notice stack">
              <p style={{ margin: 0 }}>
                This will text {approved.length} {approved.length > 1 ? 'people' : 'person'}: {approved.map((m) => m.contact.name).join(', ')}. Texts can't be unsent.
              </p>
              <div className="row">
                <button className="primary" onClick={send} disabled={!!busy}>{busy === 'send' ? 'Sending…' : 'Yes, send now'}</button>
                <button className="secondary" onClick={() => setConfirming(false)}>Not yet</button>
              </div>
            </div>
          )}
        </div>
      )}
      {note && <p className="muted">{note}</p>}
      {error && <p className="error">{error}</p>}

      {failed.length > 0 && (
        <div className="card">
          <h3>Didn't go through</h3>
          {failed.map((m) => (
            <div className="msg" key={m.id}>
              <strong>{m.contact.name}</strong> <span className="muted small">{m.error}</span>
              <div className="row" style={{ marginTop: '.4rem' }}>
                <button className="secondary" onClick={() => update(m, { status: 'approved' })}>Try again</button>
                <button className="ghost" onClick={() => update(m, { status: 'skipped' })}>Skip</button>
              </div>
            </div>
          ))}
        </div>
      )}

      {sent.length > 0 && (
        <div className="card">
          <h3>Sent ({sent.length})</h3>
          {sent.map((m) => (
            <div className="msg sent" key={m.id}>
              <div className="row spread">
                <strong>{m.contact.name}</strong>
                <span className="muted small">{m.sent_at && new Date(m.sent_at + (m.sent_at.endsWith('Z') ? '' : 'Z')).toLocaleString()}</span>
              </div>
              <div className="thread" style={{ marginTop: '.5rem' }}>
                <div className="bubble me" style={{ opacity: .85 }}>{m.body}</div>
              </div>
            </div>
          ))}
        </div>
      )}

      {skipped.length > 0 && (
        <p className="muted small">
          Skipped: {skipped.map((m, i) => (
            <span key={m.id}>
              {i > 0 && ', '}
              {m.contact.name} <button className="ghost small" onClick={() => update(m, { status: 'draft' })}>undo</button>
            </span>
          ))}
        </p>
      )}
    </div>
  )
}

function MessageRow({ m, onUpdate }: { m: Message; onUpdate: (m: Message, p: { body?: string; status?: Message['status'] }) => void }) {
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(m.body)
  useEffect(() => setText(m.body), [m.body])
  const approved = m.status === 'approved'

  return (
    <div className="msg">
      <div className="row spread">
        <span>
          <strong>{m.contact.name}</strong>
          <span className="muted small"> · {m.contact.relationship || TIER_LABEL[m.contact.tier]} · {m.contact.phone}</span>
        </span>
        {approved && <span className="pill ok">Approved</span>}
      </div>
      {editing ? (
        <textarea value={text} onChange={(e) => setText(e.target.value)} />
      ) : (
        <div className="thread" style={{ margin: '.75rem 0' }}>
          <div className="bubble me">{m.body}</div>
        </div>
      )}
      <div className="row">
        {editing ? (
          <>
            <button className="primary" onClick={() => { onUpdate(m, { body: text, status: 'approved' }); setEditing(false) }}>Save & approve</button>
            <button className="ghost" onClick={() => { setText(m.body); setEditing(false) }}>Cancel</button>
          </>
        ) : (
          <>
            {!approved && <button className="primary" onClick={() => onUpdate(m, { status: 'approved' })}>Approve</button>}
            {approved && <button className="secondary" onClick={() => onUpdate(m, { status: 'draft' })}>Unapprove</button>}
            <button className="ghost" onClick={() => setEditing(true)}>Edit</button>
            <button className="ghost" onClick={() => onUpdate(m, { status: 'skipped' })}>Skip</button>
          </>
        )}
        <span className="muted small" style={{ marginLeft: 'auto' }}>{m.body.length} chars</span>
      </div>
    </div>
  )
}
