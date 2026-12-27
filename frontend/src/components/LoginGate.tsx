import { FormEvent, useState } from 'react'
import { Link } from 'react-router-dom'
import { ShieldCheck, MessageCircle, AlertCircle, Lock } from 'lucide-react'
import { useAuth } from './AuthContext'

export function LoginGate({ children }: { children: React.ReactNode }) {
  const { authenticated, loading, login } = useAuth()
  const [apiKey, setApiKey] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="flex items-center gap-3 text-sm text-slate-500">
          <span className="w-4 h-4 rounded-full border-2 border-teal-600 border-t-transparent animate-spin" />
          Checking operator session…
        </div>
      </div>
    )
  }

  if (authenticated) {
    return <>{children}</>
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    if (!apiKey.trim()) {
      setError('Please enter your operations or demo admin key.')
      return
    }
    setSubmitting(true)
    try {
      await login(apiKey.trim())
      setApiKey('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed')
    } finally {
      setApiKey('')
      setSubmitting(false)
    }
  }

  return (
    <div className="max-w-md mx-auto mt-10">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-7">
        <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-800">
        Check System Health after sign-in for the configured TMS provider status.
        </div>
        <div className="w-11 h-11 rounded-xl bg-teal-50 text-teal-700 flex items-center justify-center mb-4">
          <Lock className="w-5 h-5" />
        </div>
        <h2 className="text-lg font-semibold text-slate-900">Operator Sign-In</h2>
        <p className="mt-1 text-sm text-slate-500 leading-relaxed">
          Enter your tenant-scoped operations key to access shipment records, conversations,
          brand settings, and evaluations. Your key is verified server-side and stored only in an{' '}
          <span className="font-medium text-slate-700">HttpOnly</span> session cookie.
        </p>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div>
            <label
              htmlFor="ops-key-input"
              className="block text-xs font-medium text-slate-700 mb-1.5"
            >
              Operations or Demo Admin Key
            </label>
            <input
              id="ops-key-input"
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="Enter your operations or demo admin key"
              autoComplete="off"
              className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500"
            />
          </div>

          {error && (
            <div className="flex items-start gap-2 rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-teal-700 hover:bg-teal-800 disabled:opacity-60 text-white font-medium text-sm px-4 py-2.5 transition-colors"
          >
            <ShieldCheck className="w-4 h-4" />
            {submitting ? 'Verifying…' : 'Sign in to Operations Console'}
          </button>
        </form>

        <div className="mt-6 pt-5 border-t border-slate-100">
          <p className="text-xs text-slate-500 mb-2.5">
            Want to test the multilingual customer experience without operator credentials?
          </p>
          <Link
            to="/chat"
            className="w-full inline-flex items-center justify-center gap-2 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700 font-medium text-sm px-4 py-2 transition-colors"
          >
            <MessageCircle className="w-4 h-4 text-teal-600" />
            Open Isolated Customer Chat Demo
          </Link>
        </div>
      </div>
    </div>
  )
}
