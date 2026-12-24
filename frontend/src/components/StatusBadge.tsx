import { cn } from '../lib/utils'

const STATUS_STYLES: Record<string, string> = {
  resolved: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  completed: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  healthy: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  REATTEMPT_SCHEDULED: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  ADDRESS_UPDATED: 'bg-teal-50 text-teal-700 ring-teal-600/20',
  PREPAID_REQUESTED: 'bg-indigo-50 text-indigo-700 ring-indigo-600/20',
  active: 'bg-sky-50 text-sky-700 ring-sky-600/20',
  pending: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  NDR_PENDING: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  uncertain: 'bg-amber-50 text-amber-800 ring-amber-600/30',
  degraded: 'bg-amber-50 text-amber-800 ring-amber-600/30',
  escalated: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  RTO_CONFIRMED: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  BLOCKED: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  unreachable: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  opted_out: 'bg-slate-100 text-slate-700 ring-slate-500/20',
  closed: 'bg-slate-100 text-slate-700 ring-slate-500/20',
}

export function StatusBadge({ status, label }: { status?: string | null; label?: string }) {
  const key = status || 'unknown'
  const cls = STATUS_STYLES[key] || 'bg-slate-100 text-slate-600 ring-slate-500/20'
  const text = label || key.replace(/_/g, ' ')
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset capitalize whitespace-nowrap',
        cls
      )}
    >
      {text}
    </span>
  )
}
