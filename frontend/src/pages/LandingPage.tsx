import { Link } from 'react-router-dom'
import { ShieldCheck, UserRound } from 'lucide-react'

export function LandingPage() {
  return (
    <main className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
      <div className="w-full max-w-3xl">
        <div className="text-center mb-8">
          <div className="mx-auto w-12 h-12 rounded-xl bg-teal-700 text-white flex items-center justify-center font-bold">D</div>
          <h1 className="mt-4 text-3xl font-bold text-slate-950">Dellivery NDR Rescue</h1>
          <p className="mt-2 text-slate-600">Choose the portal for your account.</p>
        </div>
        <div className="grid sm:grid-cols-2 gap-5">
          <Link to="/admin/login" className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm hover:border-teal-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500">
            <ShieldCheck className="w-8 h-8 text-teal-700" />
            <h2 className="mt-4 text-xl font-bold text-slate-950">Administrator Login</h2>
            <p className="mt-2 text-sm text-slate-600">Access shipments, conversations, operations metrics and takeover controls.</p>
          </Link>
          <Link to="/customer/login" className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm hover:border-teal-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500">
            <UserRound className="w-8 h-8 text-teal-700" />
            <h2 className="mt-4 text-xl font-bold text-slate-950">Customer Login</h2>
            <p className="mt-2 text-sm text-slate-600">View only your deliveries and continue authorized support conversations.</p>
          </Link>
        </div>
      </div>
    </main>
  )
}
