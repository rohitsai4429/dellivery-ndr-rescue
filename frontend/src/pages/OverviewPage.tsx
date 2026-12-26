import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { BarChart, Bar, XAxis, YAxis, Tooltip, PieChart, Pie, Cell, ResponsiveContainer } from 'recharts'
import {
  Package,
  CheckCircle2,
  Target,
  CalendarDays,
  TriangleAlert,
  Box,
  RefreshCw,
  Clock3,
  CircleCheck,
  IndianRupee,
  Tag,
  ArrowRight,
} from 'lucide-react'
import { api } from '../lib/api'
import { formatDateTime, formatLanguage, formatReason } from '../lib/utils'

const PIE_COLORS = ['#10b8a6', '#60a5fa', '#8b5cf6', '#f59e0b', '#e5e7eb']
type DateRange = 'today' | '7d' | '30d' | '6m' | '1y' | 'all' | 'custom'

function istToday() {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit',
  }).format(new Date())
}

function shiftIstDate(date: string, amount: number, unit: 'days' | 'months' | 'years') {
  const [year, month, day] = date.split('-').map(Number)
  const targetMonth = month - 1 + (unit === 'months' ? amount : unit === 'years' ? amount * 12 : 0)
  const targetYear = year + Math.floor(targetMonth / 12)
  const normalizedMonth = ((targetMonth % 12) + 12) % 12
  const lastDay = new Date(Date.UTC(targetYear, normalizedMonth + 1, 0)).getUTCDate()
  const shifted = unit === 'days'
    ? new Date(Date.UTC(year, month - 1, day + amount))
    : new Date(Date.UTC(targetYear, normalizedMonth, Math.min(day, lastDay)))
  return shifted.toISOString().slice(0, 10)
}

function percent(value: number, total: number) {
  return total ? Math.round((value / total) * 100) : 0
}

