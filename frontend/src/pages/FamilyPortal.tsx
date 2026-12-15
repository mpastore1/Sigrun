import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { useParams } from 'react-router-dom'
import { concierge, displayName, familyToken, niceDate, timeAgo, type FamilyPage, type FamilyTask, type TaskResponse } from '../api'
import Shell from '../components/Shell'

const SUGGESTIONS = ['Find an estate lawyer', 'Write the obituary', 'Deal with the paperwork', 'Send messages to people']

export default function FamilyPortal() {
  const token = useParams().token!
  const [page, setPage] = useState<FamilyPage | null>(null)
  const [error, setError] = useState('')
  const [view, setView] = useState<'chat' | 'updates'>('chat')

  const load = useCallback(() => {
    concierge.page(token).then((p) => { setPage(p); setError('') }).catch((e) => setError(e.message))
  }, [token])

  useEffect(() => {
    familyToken(token)
    load()
    const t = window.setInterval(load, 15000)
    return () => window.clearInterval(t)
  }, [token, load])

  if (error && !page) return <Shell><div className="card"><h2>We couldn't open this page</h2><p className="error">{error}</p></div></Shell>
  if (!page) return <Shell><p className="muted">Loading…</p></Shell>

  const asks = page.tasks.filter((t) => t.status === 'awaiting_family' && t.request)
  const working = page.tasks.filter((t) => t.status !== 'awaiting_family' && t.status !== 'done')
  const done = page.tasks.filter((t) => t.status === 'done')

  return (
    <Shell>
      <div className="page-head">
        <div>
          <div className="eyebrow">In memory of</div>
          <h1>{displayName(page.case)}</h1>
          {page.case.date_of_death && <p className="muted" style={{ margin: 0 }}>{niceDate(page.case.date_of_death)}</p>}
        </div>
        <div className="seg only-mobile" role="tablist">
          <button className={view === 'chat' ? 'on' : ''} onClick={() => setView('chat')}>Chat</button>
          <button className={view === 'updates' ? 'on' : ''} onClick={() => setView('updates')}>
            Updates{asks.length ? ` (${asks.length})` : ''}
          </button>
        </div>
      </div>

      <div className="portal">
        <section className={`portal-chat ${view === 'chat' ? '' : 'hide-mobile'}`}>
          <Chat token={token} page={page} onPage={setPage} />
        </section>

        <aside className={`portal-side ${view === 'updates' ? '' : 'hide-mobile'}`}>
          {asks.length > 0 && (
            <div className="stack" style={{ marginBottom: '1.5rem' }}>
              <h3>Needs your OK</h3>
              {asks.map((t) => <RequestCard key={t.id} token={token} task={t} onPage={setPage} />)}
            </div>
          )}

          <div className="card">
            <h3>What Sigrun is doing</h3>
            {working.length === 0 && done.length === 0 && (
              <p className="muted small" style={{ margin: 0 }}>Nothing yet. Tell Sigrun what's on your plate and it will show up here.</p>
            )}
            {working.map((t) => <TaskRow key={t.id} t={t} />)}
            {done.length > 0 && (
              <details style={{ marginTop: '.75rem' }}>
                <summary className="muted small">Done ({done.length})</summary>
                {done.map((t) => <TaskRow key={t.id} t={t} />)}
              </details>
            )}
          </div>

          <div className="card">
            <h3>Timeline</h3>
            {page.timeline.length === 0 && <p className="muted small">Nothing yet.</p>}
            <ol className="timeline">
              {page.timeline.map((e) => (
                <li key={e.id}>
                  <span>{e.text}</span>
                  <span className="muted small">{timeAgo(e.created_at)}</span>
                </li>
              ))}
            </ol>
          </div>
        </aside>
      </div>
    </Shell>
  )
}

function TaskRow({ t }: { t: FamilyTask }) {
  return (
    <div className="task-row">
      <div>
        <div className={t.status === 'done' ? 'muted' : ''}>{t.title}</div>
        {t.result && <div className="small" style={{ color: 'var(--ok)' }}>{t.result}</div>}
        {t.due_date && t.status !== 'done' && <div className="muted small">Due {niceDate(t.due_date)}</div>}
      </div>
      <span className={`pill ${t.status === 'done' ? 'ok' : ''}`}>{t.status_label}</span>
    </div>
  )
}

