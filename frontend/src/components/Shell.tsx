import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'

export default function Shell({ children, action, status }: { children: ReactNode; action?: ReactNode; status?: boolean }) {
  const [mode, setMode] = useState<{ sms_mode: string; ai: string } | null>(null)
  useEffect(() => {
    if (status) api.health().then(setMode).catch(() => setMode(null))
  }, [status])
  return (
    <>
      <header className="nav">
        <div className="topbar">
          <Link to="/" className="brand" aria-label="Sigrun home"><img src="/brand/sigrun-wing-logo-color.svg" alt="Sigrun" /></Link>
          <div className="row">
            {mode && (
              <>
                <span className={`pill ${mode.sms_mode === 'dry_run' ? 'warn' : 'ok'}`}>
                  <span className="dot" />
                  {mode.sms_mode === 'dry_run' ? 'Test mode' : 'Live texting'}
                </span>
                <span className="pill">{mode.ai === 'off' ? 'AI off' : `AI: ${mode.ai}`}</span>
              </>
            )}
            {action}
          </div>
        </div>
      </header>
      <main className="shell">{children}</main>
    </>
  )
}
