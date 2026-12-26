import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { LogOut, Package, MessageCircle, RefreshCw } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../components/AuthContext'
import { StatusBadge } from '../components/StatusBadge'
import { CustomerAccountChatPanel } from './CustomerAccountChatPanel'

export function CustomerDashboardPage() {
  const { customerLogout, customerName } = useAuth()
  const navigate = useNavigate()
  const query = useQuery({
    queryKey: ['customerShipments'],
    queryFn: api.customerShipments,
    refetchInterval: 2000,
    refetchIntervalInBackground: true,
    refetchOnReconnect: true,
    refetchOnWindowFocus: true,
  })
  useEffect(() => {
    const recover = () => {
      if (document.visibilityState === 'visible') void query.refetch()
    }
    window.addEventListener('online', recover)
    document.addEventListener('visibilitychange', recover)
    return () => {
      window.removeEventListener('online', recover)
      document.removeEventListener('visibilitychange', recover)
    }
  }, [query.refetch])
  const logout = async () => {
    await customerLogout()
    navigate('/')
  }
  return (
    <main className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white px-5 py-4">
        <div className="mx-auto max-w-6xl flex items-center justify-between">
          <div><p className="text-xs font-semibold text-teal-700">CUSTOMER PORTAL</p><h1 className="text-xl font-bold text-slate-950">{customerName ? `Shipments for ${customerName}` : 'My Shipments'}</h1></div>
          <button onClick={logout} className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium"><LogOut className="w-4 h-4" />Logout</button>
        </div>
      </header>
      <div className="mx-auto max-w-6xl p-5">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-bold text-slate-950">My deliveries</h2>
          <button onClick={() => void query.refetch()} className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"><RefreshCw className={`w-4 h-4 ${query.isFetching ? 'animate-spin' : ''}`} />Refresh</button>
        </div>
        {query.isLoading && <p className="text-sm text-slate-500">Loading shipments...</p>}
        {query.error && <p className="rounded-lg bg-rose-50 p-4 text-sm text-rose-700">Unable to load authorized shipments.</p>}
        <div className="grid gap-4 md:grid-cols-2">
          {query.data?.items.map((shipment) => (
            <article key={shipment.id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-start justify-between gap-3">
                <div className="flex gap-3"><Package className="mt-0.5 w-5 h-5 text-teal-700" /><div><p className="font-bold text-slate-950">{shipment.awb}</p><p className="text-sm text-slate-600">{shipment.brand_name}</p></div></div>
                <StatusBadge status={shipment.status} />
              </div>
              <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
                <div><dt className="text-slate-500">Failure reason</dt><dd className="font-medium text-slate-800">{shipment.ndr_reason}</dd></div>
                <div><dt className="text-slate-500">Handler</dt><dd className="font-medium text-slate-800">{shipment.handler}</dd></div>
                <div><dt className="text-slate-500">Scheduled</dt><dd className="font-medium text-slate-800">{shipment.scheduled_delivery || 'Not scheduled'}</dd></div>
                <div><dt className="text-slate-500">Delivery slot</dt><dd className="font-medium text-slate-800">{shipment.delivery_slot || 'Not selected'}</dd></div>
              </dl>
              {shipment.conversation_id ? (
                <Link to={`/customer/chat/${shipment.conversation_id}`} className="mt-5 inline-flex w-full items-center justify-center gap-2 rounded-lg bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-800"><MessageCircle className="w-4 h-4" />Open support conversation</Link>
              ) : <p className="mt-5 text-sm text-slate-500">No authorized conversation is available.</p>}
            </article>
          ))}
          {!query.isLoading && query.data?.items.length === 0 && <div className="col-span-full rounded-xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500">No shipments are assigned to this account.</div>}
        </div>
        <CustomerAccountChatPanel />
      </div>
    </main>
  )
}

export function CustomerChatPage() {
  const { conversationId } = useParams()
  const { customerLogout } = useAuth()
  const navigate = useNavigate()
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [sendError, setSendError] = useState('')
  const [pendingMessage, setPendingMessage] = useState<{ id: string; sender: string; text: string; created_at: string } | null>(null)
  const query = useQuery({
    queryKey: ['customerConversation', conversationId],
    queryFn: () => api.customerConversation(conversationId!),
    enabled: Boolean(conversationId),
    refetchInterval: 1000,
    refetchIntervalInBackground: true,
    refetchOnReconnect: true,
    refetchOnWindowFocus: true,
  })
  useEffect(() => {
    const recover = () => {
      if (document.visibilityState === 'visible') void query.refetch()
    }
    window.addEventListener('online', recover)
    document.addEventListener('visibilitychange', recover)
    return () => {
      window.removeEventListener('online', recover)
      document.removeEventListener('visibilitychange', recover)
    }
  }, [query.refetch])
  const persistedMessages = query.data?.messages || []
  const messages = pendingMessage && !persistedMessages.some(
    (message) => message.sender === 'customer' && message.text === pendingMessage.text,
  )
    ? [...persistedMessages, pendingMessage]
    : persistedMessages
  const send = async () => {
    if (!conversationId || !input.trim() || sending) return
    const text = input.trim()
    setSending(true)
    setSendError('')
    setPendingMessage({ id: `pending-${crypto.randomUUID()}`, sender: 'customer', text, created_at: new Date().toISOString() })
    setInput('')
    try {
      await api.customerSend(conversationId, text)
      await query.refetch()
    } catch {
      const latest = await query.refetch()
      const wasPersisted = latest.data?.messages.some(
        (message) => message.sender === 'customer' && message.text === text,
      )
      if (!wasPersisted) {
        setSendError('Message could not be confirmed. Reconnecting to the saved conversation...')
        setInput(text)
        setPendingMessage(null)
      }
    } finally {
      setSending(false)
    }
  }
  return (
    <main className="min-h-screen bg-slate-100 flex flex-col">
      <header className="bg-slate-900 text-white px-5 py-3 flex items-center justify-between">
        <div><p className="text-xs text-slate-300">Delivery support</p><p className="font-bold">{query.data?.awb || 'Authorized conversation'}</p></div>
        <button onClick={async () => { await customerLogout(); navigate('/') }} className="text-sm text-slate-200">Logout</button>
      </header>
      <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col p-4">
        {query.error && <div className="rounded-lg bg-rose-50 p-4 text-sm text-rose-700">This conversation is not authorized for your account.</div>}
        <div className="flex-1 space-y-3 overflow-y-auto rounded-xl border border-slate-200 bg-white p-4">
          {messages.map((message, index) => (
            <div key={message.id || index} className={`flex ${message.sender === 'customer' ? 'justify-end' : 'justify-start'}`}>
              <div className={`max-w-[82%] rounded-2xl px-4 py-2 text-sm ${message.sender === 'customer' ? 'bg-teal-700 text-white' : 'border border-slate-200 bg-slate-50 text-slate-900'}`}>{message.text}</div>
            </div>
          ))}
        </div>
        {sendError && <p role="status" className="mt-2 text-sm text-rose-700">{sendError}</p>}
        <div className="mt-3 flex gap-2">
          <input value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') void send() }} placeholder="Type a message" className="flex-1 rounded-lg border border-slate-300 px-3.5 py-3" />
          <button onClick={() => void send()} disabled={sending || !input.trim()} className="rounded-lg bg-teal-700 px-5 py-3 font-semibold text-white disabled:opacity-60">Send</button>
        </div>
      </div>
    </main>
  )
}
