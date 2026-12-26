import { FormEvent, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import {
  Send,
  RefreshCw,
  CheckCheck,
  ShieldCheck,
  ExternalLink,
  Ban,
  AlertCircle,
  Package,
} from 'lucide-react'
import { api } from '../lib/api'
import { cn, formatDateTime, formatLanguage, formatReason } from '../lib/utils'
import { StatusBadge } from '../components/StatusBadge'
import { useAuth } from '../components/AuthContext'
import { AdminCustomerChatPage } from './AdminCustomerChatPage'

interface ChatBubble {
  sender: 'agent' | 'customer' | 'human'
  text: string
  created_at: string
}

export function ChatPage() {
  const { authenticated, loading, role } = useAuth()
  if (loading) return <div className="p-6 text-sm text-slate-500">Loading customer chat...</div>
  if (authenticated && role === 'admin') return <AdminCustomerChatPage />
  return <DemoChatPage />
}

function DemoChatPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [selectedAwb, setSelectedAwb] = useState('')
  const [conversationId, setConversationId] = useState<string | null>(() =>
    searchParams.get('conversationId')
  )
  const [messages, setMessages] = useState<ChatBubble[]>([])
  const [status, setStatus] = useState<string>('idle')
  const [language, setLanguage] = useState<string>('en')
  const [paymentLink, setPaymentLink] = useState<{ url: string; simulated?: boolean } | null>(null)
  const [input, setInput] = useState('')
  const [error, setError] = useState<string | null>(null)
  const bottomRef = useRef<HTMLDivElement | null>(null)

  const shipmentsQuery = useQuery({
    queryKey: ['demoShipments'],
    queryFn: api.demoShipments,
  })

  const conversationQuery = useQuery({
    queryKey: ['demoConversation', conversationId],
    queryFn: () => api.demoGet(conversationId!),
    enabled: Boolean(conversationId),
    refetchInterval: 3000,
  })

  useEffect(() => {
    const requestedConversationId = searchParams.get('conversationId')
    if (requestedConversationId !== conversationId) {
      setConversationId(requestedConversationId)
    }
  }, [conversationId, searchParams])

  useEffect(() => {
    const conversation = conversationQuery.data
    if (!conversation) return

    setSelectedAwb(conversation.awb)
    setStatus(conversation.status)
    setLanguage(conversation.language)
    setPaymentLink(conversation.payment_link)

    const persistedMessages: ChatBubble[] = conversation.messages.map((message) => ({
      sender:
        message.sender === 'customer' || message.sender === 'human'
          ? message.sender
          : 'agent',
      text: message.text,
      created_at: message.created_at,
    }))
    setMessages((current) =>
      persistedMessages.length >= current.length ? persistedMessages : current
    )
  }, [conversationQuery.data])

  useEffect(() => {
    if (typeof bottomRef.current?.scrollIntoView === 'function') {
      bottomRef.current.scrollIntoView({ behavior: 'smooth' })
    }
  }, [messages])

  const startMut = useMutation({
    mutationFn: (awb: string) => api.demoStart(awb),
    onSuccess: (res, awb) => {
      setError(null)
      setSelectedAwb(awb)
      setConversationId(res.conversation_id)
      setSearchParams({ conversationId: res.conversation_id }, { replace: true })
      setStatus('active')
      setPaymentLink(null)
      setMessages(
        res.messages.map((m) => ({
          sender: 'agent',
          text: m.text,
          created_at: new Date().toISOString(),
        }))
      )
    },
    onError: (err) => setError(err instanceof Error ? err.message : 'Unable to start demo chat'),
  })

  const sendMut = useMutation({
    mutationFn: ({ id, text }: { id: string; text: string }) => api.demoSend(id, text),
    onSuccess: (res) => {
      setError(null)
      setStatus(res.status)
      setLanguage(res.language)
      if (res.payment_link) setPaymentLink(res.payment_link)
      void conversationQuery.refetch()
    },
    onError: (err) => setError(err instanceof Error ? err.message : 'Failed to send message'),
  })

  const handleSend = (text: string) => {
    const trimmed = text.trim()
    if (!trimmed || !conversationId || sendMut.isPending) return
    setMessages((prev) => [
      ...prev,
      { sender: 'customer', text: trimmed, created_at: new Date().toISOString() },
    ])
    setInput('')
    sendMut.mutate({ id: conversationId, text: trimmed })
  }

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    handleSend(input)
  }

  const quickReplies = [
    'Tomorrow morning',
    'Day after tomorrow evening',
    'कल दोपहर डिलीवरी करो',
    'நாளை காலை',
    'Switch to prepaid',
    'Yes',
    'No',
    'STOP',
  ]

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 h-[calc(100vh-8rem)] min-h-[560px]">
      {/* Shipment Picker Sidebar */}
      <div className="lg:col-span-4 bg-white rounded-xl border border-slate-200 shadow-sm flex flex-col overflow-hidden">
        <div className="p-4 border-b border-slate-200">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Isolated Demo Shipments</h2>
            <button
              onClick={() => void shipmentsQuery.refetch()}
              className="p-1 text-slate-400 hover:text-slate-700"
              aria-label="Refresh demo shipments"
            >
              <RefreshCw className={`w-4 h-4 ${shipmentsQuery.isFetching ? 'animate-spin' : ''}`} />
            </button>
          </div>
          <p className="text-[11px] text-slate-500 mt-1">
            No admin key required. This isolated demo uses simulated shipment records and a{' '}
            {shipmentsQuery.data?.tms_mode === 'mock' ? 'Mock TMS simulator' : 'configured TMS provider'}.
            {shipmentsQuery.data?.tms_mode === 'mock' && ' No actual carrier is updated.'}
          </p>
        </div>

        <div className="flex-1 overflow-y-auto divide-y divide-slate-100">
          {shipmentsQuery.isLoading ? (
            <div className="p-6 text-center text-xs text-slate-400">Loading mock shipments…</div>
          ) : shipmentsQuery.error ? (
            <div className="p-4 m-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700">
              {shipmentsQuery.error instanceof Error
                ? shipmentsQuery.error.message
                : 'Configured TMS provider unavailable'}
            </div>
          ) : (
            shipmentsQuery.data?.items.map((item) => (
              <button
                key={item.awb}
                onClick={() => startMut.mutate(item.awb)}
                disabled={startMut.isPending}
                className={cn(
                  'w-full text-left px-4 py-3 hover:bg-teal-50/50 transition-colors',
                  selectedAwb === item.awb && 'bg-teal-50 border-l-4 border-teal-600'
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-slate-900 truncate">{item.awb}</span>
                  {item.simulated && (
                    <span className="shrink-0 rounded bg-amber-100 px-1.5 py-0.5 text-[9px] font-bold uppercase text-amber-900">
                      Simulated
                    </span>
                  )}
                  <StatusBadge status={item.status} />
                </div>
                <div className="text-[11px] text-slate-600 mt-0.5 truncate">
                  {item.brand} · {formatReason(item.reason_code)}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  {item.city} · {formatLanguage(item.preferred_language)} · {item.payment_mode}
                </div>
              </button>
            ))
          )}
        </div>
      </div>

      {/* WhatsApp-Style Chat Window */}
      <div className="lg:col-span-8 bg-white rounded-xl border border-slate-200 shadow-sm flex flex-col overflow-hidden">
        {/* Top bar */}
        <div className="px-4 py-3 bg-slate-900 text-white flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-9 h-9 rounded-full bg-teal-600 flex items-center justify-center shrink-0">
              <Package className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <div className="text-sm font-semibold truncate">
                {selectedAwb ? `Delivery Assistant · ${selectedAwb}` : 'Dellivery Demo Chat'}
              </div>
              <div className="text-[11px] text-slate-300 flex items-center gap-1.5">
                <ShieldCheck className="w-3 h-3 text-teal-400" />
                <span>WhatsApp-style simulator (not official WhatsApp)</span>
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {conversationId && <StatusBadge status={status} />}
            <span className="hidden sm:inline text-[11px] text-slate-300">
              {formatLanguage(language)}
            </span>
          </div>
        </div>

        {/* Message Area */}
        <div className="flex-1 overflow-y-auto p-4 space-y-3 chat-wallpaper">
          {!conversationId ? (
            <div className="h-full flex flex-col items-center justify-center text-center px-6">
              <div className="bg-white/95 rounded-2xl border border-slate-200 shadow-sm p-6 max-w-md">
                <h3 className="text-sm font-semibold text-slate-900">
                  Select a shipment to begin
                </h3>
                <p className="text-xs text-slate-600 mt-1.5 leading-relaxed">
                  Test English, Hinglish, Hindi (हिंदी), or Tamil (தமிழ்) delivery recovery,
                  confirmation, pincode validation, prepaid conversion, and STOP opt-out. Payment
                  links are shown only when returned by the configured provider; mock links are
                  simulated.
                </p>
              </div>
            </div>
          ) : (
            messages.map((m, idx) => (
              <div
                key={idx}
                className={cn(
                  'flex',
                  m.sender === 'customer' ? 'justify-end' : 'justify-start'
                )}
              >
                <div
                  className={cn(
                    'max-w-[82%] rounded-2xl px-3.5 py-2.5 shadow-sm text-sm leading-relaxed whitespace-pre-wrap break-words',
                    m.sender === 'customer'
                      ? 'bg-[#d9fdd3] text-slate-900 rounded-tr-sm'
                      : m.sender === 'human'
                        ? 'bg-indigo-50 border border-indigo-200 text-slate-900 rounded-tl-sm'
                        : 'bg-white text-slate-900 rounded-tl-sm'
                  )}
                >
                  {m.sender === 'human' && (
                    <div className="text-[10px] font-semibold uppercase text-indigo-700 mb-0.5">
                      Operations Agent
                    </div>
                  )}
                  <div>{m.text}</div>
                  <div className="mt-1 flex items-center justify-end gap-1 text-[10px] text-slate-500">
                    <span>{formatDateTime(m.created_at)}</span>
                    {m.sender === 'customer' && <CheckCheck className="w-3 h-3 text-sky-600" />}
                  </div>
                </div>
              </div>
            ))
          )}

          {paymentLink && (
            <div className="flex justify-start">
              <div className="bg-white rounded-xl border border-indigo-200 shadow-sm p-3.5 max-w-sm">
                <div className="text-xs font-semibold text-indigo-700">
                  Prepaid Payment Link {paymentLink.simulated ? '(Simulated)' : ''}
                </div>
                <div className="text-xs text-slate-600 mt-1 break-all flex items-center gap-1">
                  <ExternalLink className="w-3 h-3 shrink-0" />
                  <span>{paymentLink.url}</span>
                </div>
              </div>
            </div>
          )}

          {sendMut.isPending && (
            <div className="flex justify-start">
              <div className="bg-white rounded-2xl rounded-tl-sm px-4 py-2.5 shadow-sm text-xs text-slate-500 flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-slate-400 animate-bounce" />
                <span className="w-1.5 h-1.5 rounded-full bg-slate-400 animate-bounce [animation-delay:120ms]" />
                <span className="w-1.5 h-1.5 rounded-full bg-slate-400 animate-bounce [animation-delay:240ms]" />
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        {/* Error strip */}
        {error && (
          <div className="px-4 py-2 bg-rose-50 border-t border-rose-200 text-xs text-rose-700 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* Quick Reply Pills */}
        {conversationId && status !== 'opted_out' && (
          <div className="px-3 py-2 bg-slate-50 border-t border-slate-200 flex items-center gap-1.5 overflow-x-auto">
            {quickReplies.map((q) => (
              <button
                key={q}
                type="button"
                disabled={sendMut.isPending}
                onClick={() => handleSend(q)}
                className={cn(
                  'shrink-0 text-xs px-2.5 py-1 rounded-full border transition-colors',
                  q === 'STOP'
                    ? 'border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100'
                    : 'border-slate-200 bg-white text-slate-700 hover:border-teal-400 hover:text-teal-700'
                )}
              >
                {q === 'STOP' && <Ban className="w-3 h-3 inline mr-1" />}
                {q}
              </button>
            ))}
          </div>
        )}

        {/* Input */}
        <form onSubmit={onSubmit} className="p-3 bg-white border-t border-slate-200 flex gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={!conversationId || sendMut.isPending}
            placeholder={
              !conversationId
                ? 'Select a shipment on the left first…'
                : status === 'opted_out'
                  ? 'Customer opted out (further messages suppressed)'
                  : 'Type a message in English, Hinglish, Hindi, or Tamil…'
            }
            className="flex-1 rounded-full border border-slate-300 px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500 disabled:bg-slate-100"
          />
          <button
            type="submit"
            disabled={!conversationId || !input.trim() || sendMut.isPending}
            aria-label="Send message"
            className="w-10 h-10 rounded-full bg-teal-700 hover:bg-teal-800 disabled:opacity-40 text-white flex items-center justify-center shrink-0 transition-colors"
          >
            <Send className="w-4 h-4" />
          </button>
        </form>
      </div>
    </div>
  )
}
