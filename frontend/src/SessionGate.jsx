import { cloneElement, useEffect, useState } from 'react'
import { getLocalWorkspaceProfile, registerAccount, SESSION_EXPIRED, setApiAccount, signIn, signOut } from './api'
import './SessionGate.css'

const ACCOUNT_CHANGED = 'insightos-account-changed'

const INSIGHT_HIGHLIGHTS = [
  {
    badge: 'Schema Intelligence',
    title: 'Explore your data.\nFind the story.',
    summary: 'Profile datasets, verify structure, and turn raw tables into grounded decisions.',
    metricLabel: 'Schema confidence',
    metricValue: '99.4%',
    statusText: 'Deterministic Core',
    stageIndex: 0,
    kpis: [
      { label: 'Rows profiled', value: '148.2K' },
      { label: 'Anomalies flagged', value: '12' },
      { label: 'Verification', value: 'Passed' },
    ],
  },
  {
    badge: 'Multi-Dataset Engine',
    title: 'Ask questions.\nVerify every metric.',
    summary: 'Run reproducible Python analytics, joins, and forecasts without guesswork.',
    metricLabel: 'Verified checks',
    metricValue: '100%',
    statusText: 'Evidence-Backed',
    stageIndex: 1,
    kpis: [
      { label: 'Join keys', value: '4 matched' },
      { label: 'Forecast horizon', value: '6 mo' },
      { label: 'Confidence', value: '98.7%' },
    ],
  },
  {
    badge: 'Executive Dashboards',
    title: 'Build reports.\nShare with clarity.',
    summary: 'Transform conversations into living charts, summaries, and exportable briefs.',
    metricLabel: 'Session isolation',
    metricValue: 'Active',
    statusText: 'Workspace Guarded',
    stageIndex: 2,
    kpis: [
      { label: 'Saved views', value: '18' },
      { label: 'Exports ready', value: 'PDF / CSV' },
      { label: 'Workspace', value: 'Isolated' },
    ],
  },
]

const PIPELINE_STEPS = ['Ingest', 'Analyze', 'Present']

const CHART_BARS = [
  { x: 18, height: 28 },
  { x: 50, height: 42 },
  { x: 82, height: 36 },
  { x: 114, height: 58 },
  { x: 146, height: 48 },
  { x: 178, height: 74 },
  { x: 210, height: 64 },
  { x: 242, height: 86 },
  { x: 274, height: 76 },
  { x: 306, height: 102 },
  { x: 338, height: 92 },
  { x: 370, height: 116 },
]

