import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  concierge, KIND_LABEL, niceDate, OPS_STATUS, timeAgo,
  type AskBody, type CStatus, type OpsCase, type OpsTask, type Option, type TaskKind,
} from '../../api'
import type { CaseCtx } from '../CaseView'

export default function Concierge({ c }: CaseCtx) {
  const [data, setData] = useState<OpsCase | null>(null)
  const [error, setError] = useState('')
  const [params] = useSearchParams()
  const [open, setOpen] = useState<number | null>(Number(params.get('task')) || null)

  const load = useCallback(() => {
    concierge.case(c.id).then(setData).catch((e) => setError(e.message))
  }, [c.id])

  useEffect(() => {
    load()
    const t = window.setInterval(load, 15000)
    return () => window.clearInterval(t)
  }, [load])

  if (error && !data) return <p className="error">{error}</p>
  if (!data) return <p className="muted">Loading…</p>

  const active = data.tasks.filter((t) => t.status !== 'done' && t.status !== 'cancelled')
  const closed = data.tasks.filter((t) => t.status === 'done' || t.status === 'cancelled')

  return (
    <div className="ops-grid">
      <div>
        <Conversation data={data} onData={setData} caseId={c.id} />
        <FamilyLink data={data} caseId={c.id} onChange={load} />
        <div className="card">
          <h3>Timeline</h3>
          <ol className="timeline">
            {data.timeline.slice(0, 40).map((e) => (
              <li key={e.id} className={e.visible === false ? 'muted' : ''}>
                <span>{e.text}{e.visible === false && ' (team only)'}</span>
                <span className="muted small">{timeAgo(e.created_at)}</span>
              </li>
            ))}
          </ol>
        </div>
      </div>

      <div>
        <div className="row spread" style={{ marginBottom: '.75rem' }}>
          <h2 style={{ margin: 0 }}>Tasks</h2>
          <NewTask caseId={c.id} onDone={load} />
        </div>
        {active.length === 0 && <div className="card"><p className="muted" style={{ margin: 0 }}>No open tasks. They appear here when the family asks Sigrun for something, or add one yourself.</p></div>}
        {active.map((t) => (
          <TaskCard key={t.id} t={t} open={open === t.id} onToggle={() => setOpen(open === t.id ? null : t.id)} onChange={load} />
        ))}
        {closed.length > 0 && (
          <details>
            <summary className="muted small" style={{ margin: '1rem 0' }}>Done and cancelled ({closed.length})</summary>
            {closed.map((t) => (
              <TaskCard key={t.id} t={t} open={open === t.id} onToggle={() => setOpen(open === t.id ? null : t.id)} onChange={load} />
            ))}
          </details>
        )}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- conversation

function Conversation({ data, onData, caseId }: { data: OpsCase; onData: (d: OpsCase) => void; caseId: number }) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const ref = useRef<HTMLDivElement>(null)
  const attention = data.chat.filter((m) => m.needs_attention).length

  useEffect(() => {
    ref.current?.scrollTo({ top: ref.current.scrollHeight })
  }, [data.chat.length])

  async function send(e: FormEvent) {
    e.preventDefault()
    if (!text.trim()) return
    setBusy(true)
    setError('')
    try {
      onData(await concierge.teamChat(caseId, text))
      setText('')
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function seen() {
    await concierge.seen(caseId)
    onData({ ...data, chat: data.chat.map((m) => ({ ...m, needs_attention: false })) })
  }

  return (
    <div className="card">
      <div className="row spread">
        <h3 style={{ margin: 0 }}>Conversation</h3>
        {attention > 0 && <button className="ghost small" onClick={seen}>Mark {attention} as handled</button>}
      </div>
      <div className="chat-body thread ops-chat" ref={ref}>
        {data.chat.map((m) => m.role === 'notice' ? (
          <div key={m.id} className={`notice-line ${m.needs_attention ? 'attention-line' : ''}`}>{m.body} · {timeAgo(m.created_at)}</div>
        ) : (
          <div key={m.id} className={`bubble ${m.role === 'family' ? 'them' : 'me'} ${m.role === 'team' ? 'team' : ''} ${m.needs_attention ? 'attention' : ''}`}>
            <div className="from-team">
              {m.role === 'family' ? data.case.organizer_name : m.role === 'team' ? 'You (team)' : 'Sigrun'}
              {m.channel === 'sms' && ' · by text'} · {timeAgo(m.created_at)}
            </div>
            {m.body}
          </div>
        ))}
      </div>
      <form className="composer" onSubmit={send}>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Reply to the family as the Sigrun team…" />
        <button className="primary" disabled={busy || !text.trim()}>Send</button>
      </form>
      {data.access.channel !== 'web' && data.access.phone && (
        <p className="muted small" style={{ margin: '.5rem 0 0' }}>
          Also texted to {data.access.phone}{data.sms_mode === 'dry_run' ? ' (test mode: not actually sent)' : ''}.
        </p>
      )}
      {error && <p className="error">{error}</p>}
    </div>
  )
}

function FamilyLink({ data, caseId, onChange }: { data: OpsCase; caseId: number; onChange: () => void }) {
  const [copied, setCopied] = useState(false)
  const [phone, setPhone] = useState(data.access.phone ?? '')
  const [error, setError] = useState('')
  async function set(a: { channel?: string; phone?: string }) {
    setError('')
    try {
      await concierge.setAccess(caseId, a)
      onChange()
    } catch (e) {
      setError((e as Error).message)
    }
  }
  return (
    <div className="card">
      <h3>Family's page</h3>
      <div className="row">
        <input readOnly value={data.access.link} style={{ flex: 1, minWidth: 0 }} onFocus={(e) => e.target.select()} />
        <button className="secondary" onClick={() => { navigator.clipboard?.writeText(data.access.link); setCopied(true) }}>{copied ? 'Copied' : 'Copy'}</button>
        <a className="btn secondary" href={`/f/${data.access.token}`} target="_blank" rel="noreferrer">Open ↗</a>
      </div>
      <div className="row" style={{ marginTop: '.75rem' }}>
        <span className="small muted">Reach them by</span>
        <div className="seg">
          {['web', 'sms', 'both'].map((ch) => (
            <button key={ch} className={data.access.channel === ch ? 'on' : ''} onClick={() => set({ channel: ch })}>
              {ch === 'web' ? 'Page only' : ch === 'sms' ? 'Text' : 'Both'}
            </button>
          ))}
        </div>
      </div>
      <div className="row" style={{ marginTop: '.5rem' }}>
        <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Family mobile" style={{ flex: 1 }} />
        <button className="secondary" disabled={phone === (data.access.phone ?? '')} onClick={() => set({ phone })}>Save</button>
      </div>
      {error && <p className="error">{error}</p>}
    </div>
  )
}

// ---------------------------------------------------------------- tasks

const KINDS: TaskKind[] = ['find_service', 'obituary', 'notify', 'tell_people', 'visitation', 'other']

function NewTask({ caseId, onDone }: { caseId: number; onDone: () => void }) {
  const [show, setShow] = useState(false)
  const [kind, setKind] = useState<TaskKind>('find_service')
  const [title, setTitle] = useState('')
  const [due, setDue] = useState('')
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')

  async function add(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    try {
      await concierge.createTask(caseId, { kind, title, due_date: due || undefined, data: kind === 'find_service' ? { need: title } : {} })
      setTitle('')
      setDue('')
      setShow(false)
      onDone()
    } finally {
      setBusy(false)
    }
  }

  async function paperwork() {
    const r = await concierge.paperworkPlan(caseId)
    setNote(r.created ? `Added ${r.created} paperwork tasks` : 'Paperwork plan is already in place')
    onDone()
  }

  return (
    <div className="row" style={{ position: 'relative' }}>
      {note && <span className="muted small">{note}</span>}
      <button className="secondary" onClick={paperwork}>Start paperwork plan</button>
      <button className="primary" onClick={() => setShow(!show)}>{show ? 'Close' : '+ Task'}</button>
      {show && (
        <form className="card new-task" onSubmit={add}>
          <label>Kind</label>
          <select value={kind} onChange={(e) => setKind(e.target.value as TaskKind)}>
            {KINDS.map((k) => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}
          </select>
          <label style={{ marginTop: '.6rem' }}>Title</label>
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder={kind === 'find_service' ? 'e.g. Find a caterer for the reception' : 'What needs doing'} />
          <label style={{ marginTop: '.6rem' }}>Due <span className="muted">(optional)</span></label>
          <input type="date" value={due} onChange={(e) => setDue(e.target.value)} />
          <button className="primary" style={{ marginTop: '.8rem' }} disabled={!title.trim() || busy}>Add task</button>
        </form>
      )}
    </div>
  )
}

const NEXT: { status: CStatus; label: string }[] = [
  { status: 'in_progress', label: 'Working on it' },
  { status: 'waiting', label: 'Waiting on others' },
  { status: 'done', label: 'Done' },
  { status: 'cancelled', label: 'Cancel' },
]

function TaskCard({ t, open, onToggle, onChange }: { t: OpsTask; open: boolean; onToggle: () => void; onChange: () => void }) {
  const today = new Date().toISOString().slice(0, 10)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (open) ref.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [open])
  const yourTurn = ['new', 'needs_review', 'in_progress'].includes(t.status)
  return (
    <div className={`card task ${open ? 'open' : ''}`} ref={ref}>
      <button className="task-head" onClick={onToggle} aria-expanded={open}>
        <div style={{ textAlign: 'left' }}>
          <div className="muted small">{KIND_LABEL[t.kind]}{t.due_date && <span className={t.due_date < today && t.status !== 'done' ? 'overdue' : ''}> · due {niceDate(t.due_date)}</span>}</div>
          <strong className={t.status === 'cancelled' ? 'done' : ''}>{t.title}</strong>
        </div>
        <span className={`pill ${t.status === 'done' ? 'ok' : yourTurn ? 'warn' : ''}`}>{OPS_STATUS[t.status]}</span>
      </button>
      {open && <TaskPanel t={t} onChange={onChange} />}
    </div>
  )
}

function useRun(onChange: () => void) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true)
    setError('')
    try {
      await fn()
      onChange()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, run }
}

function TaskPanel({ t, onChange }: { t: OpsTask; onChange: () => void }) {
  const { busy, error, run } = useRun(onChange)
  const [result, setResult] = useState(t.data.result ?? '')
  const [tell, setTell] = useState('')

  return (
    <div className="task-body">
      {t.summary && <p className="muted small">{t.summary}</p>}

      {t.status === 'awaiting_family' && t.request && (
        <div className="notice" style={{ marginBottom: '1rem' }}>
          Waiting for the family to answer: <em>{t.request.prompt}</em>
        </div>
      )}
      <FamilyAnswers t={t} />

      {t.kind === 'find_service' && <ServicePanel t={t} onChange={onChange} />}
      {t.kind === 'obituary' && <TextDraftPanel t={t} onChange={onChange} what="obituary" />}
      {t.kind === 'notify' && <NotifyPanel t={t} onChange={onChange} />}
      {t.kind === 'tell_people' && <TellPeoplePanel t={t} onChange={onChange} />}
      {t.kind === 'visitation' && (
        <p className="small">Put the details into the <Link to="visitation">Visitation</Link> tab to publish the event page, then send invitations from <Link to="messages">Messages</Link>.</p>
      )}

      <AskFamily t={t} onChange={onChange} />

      <div className="divider" />
      <label>What happened <span className="muted">(the family sees this)</span></label>
      <input value={result} onChange={(e) => setResult(e.target.value)} placeholder="e.g. Booked Thursday 10 am with Ms. Patel" />
      <label style={{ marginTop: '.6rem' }}>Message to the family <span className="muted">(optional)</span></label>
      <textarea className="short" value={tell} onChange={(e) => setTell(e.target.value)} placeholder="Sent to their chat, and by text if they chose that" />
      <div className="row" style={{ marginTop: '.75rem' }}>
        {NEXT.filter((n) => n.status !== t.status).map((n) => (
          <button key={n.status} className={n.status === 'done' ? 'primary' : n.status === 'cancelled' ? 'ghost' : 'secondary'} disabled={busy}
            onClick={() => run(async () => {
              await concierge.updateTask(t.id, { status: n.status, result: result || undefined, tell_family: tell || undefined })
              setTell('')
            })}>
            {n.label}
          </button>
        ))}
        {(result !== (t.data.result ?? '') || tell) && (
          <button className="secondary" disabled={busy} onClick={() => run(async () => {
            await concierge.updateTask(t.id, { result, tell_family: tell || undefined })
            setTell('')
          })}>Save update</button>
        )}
      </div>
      {error && <p className="error">{error}</p>}
    </div>
  )
}

function FamilyAnswers({ t }: { t: OpsTask }) {
  const history = t.data.history ?? []
  if (!history.length) return null
  return (
    <div className="answers">
      {history.slice().reverse().map((h, i) => (
        <div key={i} className="answer">
          <div className="muted small">Family answered: {h.request.prompt}</div>
          {h.request.type === 'choose_option' && h.response.choice != null && (
            <div><strong>Chose: {h.request.options?.[h.response.choice]?.label}</strong></div>
          )}
          {(h.request.type === 'approve_text' || h.request.type === 'confirm') && (
            <div><strong>{h.response.approved ? 'Approved' : h.request.type === 'confirm' ? 'Said no' : 'Asked for changes'}</strong></div>
          )}
          {h.request.type === 'approve_text' && h.response.text && h.response.text.trim() !== (h.request.text ?? '').trim() && (
            <details><summary className="small">Their edited version</summary><div className="draft-text">{h.response.text}</div></details>
          )}
          {h.response.answers?.map((a, j) => a.trim() && (
            <div key={j} className="small"><span className="muted">{h.request.questions?.[j]}</span><div style={{ whiteSpace: 'pre-wrap' }}>{a}</div></div>
          ))}
          {h.response.comment && <div className="small">Note: “{h.response.comment}”</div>}
        </div>
      ))}
    </div>
  )
}

// ---- find & compare a service

function ServicePanel({ t, onChange }: { t: OpsTask; onChange: () => void }) {
  const { busy, error, run } = useRun(onChange)
  const plan = t.data.plan
  const [options, setOptions] = useState<Option[]>(t.data.options?.length ? t.data.options : [{ label: '', detail: '' }])
  const [email, setEmail] = useState(plan?.outreach ?? { subject: '', body: '' })
  const [to, setTo] = useState('')
  useEffect(() => { if (plan) setEmail(plan.outreach) }, [plan])

  const clean = options.filter((o) => o.label.trim())
  return (
    <div className="stack">
      {!plan ? (
        <button className="secondary" disabled={busy} onClick={() => run(() => concierge.draft(t.id))}>
          {busy ? 'Working…' : 'Draft a search plan'}
        </button>
      ) : (
        <>
          <div className="grid two">
            <div>
              <div className="eyebrow">Compare on</div>
              <ul className="small tight">{plan.criteria.map((x) => <li key={x}>{x}</li>)}</ul>
            </div>
            <div>
              <div className="eyebrow">Ask each one</div>
              <ul className="small tight">{plan.questions.map((x) => <li key={x}>{x}</li>)}</ul>
            </div>
          </div>
          <div>
            <div className="eyebrow">Search</div>
            <div className="row">{plan.search_links.map((l) => <a key={l.url} className="btn secondary small" href={l.url} target="_blank" rel="noreferrer">{l.label} ↗</a>)}</div>
          </div>
          <details>
            <summary className="small"><strong>Outreach email</strong> <span className="muted">(edit, then open in your mail app)</span></summary>
            <input value={to} onChange={(e) => setTo(e.target.value)} placeholder="Provider's email" style={{ marginTop: '.5rem' }} />
            <input value={email.subject} onChange={(e) => setEmail({ ...email, subject: e.target.value })} style={{ marginTop: '.5rem' }} />
            <textarea value={email.body} onChange={(e) => setEmail({ ...email, body: e.target.value })} style={{ minHeight: 200, marginTop: '.5rem' }} />
            <a className="btn secondary" href={`mailto:${encodeURIComponent(to)}?subject=${encodeURIComponent(email.subject)}&body=${encodeURIComponent(email.body)}`}>
              Open in mail app
            </a>
          </details>
        </>
      )}

      <div>
        <div className="eyebrow">Shortlist for the family</div>
        {options.map((o, i) => (
          <div className="option-edit" key={i}>
            <input value={o.label} placeholder="Name" onChange={(e) => setOptions(options.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))} />
            <input value={o.detail ?? ''} placeholder="Price, availability, why it fits" onChange={(e) => setOptions(options.map((x, j) => (j === i ? { ...x, detail: e.target.value } : x)))} />
            <button className="ghost" aria-label="Remove" onClick={() => setOptions(options.filter((_, j) => j !== i))}>×</button>
          </div>
        ))}
        <div className="row" style={{ marginTop: '.5rem' }}>
          <button className="ghost" onClick={() => setOptions([...options, { label: '', detail: '' }])}>+ Add option</button>
          <button className="secondary" disabled={busy} onClick={() => run(() => concierge.updateTask(t.id, { data: { options: clean } }))}>Save shortlist</button>
          <button className="primary" disabled={busy || !clean.length || t.status === 'awaiting_family'}
            onClick={() => run(async () => {
              await concierge.updateTask(t.id, { data: { options: clean } })
              await concierge.ask(t.id, { type: 'choose_option', prompt: `Here's what I found. Which ${plan?.service_label ?? 'one'} should I go ahead with?`, options: clean })
            })}>
            Send options to family
          </button>
        </div>
      </div>
      {error && <p className="error">{error}</p>}
    </div>
  )
}

