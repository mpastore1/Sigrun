import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type Contact } from '../../api'
import type { CaseCtx } from '../CaseView'

export default function Overview({ c, summary, refresh }: CaseCtx) {
  const [inner, setInner] = useState<Contact[]>([])

  useEffect(() => {
    api.contacts(c.id).then((all) => setInner(all.filter((x) => x.tier === 1)))
  }, [c.id])

  async function toggleCalled(ct: Contact) {
    const updated = await api.updateContact(ct.id, { called: !ct.called })
    setInner((xs) => xs.map((x) => (x.id === ct.id ? updated : x)))
    refresh()
  }

  const notice = summary?.messages.death_notice ?? {}
  const invites = summary?.messages.invitation ?? {}
  const steps = [
    { done: (summary?.contacts ?? 0) > 0, label: 'Add the people who should hear', to: '../people' },
    {
      done: !!summary && summary.inner_total > 0 && summary.inner_called === summary.inner_total,
      label: 'Call immediate family personally',
      to: '',
    },
    { done: (notice.sent ?? 0) > 0, label: 'Let everyone else know', to: '../messages' },
    { done: !!summary?.has_event, label: 'Add the visitation details', to: '../visitation' },
    { done: (invites.sent ?? 0) > 0, label: 'Send invitations', to: '../messages' },
    {
      done: !!summary && summary.paperwork_done === summary.paperwork_total,
      label: `Death certificate, will & lawyer${summary ? ` (${summary.paperwork_done}/${summary.paperwork_total})` : ''}`,
      to: '../paperwork',
    },
    {
      done: !!summary && summary.accounts.total > 0 && summary.accounts.done === summary.accounts.total,
      label: `Their online accounts${summary?.accounts.total ? ` (${summary.accounts.done}/${summary.accounts.total})` : ''}`,
      to: '../accounts',
    },
  ]

  return (
    <div className="grid two" style={{ alignItems: 'start' }}>
      <div className="card">
        <h3>Next steps</h3>
        <p className="muted small">Take these one at a time. There's no rush to do them all today.</p>
        {steps.map((s) => (
          <div key={s.label} className="check">
            <input type="checkbox" checked={s.done} readOnly />
            {s.to ? <Link to={s.to} className={s.done ? 'done' : ''}>{s.label}</Link> : <span className={s.done ? 'done' : ''}>{s.label}</span>}
          </div>
        ))}
      </div>

      <div>
        <div className="card">
          <h3>Call list: immediate family</h3>
          <p className="muted small">
            The closest people deserve to hear this in a voice, not a text. Tick each person once someone has spoken with them.
          </p>
          {inner.length === 0 && (
            <p className="small">No one yet. <Link to="../people">Add people</Link> and mark them "Immediate family".</p>
          )}
          {inner.map((ct) => (
            <label key={ct.id} className="check" style={{ fontWeight: 400 }}>
              <input type="checkbox" checked={ct.called} onChange={() => toggleCalled(ct)} />
              <span className={ct.called ? 'done' : ''}>
                {ct.name}
                {ct.relationship && <span className="muted"> · {ct.relationship}</span>}
                {ct.phone && <> · <a href={`tel:${ct.phone}`}>{ct.phone}</a></>}
              </span>
            </label>
          ))}
        </div>

        {summary && (
          <div className="grid two">
            <div className="card">
              <div className="stat">{(notice.sent ?? 0) + (invites.sent ?? 0)}</div>
              <div className="muted small">texts sent</div>
            </div>
            <div className="card">
              <div className="stat">{summary.rsvp.attending_people}</div>
              <div className="muted small">people coming</div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
