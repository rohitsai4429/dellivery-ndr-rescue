import { FormEvent, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertCircle, ArrowLeft, Lock } from 'lucide-react'
import { useAuth } from '../components/AuthContext'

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
      setLoading(false)
    }
  }
  return (
    <main className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
      <form onSubmit={submit} className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-7 shadow-sm">
        <Link to="/" className="inline-flex items-center gap-2 text-sm text-slate-600 hover:text-slate-950"><ArrowLeft className="w-4 h-4" /> Back</Link>
        <Lock className="mt-6 w-8 h-8 text-teal-700" />
        <h1 className="mt-3 text-2xl font-bold text-slate-950">Administrator Login</h1>
        <label className="mt-5 block text-sm font-medium text-slate-700" htmlFor="ops-key">Tenant operations key</label>
        <input id="ops-key" type="password" value={key} onChange={(e) => setKey(e.target.value)} className="mt-2 w-full rounded-lg border border-slate-300 px-3.5 py-2.5" required />
        {error && <div className="mt-3 flex gap-2 rounded-lg bg-rose-50 p-3 text-sm text-rose-700"><AlertCircle className="w-4 h-4 shrink-0" />{error}</div>}
        <button disabled={loading} className="mt-5 w-full rounded-lg bg-teal-700 px-4 py-2.5 font-semibold text-white hover:bg-teal-800 disabled:opacity-60">{loading ? 'Signing in...' : 'Sign in'}</button>
      </form>
    </main>
  )
}

export function CustomerLoginPage() {
  const { customerLogin } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setLoading(true)
    setError('')
    try {
      await customerLogin(email, password)
      navigate('/customer/dashboard')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed')
    } finally {
      setLoading(false)
    }
  }
  return (
    <main className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
      <form onSubmit={submit} className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-7 shadow-sm">
        <Link to="/" className="inline-flex items-center gap-2 text-sm text-slate-600 hover:text-slate-950"><ArrowLeft className="w-4 h-4" /> Back</Link>
        <Lock className="mt-6 w-8 h-8 text-teal-700" />
        <h1 className="mt-3 text-2xl font-bold text-slate-950">Customer Login</h1>
        <label className="mt-5 block text-sm font-medium text-slate-700" htmlFor="customer-email">Email</label>
        <input id="customer-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} className="mt-2 w-full rounded-lg border border-slate-300 px-3.5 py-2.5" required />
        <label className="mt-4 block text-sm font-medium text-slate-700" htmlFor="customer-password">Password</label>
        <input id="customer-password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} className="mt-2 w-full rounded-lg border border-slate-300 px-3.5 py-2.5" required />
        {error && <div className="mt-3 flex gap-2 rounded-lg bg-rose-50 p-3 text-sm text-rose-700"><AlertCircle className="w-4 h-4 shrink-0" />{error}</div>}
        <button disabled={loading} className="mt-5 w-full rounded-lg bg-teal-700 px-4 py-2.5 font-semibold text-white hover:bg-teal-800 disabled:opacity-60">{loading ? 'Signing in...' : 'Sign in'}</button>
      </form>
    </main>
  )
}