export default function SessionGate({ children }) {
  const [profile, setProfile] = useState(null)
  const [checking, setChecking] = useState(true)
  const [registering, setRegistering] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const [passwordLength, setPasswordLength] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [highlightIndex, setHighlightIndex] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    const expire = () => {
      controller.abort()
      setApiAccount(null)
      setProfile(null)
      setChecking(false)
    }
    const accountChanged = (event) => {
      if (event.key === ACCOUNT_CHANGED) expire()
    }
    window.addEventListener(SESSION_EXPIRED, expire)
    window.addEventListener('storage', accountChanged)
    getLocalWorkspaceProfile(controller.signal).then((account) => {
      if (!controller.signal.aborted) {
        setApiAccount(account.profile.id)
        setProfile(account.profile)
      }
    }).catch((requestError) => {
      if (!controller.signal.aborted && requestError.status !== 401) setError(requestError.message)
    }).finally(() => {
      if (!controller.signal.aborted) setChecking(false)
    })
    return () => {
      controller.abort()
      window.removeEventListener(SESSION_EXPIRED, expire)
      window.removeEventListener('storage', accountChanged)
    }
  }, [])

  useEffect(() => {
    if (profile) return undefined
    const timer = window.setInterval(() => {
      setHighlightIndex((current) => (current + 1) % INSIGHT_HIGHLIGHTS.length)
    }, 4600)
    return () => window.clearInterval(timer)
  }, [profile])

  const announceChange = () => {
    try {
      window.localStorage.setItem(ACCOUNT_CHANGED, window.crypto.randomUUID())
    } catch {
      // Browser storage may be unavailable.
    }
  }

  const switchMode = (nextRegistering) => {
    if (busy || nextRegistering === registering) return
    setRegistering(nextRegistering)
    setShowPassword(false)
    setError('')
  }

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    const form = new FormData(event.currentTarget)
    const credentials = { email: form.get('email'), password: form.get('password') }
    try {
      const account = registering
        ? await registerAccount({ ...credentials, display_name: form.get('display_name') })
        : await signIn(credentials)
      announceChange()
      setApiAccount(account.id)
      setProfile(account)
    } catch (requestError) {
      setError(requestError.status === 401 ? 'The email or password is incorrect.' : requestError.message)
    } finally {
      setBusy(false)
    }
  }

  const logout = async () => {
    setBusy(true)
    setError('')
    try {
      await signOut()
      setApiAccount(null)
      setProfile(null)
      setPasswordLength(0)
      window.history.replaceState(null, '', window.location.pathname + window.location.search)
      announceChange()
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  if (profile) return cloneElement(children, { key: profile.id, accountId: profile.id, onSignOut: logout, sessionBusy: busy, sessionError: error })

  const activeHighlight = INSIGHT_HIGHLIGHTS[highlightIndex]
  const passwordProgress = Math.min(100, Math.round((passwordLength / 12) * 100))
  const passwordReady = passwordLength >= 12

  return (
    <main className={`session-gate ${registering ? 'is-registering' : 'is-signin'}`}>
      <aside className="session-brand">
        <div className="session-brand-backdrop" aria-hidden="true">
          <span className="session-orb session-orb-one" />
          <span className="session-orb session-orb-two" />
          <span className="session-orb session-orb-three" />
          <div className="session-grid-overlay" />
        </div>

        <div className="session-brand-top">
          <div className="session-wordmark">
            <span className="session-wordmark-badge insight-mark" aria-hidden="true" />
            <span>InsightOS</span>
          </div>
          <div className="session-live-pill" aria-hidden="true">
            <span className="session-live-dot" />
            <span>{activeHighlight.statusText}</span>
          </div>
        </div>

        <div className="session-brand-copy" key={highlightIndex}>
          <p className="session-brand-eyebrow">{activeHighlight.badge}</p>
          <h2>{activeHighlight.title.split('\n').map((line, index) => (
            <span key={index} className="session-headline-line">
              {line}
              {index === 0 && <br />}
            </span>
          ))}</h2>
          <p className="session-brand-summary">{activeHighlight.summary}</p>
          <div className="session-carousel-dots" role="group" aria-label="Platform highlights">
            {INSIGHT_HIGHLIGHTS.map((item, index) => (
              <button
                key={item.badge}
                type="button"
                className={`session-carousel-dot ${index === highlightIndex ? 'active' : ''}`}
                onClick={() => setHighlightIndex(index)}
                aria-label={`Show highlight: ${item.badge}`}
                aria-pressed={index === highlightIndex}
              />
            ))}
          </div>
        </div>

        <div className="session-telemetry-shell" aria-hidden="true">
          <div className="session-telemetry-topbar">
            <div className="session-pipeline-steps">
              {PIPELINE_STEPS.map((step, index) => (
                <span
                  key={step}
                  className={`session-pipeline-step ${index === activeHighlight.stageIndex ? 'active' : ''}`}
                >
                  {step}
                </span>
              ))}
            </div>
            <div className="session-telemetry-chip">
              <span className="session-chip-pulse" />
              <span className="session-chip-label">{activeHighlight.metricLabel}:</span>
              <strong key={activeHighlight.metricValue}>{activeHighlight.metricValue}</strong>
            </div>
          </div>

          <div className="session-art">
            <div className="session-scan-beam" />
            <svg
              className="session-chart-svg"
              viewBox="0 0 408 152"
              preserveAspectRatio="xMidYMid meet"
            >
              <defs>
                <linearGradient id="sessionBarGrad" x1="0%" y1="0%" x2="0%" y2="100%">
                  <stop offset="0%" stopColor="#ffc194" stopOpacity="0.95" />
                  <stop offset="55%" stopColor="#d96736" stopOpacity="0.82" />
                  <stop offset="100%" stopColor="#5e2715" stopOpacity="0.28" />
                </linearGradient>
                <linearGradient id="sessionAreaGrad" x1="0%" y1="0%" x2="0%" y2="100%">
                  <stop offset="0%" stopColor="#ff9b59" stopOpacity="0.24" />
                  <stop offset="100%" stopColor="#ff9b59" stopOpacity="0" />
                </linearGradient>
                <linearGradient id="sessionLineGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                  <stop offset="0%" stopColor="#ffad76" stopOpacity="0.4" />
                  <stop offset="55%" stopColor="#ffe1cc" stopOpacity="1" />
                  <stop offset="100%" stopColor="#ff884d" stopOpacity="0.95" />
                </linearGradient>
              </defs>

              {[34, 68, 102, 136].map((y) => (
                <line
                  key={y}
                  x1="10"
                  y1={y}
                  x2="398"
                  y2={y}
                  className="session-chart-gridline"
                />
              ))}

              <path
                className="session-chart-area"
                d="M28 118 C64 102, 92 106, 124 88 C156 70, 188 80, 220 56 C252 34, 284 48, 316 28 C342 14, 366 18, 380 14 L380 140 L28 140 Z"
                fill="url(#sessionAreaGrad)"
              />

              {CHART_BARS.map((bar, index) => (
                <rect
                  key={bar.x}
                  x={bar.x}
                  y={140 - bar.height}
                  width="20"
                  height={bar.height}
                  rx="4"
                  fill="url(#sessionBarGrad)"
                  className="session-svg-bar"
                  style={{ '--bar-delay': `${index * 0.11}s` }}
                />
              ))}

              <path
                className="session-trend-path"
                d="M28 118 C64 102, 92 106, 124 88 C156 70, 188 80, 220 56 C252 34, 284 48, 316 28 C342 14, 366 18, 380 14"
              />

              <circle className="session-trend-node session-node-1" cx="124" cy="88" r="4" />
              <circle className="session-trend-node session-node-2" cx="220" cy="56" r="4" />
              <circle className="session-trend-node session-node-3" cx="316" cy="28" r="4.5" />
              <circle className="session-trend-node session-node-4" cx="380" cy="14" r="5" />
            </svg>
          </div>

          <div className="session-telemetry-kpis" key={`kpis-${highlightIndex}`}>
            {activeHighlight.kpis.map((item) => (
              <div key={item.label} className="session-kpi-tile">
                <span>{item.label}</span>
                <strong>{item.value}</strong>
              </div>
            ))}
          </div>
        </div>
      </aside>

      <section className="session-panel" aria-label="Account access">
        <div className="session-panel-glow" aria-hidden="true" />
        <div className="session-card">
          {checking ? (
            <div className="session-checking" role="status">
              <div className="session-checking-header">
                <span className="session-spinner" aria-hidden="true" />
                <p className="session-status">Checking your session…</p>
              </div>
              <div className="session-skeleton" aria-hidden="true">
                <span className="session-skeleton-line wide" />
                <span className="session-skeleton-line medium" />
                <span className="session-skeleton-box" />
                <span className="session-skeleton-box" />
                <span className="session-skeleton-btn" />
              </div>
            </div>
          ) : (
            <form className="session-form" onSubmit={submit} aria-busy={busy}>
              <div className="session-mode-tabs" role="tablist" aria-label="Account mode">
                <span
                  className={`session-mode-slider ${registering ? 'is-right' : ''}`}
                  aria-hidden="true"
                />
                <button
                  type="button"
                  role="tab"
                  aria-selected={!registering}
                  className={`session-mode-tab ${!registering ? 'active' : ''}`}
                  disabled={busy}
                  onClick={() => switchMode(false)}
                >
                  Sign in
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={registering}
                  className={`session-mode-tab ${registering ? 'active' : ''}`}
                  disabled={busy}
                  onClick={() => switchMode(true)}
                >
                  Create account
                </button>
              </div>

              <header className="session-heading" key={registering ? 'signup-heading' : 'signin-heading'}>
                <h1>{registering ? 'Create an InsightOS account' : 'Sign in to InsightOS'}</h1>
                <p>{registering ? 'Set up your workspace to start exploring your data.' : 'Access your datasets, conversations, and dashboards.'}</p>
              </header>

              {registering && (
                <label className="session-field session-field-reveal">
                  <span>Name</span>
                  <div className="session-input-wrap">
                    <svg className="session-input-icon" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                      <path d="M10 10a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Zm-6 6.5a6 6 0 0 1 12 0" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
                    </svg>
                    <input
                      name="display_name"
                      autoComplete="name"
                      placeholder="Your name"
                      maxLength={255}
                      required
                    />
                  </div>
                </label>
              )}

              <label className="session-field">
                <span>Email</span>
                <div className="session-input-wrap">
                  <svg className="session-input-icon" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                    <rect x="2.5" y="4.5" width="15" height="11" rx="2.2" stroke="currentColor" strokeWidth="1.6" />
                    <path d="m3.5 6 6.5 4.7L16.5 6" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  <input
                    name="email"
                    type="email"
                    autoComplete="username"
                    placeholder="you@example.com"
                    maxLength={255}
                    required
                  />
                </div>
              </label>

              <div className="session-password">
                <label htmlFor="session-password">Password</label>
                <div className="session-password-control session-input-wrap">
                  <svg className="session-input-icon" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                    <rect x="3.5" y="8.5" width="13" height="8.5" rx="2" stroke="currentColor" strokeWidth="1.6" />
                    <path d="M6.5 8.5V6a3.5 3.5 0 1 1 7 0v2.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
                  </svg>
                  <input
                    id="session-password"
                    name="password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete={registering ? 'new-password' : 'current-password'}
                    aria-describedby={registering ? 'session-password-hint' : undefined}
                    minLength={registering ? 12 : undefined}
                    maxLength={128}
                    onChange={(event) => setPasswordLength(event.target.value.length)}
                    required
                  />
                  <button
                    type="button"
                    className="session-password-toggle"
                    onClick={() => setShowPassword(!showPassword)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                  >
                    {showPassword ? 'Hide' : 'Show'}
                  </button>
                </div>
                {registering && (
                  <div className="session-password-meter-wrap">
                    <div className="session-password-track" aria-hidden="true">
                      <span
                        className={`session-password-fill ${passwordReady ? 'is-ready' : ''}`}
                        style={{ width: `${passwordProgress}%` }}
                      />
                    </div>
                    <div className="session-password-meta">
                      <p id="session-password-hint">Use at least 12 characters.</p>
                      <span
                        className={`session-password-count ${passwordReady ? 'is-ready' : ''}`}
                        aria-hidden="true"
                      >
                        {passwordLength}/12
                      </span>
                    </div>
                  </div>
                )}
              </div>

              {error && (
                <p className="session-error" role="alert">
                  <span className="session-error-dot" aria-hidden="true">!</span>
                  <span>{error}</span>
                </p>
              )}

              <button className="session-submit" disabled={busy} type="submit">
                <span className="session-submit-label">
                  {busy && <span className="session-submit-spinner" aria-hidden="true" />}
                  <span>
                    {busy ? (registering ? 'Creating account…' : 'Signing in…') : (registering ? 'Create account' : 'Sign in')}
                  </span>
                </span>
                {!busy && <span className="session-submit-arrow" aria-hidden="true">→</span>}
              </button>

              <p className="session-switch">
                {registering ? 'Already have an account?' : 'New to InsightOS?'}{' '}
                <button disabled={busy} type="button" onClick={() => switchMode(!registering)}>
                  {registering ? 'Sign in instead' : 'Create an account'}
                </button>
              </p>
            </form>
          )}
        </div>
      </section>
    </main>
  )
}
