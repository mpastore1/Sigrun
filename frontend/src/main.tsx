import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes, useParams } from 'react-router-dom'
import './index.css'
import Home from './pages/Home'
import CaseView from './pages/CaseView'
import PublicEvent from './pages/PublicEvent'
import FamilyPortal from './pages/FamilyPortal'
import OpsLogin from './pages/ops/OpsLogin'
import OpsHome from './pages/ops/OpsHome'

function OldCaseLink() {
  const { id, '*': rest } = useParams()
  return <Navigate to={`/ops/cases/${id}${rest ? `/${rest}` : ''}`} replace />
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/f/:token" element={<FamilyPortal />} />
        <Route path="/e/:slug" element={<PublicEvent />} />
        <Route path="/ops/login" element={<OpsLogin />} />
        <Route path="/ops" element={<OpsHome />} />
        <Route path="/ops/cases/:id/*" element={<CaseView />} />
        <Route path="/cases/:id/*" element={<OldCaseLink />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
)