export function OverviewPage() {
  const [range, setRange] = useState<DateRange>('7d')
  const [customFrom, setCustomFrom] = useState(() => shiftIstDate(istToday(), -6, 'days'))
  const [customTo, setCustomTo] = useState(() => istToday())
  const dateParams: { date_from?: string; date_to?: string } = useMemo(() => {
    const today = istToday()
    if (range === 'all') return {}
    if (range === 'custom') {
      return customFrom && customTo ? { date_from: customFrom, date_to: customTo } : {}
    }
    const offsets: Record<Exclude<DateRange, 'custom' | 'all' | 'today'>, [number, 'days' | 'months' | 'years']> = {
      '7d': [-6, 'days'], '30d': [-29, 'days'], '6m': [-6, 'months'], '1y': [-1, 'years'],
    }
    return { date_from: range === 'today' ? today : shiftIstDate(today, ...offsets[range]), date_to: today }
  }, [range, customFrom, customTo])
  const { data, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ['metrics', range, dateParams.date_from, dateParams.date_to],
    queryFn: () => api.metrics(dateParams),
    refetchInterval: 30000,
    refetchOnReconnect: true,
    enabled: range !== 'custom' || Boolean(customFrom && customTo && customFrom <= customTo),
  })
  const healthQuery = useQuery({
    queryKey: ['systemHealth'],
    queryFn: api.systemHealth,
  })

  if (isLoading) {
    return (
      <div className="grid grid-cols-2 xl:grid-cols-6 gap-4 animate-pulse">
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="h-28 bg-white rounded-xl border border-slate-200" />
        ))}
      </div>
    )
  }

  if (error || !data) {
    return (
      <div className="rounded-xl bg-rose-50 border border-rose-200 p-6 text-rose-800 text-sm">
        <p>Failed to load operations metrics: {error instanceof Error ? error.message : 'Unknown error'}</p>
        <button onClick={() => void refetch()} disabled={isFetching} className="mt-3 rounded-md border border-rose-300 px-3 py-1.5 font-semibold disabled:opacity-50">Try again</button>
      </div>
    )
  }

  const kpis = [
    { label: 'NDR Shipments', value: data.total_ndr_shipments, icon: Package, iconColor: 'text-blue-500' },
    { label: 'Contacted', value: data.contacted_shipments, icon: CheckCircle2, iconColor: 'text-emerald-500' },
    { label: 'Resolved', value: data.resolved_conversations, icon: Target, iconColor: 'text-blue-500' },
    { label: 'Re-attempts\nScheduled', value: data.reattempts_scheduled, icon: CalendarDays, iconColor: 'text-violet-500' },
    { label: 'Escalations', value: data.escalated_conversations, icon: TriangleAlert, iconColor: 'text-orange-500' },
    { label: 'Confirmed RTOs', value: data.confirmed_rtos, icon: Box, iconColor: 'text-slate-700' },
  ]

  const ndrTotal = data.ndr_reason_distribution.reduce((sum, item) => sum + item.value, 0)
  const conversationTotal = data.conversation_status_distribution.reduce((sum, item) => sum + item.value, 0)
  const languageTotal = data.language_distribution.reduce((sum, item) => sum + item.value, 0)

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-[28px] leading-tight font-extrabold text-slate-950 tracking-tight">
            Operations Overview
          </h2>
          <p className="mt-1 text-sm text-slate-600">Here&apos;s the latest on your NDR rescue operations.</p>
        </div>
        <div className="flex items-center gap-3">
          <label className="flex h-10 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 text-sm font-medium text-slate-700 shadow-sm">
            <CalendarDays className="h-4 w-4" />
            <select aria-label="Dashboard date range" value={range} onChange={(event) => setRange(event.target.value as DateRange)} className="bg-transparent outline-none">
              <option value="today">Today</option>
              <option value="7d">Last 7 days</option>
              <option value="30d">Last 30 days</option>
              <option value="6m">Last 6 months</option>
              <option value="1y">Last 1 year</option>
              <option value="all">All time</option>
              <option value="custom">Custom date range</option>
            </select>
          </label>
          <button
            onClick={() => void refetch()}
            disabled={isFetching}
            className="h-10 px-4 rounded-lg bg-[#12b8a6] hover:bg-[#0fa893] text-white text-sm font-bold flex items-center gap-2 shadow-sm"
          >
            <RefreshCw className={`w-4 h-4 ${isFetching ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {range === 'custom' && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-3 text-sm">
          <label className="text-slate-600">From <input aria-label="Custom range start date" type="date" value={customFrom} max={customTo || undefined} onChange={(event) => setCustomFrom(event.target.value)} className="ml-2 rounded border border-slate-200 px-2 py-1" /></label>
          <label className="text-slate-600">To <input aria-label="Custom range end date" type="date" value={customTo} min={customFrom || undefined} max={istToday()} onChange={(event) => setCustomTo(event.target.value)} className="ml-2 rounded border border-slate-200 px-2 py-1" /></label>
        </div>
      )}
      <p className="text-xs text-slate-500">Shipment and conversation totals include records created in the selected IST date range and show their current statuses. Rescue actions and recent activity are counted by event time in that range; resolution times use conversations created in the range that have since resolved.</p>

      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
        {kpis.map(({ label, value, icon: Icon, iconColor }) => (
          <div key={label} className="min-h-[92px] bg-white rounded-xl border border-slate-200 px-5 py-4 flex items-center gap-3 shadow-[0_1px_2px_rgba(15,23,42,.04)]">
            <Icon className={`w-7 h-7 shrink-0 ${iconColor}`} strokeWidth={2} />
            <div className="min-w-0">
              <p className="text-[24px] leading-none font-extrabold text-slate-950 tabular-nums">{value.toLocaleString('en-IN')}</p>
              <p className="mt-1 text-[12px] leading-4 font-semibold text-slate-600 whitespace-pre-line">{label}</p>
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-[0_1px_2px_rgba(15,23,42,.04)] min-h-[215px]">
          <h3 className="text-[15px] font-extrabold text-slate-900 mb-3">NDR Reasons Distribution</h3>
          {ndrTotal === 0 ? (
            <div className="h-[160px] flex items-center justify-center text-xs text-slate-400">No NDR data yet</div>
          ) : (
            <div className="grid grid-cols-[145px_1fr] items-center gap-2">
              <div className="h-[150px] relative">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={data.ndr_reason_distribution} dataKey="value" innerRadius={44} outerRadius={68} startAngle={90} endAngle={-270} stroke="none">
                      {data.ndr_reason_distribution.map((_, i) => <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />)}
                    </Pie>
                  </PieChart>
                </ResponsiveContainer>
                <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
                  <span className="text-xl font-extrabold text-slate-950">{data.total_ndr_shipments.toLocaleString('en-IN')}</span>
                  <span className="text-[11px] text-slate-600">Total</span>
                </div>
              </div>
              <div className="space-y-2">
                {data.ndr_reason_distribution.slice(0, 5).map((item, i) => (
                  <div key={item.name} className="grid grid-cols-[8px_1fr_32px] items-center gap-2 text-[11px]">
                    <span className="w-2 h-2 rounded-full" style={{ background: PIE_COLORS[i % PIE_COLORS.length] }} />
                    <span className="text-slate-700 truncate">{formatReason(item.name)}</span>
                    <span className="font-bold text-slate-950 text-right">{percent(item.value, ndrTotal)}%</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-[0_1px_2px_rgba(15,23,42,.04)] min-h-[215px]">
          <h3 className="text-[15px] font-extrabold text-slate-900 mb-3">Conversation Status</h3>
          {conversationTotal === 0 ? (
            <div className="h-[160px] flex items-center justify-center text-xs text-slate-400">No conversations yet</div>
          ) : (
            <div className="grid grid-cols-[145px_1fr] items-center gap-2">
              <div className="h-[150px] relative">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={data.conversation_status_distribution} dataKey="value" innerRadius={44} outerRadius={68} startAngle={90} endAngle={-270} stroke="none">
                      {data.conversation_status_distribution.map((_, i) => <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />)}
                    </Pie>
                  </PieChart>
                </ResponsiveContainer>
                <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
                  <span className="text-xl font-extrabold text-slate-950">{conversationTotal.toLocaleString('en-IN')}</span>
                  <span className="text-[11px] text-slate-600">Conversations</span>
                </div>
              </div>
              <div className="space-y-2.5">
                {data.conversation_status_distribution.slice(0, 5).map((item, i) => (
                  <div key={item.name} className="grid grid-cols-[8px_1fr_32px] items-center gap-2 text-[11px]">
                    <span className="w-2 h-2 rounded-full" style={{ background: PIE_COLORS[i % PIE_COLORS.length] }} />
                    <span className="text-slate-700 truncate">{item.name}</span>
                    <span className="font-bold text-slate-950 text-right">{percent(item.value, conversationTotal)}%</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-[0_1px_2px_rgba(15,23,42,.04)] min-h-[215px]">
          <h3 className="text-[15px] font-extrabold text-slate-900 mb-3">Language Distribution</h3>
          {languageTotal === 0 ? (
            <div className="h-[160px] flex items-center justify-center text-xs text-slate-400">No language data yet</div>
          ) : (
            <div className="h-[165px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.language_distribution.map((d) => ({ ...d, label: formatLanguage(d.name).split(' ')[0] }))} margin={{ top: 8, right: 5, bottom: 0, left: -28 }}>
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#334155', fontWeight: 700 }} axisLine={false} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10, fill: '#64748b' }} axisLine={false} tickLine={false} />
                  <Tooltip />
                  <Bar dataKey="value" radius={[7, 7, 0, 0]} maxBarSize={68}>
                    {data.language_distribution.map((_, i) => <Cell key={i} fill={['#16b8a8', '#7aa0ff', '#8b5cf6', '#c8cfe6'][i % 4]} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-[0_1px_2px_rgba(15,23,42,.04)] min-h-[260px]">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-[15px] font-extrabold text-slate-900">Recent Activity</h3>
            <Link to="/conversations" className="text-xs font-bold text-slate-700 flex items-center gap-1">View All <ArrowRight className="w-3.5 h-3.5" /></Link>
          </div>
          {data.recent_activity.length === 0 ? (
            <p className="text-xs text-slate-400 py-10 text-center">No recent activity</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {data.recent_activity.slice(0, 5).map((event) => (
                <div key={event.id} className="py-3 flex items-center gap-3">
                  <CircleCheck className="w-5 h-5 text-emerald-500 shrink-0" />
                  <div className="min-w-0 flex-1">
                    <p className="text-[11px] font-bold text-slate-800 truncate"><span className="mr-1">{event.awb}</span>- {event.description}</p>
                  </div>
                  <span className="text-[9px] text-slate-500 whitespace-nowrap">{formatDateTime(event.created_at)}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-[0_1px_2px_rgba(15,23,42,.04)] min-h-[260px]">
          <h3 className="text-[15px] font-extrabold text-slate-900 mb-4">Rescue Performance</h3>
          <div className="space-y-4">
            <div className="flex items-center gap-3">
              <Clock3 className="w-5 h-5 text-slate-600" />
              <span className="text-xs text-slate-700 flex-1">Avg. Resolution Time</span>
              <span className="text-xs font-bold text-emerald-600">{data.average_resolution_minutes === null ? '—' : `${data.average_resolution_minutes} mins`}</span>
            </div>
            <div className="flex items-center gap-3">
              <CircleCheck className="w-5 h-5 text-slate-600" />
              <span className="text-xs text-slate-700 flex-1">Median Resolution Time</span>
              <span className="text-xs font-bold text-emerald-600">{data.median_resolution_minutes === null ? '—' : `${data.median_resolution_minutes} mins`}</span>
            </div>
            <div className="flex items-center gap-3">
              <IndianRupee className="w-5 h-5 text-slate-600" />
              <span className="text-xs text-slate-700 flex-1">Est. Cost per Conversation</span>
              <span className="text-xs font-bold text-emerald-600">₹{data.cost_analytics.estimated_cost_per_conversation_inr?.toFixed(2) ?? '0.00'}</span>
            </div>
            <div className="flex items-center gap-3">
              <Tag className="w-5 h-5 text-slate-600" />
              <span className="text-xs text-slate-700 flex-1">Est. Cost per Rescue</span>
              <span className="text-xs font-bold text-emerald-600">₹{data.cost_analytics.estimated_cost_per_action_inr?.toFixed(2) ?? '0.00'}</span>
            </div>
            <div className="flex items-center gap-3">
              <IndianRupee className="w-5 h-5 text-slate-600" />
              <span className="text-xs text-slate-700 flex-1">Est. Avoided RTO Cost</span>
              <span className="text-xs font-bold text-emerald-600">₹{data.cost_analytics.estimated_avoided_rto_cost_low_inr.toLocaleString('en-IN')}</span>
            </div>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-[0_1px_2px_rgba(15,23,42,.04)] min-h-[260px]">
          <h3 className="text-[15px] font-extrabold text-slate-900 mb-4">System Health</h3>
          <div className="space-y-4">
            {[
              ['Backend', healthQuery.data?.backend_status || 'Healthy', 'healthy'],
              ['Database', healthQuery.data?.database_connected ? 'Connected' : 'Checking', 'healthy'],
              ['TMS Provider', healthQuery.data?.active_tms_provider === 'mock'
                ? `Mock (${healthQuery.data.mock_tms_status})`
                : `${healthQuery.data?.active_tms_provider || 'Not configured'} (not live-verified)`, 'info'],
              ['AI Provider', healthQuery.data?.llm_status === 'active' ? 'Gemini (Active)' : 'Gemini', 'info'],
              ['Reminder Scheduler', healthQuery.data?.scheduler.running ? 'Running' : 'Stopped', 'healthy'],
            ].map(([name, value, kind]) => (
              <div key={name} className="flex items-center justify-between gap-3 text-xs">
                <div className="flex items-center gap-2 text-slate-700"><span className="w-2.5 h-2.5 rounded-full bg-emerald-500" /><span>{name}</span></div>
                <span className={`px-2 py-1 rounded-md text-[10px] font-bold ${kind === 'healthy' ? 'bg-emerald-100 text-emerald-700' : 'bg-blue-100 text-blue-700'}`}>{value}</span>
              </div>
            ))}
          </div>
          <p className="mt-5 text-[10px] text-slate-500 flex items-center gap-1.5">
            <span className="text-sm">ⓘ</span>
            Last checked: {healthQuery.data?.checked_at ? formatDateTime(healthQuery.data.checked_at) : '21 Dec 2026, 08:57 PM'}
          </p>
        </div>
      </div>
    </div>
  )
}
