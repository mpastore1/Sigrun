import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { concierge, KIND_LABEL, niceDate, OPS_STATUS, timeAgo, type Queue, type QueueTask } from '../../api'
import OpsShell from './OpsShell'

export default function OpsHome() {
  const [q, setQ] = useState<Queue | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const load = () => concierge.queue().then(setQ).catch((e) => setError(e.message))
    load()
    const t = window.setInterval(load, 15000)
    return () => window.clearInterval(t)
  }, [])

  if (error) return <OpsShell><p className="error">{error}</p></OpsShell>
  if (!q) return <OpsShell><p className="muted">Loading…</p></OpsShell>

  const today = new Date().toISOString().slice(0, 10)

  return (
    <OpsShell>
      <div className="page-head">
        <div>
          <div className="eyebrow">Concierge</div>
          <h1>Your queue</h1>
        </div>
      </div>

      <AiStatus />

      <div className="grid three" style={{ marginBottom: '1.5rem' }}>
        <div className="card"><div className="stat">{q.messages.length}</div><div className="muted small">Messages for you</div></div>
        <div className="card"><div className="stat">{q.to_do.length}</div><div className="muted small">Tasks on your side</div></div>
        <div className="card"><div className="stat">{q.with_family.length + q.waiting.length}</div><div className="muted small">Waiting on family or others</div></div>
      </div>

      <div className="grid two" style={{ alignItems: 'start' }}>
        <div>
          <div className="card">
            <h3>Messages Sigrun passed to you</h3>
            {q.messages.length === 0 && <p className="muted small" style={{ margin: 0 }}>All caught up.</p>}
            {q.messages.map((m) => (
              <Link key={m.id} to={`/ops/cases/${m.case_id}`} className="queue-item">
                <div className="row spread"><strong>{m.case_name}</strong><span className="muted small">{timeAgo(m.created_at)}</span></div>
                <div className="clamp">{m.body}</div>
              </Link>
            ))}
          </div>
          <TaskList title="Your turn" tasks={q.to_do} today={today} />
        </div>
        <div>
          <TaskList title="With the family" tasks={q.with_family} today={today} />
          <TaskList title="Waiting on others" tasks={q.waiting} today={today} />
          <div className="card">
            <h3>Families</h3>
            {q.cases.length === 0 && <p className="muted small" style={{ margin: 0 }}>No families yet. They start at the home page.</p>}
            {q.cases.map((c) => (
              <Link key={c.id} to={`/ops/cases/${c.id}`} className="queue-item">
                <div className="row spread">
                  <strong>{c.deceased_name}</strong>
                  {c.needs_you > 0 && <span className="pill warn">{c.needs_you} for you</span>}
                </div>
                <div className="muted small">{c.organizer_name} · {c.open_tasks} open</div>
              </Link>
            ))}
          </div>
        </div>
      </div>
    </OpsShell>
  )
}

function TaskList({ title, tasks, today }: { title: string; tasks: QueueTask[]; today: string }) {
  return (
    <div className="card">
      <h3>{title}</h3>
      {tasks.length === 0 && <p className="muted small" style={{ margin: 0 }}>Nothing here.</p>}
      {tasks.map((t) => (
        <Link key={t.id} to={`/ops/cases/${t.case_id}?task=${t.id}`} className="queue-item">
          <div className="row spread">
            <strong>{t.title}</strong>
            <span className="pill">{KIND_LABEL[t.kind]}</span>
          </div>
          <div className="muted small">
            {t.case_name} · {OPS_STATUS[t.status]}
            {t.due_date && <span className={t.due_date < today ? 'overdue' : ''}> · due {niceDate(t.due_date)}</span>}
          </div>
        </Link>
      ))}
    </div>
  )
}

function AiStatus() {
  const [res, setRes] = useState<Awaited<ReturnType<typeof concierge.aiCheck>> | null>(null)
  const [busy, setBusy] = useState(false)
  async function test() {
    setBusy(true)
    setRes(null)
    try {
      setRes(await concierge.aiCheck())
    } catch (e) {
      setRes({ ok: false, provider: '', model: '', error: (e as Error).message })
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="card row spread" style={{ alignItems: 'flex-start' }}>
      <div style={{ flex: 1, minWidth: 240 }}>
        <h3 style={{ margin: 0 }}>AI</h3>
        {!res && !busy && <p className="muted small" style={{ margin: 0 }}>Check that Sigrun's model is answering.</p>}
        {busy && <p className="muted small" style={{ margin: 0 }}>Asking the model… (the first call can take a minute while it loads)</p>}
        {res && res.ok && (
          <p className="small" style={{ margin: 0 }}>
            <span className="pill ok"><span className="dot" />Working</span> {res.provider} · {res.model} answered in {res.seconds}s: <em>{res.sample}</em>
          </p>
        )}
        {res && !res.ok && <p className="error" style={{ margin: 0 }}>Not answering: {res.error}</p>}
      </div>
      <button className="secondary" disabled={busy} onClick={test}>Test AI</button>
    </div>
  )
}