// ---- obituary (and any long text the family approves)

function TextDraftPanel({ t, onChange, what }: { t: OpsTask; onChange: () => void; what: string }) {
  const { busy, error, run } = useRun(onChange)
  const [text, setText] = useState(t.data.draft?.text ?? '')
  useEffect(() => { setText(t.data.draft?.text ?? '') }, [t.data.draft?.text])
  return (
    <div className="stack">
      <div className="row">
        <button className="secondary" disabled={busy} onClick={() => run(() => concierge.draft(t.id))}>
          {busy ? 'Drafting…' : t.data.draft ? 'Redraft from their answers' : `Draft the ${what}`}
        </button>
        {t.data.draft && <span className="muted small">{t.data.draft.source === 'ai' ? 'AI draft' : 'Template draft'}: edit freely</span>}
      </div>
      {t.data.draft && (
        <>
          <textarea value={text} onChange={(e) => setText(e.target.value)} style={{ minHeight: 260 }} />
          <div className="row">
            <button className="secondary" disabled={busy} onClick={() => run(() => concierge.updateTask(t.id, { data: { draft: { ...t.data.draft, text } } }))}>Save</button>
            <button className="primary" disabled={busy || !text.trim() || t.status === 'awaiting_family'}
              onClick={() => run(async () => {
                await concierge.updateTask(t.id, { data: { draft: { ...t.data.draft, text } } })
                await concierge.ask(t.id, { type: 'approve_text', prompt: `Here's a draft of the ${what}. Change anything you like.`, text })
              })}>
              Send to family for approval
            </button>
          </div>
        </>
      )}
      {error && <p className="error">{error}</p>}
    </div>
  )
}