function Chat({ token, page, onPage }: { token: string; page: FamilyPage; onPage: (p: FamilyPage) => void }) {
  const [text, setText] = useState('')
  const [sending, setSending] = useState<string | null>(null)
  const [thinking, setThinking] = useState(false)
  const [error, setError] = useState('')
  const bodyRef = useRef<HTMLDivElement>(null)
  const greeted = useRef(false)
  const talk = page.chat.filter((m) => m.role !== 'notice')

  useEffect(() => {
    bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight, behavior: 'smooth' })
  }, [page.chat.length, sending, thinking])

  // Sigrun's first message is written by the AI the first time the page opens.
  useEffect(() => {
    if (greeted.current || talk.length > 0) return
    greeted.current = true
    run(() => concierge.greet(token))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, talk.length])

  async function run(fn: () => Promise<FamilyPage>) {
    setThinking(true)
    setError('')
    try {
      onPage(await fn())
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setThinking(false)
    }
  }

  async function send(body: string) {
    if (!body.trim() || sending || thinking) return
    setSending(body)
    setText('')
    setError('')
    setThinking(true)
    try {
      onPage(await concierge.chat(token, body))
    } catch (e) {
      setError((e as Error).message)
      setText(body)
    } finally {
      setSending(null)
      setThinking(false)
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault()
    send(text)
  }

  const unanswered = page.awaiting_reply && !thinking
  const noGreeting = talk.length === 0 && !thinking

  return (
    <div className="chat-card portal-chat-card">
      <div className="chat-head">
        <div className="avatar"><img src="/brand/sigrun-wing-white.svg" alt="" /></div>
        <div>
          <strong>Sigrun</strong>
          <div className="muted small">
            {page.channel === 'web' ? 'Your coordinator reviews everything' : 'You can also text Sigrun from your phone'}
          </div>
        </div>
      </div>
      <div className="chat-body thread" ref={bodyRef}>
        {page.chat.map((m) =>
          m.role === 'notice' ? (
            <div key={m.id} className="notice-line">{m.body}</div>
          ) : (
            <div key={m.id} className={`bubble ${m.role === 'family' ? 'me' : 'them'}`}>
              {m.from_team && <div className="from-team">Sigrun team</div>}
              {m.body}
            </div>
          ),
        )}
        {sending && <div className="bubble me">{sending}</div>}
        {thinking && <div className="bubble them typing" aria-label="Sigrun is typing"><span /><span /><span /></div>}
        {(unanswered || noGreeting) && (
          <div className="chat-alert">
            <span>Sigrun couldn't reply just now. {unanswered && 'Your coordinator can see your message.'}</span>
            <button className="secondary small" onClick={() => run(() => (unanswered ? concierge.retry(token) : concierge.greet(token)))}>
              Try again
            </button>
          </div>
        )}
        {error && <p className="error">{error}</p>}
      </div>
      {talk.filter((m) => m.role === 'family').length === 0 && !sending && (
        <div className="row" style={{ marginBottom: '.6rem' }}>
          {SUGGESTIONS.map((s) => <button key={s} className="chip" disabled={thinking} onClick={() => send(s)}>{s}</button>)}
        </div>
      )}
      <form className="composer" onSubmit={submit}>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Ask Sigrun anything, or tell it what you need…" aria-label="Message Sigrun" />
        <button className="primary" disabled={!text.trim() || !!sending || thinking} aria-label="Send">→</button>
      </form>
    </div>
  )
}

function RequestCard({ token, task, onPage }: { token: string; task: FamilyTask; onPage: (p: FamilyPage) => void }) {
  const r = task.request!
  const [choice, setChoice] = useState<number | null>(null)
  const [text, setText] = useState(r.text ?? '')
  const [answers, setAnswers] = useState<string[]>((r.questions ?? []).map(() => ''))
  const [comment, setComment] = useState('')
  const [changes, setChanges] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function respond(resp: TaskResponse) {
    setBusy(true)
    setError('')
    try {
      onPage(await concierge.respond(token, task.id, { ...resp, comment: comment.trim() || undefined }))
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  return (
    <div className="card request">
      <div className="eyebrow">{task.title}</div>
      <p style={{ fontWeight: 500 }}>{r.prompt}</p>

      {r.type === 'choose_option' && (
        <div className="stack">
          {(r.options ?? []).map((o, i) => (
            <label key={i} className={`option ${choice === i ? 'on' : ''}`}>
              <input type="radio" name={`opt-${task.id}`} checked={choice === i} onChange={() => setChoice(i)} />
              <span>
                <strong>{o.label}</strong>
                {o.detail && <span className="muted small option-detail">{o.detail}</span>}
              </span>
            </label>
          ))}
          <textarea className="short" placeholder="Anything we should know? (optional)" value={comment} onChange={(e) => setComment(e.target.value)} />
          <button className="primary" disabled={choice === null || busy} onClick={() => respond({ choice: choice! })}>Go with this one</button>
        </div>
      )}

      {r.type === 'approve_text' && (
        <div className="stack">
          {changes ? (
            <>
              <textarea value={text} onChange={(e) => setText(e.target.value)} style={{ minHeight: 220 }} />
              <textarea className="short" placeholder="What should change? (optional)" value={comment} onChange={(e) => setComment(e.target.value)} />
              <div className="row">
                <button className="primary" disabled={busy} onClick={() => respond({ approved: true, text })}>
                  Approve my edited version
                </button>
                <button className="secondary" disabled={busy} onClick={() => respond({ approved: false, text })}>Send back for changes</button>
              </div>
            </>
          ) : (
            <>
              <div className="draft-text">{r.text}</div>
              <div className="row">
                <button className="primary" disabled={busy} onClick={() => respond({ approved: true })}>Looks good</button>
                <button className="secondary" disabled={busy} onClick={() => setChanges(true)}>Make changes</button>
              </div>
            </>
          )}
        </div>
      )}

      {r.type === 'provide_info' && (
        <div className="stack">
          {(r.questions ?? []).map((q, i) => (
            <div key={i}>
              <label>{q}</label>
              <textarea className="short" value={answers[i]} onChange={(e) => setAnswers(answers.map((a, j) => (j === i ? e.target.value : a)))} />
            </div>
          ))}
          <button className="primary" disabled={busy || !answers.some((a) => a.trim())} onClick={() => respond({ answers })}>Send to Sigrun</button>
        </div>
      )}

      {r.type === 'confirm' && (
        <div className="stack">
          <textarea className="short" placeholder="Anything to add? (optional)" value={comment} onChange={(e) => setComment(e.target.value)} />
          <div className="row">
            <button className="primary" disabled={busy} onClick={() => respond({ approved: true })}>Yes, go ahead</button>
            <button className="secondary" disabled={busy} onClick={() => respond({ approved: false })}>No</button>
          </div>
        </div>
      )}
      {error && <p className="error">{error}</p>}
    </div>
  )
}
