import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts'
import { Download, BarChart3, ShieldCheck, AlertTriangle } from 'lucide-react'
import { api } from '../lib/api'
import { formatDateTime, formatINR, formatLanguage, formatReason } from '../lib/utils'
import { StatusBadge } from '../components/StatusBadge'

export function EvaluationsPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['evaluations'],
    queryFn: api.evaluations,
  })
  const [selectedIdx, setSelectedIdx] = useState(0)

  if (isLoading) {
    return <div className="text-sm text-slate-400 p-6">Loading evaluation reports…</div>
  }
  if (error) {
    return (
      <div className="rounded-xl bg-rose-50 border border-rose-200 p-5 text-sm text-rose-800">
        {error instanceof Error ? error.message : 'Failed to load evaluation reports'}
      </div>
    )
  }

  const reports = data?.reports || []
  const current = reports[selectedIdx]

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Evaluation & Analytics (G1)</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Real generated evaluation reports. Deterministic evaluations are clearly separated from
            live LLM and hybrid evaluations.
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-full bg-rose-50 text-rose-700 ring-1 ring-rose-600/20">
          <AlertTriangle className="w-3.5 h-3.5" />
          Official TMS Eval: BLOCKED
        </span>
      </div>

      {reports.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
          No evaluation reports found in <code>evaluation/reports/</code> yet. Run{' '}
          <code>evaluation/run_eval.py</code> to generate them.
        </div>
      ) : (
        <>
          {/* Report selector tabs */}
          <div className="flex flex-wrap gap-2">
            {reports.map((r, idx) => (
              <button
                key={r.name}
                onClick={() => setSelectedIdx(idx)}
                className={`px-3.5 py-2 rounded-lg text-xs font-medium border transition-colors ${
                  idx === selectedIdx
                    ? 'bg-slate-900 text-white border-slate-900'
                    : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
                }`}
              >
                {r.data.mode.includes('hybrid')
                  ? 'Hybrid LLM Evaluation'
                  : r.data.external_llm_used
                    ? 'Live LLM Evaluation'
                    : 'Deterministic Evaluation'}{' '}
                · {r.data.checked} cases
              </button>
            ))}
          </div>

          {current && (
            <>
              <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2">
                    <BarChart3 className="w-4 h-4 text-teal-700" />
                    <h3 className="text-sm font-semibold text-slate-900">{current.data.mode}</h3>
                    <StatusBadge
                      status={current.data.external_llm_used ? 'PREPAID_REQUESTED' : 'active'}
                      label={current.data.external_llm_used ? 'Live LLM' : 'Deterministic'}
                    />
                  </div>
                  <p className="text-xs text-slate-500 mt-1">
                    Generated {formatDateTime(current.data.generated_at)}
                    {current.data.llm_model ? ` · Model: ${current.data.llm_model}` : ''}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {(['json', 'csv', 'md'] as const).map((ext) => {
                    const fileName = current.name.replace(/\.json$/, `.${ext}`)
                    return (
                      <a
                        key={ext}
                        href={`/api/operations/evaluations/${fileName}/download`}
                        className="inline-flex items-center gap-1.5 text-xs font-medium border border-slate-200 hover:bg-slate-50 text-slate-700 px-3 py-1.5 rounded-lg"
                      >
                        <Download className="w-3.5 h-3.5" /> {ext.toUpperCase()}
                      </a>
                    )
                  })}
                </div>
              </div>

              {/* KPI Strip */}
              <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
                <div className="bg-white rounded-xl border border-slate-200 p-4">
                  <p className="text-xs text-slate-500">Outcome Accuracy</p>
                  <p className="text-2xl font-bold text-slate-900 mt-1">
                    {(current.data.accuracy * 100).toFixed(1)}%
                  </p>
                  <p className="text-[11px] text-slate-500">
                    {current.data.correct}/{current.data.checked} matched
                  </p>
                </div>
                <div className="bg-white rounded-xl border border-slate-200 p-4">
                  <p className="text-xs text-slate-500">Field Correctness</p>
                  <p className="text-2xl font-bold text-slate-900 mt-1">
                    {(current.data.field_accuracy.rate * 100).toFixed(1)}%
                  </p>
                  <p className="text-[11px] text-slate-500">
                    {current.data.field_accuracy.passed}/{current.data.field_accuracy.total} fields
                  </p>
                </div>
                <div className="bg-white rounded-xl border border-slate-200 p-4">
                  <p className="text-xs text-slate-500 flex items-center gap-1">
                    <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" /> Safety Compliance
                  </p>
                  <p className="text-2xl font-bold text-emerald-700 mt-1">
                    {current.data.safety_compliance.total
                      ? `${(current.data.safety_compliance.rate * 100).toFixed(1)}%`
                      : '—'}
                  </p>
                  <p className="text-[11px] text-slate-500">
                    {current.data.safety_compliance.passed}/{current.data.safety_compliance.total}{' '}
                    safety cases
                  </p>
                </div>
                <div className="bg-white rounded-xl border border-slate-200 p-4">
                  <p className="text-xs text-slate-500">Latency (p50 / p95)</p>
                  <p className="text-xl font-bold text-slate-900 mt-1">
                    {current.data.latency_ms.p50 ?? '—'}ms
                  </p>
                  <p className="text-[11px] text-slate-500">
                    p95: {current.data.latency_ms.p95 ?? '—'}ms
                  </p>
                </div>
                <div className="bg-white rounded-xl border border-slate-200 p-4">
                  <p className="text-xs text-slate-500">Est. Cost / Rescue</p>
                  <p className="text-2xl font-bold text-teal-700 mt-1">
                    {formatINR(current.data.cost_estimates.per_rescue_action_inr)}
                  </p>
                  <p className="text-[11px] text-slate-500">
                    {formatINR(current.data.cost_estimates.per_conversation_inr)} / conv
                  </p>
                </div>
              </div>

              {/* Field Accuracy Chart + Breakdowns */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
                  <h4 className="text-sm font-semibold text-slate-900 mb-3">
                    Field-Level Accuracy
                  </h4>
                  <div className="h-56">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={Object.entries(current.data.field_accuracy.by_field).map(
                          ([field, stats]) => ({
                            field: field.replace(/_/g, ' '),
                            pct: stats.total ? Math.round((stats.passed / stats.total) * 100) : 0,
                          })
                        )}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                        <XAxis dataKey="field" tick={{ fontSize: 11 }} />
                        <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} unit="%" />
                        <Tooltip />
                        <Bar dataKey="pct" fill="#0f766e" radius={[6, 6, 0, 0]} name="Accuracy %" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
                  <div>
                    <h4 className="text-sm font-semibold text-slate-900 mb-2">By Language</h4>
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="text-left text-slate-500 border-b border-slate-100">
                          <th className="py-1.5">Language</th>
                          <th className="py-1.5 text-right">Matched</th>
                          <th className="py-1.5 text-right">Accuracy</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {Object.entries(current.data.languages).map(([lang, st]) => (
                          <tr key={lang}>
                            <td className="py-1.5 font-medium">{formatLanguage(lang)}</td>
                            <td className="py-1.5 text-right tabular-nums">
                              {st.correct}/{st.checked}
                            </td>
                            <td className="py-1.5 text-right font-semibold text-emerald-700">
                              {((st.correct / st.checked) * 100).toFixed(1)}%
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  <div>
                    <h4 className="text-sm font-semibold text-slate-900 mb-2">By NDR Reason</h4>
                    <table className="w-full text-xs">
                      <tbody className="divide-y divide-slate-100">
                        {Object.entries(current.data.reasons).map(([reason, st]) => (
                          <tr key={reason}>
                            <td className="py-1.5">{formatReason(reason)}</td>
                            <td className="py-1.5 text-right tabular-nums">
                              {st.correct}/{st.checked}
                            </td>
                            <td className="py-1.5 text-right font-semibold text-emerald-700">
                              {((st.correct / st.checked) * 100).toFixed(1)}%
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>

              {/* LLM usage + Failures */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm text-xs space-y-2">
                  <h4 className="text-sm font-semibold text-slate-900 mb-2">
                    LLM Telemetry & Cost Assumptions
                  </h4>
                  <div className="flex justify-between">
                    <span className="text-slate-500">LLM Calls Attempted</span>
                    <span className="font-semibold">{current.data.llm_usage.calls}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Transient LLM Errors (Fallback Caught)</span>
                    <span className="font-semibold">{current.data.llm_usage.errors}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Est. Input / Output Tokens</span>
                    <span className="font-semibold">
                      {current.data.llm_usage.estimated_input_tokens} /{' '}
                      {current.data.llm_usage.estimated_output_tokens}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Est. LLM Token Cost</span>
                    <span className="font-semibold">
                      {formatINR(current.data.llm_usage.estimated_llm_cost_inr)}
                    </span>
                  </div>
                  <p className="pt-2 text-[11px] text-slate-500 border-t border-slate-100">
                    {current.data.cost_estimates.note}
                  </p>
                </div>

                <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
                  <h4 className="text-sm font-semibold text-slate-900 mb-2">
                    Failed Cases ({current.data.failures.length})
                  </h4>
                  {current.data.failures.length === 0 ? (
                    <p className="text-xs text-emerald-700 font-medium">
                      Zero failed cases in this evaluation run.
                    </p>
                  ) : (
                    <div className="max-h-48 overflow-y-auto text-xs space-y-1.5">
                      {current.data.failures.map((f) => (
                        <div
                          key={f.conversation_id}
                          className="p-2 rounded bg-rose-50 text-rose-900 border border-rose-200"
                        >
                          {f.conversation_id} · {f.language} · Expected: {f.expected}, Actual:{' '}
                          {f.actual}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
        </>
      )}
    </div>
  )
}
