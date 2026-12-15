import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { familyToken } from '../api'
import Shell from '../components/Shell'
import Onboarding from '../components/Onboarding'

const STEPS = [
  { title: 'Tell Sigrun what you need', body: 'Chat on this page or by text. "We need an estate lawyer," "Can you help with the obituary," "Who do we tell at the bank?"' },
  { title: 'Sigrun does the legwork', body: 'Researches and compares options, drafts letters and the obituary, and prepares everything. A real person on the Sigrun team checks it all.' },
  { title: 'You just say yes', body: 'Choices and drafts arrive as simple cards. Nothing is sent, booked or paid for until you OK it, and every step lands on your timeline.' },
]

const JOBS = [
  { title: 'Find & compare services', body: 'Estate lawyers, caterers, florists, venues, cleaners. We shortlist, ask the questions and book the one you choose.' },
  { title: 'The obituary', body: 'Answer a few questions in your own words. We write it, you approve it, we help get it published.' },
  { title: 'Paperwork & notifications', body: 'Death certificate, CPP, CRA, banks, insurers, employers. Letters drafted, deadlines tracked.' },
  { title: 'Telling people & visitation', body: 'Personal texts in your voice, and one page with the visitation details where people can RSVP.' },
]

function focusChat() {
  document.getElementById('start')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  setTimeout(() => document.querySelector<HTMLInputElement>('#start input')?.focus({ preventScroll: true }), 400)
}

export default function Home() {
  const [mine, setMine] = useState<string | null>(null)
  useEffect(() => {
    setMine(familyToken())
  }, [])

  return (
    <Shell action={<button className="primary" onClick={focusChat}>Begin</button>}>
      <section className="hero">
        <div>
          <h1>
            When someone dies, let us do <span className="accent">the work.</span>
          </h1>
          <p className="lede">
            Sigrun researches, compares, drafts, contacts and books on your behalf: lawyers, the obituary, the bank,
            telling people. You approve each step from your phone, and get to be with your family.
          </p>
          <div className="row">
            <button className="chip" onClick={focusChat}>Find an estate lawyer</button>
            <button className="chip" onClick={focusChat}>Write the obituary</button>
            <button className="chip" onClick={focusChat}>Deal with the paperwork</button>
            <button className="chip" onClick={focusChat}>Send messages to people</button>
          </div>
          <div className="trust">
            <div><strong>You approve</strong>before anything is sent</div>
            <div><strong>Real people</strong>check every step</div>
            <div><strong>Web or text</strong>whatever's easier</div>
          </div>
        </div>
        <Onboarding />
      </section>

      {mine && (
        <div className="card row spread">
          <div>
            <h3 style={{ margin: 0 }}>Welcome back</h3>
            <p className="muted small" style={{ margin: 0 }}>Your page has everything Sigrun is working on.</p>
          </div>
          <Link className="btn primary" to={`/f/${mine}`}>Go to your page</Link>
        </div>
      )}

      <section className="section">
        <div className="section-head">
          <div className="eyebrow">How it works</div>
          <h2>You say what you need. We handle it.</h2>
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
          <div className="eyebrow">What Sigrun takes on</div>
          <h2>The work that lands on families</h2>
        </div>
        <div className="grid two">
          {JOBS.map((s) => (
            <div className="card" key={s.title}>
              <h3>{s.title}</h3>
              <p className="muted" style={{ margin: 0 }}>{s.body}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="cta-band">
        <img className="cta-logo" src="/brand/sigrun-wing-logo-white.svg" alt="Sigrun" />
        <p>Whenever you're ready. Tell us what's on your plate and we'll start there.</p>
        <button className="btn" onClick={focusChat}>Begin</button>
      </section>

      <footer className="footer">
        <span>© {new Date().getFullYear()} Sigrun</span>
        <span>Made with care for families.</span>
      </footer>
    </Shell>
  )
}
