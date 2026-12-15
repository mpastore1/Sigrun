import type { ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { opsToken } from '../../api'
import Shell from '../../components/Shell'

export default function OpsShell({ children }: { children: ReactNode }) {
  const nav = useNavigate()
  return (
    <Shell
      status
      action={
        <>
          <Link to="/ops" className="btn secondary">Queue</Link>
          <button className="ghost" onClick={() => { opsToken(null); nav('/ops/login') }}>Sign out</button>
        </>
      }
    >
      {children}
    </Shell>
  )
}
