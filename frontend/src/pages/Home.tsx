import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, displayName, type Case } from '../api'
import Shell from '../components/Shell'
import Onboarding from '../components/Onboarding'

const STEPS = [
  { title: 'Tell me who to reach', body: 'Paste a list or add people one by one. I sort them into immediate family, close friends, and the wider circle.' },
  { title: 'Review every word', body: 'I draft a message for each person in your voice. You read, edit or skip each one. Nothing sends without you.' },
  { title: 'Bring people together', body: 'Everyone gets a personal link to the visitation details, so you know who is coming and can read what they wrote.' },
]

const SOON = [
  { title: 'Lawyers & estate', body: 'Find an estate lawyer nearby and hand them a clean summary.' },
  { title: 'Digital footprint', body: 'Find their accounts and memorialize or close them the right way.' },
  { title: 'Who else to notify', body: 'Banks, government, insurers and subscriptions, tracked in one place.' },
]

function focusChat() {
  document.getElementById('start')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  setTimeout(() => document.querySelector<HTMLInputElement>('#start input')?.focus({ preventScroll: true }), 400)
}

export default function Home() {
  const [cases, setCases] = useState<Case[]>([])
  useEffect(() => {
    api.cases().then(setCases).catch(() => {})
  }, [])

  return (
    <Shell action={<button className="primary" onClick={focusChat}>Begin</button>}>
      <section className="hero">
        <div>
          <h1>
            Let me help you tell everyone, <span className="accent">gently.</span>
          </h1>
          <p className="lede">
            When someone you love dies, dozens of people need to hear, and someone has to tell them. I'll draft the
            messages, send the invitations and keep track, so you can be with your family.
          </p>
          <div className="row">
            <button className="chip" onClick={focusChat}>Help me tell people</button>
            <button className="chip" onClick={focusChat}>Invite people to the visitation</button>
            <button className="chip" onClick={focusChat}>Help me reach out to a Lawyer</button>
            <button className="chip" onClick={focusChat}>Help me find a good funeral home</button>
          </div>
          <div className="trust">
            <div><strong>You approve</strong>every single message</div>
            <div><strong>Family first</strong>a call list before any texts</div>
            <div><strong>One link</strong>for details & RSVPs</div>
          </div>
        </div>
        <Onboarding />
      </section>

      {cases.length > 0 && (
        <div className="card">
          <div className="row spread">
            <h3>Pick up where you left off</h3>
          </div>
          <div className="row" style={{ marginTop: '.5rem' }}>
            {cases.map((c) => (
              <Link key={c.id} to={`/cases/${c.id}`} className="btn secondary">
                {displayName(c)} <span className="muted small">· {c.organizer_name}</span>
              </Link>
            ))}
          </div>
        </div>
      )}

      <section className="section">
        <div className="section-head">
          <div className="eyebrow">How it works</div>
          <h2>Three steps, at your own pace</h2>
        </div>
        <div className="grid three">
          {STEPS.map((s, n) => (
            <div className="card" key={s.title}>
              <div className="step-num">{n + 1}</div>
              <h3>{s.title}</h3>
              <p className="muted" style={{ margin: 0 }}>{s.body}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="section">
        <div className="grid two" style={{ alignItems: 'center', gap: '3rem' }}>
          <div>
            <div className="eyebrow">What they receive</div>
            <h2 style={{ fontSize: 'clamp(1.8rem, 4vw, 2.6rem)', letterSpacing: '-0.035em' }}>
              A personal note from you, not a mass message
            </h2>
            <p className="muted" style={{ fontSize: '1.05rem' }}>
              Each person is greeted by name, hears it in your words, and gets their own link to the visitation.
              When they reply, you'll see their RSVP and any message they left for the family.
            </p>
          </div>
          <div className="phone" aria-label="Example text message">
            <div className="phone-top"><strong>Sam Tremblay</strong>Text Message · Today</div>
            <div className="thread">
              <div className="bubble them">
                Hi Bob, this is Sam. I'm so sorry to tell you that Grandma Rose passed away on Tuesday. You meant so much
                to her. The visitation is Friday afternoon, and the details are here: sigrun.app/e/rose
              </div>
              <div className="bubble me">Oh Sam, I'm so sorry. I'll be there. Thinking of all of you.</div>
            </div>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="section-head">
          <div className="eyebrow">Coming soon</div>
          <h2>The rest of what comes after</h2>
        </div>
        <div className="grid three">
          {SOON.map((s) => (
            <div className="card" key={s.title} style={{ background: 'transparent', boxShadow: 'none' }}>
              <h3>{s.title}</h3>
              <p className="muted" style={{ margin: 0 }}>{s.body}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="cta-band">
        <img className="cta-logo" src="/brand/sigrun-wing-logo-white.svg" alt="Sigrun" />
        <p>Whenever you're ready. You can stop at any point and come back later.</p>
        <button className="btn" onClick={focusChat}>Begin</button>
      </section>

      <footer className="footer">
        <span>© {new Date().getFullYear()} Sigrun</span>
        <span>Made with care for families.</span>
      </footer>
    </Shell>
  )
}
