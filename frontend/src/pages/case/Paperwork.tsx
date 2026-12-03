import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api, STATUS_LABEL, type Estate, type PaperworkStep, type TaskStatus } from '../../api'
import type { CaseCtx } from '../CaseView'

const STATUSES: TaskStatus[] = ['todo', 'in_progress', 'done', 'not_needed']

export default function Paperwork({ c, refresh }: CaseCtx) {
  const [steps, setSteps] = useState<PaperworkStep[]>([])
  const [open, setOpen] = useState<string | null>(null)

  const load = useCallback(() => {
    api.paperwork(c.id).then((s) => {
      setSteps(s)
      setOpen((o) => o ?? s.find((x) => x.status !== 'done' && x.status !== 'not_needed')?.key ?? null)
    })
    refresh()
  }, [c.id, refresh])
  useEffect(load, [load])

  async function setStatus(step: PaperworkStep, status: TaskStatus) {
    await api.updatePaperwork(c.id, step.key, { status })
    load()
  }

  async function saveNotes(step: PaperworkStep, notes: string) {
    if ((step.notes ?? '') === notes) return
    await api.updatePaperwork(c.id, step.key, { notes: notes || null })
    load()
  }

  return (
    <div className="stack">
      <p className="muted" style={{ maxWidth: '42rem' }}>
        The official side of things, in the order it usually happens. These steps are for Ontario.
        The funeral home handles a lot of it, so ask them first.
      </p>

      {steps.map((s, i) => {
        const isOpen = open === s.key
        const finished = s.status === 'done' || s.status === 'not_needed'
        return (
          <div className="card" key={s.key} style={{ marginBottom: 0 }}>
            <div className="row spread" style={{ cursor: 'pointer' }} onClick={() => setOpen(isOpen ? null : s.key)}>
              <div className="row" style={{ flexWrap: 'nowrap', gap: '.9rem' }}>
                <div className="step-num" style={{ margin: 0, ...(finished ? { background: 'var(--ok-soft)', color: 'var(--ok)' } : {}) }}>
                  {finished ? '✓' : i + 1}
                </div>
                <div>
                  <h3 style={{ margin: 0 }} className={finished ? 'done' : ''}>{s.title}</h3>
                  <span className="muted small">{s.who}</span>
                </div>
              </div>
              <span className={`pill ${s.status === 'done' ? 'ok' : s.status === 'in_progress' ? '' : 'warn'}`} style={s.status === 'not_needed' || s.status === 'todo' ? { background: 'var(--cream-deep)', color: 'var(--muted)' } : undefined}>
                {STATUS_LABEL[s.status]}
              </span>
            </div>

            {isOpen && (
              <div className="stack" style={{ marginTop: '1rem' }}>
                <p style={{ margin: 0 }}>{s.summary}</p>
                {s.details.length > 0 && (
                  <ul className="muted" style={{ margin: 0, paddingLeft: '1.2rem' }}>
                    {s.details.map((d) => <li key={d} style={{ marginBottom: '.3rem' }}>{d}</li>)}
                  </ul>
                )}
                {s.links.length > 0 && (
                  <div className="row">
                    {s.links.map((l) => (
                      <a key={l.url} className="btn secondary" href={l.url} target="_blank" rel="noreferrer">{l.label} ↗</a>
                    ))}
                  </div>
                )}
                <div className="seg">
                  {STATUSES.map((st) => (
                    <button key={st} className={s.status === st ? 'on' : ''} onClick={() => setStatus(s, st)}>{STATUS_LABEL[st]}</button>
                  ))}
                </div>
                <div>
                  <label>Notes <span className="muted">(who you spoke to, reference numbers…)</span></label>
                  <textarea defaultValue={s.notes ?? ''} onBlur={(e) => saveNotes(s, e.target.value)} style={{ minHeight: 60 }} />
                </div>
                {s.key === 'find_lawyer' && <LawyerIntake caseId={c.id} />}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}

const YNU = [
  { v: 'yes', l: 'Yes' },
  { v: 'no', l: 'No' },
  { v: 'unsure', l: 'Not sure' },
]

function LawyerIntake({ caseId }: { caseId: number }) {
  const [e, setE] = useState<Estate>({})
  const [saved, setSaved] = useState(false)
  const [draft, setDraft] = useState<{ to: string | null; subject: string; body: string; source: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    api.estate(caseId).then((x) => x && setE(x))
  }, [caseId])

  const set = (k: keyof Estate) => (ev: { target: { value: string } }) => {
    setSaved(false)
    setE({ ...e, [k]: ev.target.value })
  }

  const clean = () =>
    Object.fromEntries(Object.entries(e).map(([k, v]) => [k, typeof v === 'string' ? v.trim() || null : v])) as Estate

  async function save(ev?: FormEvent) {
    ev?.preventDefault()
    await api.saveEstate(caseId, clean())
    setSaved(true)
  }

  async function writeEmail() {
    setBusy(true)
    try {
      await api.saveEstate(caseId, clean())
      setDraft(await api.lawyerEmail(caseId))
    } finally {
      setBusy(false)
    }
  }

  const mailto = draft
    ? `mailto:${encodeURIComponent(draft.to ?? '')}?subject=${encodeURIComponent(draft.subject)}&body=${encodeURIComponent(draft.body)}`
    : ''

  const choice = (k: 'has_will' | 'owned_home') => (
    <div className="seg">
      {YNU.map((o) => (
        <button type="button" key={o.v} className={e[k] === o.v ? 'on' : ''} onClick={() => { setSaved(false); setE({ ...e, [k]: o.v }) }}>{o.l}</button>
      ))}
    </div>
  )

  return (
    <div style={{ background: 'var(--cream)', borderRadius: 16, padding: '1.25rem', marginTop: '.5rem' }}>
      <h3>Before you call: a quick summary for the lawyer</h3>
      <p className="muted small">
        Fill in what you know and skip the rest. I'll turn it into an email you can send, so the free consultation goes further.
      </p>
      <form className="stack" onSubmit={save}>
        <div className="grid two">
          <div><label>Is there a will?</label>{choice('has_will')}</div>
          <div><label>Did they own a home?</label>{choice('owned_home')}</div>
        </div>
        <div className="grid two">
          <div><label>Where is the will?</label><input value={e.will_location ?? ''} onChange={set('will_location')} placeholder="Safe at home, with their lawyer…" /></div>
          <div><label>Executor named in the will</label><input value={e.executor_name ?? ''} onChange={set('executor_name')} /></div>
        </div>
        <div>
          <label>Other assets <span className="muted">(roughly: bank accounts, investments, pensions, car…)</span></label>
          <textarea value={e.assets ?? ''} onChange={set('assets')} style={{ minHeight: 60 }} />
        </div>
        <div>
          <label>Debts you know of <span className="muted">(optional)</span></label>
          <input value={e.debts ?? ''} onChange={set('debts')} placeholder="Mortgage, credit cards, line of credit…" />
        </div>
        <div>
          <label>What do you want to ask?</label>
          <input value={e.questions ?? ''} onChange={set('questions')} placeholder="Do we need probate? What does the executor have to do first?" />
        </div>
        <div className="grid two">
          <div><label>Lawyer's name <span className="muted">(if you have one)</span></label><input value={e.lawyer_name ?? ''} onChange={set('lawyer_name')} /></div>
          <div><label>Lawyer's email</label><input type="email" value={e.lawyer_email ?? ''} onChange={set('lawyer_email')} /></div>
        </div>
        <div className="row">
          <button type="button" className="primary" onClick={writeEmail} disabled={busy}>{busy ? 'Writing…' : 'Write the email'}</button>
          <button className="secondary">Save</button>
          {saved && <span className="muted small">Saved.</span>}
        </div>
      </form>

      {draft && (
        <div className="stack" style={{ marginTop: '1.25rem' }}>
          <div>
            <label>Subject</label>
            <input value={draft.subject} onChange={(ev) => setDraft({ ...draft, subject: ev.target.value })} />
          </div>
          <div>
            <label>Email</label>
            <textarea value={draft.body} onChange={(ev) => setDraft({ ...draft, body: ev.target.value })} style={{ minHeight: 280 }} />
          </div>
          <div className="row">
            <a className="btn primary" href={mailto}>Open in my email</a>
            <button
              className="secondary"
              onClick={async () => {
                await navigator.clipboard.writeText(`${draft.subject}\n\n${draft.body}`)
                setCopied(true)
                setTimeout(() => setCopied(false), 2000)
              }}
            >
              {copied ? 'Copied' : 'Copy'}
            </button>
            {!draft.to && <span className="muted small">Add the lawyer's email above to fill in the "To" line.</span>}
          </div>
        </div>
      )}
    </div>
  )
}
