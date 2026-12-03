import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import './index.css'
import Home from './pages/Home'
import CaseView from './pages/CaseView'
import PublicEvent from './pages/PublicEvent'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/cases/:id/*" element={<CaseView />} />
        <Route path="/e/:slug" element={<PublicEvent />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
)
