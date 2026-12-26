import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import {
  Search,
  RefreshCw,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  X,
  MessageSquarePlus,
  GitCommitHorizontal,
  ShieldAlert,
} from 'lucide-react'
import { api } from '../lib/api'
import { formatDateTime, formatLanguage, formatReason } from '../lib/utils'
import { StatusBadge } from '../components/StatusBadge'

export function ShipmentsPage() {
  const competitionDemoMode =
    import.meta.env.VITE_COMPETITION_DEMO_MODE === 'true'
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [reason, setReason] = useState('')
  const [status, setStatus] = useState('')
  const [language, setLanguage] = useState('')
  const [brand, setBrand] = useState('')
  const [escalated, setEscalated] = useState('')
  const [sortBy, setSortBy] = useState('created_at')
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [actionMsg, setActionMsg] = useState<string | null>(null)

  const shipmentsQuery = useQuery({
    queryKey: ['shipments', { page, search, reason, status, language, brand, escalated, sortBy, sortDir }],
    queryFn: () =>
      api.shipments({
        page,
        limit: 15,
        search: search || undefined,
        reason: reason || undefined,
        status: status || undefined,
        language: language || undefined,
        brand: brand || undefined,
        escalated: escalated === '' ? undefined : escalated === 'true',
        sort_by: sortBy,
        sort_dir: sortDir,
      }),
  })

  const detailQuery = useQuery({
    queryKey: ['shipmentDetail', selectedId],
    queryFn: () => api.shipmentDetail(selectedId!),
    enabled: Boolean(selectedId),
  })

  const startConvMut = useMutation({
    mutationFn: (id: string) => api.startShipmentConversation(id),
    onSuccess: (res) => {
      setActionMsg('Conversation started successfully.')
      void qc.invalidateQueries({ queryKey: ['shipments'] })
      void qc.invalidateQueries({ queryKey: ['shipmentDetail', selectedId] })
      navigate(`/conversations?selected=${res.conversation_id}`)
    },
    onError: (err) => setActionMsg(err instanceof Error ? err.message : 'Failed to start conversation'),
  })

  const toggleSort = (col: string) => {
    if (sortBy === col) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortBy(col)
      setSortDir('asc')
    }
  }

  const totalPages = shipmentsQuery.data
    ? Math.max(1, Math.ceil(shipmentsQuery.data.total / shipmentsQuery.data.limit))
    : 1

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">NDR Shipment Management</h2>
          <p className="text-xs text-slate-500 mt-0.5 flex items-center gap-1.5">
            <ShieldAlert className="w-3.5 h-3.5 text-teal-600" />
            Sensitive customer phone numbers and addresses are masked by default.
          </p>
        </div>
        <button
          onClick={() => void shipmentsQuery.refetch()}
          className="inline-flex items-center gap-1.5 text-xs font-medium bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 px-3 py-1.5 rounded-lg"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${shipmentsQuery.isFetching ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {/* Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
        <div className="relative lg:col-span-2">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              setPage(1)
            }}
            placeholder="Search by AWB..."
            className="w-full pl-9 pr-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
          />
        </div>
        <select
          value={reason}
          onChange={(e) => {
            setReason(e.target.value)
            setPage(1)
          }}
          className="text-sm border border-slate-200 rounded-lg px-2.5 py-2 bg-white"
        >
          <option value="">All Reasons</option>
          <option value="CUSTOMER_NOT_REACHABLE">Not Reachable</option>
          <option value="ADDRESS_ISSUE">Address Issue</option>
          <option value="FUTURE_DELIVERY_REQUESTED">Future Delivery</option>
          <option value="CUSTOMER_REFUSED">Customer Refused</option>
          <option value="COD_NOT_READY">COD Not Ready</option>
        </select>
        <select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value)
            setPage(1)
          }}
          className="text-sm border border-slate-200 rounded-lg px-2.5 py-2 bg-white"
        >
          <option value="">All Statuses</option>
          <option value="NDR_PENDING">NDR Pending</option>
          <option value="REATTEMPT_SCHEDULED">Re-attempt Scheduled</option>
          <option value="ADDRESS_UPDATED">Address Updated</option>
          <option value="PREPAID_REQUESTED">Prepaid Requested</option>
          <option value="RTO_CONFIRMED">RTO Confirmed</option>
        </select>
        <select
          value={language}
          onChange={(e) => {
            setLanguage(e.target.value)
            setPage(1)
          }}
          className="text-sm border border-slate-200 rounded-lg px-2.5 py-2 bg-white"
        >
          <option value="">All Languages</option>
          <option value="en">English</option>
          <option value="hinglish">Hinglish</option>
          <option value="hi">Hindi</option>
          <option value="ta">Tamil</option>
        </select>
        <select
          value={escalated}
          onChange={(e) => {
            setEscalated(e.target.value)
            setPage(1)
          }}
          className="text-sm border border-slate-200 rounded-lg px-2.5 py-2 bg-white"
        >
          <option value="">Any Escalation</option>
          <option value="true">Escalated Only</option>
          <option value="false">Not Escalated</option>
        </select>
      </div>

      {/* Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs text-slate-600 uppercase tracking-wide">
              <tr>
                <th className="px-4 py-3 text-left">
                  <button
                    onClick={() => toggleSort('awb')}
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                  >
                    AWB <ArrowUpDown className="w-3 h-3" />
                  </button>
                </th>
                <th className="px-4 py-3 text-left">Brand</th>
                <th className="px-4 py-3 text-left">
                  <button
                    onClick={() => toggleSort('ndr_reason')}
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                  >
                    NDR Reason <ArrowUpDown className="w-3 h-3" />
                  </button>
                </th>
                <th className="px-4 py-3 text-left">Language</th>
                <th className="px-4 py-3 text-left">
                  <button
                    onClick={() => toggleSort('status')}
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                  >
                    Shipment Status <ArrowUpDown className="w-3 h-3" />
                  </button>
                </th>
                <th className="px-4 py-3 text-left">Conversation</th>
                <th className="px-4 py-3 text-left">Latest Activity</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {shipmentsQuery.isLoading ? (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-slate-400">
                    Loading shipments…
                  </td>
                </tr>
              ) : !shipmentsQuery.data?.items.length ? (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-slate-400">
                    No shipments match the current filters.
                  </td>
                </tr>
              ) : (
                shipmentsQuery.data.items.map((item) => (
                  <tr
                    key={item.id}
                    onClick={() => {
                      setSelectedId(item.id)
                      setActionMsg(null)
                    }}
                    className="hover:bg-slate-50 cursor-pointer transition-colors"
                  >
                    <td className="px-4 py-3 font-medium text-teal-700 whitespace-nowrap">
                      {item.awb}
                      {competitionDemoMode && (
                        <span className="ml-2 text-[10px] font-semibold uppercase px-1.5 py-0.5 rounded bg-amber-100 text-amber-900">
                          Simulated
                        </span>
                      )}
                      {item.opted_out && (
                        <span className="ml-2 text-[10px] font-semibold uppercase px-1.5 py-0.5 rounded bg-slate-200 text-slate-700">
                          STOP
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-700">{item.brand_name}</td>
                    <td className="px-4 py-3 text-slate-600 text-xs">
                      {formatReason(item.ndr_reason)}
                    </td>
                    <td className="px-4 py-3 text-slate-600 text-xs">
                      {formatLanguage(item.preferred_language)}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={item.status} />
                    </td>
                    <td className="px-4 py-3">
                      {item.conversation_status ? (
                        <StatusBadge status={item.conversation_status} />
                      ) : (
                        <span className="text-xs text-slate-400">None</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500 whitespace-nowrap">
                      {formatDateTime(item.latest_activity_at)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="px-4 py-3 border-t border-slate-200 flex items-center justify-between text-xs text-slate-600">
          <span>
            Showing {shipmentsQuery.data?.items.length || 0} of {shipmentsQuery.data?.total || 0}{' '}
            shipments (Page {page} of {totalPages})
          </span>
          <div className="flex items-center gap-1.5">
            <button
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-slate-200 hover:bg-slate-50 disabled:opacity-40"
            >
              <ChevronLeft className="w-3.5 h-3.5" /> Prev
            </button>
            <button
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-slate-200 hover:bg-slate-50 disabled:opacity-40"
            >
              Next <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Details Slide-over Drawer */}
      {selectedId && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40">
          <div className="w-full max-w-lg bg-white h-full shadow-2xl border-l border-slate-200 flex flex-col">
            <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h3 className="text-base font-semibold text-slate-900">
                  {detailQuery.data?.awb || 'Shipment Details'}
                </h3>
                {competitionDemoMode && (
                  <p className="text-[11px] font-semibold text-amber-800">
                    Simulated shipment record
                  </p>
                )}
                <p className="text-xs text-slate-500">
                  {detailQuery.data?.brand_name} · {formatReason(detailQuery.data?.ndr_reason)}
                </p>
              </div>
              <button
                onClick={() => setSelectedId(null)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-5 space-y-5">
              {detailQuery.isLoading || !detailQuery.data ? (
                <p className="text-sm text-slate-400">Loading shipment details…</p>
              ) : (
                <>
                  <div className="flex flex-wrap gap-2">
                    <StatusBadge status={detailQuery.data.status} />
                    {detailQuery.data.opted_out && <StatusBadge status="opted_out" label="Opted Out (STOP)" />}
                  </div>

                  {actionMsg && (
                    <div className="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-800">
                      {actionMsg}
                    </div>
                  )}

                  <div className="flex flex-wrap gap-2">
                    <button
                      disabled={detailQuery.data.opted_out || startConvMut.isPending}
                      onClick={() => startConvMut.mutate(detailQuery.data.id)}
                      className="inline-flex items-center gap-1.5 text-xs font-medium bg-teal-700 hover:bg-teal-800 disabled:opacity-50 text-white px-3.5 py-2 rounded-lg"
                    >
                      <MessageSquarePlus className="w-3.5 h-3.5" />
                      {startConvMut.isPending ? 'Starting…' : 'Start Outreach Conversation'}
                    </button>
                    <Link
                      to={`/timeline?shipmentId=${detailQuery.data.id}`}
                      className="inline-flex items-center gap-1.5 text-xs font-medium border border-slate-200 hover:bg-slate-50 text-slate-700 px-3.5 py-2 rounded-lg"
                    >
                      <GitCommitHorizontal className="w-3.5 h-3.5" />
                      View Timeline
                    </Link>
                  </div>

                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
                      Conversations ({detailQuery.data.conversations.length})
                    </h4>
                    <div className="space-y-2">
                      {detailQuery.data.conversations.map((c) => (
                        <Link
                          key={c.id}
                          to={`/conversations?selected=${c.id}`}
                          className="block rounded-lg border border-slate-200 p-3 hover:border-teal-400 transition-colors"
                        >
                          <div className="flex items-center justify-between">
                            <StatusBadge status={c.status} />
                            <span className="text-[11px] text-slate-400">
                              {formatDateTime(c.created_at)}
                            </span>
                          </div>
                          <p className="text-xs text-slate-600 mt-1">
                            {formatLanguage(c.language)} · Reminders: {c.reminder_count}
                            {c.human_takeover ? ' · Human Takeover Active' : ''}
                          </p>
                        </Link>
                      ))}
                    </div>
                  </div>

                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
                      TMS Actions ({detailQuery.data.actions.length})
                    </h4>
                    {competitionDemoMode && (
                      <p className="mb-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-900">
                        Simulated TMS actions only — no carrier update was sent.
                      </p>
                    )}
                    {!detailQuery.data.actions.length ? (
                      <p className="text-xs text-slate-400">No TMS write-back actions yet.</p>
                    ) : (
                      <div className="space-y-2">
                        {detailQuery.data.actions.map((a) => (
                          <div
                            key={a.id}
                            className="rounded-lg border border-slate-200 p-3 bg-slate-50/70"
                          >
                            <div className="flex items-center justify-between">
                              <span className="text-xs font-semibold text-slate-800 capitalize">
                                {a.action_type.replace(/_/g, ' ')}
                              </span>
                              <StatusBadge status={a.status} />
                            </div>
                            <p className="text-[11px] text-slate-500 mt-1">
                              Retries: {a.retry_count} · {formatDateTime(a.updated_at)}
                            </p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
