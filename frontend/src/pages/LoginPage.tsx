import { FormEvent, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertCircle, ArrowLeft, Lock } from 'lucide-react'
import { useAuth } from '../components/AuthContext'
import { api, type CustomerOtpResponse } from '../lib/api'

declare global {
  interface Window {
    google?: { accounts: { id: { initialize: (options: { client_id: string; callback: (response: { credential: string }) => void }) => void; renderButton: (element: HTMLElement, options: { theme: string; size: string; width: number }) => void } } }
  }
}

export function AdminLoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [key, setKey] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setLoading(true)
    setError('')
    try {
      await login(key)
      navigate('/admin/dashboard')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed')
    } finally {
      setKey('')
      setLoading(false)
    }
  }
  return (
    <main className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
      <form onSubmit={submit} className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-7 shadow-sm">
        <Link to="/" className="inline-flex items-center gap-2 text-sm text-slate-600 hover:text-slate-950"><ArrowLeft className="w-4 h-4" /> Back</Link>
        <Lock className="mt-6 w-8 h-8 text-teal-700" />
        <h1 className="mt-3 text-2xl font-bold text-slate-950">Administrator Login</h1>
        <label className="mt-5 block text-sm font-medium text-slate-700" htmlFor="ops-key">Operations or demo admin key</label>
        <input id="ops-key" type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} className="mt-2 w-full rounded-lg border border-slate-300 px-3.5 py-2.5" required />
        {error && <div className="mt-3 flex gap-2 rounded-lg bg-rose-50 p-3 text-sm text-rose-700"><AlertCircle className="w-4 h-4 shrink-0" />{error}</div>}
        <button disabled={loading} className="mt-5 w-full rounded-lg bg-teal-700 px-4 py-2.5 font-semibold text-white hover:bg-teal-800 disabled:opacity-60">{loading ? 'Signing in...' : 'Sign in'}</button>
      </form>
    </main>
  )
}

