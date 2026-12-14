import { useState } from 'react'
import { ArrowUpRight, Sparkles } from 'lucide-react'
import { API_BASE } from '../constants'

export default function LoginPage({ onLogin }) {
  const [mode, setMode] = useState('login')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const submit = async (event) => {
    event.preventDefault()
    setError('')
    setLoading(true)
    try {
      const endpoint = mode === 'login' ? '/auth/login' : '/auth/signup'
      const body =
        mode === 'login'
          ? { email: email.trim(), password }
          : { name: name.trim(), email: email.trim(), password }
      const response = await fetch(`${API_BASE}${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      const rawText = await response.text()
      let result = null
      try {
        result = rawText ? JSON.parse(rawText) : null
      } catch {
        result = null
      }
      if (!response.ok) {
        throw new Error(
          result?.detail ||
            (response.status >= 500
              ? 'Server is waking up or unavailable. Please try again in a moment.'
              : 'Unable to sign in'),
        )
      }
      if (!result?.access_token) {
        throw new Error('Authentication server returned an invalid response.')
      }
      onLogin(result.access_token, result.user)
    } catch (requestError) {
      setError(requestError.message || 'Unable to connect to authentication server.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="auth-shell">
      <section className="auth-card">
        <div className="brand auth-brand">
          <span className="brand-mark">RS</span>
          <span>Recommendation System</span>
        </div>
        <div className="auth-copy">
          <span className="eyebrow">RECOMMENDATION ENGINE</span>
          <h1>
            {mode === 'login'
              ? 'Make every customer moment count.'
              : 'Start growing with customer intelligence.'}
          </h1>
          <p>
            {mode === 'login'
              ? 'Sign in to monitor customer momentum, activate retention campaigns, and tune your next-best recommendations.'
              : 'Create a workspace account to explore segmentation, recommendations, and retention workflows.'}
          </p>
        </div>
        <form onSubmit={submit} className="auth-form">
          {mode === 'signup' && (
            <label>
              Your name
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="Amelie Laurent"
                required
              />
            </label>
          )}
          <label>
            {mode === 'login' ? 'User ID or Email' : 'Email'}
            <input
              type={mode === 'login' ? 'text' : 'email'}
              value={email}
              placeholder={mode === 'login' ? 'Enter user ID or email' : 'you@example.com'}
              autoComplete="username"
              onChange={(event) => setEmail(event.target.value)}
              required
            />
          </label>
          <label>
            Password
            <input
              type="password"
              value={password}
              placeholder="Enter your password"
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              onChange={(event) => setPassword(event.target.value)}
              minLength={6}
              required
            />
          </label>
          {error && <div className="auth-error">{error}</div>}
          <button className="primary-button auth-submit" disabled={loading}>
            {loading ? 'Please wait...' : mode === 'login' ? 'Sign in to workspace' : 'Create workspace account'}{' '}
            <ArrowUpRight size={15} />
          </button>
        </form>
        <div className="auth-switch">
          {mode === 'login' ? 'New to MindsIT?' : 'Already have an account?'}{' '}
          <button
            type="button"
            onClick={() => {
              setMode(mode === 'login' ? 'signup' : 'login')
              setError('')
            }}
          >
            {mode === 'login' ? 'Create an account' : 'Sign in'}
          </button>
        </div>
      </section>
      <div className="auth-art">
        <div className="auth-art-ring ring-one"></div>
        <div className="auth-art-ring ring-two"></div>
        <div className="auth-art-core">
          <Sparkles size={28} />
        </div>
        <span className="auth-art-label">
          +8.4%<small>momentum</small>
        </span>
      </div>
    </main>
  )
}