// ---- paperwork & notifications

function NotifyPanel({ t, onChange }: { t: OpsTask; onChange: () => void }) {
  const { busy, error, run } = useRun(onChange)
  const [institution, setInstitution] = useState<string>(t.data.institution ?? '')
  return (
    <div className="stack">
      {t.data.how && <p className="small" style={{ margin: 0 }}>{t.data.how}</p>}
      {t.data.link && <a className="small" href={t.data.link} target="_blank" rel="noreferrer">Official page ↗</a>}
      {t.data.letter && (
        <>
          <div className="row">
            <input value={institution} onChange={(e) => setInstitution(e.target.value)} placeholder="Which institution? e.g. TD Bank, Sun Life" style={{ flex: 1 }} />
            <button className="secondary" disabled={busy || institution === (t.data.institution ?? '')}
              onClick={() => run(() => concierge.updateTask(t.id, { data: { institution } }))}>Save</button>
          </div>
          <TextDraftPanel t={t} onChange={onChange} what="letter" />
        </>
      )}
      {error && <p className="error">{error}</p>}
    </div>
  )
}

// ---- telling people

function TellPeoplePanel({ t, onChange }: { t: OpsTask; onChange: () => void }) {
  const { busy, error, run } = useRun(onChange)
  const [note, setNote] = useState('')
  const hasList = (t.data.history ?? []).some((h) => h.response.answers?.[0]?.trim())
  return (
    <div className="stack">
      <div className="row">
        <button className="secondary" disabled={busy || !hasList} onClick={() => run(async () => {
          const r = await concierge.importContacts(t.id)
          setNote(`Added ${r.added} people${r.skipped.length ? `, skipped ${r.skipped.length}` : ''}.`)
        })}>Import their list into People</button>
        <Link className="btn secondary" to="people">People</Link>
        <Link className="btn secondary" to="messages">Draft & send texts</Link>
      </div>
      {!hasList && <p className="muted small" style={{ margin: 0 }}>Once the family sends names and numbers, import them here.</p>}
      {note && <p className="small" style={{ margin: 0 }}>{note}</p>}
      {error && <p className="error">{error}</p>}
    </div>
  )
}

