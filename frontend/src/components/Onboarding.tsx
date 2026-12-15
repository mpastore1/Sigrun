import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { concierge, familyToken } from '../api'

type Field = 'deceased_name' | 'preferred_name' | 'date_of_death' | 'about' | 'organizer_name' | 'organizer_phone'

interface Step {
  field: Field
  ask: (a: Partial<Record<Field, string>>) => string
  placeholder?: string
  type?: 'text' | 'date' | 'tel'
  optional?: boolean
}

const first = (s?: string) => (s ?? '').trim().split(' ')[0]

const STEPS: Step[] = [
  {
    field: 'deceased_name',
    ask: () => "I'm so sorry. I'm Sigrun. I'll take the calls, forms and searching off your plate, and check with you before anything goes out. Who are we remembering?",
    placeholder: 'Their full name',
  },
  {
    field: 'preferred_name',
    ask: (a) => `What did people call ${first(a.deceased_name)}? A nickname, or what the grandkids said.`,
    placeholder: 'e.g. Grandma Rose',
    optional: true,
  },
  {
    field: 'date_of_death',
    ask: () => 'When did they pass?',
    type: 'date',
    optional: true,
  },
  {
    field: 'about',
    ask: (a) => `Tell me a little about ${first(a.preferred_name || a.deceased_name)}, if you'd like. It helps me write things that sound like your family.`,
    placeholder: 'Loved her garden, never missed Sunday dinner…',
    optional: true,
  },
  {
    field: 'organizer_name',
    ask: () => "Thank you. And what's your name?",
    placeholder: 'Your name',
  },
  {
    field: 'organizer_phone',
    ask: (a) => `Last one, ${first(a.organizer_name)}. What's your mobile number? I'll text you when I need your OK, and you can text me back.`,
    placeholder: 'Your mobile',
    type: 'tel',
    optional: true,
  },
]

export default function Onboarding() {
  const nav = useNavigate()
  const [answers, setAnswers] = useState<Partial<Record<Field, string>>>({})
  const [i, setI] = useState(0)
  const [value, setValue] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const bodyRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const step = STEPS[i]
  const finished = i >= STEPS.length

  useEffect(() => {
    bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight, behavior: 'smooth' })
    if (i > 0) inputRef.current?.focus({ preventScroll: true })
  }, [i, busy, error])

  async function create(all: Partial<Record<Field, string>>) {
    setBusy(true)
    setError('')
    try {
      const body: Record<string, string | null> = Object.fromEntries(Object.entries(all).map(([k, v]) => [k, v?.trim() || null]))
      body.channel = body.organizer_phone ? 'both' : 'web'
      const { token } = await concierge.start(body)
      familyToken(token)
      nav(`/f/${token}`)
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  function answer(v: string) {
    if (!step) return
    if (!v.trim() && !step.optional) return
    const next = { ...answers, [step.field]: v.trim() }
    setAnswers(next)
    setValue('')
    setI(i + 1)
    if (i + 1 >= STEPS.length) create(next)
  }

  function submit(e: FormEvent) {
    e.preventDefault()
    answer(value)
  }

  const shown = (s: Step, v?: string) => {
    if (!v) return 'Skip'
    if (s.type === 'date') {
      const d = new Date(v + 'T12:00')
      return isNaN(d.getTime()) ? v : d.toLocaleDateString(undefined, { month: 'long', day: 'numeric', year: 'numeric' })
    }
    return v
  }

  return (
    <div className="chat-card" id="start">
      <div className="chat-head">
        <div className="avatar"><img src="/brand/sigrun-wing-white.svg" alt="" /></div>
        <div>
          <strong>Sigrun</strong>
          <div className="muted small">Here to help, one step at a time</div>
        </div>
      </div>
      <div className="chat-body thread" ref={bodyRef}>
        {STEPS.slice(0, Math.min(i + 1, STEPS.length)).map((s, n) => (
          <div key={s.field} className="thread">
            <div className="bubble them">{s.ask(answers)}</div>
            {n < i && <div className="bubble me" style={!answers[s.field] ? { opacity: .6 } : undefined}>{shown(s, answers[s.field])}</div>}
          </div>
        ))}
        {finished && !error && <div className="bubble them">Setting things up…</div>}
        {finished && error && (
          <div className="chat-alert">
            <span>Sorry, I couldn't set up your page: {error}</span>
            <button className="secondary small" disabled={busy} onClick={() => create(answers)}>Try again</button>
          </div>
        )}
      </div>
      {!finished && (
        <form className="composer" onSubmit={submit}>
          <input
            ref={inputRef}
            type={step.type ?? 'text'}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder={step.placeholder ?? ''}
            aria-label={step.ask(answers)}
          />
          {step.optional && !value && (
            <button type="button" className="ghost" onClick={() => answer('')}>Skip</button>
          )}
          <button className="primary" disabled={!value.trim() && !step.optional} aria-label="Send">→</button>
        </form>
      )}
    </div>
  )
}