import { useCallback, useEffect, useState } from 'react'
import { NavLink, Route, Routes, useParams } from 'react-router-dom'
import { api, displayName, type Case, type Summary } from '../api'
import OpsShell from './ops/OpsShell'
import Concierge from './ops/Concierge'
import Overview from './case/Overview'
import People from './case/People'
import Visitation from './case/Visitation'
import Messages from './case/Messages'
import Responses from './case/Responses'
import Paperwork from './case/Paperwork'
import Accounts from './case/Accounts'

export interface CaseCtx {
  c: Case
  summary: Summary | null
  refresh: () => void
}

export default function CaseView() {
  const id = Number(useParams().id)
  const [c, setCase] = useState<Case | null>(null)
  const [summary, setSummary] = useState<Summary | null>(null)
  const [error, setError] = useState('')

  const refresh = useCallback(() => {
    api.summary(id).then(setSummary).catch(() => {})
  }, [id])

  useEffect(() => {
    api.getCase(id).then(setCase).catch((e) => setError(e.message))
    refresh()
  }, [id, refresh])

  if (error) return <OpsShell><p className="error">{error}</p></OpsShell>
  if (!c) return <OpsShell><p className="muted">Loading…</p></OpsShell>

  const ctx: CaseCtx = { c, summary, refresh }
  const tab = (to: string, label: string) => (
    <NavLink to={`/ops/cases/${id}${to ? `/${to}` : ''}`} end className={({ isActive }) => (isActive ? 'active' : '')}>{label}</NavLink>
  )

  return (
    <OpsShell>
      <div className="page-head">
        <div>
          <div className="eyebrow">In memory of</div>
          <h1>{displayName(c)}</h1>
        </div>
        {summary?.event_slug && (
          <a className="btn secondary" href={`/e/${summary.event_slug}`} target="_blank" rel="noreferrer">View event page ↗</a>
        )}
      </div>
      <nav className="tabs">
        {tab('', 'Concierge')}
        {tab('overview', 'Overview')}
        {tab('people', `People${summary ? ` (${summary.contacts})` : ''}`)}
        {tab('visitation', 'Visitation')}
        {tab('messages', 'Messages')}
        {tab('responses', `Responses${summary?.rsvp.responses ? ` (${summary.rsvp.responses})` : ''}`)}
        {tab('paperwork', 'Paperwork')}
        {tab('accounts', 'Online accounts')}
      </nav>
      <Routes>
        <Route index element={<Concierge {...ctx} />} />
        <Route path="overview" element={<Overview {...ctx} />} />
        <Route path="people" element={<People {...ctx} />} />
        <Route path="visitation" element={<Visitation {...ctx} />} />
        <Route path="messages" element={<Messages {...ctx} />} />
        <Route path="responses" element={<Responses {...ctx} />} />
        <Route path="paperwork" element={<Paperwork {...ctx} />} />
        <Route path="accounts" element={<Accounts {...ctx} />} />
      </Routes>
    </OpsShell>
  )
}