// ---- ask the family anything

function AskFamily({ t, onChange }: { t: OpsTask; onChange: () => void }) {
  const { busy, error, run } = useRun(onChange)
  const [show, setShow] = useState(false)
  const [type, setType] = useState<AskBody['type']>('confirm')
  const [prompt, setPrompt] = useState('')
  const [lines, setLines] = useState('')
  if (t.status === 'awaiting_family') return null
  if (!show) return <button className="ghost" style={{ marginTop: '.5rem' }} onClick={() => setShow(true)}>Ask the family something…</button>

  const body = (): AskBody => {
    const list = lines.split('\n').map((x) => x.trim()).filter(Boolean)
    if (type === 'provide_info') return { type, prompt, questions: list }
    if (type === 'approve_text') return { type, prompt, text: lines }
    if (type === 'choose_option') return { type, prompt, options: list.map((l) => { const [label, ...rest] = l.split(' - '); return { label, detail: rest.join(' - ') } }) }
    return { type, prompt }
  }
  return (
    <div className="card" style={{ background: 'var(--cream)', marginTop: '.75rem' }}>
      <div className="seg" style={{ marginBottom: '.6rem' }}>
        {(['confirm', 'provide_info', 'choose_option', 'approve_text'] as const).map((x) => (
          <button key={x} className={type === x ? 'on' : ''} onClick={() => setType(x)}>
            {{ confirm: 'Yes / no', provide_info: 'Questions', choose_option: 'Choice', approve_text: 'Approve text' }[x]}
          </button>
        ))}
      </div>
      <input value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder="What you're asking, in plain words" />
      {type !== 'confirm' && (
        <textarea value={lines} onChange={(e) => setLines(e.target.value)} style={{ marginTop: '.5rem' }}
          placeholder={type === 'provide_info' ? 'One question per line' : type === 'choose_option' ? 'One option per line: Name - detail' : 'The text they should approve'} />
      )}
      <div className="row" style={{ marginTop: '.6rem' }}>
        <button className="primary" disabled={busy || !prompt.trim()} onClick={() => run(async () => { await concierge.ask(t.id, body()); setShow(false) })}>Send to family</button>
        <button className="ghost" onClick={() => setShow(false)}>Cancel</button>
      </div>
      {error && <p className="error">{error}</p>}
    </div>
  )
}