export function CustomerLoginPage() {
  const { refresh } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [mode, setMode] = useState<'login' | 'register' | 'forgot' | 'otp' | 'reset'>('login')
  const [challenge, setChallenge] = useState<(CustomerOtpResponse & { purpose?: 'verify' | 'login' | 'reset' }) | null>(null)
  const [code, setCode] = useState('')
  const [linkCredential, setLinkCredential] = useState('')
  const [linkConfirm, setLinkConfirm] = useState(false)

  const startGoogle = (credential: string, confirm = false) => api.customerGoogle(credential, confirm).then((result) => {
    if ('link_confirmation_required' in result) {
      setLinkCredential(credential)
      setLinkConfirm(true)
      return
    }
    setLinkConfirm(false)
    setChallenge(result)
    if (result.email) setEmail(result.email)
    setMode('otp')
  })

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setLoading(true)
    setError('')
    try {
      if (mode === 'login') {
        const next = await api.customerLogin(email, password)
        setChallenge(next)
        if (next.email) setEmail(next.email)
        setMode('otp')
      } else if (mode === 'register') {
        const next = await api.customerRegister(email, password, name)
        setChallenge(next)
        if (next.email) setEmail(next.email)
        setMode('otp')
      } else if (mode === 'forgot') {
        const next = await api.customerForgotPassword(email)
        setChallenge({ otp_required: true, challenge_id: next.challenge_id, purpose: 'verify', expires_in_seconds: 300, resend_after_seconds: 60 })
        setMode('reset')
      } else if (mode === 'reset' && challenge) {
        await api.customerResetPassword(challenge.challenge_id, code, password)
        setMode('login')
        setCode('')
        setPassword('')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed')
    } finally {
      setLoading(false)
    }
  }

  const verify = async (event: FormEvent) => {
    event.preventDefault()
    if (!challenge) return
    setLoading(true)
    setError('')
    try {
      await api.customerVerifyOtp(challenge.challenge_id, code, challenge.purpose === 'verify' ? 'verify' : 'login')
      await refresh()
      navigate('/customer/dashboard')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Verification failed')
    } finally {
      setLoading(false)
    }
  }

  const googleClientId = (import.meta as ImportMeta & { env: { VITE_GOOGLE_CLIENT_ID?: string } }).env.VITE_GOOGLE_CLIENT_ID
  useEffect(() => {
    if (!googleClientId || mode !== 'login') return
    let active = true
    const render = () => {
      const target = document.getElementById('customer-google-button')
      if (!active || !target || !window.google) return
      window.google.accounts.id.initialize({ client_id: googleClientId, callback: (res) => { if (res.credential) void startGoogle(res.credential).catch((err) => setError(err.message || 'Google sign-in failed')) } })
      window.google.accounts.id.renderButton(target, { theme: 'outline', size: 'large', width: Math.max(220, target.clientWidth) })
    }
    if (window.google) render()
    else {
      let script = document.querySelector<HTMLScriptElement>('script[src="https://accounts.google.com/gsi/client"]')
      if (!script) { script = document.createElement('script'); script.src = 'https://accounts.google.com/gsi/client'; script.async = true; script.defer = true; document.head.appendChild(script) }
      script.addEventListener('load', render, { once: true })
    }
    return () => { active = false }
  }, [googleClientId, mode])

  return (
    <main className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
      <form onSubmit={mode === 'otp' ? verify : submit} className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-7 shadow-sm">
        <Link to="/" className="inline-flex items-center gap-2 text-sm text-slate-600 hover:text-slate-950"><ArrowLeft className="w-4 h-4" /> Back</Link>
        <Lock className="mt-6 w-8 h-8 text-teal-700" />
        <h1 className="mt-3 text-2xl font-bold text-slate-950">{mode === 'register' ? 'Create Customer Account' : mode === 'forgot' ? 'Reset Password' : mode === 'otp' ? 'Verify Email' : mode === 'reset' ? 'Choose a New Password' : 'Customer Login'}</h1>
        {mode === 'otp' ? <>
          <p className="mt-3 text-sm text-slate-600">Enter the six-digit code sent to {email}.</p>
          <label className="mt-5 block text-sm font-medium text-slate-700" htmlFor="customer-code">Email verification code</label>
          <input id="customer-code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} className="mt-2 w-full rounded-lg border border-slate-300 px-3.5 py-2.5" required />
        </> : <>
          {mode === 'register' && <><label className="mt-5 block text-sm font-medium text-slate-700" htmlFor="customer-name">Name</label><input id="customer-name" value={name} onChange={(e) => setName(e.target.value)} className="mt-2 w-full rounded-lg border border-slate-300 px-3.5 py-2.5" required /></>}
          <label className="mt-5 block text-sm font-medium text-slate-700" htmlFor="customer-email">Email</label>
          <input id="customer-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} className="mt-2 w-full rounded-lg border border-slate-300 px-3.5 py-2.5" required />
          {(mode === 'login' || mode === 'register' || mode === 'reset') && <><label className="mt-4 block text-sm font-medium text-slate-700" htmlFor="customer-password">{mode === 'reset' ? 'New password' : 'Password'}</label><input id="customer-password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} className="mt-2 w-full rounded-lg border border-slate-300 px-3.5 py-2.5" minLength={8} required /></>}
          {mode === 'reset' && <><label className="mt-4 block text-sm font-medium text-slate-700" htmlFor="customer-code">Reset code</label><input id="customer-code" inputMode="numeric" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} className="mt-2 w-full rounded-lg border border-slate-300 px-3.5 py-2.5" required /></>}
        </>}
        {error && <div className="mt-3 flex gap-2 rounded-lg bg-rose-50 p-3 text-sm text-rose-700"><AlertCircle className="w-4 h-4 shrink-0" />{error}</div>}
        {linkConfirm && <div className="mt-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">This email already has an account. Confirm linking Google, then verify the email code.<button type="button" className="ml-2 underline" onClick={() => void startGoogle(linkCredential, true)}>Confirm Google link</button></div>}
        <button disabled={loading || (mode === 'otp' && code.length !== 6) || (mode === 'reset' && code.length !== 6)} className="mt-5 w-full rounded-lg bg-teal-700 px-4 py-2.5 font-semibold text-white hover:bg-teal-800 disabled:opacity-60">{loading ? 'Please wait...' : mode === 'register' ? 'Create account and send code' : mode === 'forgot' ? 'Send reset code' : mode === 'otp' ? 'Verify and continue' : mode === 'reset' ? 'Reset password' : 'Sign in'}</button>
        {mode === 'otp' && <button type="button" className="mt-3 w-full text-sm text-teal-700" onClick={() => void api.customerResendOtp(email).catch((err) => setError(err.message))}>Resend verification code</button>}
        {mode === 'login' && <><div id="customer-google-button" className="mt-4 flex justify-center" /><button type="button" className="mt-3 w-full text-sm text-teal-700" onClick={() => setMode('forgot')}>Forgot password?</button><button type="button" className="mt-2 w-full text-sm text-teal-700" onClick={() => setMode('register')}>Create customer account</button></>}
        {(mode === 'register' || mode === 'forgot' || mode === 'reset' || mode === 'otp') && <button type="button" className="mt-3 w-full text-sm text-slate-600" onClick={() => { setMode('login'); setError(''); setCode('') }}>Back to login</button>}
      </form>
    </main>
  )
}
