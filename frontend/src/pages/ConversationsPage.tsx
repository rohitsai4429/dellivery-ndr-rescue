import { FormEvent, useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useSearchParams, Link } from 'react-router-dom'
import {
  Search,
  Hand,
  Play,
  CheckCircle2,
  Send,
  PhoneCall,
  RefreshCw,
  AlertTriangle,
  GitCommitHorizontal,
  ShieldCheck,
} from 'lucide-react'
import { api } from '../lib/api'
import { cn, formatDateTime, formatLanguage, formatReason } from '../lib/utils'
import { StatusBadge } from '../components/StatusBadge'

export function ConversationsPage() {
  const qc = useQueryClient()
  const [searchParams, setSearchParams] = useSearchParams()
  const initialSelected = searchParams.get('selected')
  const [selectedId, setSelectedId] = useState<string | null>(initialSelected)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [languageFilter, setLanguageFilter] = useState('')
  const [replyText, setReplyText] = useState('')
  const [notice, setNotice] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null)

  useEffect(() => {
    if (initialSelected) setSelectedId(initialSelected)
  }, [initialSelected])

  const listQuery = useQuery({
    queryKey: ['conversations', { search, statusFilter, languageFilter }],
    queryFn: () =>
      api.conversations({
        limit: 50,
        search: search || undefined,
        status: statusFilter || undefined,
        language: languageFilter || undefined,
      }),
    refetchInterval: 2000,
    refetchIntervalInBackground: true,
    refetchOnReconnect: true,
    refetchOnWindowFocus: true,
  })

  const detailQuery = useQuery({
    queryKey: ['conversationDetail', selectedId],
    queryFn: () => api.conversationDetail(selectedId!),
    enabled: Boolean(selectedId),
    refetchInterval: 1000,
    refetchIntervalInBackground: true,
    refetchOnReconnect: true,
    refetchOnWindowFocus: true,
  })
  useEffect(() => {
    const recover = () => {
      if (document.visibilityState !== 'visible') return
      void listQuery.refetch()
      if (selectedId) void detailQuery.refetch()
    }
    window.addEventListener('online', recover)
    document.addEventListener('visibilitychange', recover)
    return () => {
      window.removeEventListener('online', recover)
      document.removeEventListener('visibilitychange', recover)
    }
  }, [detailQuery.refetch, listQuery.refetch, selectedId])

  const invalidateAll = () => {
    void qc.invalidateQueries({ queryKey: ['conversations'] })
    void qc.invalidateQueries({ queryKey: ['conversationDetail', selectedId] })
    void qc.invalidateQueries({ queryKey: ['metrics'] })
    void qc.invalidateQueries({ queryKey: ['escalations'] })
  }

  const takeoverMut = useMutation({
    mutationFn: (id: string) => api.takeover(id),
    onSuccess: () => {
      setNotice({ kind: 'ok', text: 'Human takeover activated. AI automation paused.' })
      invalidateAll()
    },
    onError: (e) => setNotice({ kind: 'err', text: e instanceof Error ? e.message : 'Takeover failed' }),
  })

  const resumeMut = useMutation({
    mutationFn: (id: string) => api.resumeAI(id),
    onSuccess: () => {
      setNotice({ kind: 'ok', text: 'AI handling resumed with stale confirmations cleared.' })
      invalidateAll()
    },
    onError: (e) => setNotice({ kind: 'err', text: e instanceof Error ? e.message : 'Resume failed' }),
  })

  const resolveMut = useMutation({
    mutationFn: (id: string) => api.resolveConversation(id),
    onSuccess: () => {
      setNotice({ kind: 'ok', text: 'Conversation marked resolved.' })
      invalidateAll()
    },
    onError: (e) => setNotice({ kind: 'err', text: e instanceof Error ? e.message : 'Resolve failed' }),
  })

  const replyMut = useMutation({
    mutationFn: ({ id, text }: { id: string; text: string }) => api.humanReply(id, text),
    onSuccess: (res) => {
      setReplyText('')
      setNotice({
        kind: 'ok',
        text: `Reply persisted (${res.status}). No live outbound WhatsApp provider connected.`,
      })
      invalidateAll()
    },
    onError: (e) => setNotice({ kind: 'err', text: e instanceof Error ? e.message : 'Reply failed' }),
  })

  const reconcileMut = useMutation({
    mutationFn: (actionId: string) => api.reconcileAction(actionId),
    onSuccess: (res) => {
      setNotice({
        kind: res.reconciled ? 'ok' : 'err',
        text: res.reconciled
          ? 'Action reconciled from TMS shipment state.'
          : 'TMS state does not yet reflect the requested update; remains uncertain.',
      })
      invalidateAll()
    },
    onError: (e) => setNotice({ kind: 'err', text: e instanceof Error ? e.message : 'Reconciliation failed' }),
  })

  const voiceMut = useMutation({
    mutationFn: (id: string) => api.triggerVoiceEscalation(id),
    onSuccess: (res) => {
      setNotice({
        kind: 'ok',
        text: `Simulated voice call logged (${res.outcome}). No real call was placed.`,
      })
      invalidateAll()
    },
    onError: (e) => setNotice({ kind: 'err', text: e instanceof Error ? e.message : 'Voice escalation blocked' }),
  })

  const selectConv = (id: string) => {
    setSelectedId(id)
    setNotice(null)
    setSearchParams({ selected: id })
  }

  const handleReply = (e: FormEvent) => {
    e.preventDefault()
    if (!selectedId || !replyText.trim()) return
    replyMut.mutate({ id: selectedId, text: replyText.trim() })
  }

  const conv = detailQuery.data

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 h-[calc(100vh-8rem)] min-h-[600px]">
      {/* Inbox */}
      <div className="lg:col-span-4 bg-white rounded-xl border border-slate-200 shadow-sm flex flex-col overflow-hidden">
        <div className="p-3.5 border-b border-slate-200 space-y-2.5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Conversation Inbox</h2>
            <button
              onClick={() => void listQuery.refetch()}
              className="p-1 text-slate-400 hover:text-slate-700"
              aria-label="Refresh conversations"
            >
              <RefreshCw className={`w-4 h-4 ${listQuery.isFetching ? 'animate-spin' : ''}`} />
            </button>
          </div>
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search AWB…"
              className="w-full pl-8 pr-2.5 py-1.5 text-xs border border-slate-200 rounded-lg"
            />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="text-xs border border-slate-200 rounded-lg px-2 py-1.5 bg-white"
            >
              <option value="">All Statuses</option>
              <option value="active">Active</option>
              <option value="escalated">Escalated</option>
              <option value="resolved">Resolved</option>
              <option value="opted_out">Opted Out</option>
            </select>
            <select
              value={languageFilter}
              onChange={(e) => setLanguageFilter(e.target.value)}
              className="text-xs border border-slate-200 rounded-lg px-2 py-1.5 bg-white"
            >
              <option value="">All Languages</option>
              <option value="en">English</option>
              <option value="hinglish">Hinglish</option>
              <option value="hi">Hindi</option>
              <option value="ta">Tamil</option>
            </select>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto divide-y divide-slate-100">
          {listQuery.isLoading ? (
            <div className="p-6 text-center text-xs text-slate-400">Loading inbox…</div>
          ) : !listQuery.data?.items.length ? (
            <div className="p-6 text-center text-xs text-slate-400">No conversations found.</div>
          ) : (
            listQuery.data.items.map((item) => (
              <button
                key={item.id}
                onClick={() => selectConv(item.id)}
                className={cn(
                  'w-full text-left px-3.5 py-3 hover:bg-slate-50 transition-colors',
                  selectedId === item.id && 'bg-teal-50/70 border-l-4 border-teal-600'
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-slate-900 truncate">{item.awb}</span>
                  <StatusBadge status={item.status} />
                </div>
                <p className="text-[11px] text-slate-600 mt-0.5 truncate">
                  {formatReason(item.ndr_reason)} · {formatLanguage(item.language)}
                </p>
                <div className="flex items-center justify-between text-[10px] text-slate-400 mt-1">
                  <span>
                    {item.human_takeover ? 'Human active' : 'AI managed'} · Rem: {item.reminder_count}
                  </span>
                  <span>{formatDateTime(item.created_at)}</span>
                </div>
              </button>
            ))
          )}
        </div>
      </div>

      {/* Transcript + Controls */}
      <div className="lg:col-span-8 bg-white rounded-xl border border-slate-200 shadow-sm flex flex-col overflow-hidden">
        {!selectedId || !conv ? (
          <div className="flex-1 flex items-center justify-center text-sm text-slate-400">
            Select a conversation from the inbox to inspect transcript and operate controls.
          </div>
        ) : (
          <>
            {/* Header */}
            <div className="px-4 py-3 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-semibold text-slate-900">{conv.awb}</h3>
                  <StatusBadge status={conv.status} />
                  <StatusBadge status={conv.shipment_status} />
                </div>
                <p className="text-xs text-slate-500 mt-0.5">
                  {conv.brand_name} · {formatReason(conv.ndr_reason)} · {formatLanguage(conv.language)}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {!conv.human_takeover && !['resolved', 'opted_out', 'closed'].includes(conv.status) && (
                  <button
                    disabled={takeoverMut.isPending || Boolean(conv.active_action)}
                    onClick={() => takeoverMut.mutate(conv.id)}
                    className="inline-flex items-center gap-1.5 text-xs font-medium bg-amber-600 hover:bg-amber-700 disabled:opacity-40 text-white px-3 py-1.5 rounded-lg"
                  >
                    <Hand className="w-3.5 h-3.5" /> Take Over
                  </button>
                )}
                {conv.human_takeover && !['resolved', 'opted_out', 'closed'].includes(conv.status) && (
                  <button
                    disabled={resumeMut.isPending || Boolean(conv.active_action)}
                    onClick={() => resumeMut.mutate(conv.id)}
                    className="inline-flex items-center gap-1.5 text-xs font-medium bg-sky-600 hover:bg-sky-700 disabled:opacity-40 text-white px-3 py-1.5 rounded-lg"
                  >
                    <Play className="w-3.5 h-3.5" /> Resume AI
                  </button>
                )}
                {!['resolved', 'opted_out', 'closed'].includes(conv.status) && (
                  <button
                    disabled={resolveMut.isPending}
                    onClick={() => resolveMut.mutate(conv.id)}
                    className="inline-flex items-center gap-1.5 text-xs font-medium border border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 px-3 py-1.5 rounded-lg"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" /> Resolve
                  </button>
                )}
                <button
                  disabled={
                    voiceMut.isPending ||
                    conv.opted_out ||
                    conv.reminder_count < 1 ||
                    conv.voice_calls.length > 0
                  }
                  onClick={() => voiceMut.mutate(conv.id)}
                  title={
                    conv.opted_out
                      ? 'Customer opted out'
                      : conv.reminder_count < 1
                        ? 'Requires 1 reminder first'
                        : conv.voice_calls.length > 0
                          ? 'Voice call already logged'
                          : 'Log simulated outbound voice escalation'
                  }
                  className="inline-flex items-center gap-1.5 text-xs font-medium border border-slate-200 hover:bg-slate-50 disabled:opacity-40 text-slate-700 px-3 py-1.5 rounded-lg"
                >
                  <PhoneCall className="w-3.5 h-3.5" /> Voice (Sim)
                </button>
                <Link
                  to={`/timeline?shipmentId=${conv.shipment_id}`}
                  className="inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:underline px-2"
                >
                  <GitCommitHorizontal className="w-3.5 h-3.5" /> Timeline
                </Link>
              </div>
            </div>

            {/* Active / Uncertain Action Warning */}
            {conv.active_action && (
              <div className="px-4 py-2.5 bg-amber-50 border-b border-amber-200 flex flex-wrap items-center justify-between gap-2 text-xs text-amber-900">
                <div className="flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0 text-amber-600" />
                  <span>
                    TMS action <strong>{conv.active_action.action_type}</strong> is{' '}
                    <strong>{conv.active_action.status}</strong>. Duplicate writes are blocked.
                  </span>
                </div>
                {conv.active_action.status === 'uncertain' && (
                  <button
                    disabled={reconcileMut.isPending}
                    onClick={() => reconcileMut.mutate(conv.active_action!.id)}
                    className="px-2.5 py-1 rounded bg-amber-700 hover:bg-amber-800 text-white font-medium"
                  >
                    Reconcile with TMS
                  </button>
                )}
              </div>
            )}

            {/* Notice */}
            {notice && (
              <div
                className={cn(
                  'px-4 py-2 text-xs border-b',
                  notice.kind === 'ok'
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : 'bg-rose-50 border-rose-200 text-rose-800'
                )}
              >
                {notice.text}
              </div>
            )}

            {/* State summary bar */}
            <div className="px-4 py-2 bg-slate-50 border-b border-slate-200 flex flex-wrap items-center gap-4 text-[11px] text-slate-600">
              <span className="flex items-center gap-1">
                <ShieldCheck className="w-3.5 h-3.5 text-teal-600" />
                Intent: <strong className="text-slate-800">{conv.intent || '—'}</strong>
              </span>
              <span>
                Pending Action: <strong className="text-slate-800">{conv.pending_action || 'None'}</strong>
              </span>
              <span>
                Confirmed: <strong className="text-slate-800">{conv.confirmation_received ? 'Yes' : 'No'}</strong>
              </span>
              <span>
                Reminders Sent: <strong className="text-slate-800">{conv.reminder_count}/1</strong>
              </span>
            </div>

            {/* Transcript */}
            <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-slate-50/40">
              {conv.messages.map((m) => (
                <div
                  key={m.id}
                  className={cn(
                    'flex',
                    m.sender === 'customer' ? 'justify-start' : 'justify-end'
                  )}
                >
                  <div
                    className={cn(
                      'max-w-[78%] rounded-xl px-3.5 py-2.5 text-sm shadow-sm border whitespace-pre-wrap break-words',
                      m.sender === 'customer'
                        ? 'bg-white border-slate-200 text-slate-900'
                        : m.sender === 'human'
                          ? 'bg-indigo-600 border-indigo-600 text-white'
                          : 'bg-teal-700 border-teal-700 text-white'
                    )}
                  >
                    <div
                      className={cn(
                        'text-[10px] font-semibold uppercase mb-0.5',
                        m.sender === 'customer' ? 'text-slate-500' : 'text-white/80'
                      )}
                    >
                      {m.sender === 'customer'
                        ? 'Customer'
                        : m.sender === 'human'
                          ? 'Operator (Persisted)'
                          : 'AI Agent'}
                    </div>
                    <div>{m.text}</div>
                    <div
                      className={cn(
                        'text-[10px] mt-1',
                        m.sender === 'customer' ? 'text-slate-400' : 'text-white/70'
                      )}
                    >
                      {formatDateTime(m.created_at)}
                    </div>
                  </div>
                </div>
              ))}
            </div>

            {/* Operator reply box */}
            <form onSubmit={handleReply} className="p-3 bg-white border-t border-slate-200 flex gap-2">
              <input
                type="text"
                value={replyText}
                onChange={(e) => setReplyText(e.target.value)}
                disabled={!conv.human_takeover || replyMut.isPending}
                placeholder={
                  conv.human_takeover
                    ? 'Write an operator reply (masked before storage; persisted_not_delivered)…'
                    : 'Click "Take Over" to pause AI and send an operator reply'
                }
                className="flex-1 rounded-lg border border-slate-300 px-3.5 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500 disabled:bg-slate-100"
              />
              <button
                type="submit"
                disabled={!conv.human_takeover || !replyText.trim() || replyMut.isPending}
                className="inline-flex items-center gap-1.5 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-40 text-white text-sm font-medium px-4 py-2 rounded-lg"
              >
                <Send className="w-4 h-4" /> Send
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  )
}
