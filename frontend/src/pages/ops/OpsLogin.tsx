import { useState, type FormEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { concierge, opsToken } from '../../api'
import Shell from '../../components/Shell'

export default function OpsLogin() {
  const nav = useNavigate()
  const [params] = useSearchParams()
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const { token } = await concierge.login(password)
      opsToken(token)
      const next = params.get('next')
      nav(next && next.startsWith('/ops') && next !== '/ops/login' ? next : '/ops')
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  return (
    <Shell>
      <form className="card" onSubmit={submit} style={{ maxWidth: 420, margin: '4rem auto' }}>
        <div className="eyebrow">Sigrun team</div>
        <h2>Sign in</h2>
        <label htmlFor="pw">Password</label>
        <input id="pw" type="password" autoFocus value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <p className="error" style={{ marginTop: '.5rem' }}>{error}</p>}
        <button className="primary" style={{ marginTop: '1rem', width: '100%' }} disabled={!password || busy}>Sign in</button>
      </form>
    </Shell>
  )
}
