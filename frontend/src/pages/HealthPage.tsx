import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Activity,
  Database,
  Server,
  ShieldCheck,
  Sparkles,
  Clock,
  RefreshCw,
  AlertTriangle,
  PhoneCall,
} from 'lucide-react'
import { api } from '../lib/api'
import { formatDateTime } from '../lib/utils'
import { StatusBadge } from '../components/StatusBadge'

export function HealthPage() {
  const qc = useQueryClient()
  const healthQuery = useQuery({
    queryKey: ['systemHealth'],
    queryFn: api.systemHealth,
    refetchInterval: 20000,
  })
  const uncertainQuery = useQuery({
    queryKey: ['uncertainActions'],
    queryFn: api.uncertainActions,
  })

  const reconcileMut = useMutation({
    mutationFn: (id: string) => api.reconcileAction(id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['uncertainActions'] })
      void qc.invalidateQueries({ queryKey: ['systemHealth'] })
    },
  })

  if (healthQuery.isLoading || !healthQuery.data) {
    return <div className="text-sm text-slate-400 p-6">Checking system health…</div>
  }

  const h = healthQuery.data

  const cards = [
    {
      title: 'Backend API',
      icon: Server,
      status: h.backend_status,
      detail: `Version ${h.version} · Env: ${h.environment}`,
    },
    {
      title: 'PostgreSQL Database',
      icon: Database,
      status: h.database_connected ? 'healthy' : 'unreachable',
      detail: h.database_connected ? 'Connected & responsive' : 'Connection failed',
    },
    {
      title: 'Active TMS Provider',
      icon: Activity,
      status: h.active_tms_provider === 'mock' ? h.mock_tms_status : 'configured',
      detail:
        h.active_tms_provider === 'mock'
          ? 'Mode: MOCK (Local simulator)'
          : `Provider: ${h.active_tms_provider.toUpperCase()} · Live connectivity not verified`,
    },
    {
      title: 'Official TMS Sandbox',
      icon: AlertTriangle,
      status: h.official_sandbox_status,
      detail: h.official_sandbox_note,
    },
    {
      title: 'Primary AI (Gemini)',
      icon: Sparkles,
      status: h.llm_multi_provider?.providers?.gemini?.status ?? h.llm_status,
      detail: (() => {
        const g = h.llm_multi_provider?.providers?.gemini
        if (!g) {
          return `${h.llm_model} · Configured: ${h.llm_configured ? 'Yes' : 'No'}${
            h.llm_last_error ? ` · Last error: ${h.llm_last_error}` : ''
          }`
        }
        return `${g.model} · Mode: ${h.llm_multi_provider?.active_mode ?? 'deterministic'} · OK: ${
          g.success_count
        } · Fail: ${g.failure_count} · Circuit: ${g.circuit_state}${
          g.last_latency_ms != null ? ` · ${g.last_latency_ms} ms` : ''
        }${g.last_error ? ` · Error: ${g.last_error}` : ''}`
      })(),
    },
    ...(h.llm_multi_provider?.providers?.groq
      ? [
          {
            title: 'Fallback AI (Groq)',
            icon: Sparkles,
            status: h.llm_multi_provider.providers.groq.status,
            detail: (() => {
              const q = h.llm_multi_provider.providers.groq
              return `${q.model} · Configured: ${q.configured ? 'Yes' : 'No'} · OK: ${
                q.success_count
              } · Fail: ${q.failure_count} · Fallbacks: ${q.fallback_in_count} · Circuit: ${
                q.circuit_state
              }${q.last_latency_ms != null ? ` · ${q.last_latency_ms} ms` : ''}${
                q.last_error ? ` · Error: ${q.last_error}` : ''
              }`
            })(),
          },
        ]
      : []),
    {
      title: 'Encryption & Keyring',
      icon: ShieldCheck,
      status: h.encryption_keyring_count > 0 ? 'healthy' : 'degraded',
      detail: `Keyring size: ${h.encryption_keyring_count} · Stable fingerprint key: ${
        h.fingerprint_key_configured ? 'Configured' : 'Fallback'
      }`,
    },
    {
      title: 'Reminder Scheduler',
      icon: Clock,
      status: h.scheduler.running ? 'healthy' : 'degraded',
      detail: `Last run: ${formatDateTime(h.scheduler.last_run_at)} · Processed: ${
        h.scheduler.last_processed_count
      }`,
    },
    {
      title: 'Voice Escalation (Bonus)',
      icon: PhoneCall,
      status: h.voice_simulated ? 'pending' : 'healthy',
      label: h.voice_simulated ? 'Simulated Adapter' : h.voice_provider,
      detail: h.voice_simulated
        ? 'No real telephony credentials configured; calls are simulated and labeled.'
        : `Active provider: ${h.voice_provider}`,
    },
  ]

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">System Health & Diagnostics</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Checked {formatDateTime(h.checked_at)} · Mock integration is never displayed as verified
            official connectivity.
          </p>
        </div>
        <button
          onClick={() => {
            void healthQuery.refetch()
            void uncertainQuery.refetch()
          }}
          className="inline-flex items-center gap-1.5 text-xs font-medium bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 px-3 py-1.5 rounded-lg"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${healthQuery.isFetching ? 'animate-spin' : ''}`} />
          Re-check
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
        {cards.map((c) => {
          const Icon = c.icon
          return (
            <div
              key={c.title}
              className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-col justify-between gap-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Icon className="w-4 h-4 text-slate-600 shrink-0" />
                  <h3 className="text-xs font-semibold text-slate-900">{c.title}</h3>
                </div>
                <StatusBadge status={c.status} label={c.label} />
              </div>
              <p className="text-[11px] text-slate-500 leading-relaxed">{c.detail}</p>
            </div>
          )
        })}
      </div>

      {/* Uncertain Actions Queue */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold text-slate-900">
            Pending / Uncertain TMS Actions ({h.pending_actions} pending · {h.uncertain_actions}{' '}
            uncertain)
          </h3>
        </div>
        {!uncertainQuery.data?.items.length ? (
          <p className="text-xs text-emerald-700">No uncertain actions awaiting reconciliation.</p>
        ) : (
          <div className="divide-y divide-slate-100">
            {uncertainQuery.data.items.map((a) => (
              <div key={a.id} className="py-3 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <span className="text-xs font-semibold text-slate-900">{a.awb}</span>
                  <span className="text-xs text-slate-500 ml-2">
                    {a.action_type} · retries: {a.retry_count} · {formatDateTime(a.updated_at)}
                  </span>
                </div>
                <button
                  disabled={reconcileMut.isPending}
                  onClick={() => reconcileMut.mutate(a.id)}
                  className="text-xs font-medium bg-amber-600 hover:bg-amber-700 text-white px-3 py-1.5 rounded-lg"
                >
                  Reconcile
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Recent Errors */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <h3 className="text-sm font-semibold text-slate-900 mb-3">Recent Operational Warnings</h3>
        {!h.recent_errors.length ? (
          <p className="text-xs text-slate-400">No recent TMS or validation warnings.</p>
        ) : (
          <div className="space-y-2">
            {h.recent_errors.map((err, i) => (
              <div
                key={i}
                className="flex flex-wrap items-center justify-between gap-2 text-xs rounded-lg bg-slate-50 border border-slate-200 px-3 py-2"
              >
                <div>
                  <span className="font-semibold text-slate-800">{err.event_type}</span>
                  <span className="text-slate-600 ml-2">{err.description}</span>
                </div>
                <span className="text-[11px] text-slate-400">{formatDateTime(err.created_at)}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
