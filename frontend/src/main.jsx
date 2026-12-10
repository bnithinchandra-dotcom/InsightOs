import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter'
import '@fontsource-variable/space-grotesk'
import '@fontsource/jetbrains-mono/400.css'
import './index.css'
import App from './App.jsx'
import SessionGate from './SessionGate.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <SessionGate><App /></SessionGate>
  </StrictMode>,
)
