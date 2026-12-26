import { FormEvent, useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { MessageCircle, Search, Send, ShieldCheck } from 'lucide-react'
import { api } from '../lib/api'

export function AdminCustomerChatPage() {
  const queryClient = useQueryClient()
  const [search, setSearch] = useState('')
  const [selectedId, setSelectedId] = useState('')
  const [draft, setDraft] = useState('')
  const [error, setError] = useState('')

  const inboxQuery = useQuery({
    queryKey: ['customerChatInbox', search],
    queryFn: () => api.operationsCustomerChats(search),
    refetchInterval: 1000,
    refetchIntervalInBackground: true,
    refetchOnReconnect: true,
    refetchOnWindowFocus: true,
  })

  useEffect(() => {
    const items = inboxQuery.data?.items || []
    if (!selectedId && items.length) setSelectedId(items[0].id)
    if (selectedId && inboxQuery.data && !items.some((item) => item.id === selectedId)) {
      setSelectedId(items[0]?.id || '')
    }
  }, [inboxQuery.data, selectedId])

  const chatQuery = useQuery({
    queryKey: ['customerChatMessages', selectedId],
    queryFn: () => api.operationsCustomerChatMessages(selectedId),
    enabled: Boolean(selectedId),
    refetchInterval: 1000,
    refetchIntervalInBackground: true,
    refetchOnReconnect: true,
    refetchOnWindowFocus: true,
  })

  const sendMutation = useMutation({
    mutationFn: () => api.operationsSendCustomerChatMessage(selectedId, draft.trim()),
    onSuccess: () => {
      setDraft('')
      setError('')
      void queryClient.invalidateQueries({ queryKey: ['customerChatMessages', selectedId] })
      void queryClient.invalidateQueries({ queryKey: ['customerChatInbox'] })
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : 'Message could not be sent.'),
  })

  const send = (event: FormEvent) => {
    event.preventDefault()
    if (!selectedId || !draft.trim() || sendMutation.isPending) return
    sendMutation.mutate()
  }

  const selected = inboxQuery.data?.items.find((item) => item.id === selectedId)
  const messages = chatQuery.data?.items || []

  return (
    <div className="grid h-[calc(100vh-8rem)] min-h-[560px] grid-cols-1 gap-4 lg:grid-cols-12">
      <section className="flex min-h-0 flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm lg:col-span-4">
        <div className="space-y-3 border-b border-slate-200 p-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-semibold text-slate-900">Customer inbox</h2>
              <p className="mt-1 text-xs text-slate-500">Tenant accounts update automatically.</p>
            </div>
            <MessageCircle className="h-5 w-5 text-teal-700" />
          </div>
          <label className="relative block">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              aria-label="Search customer chats"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search customers"
              className="w-full rounded-lg border border-slate-200 py-2 pl-9 pr-3 text-sm"
            />
          </label>
          <p className="text-xs text-slate-500">{inboxQuery.data?.total || 0} customer account(s)</p>
        </div>
        <div className="flex-1 divide-y divide-slate-100 overflow-y-auto">
          {inboxQuery.isLoading && <p className="p-4 text-sm text-slate-500">Loading customers...</p>}
          {inboxQuery.isError && <p className="p-4 text-sm text-rose-700">Could not load this tenant’s customers.</p>}
          {inboxQuery.data?.items.map((item) => (
            <button
              key={item.id}
              onClick={() => { setSelectedId(item.id); setError('') }}
              className={`w-full p-4 text-left hover:bg-slate-50 ${selectedId === item.id ? 'bg-teal-50 ring-1 ring-inset ring-teal-200' : ''}`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-sm font-semibold text-slate-900">{item.name}</span>
                <span className={`shrink-0 text-[11px] ${item.email_verified ? 'text-emerald-700' : 'text-amber-700'}`}>
                  {item.email_verified ? 'Verified' : 'Pending'}
                </span>
              </div>
              <p className="mt-1 truncate text-xs text-slate-500">{item.email}</p>
              <p className="mt-2 truncate text-xs text-slate-600">{item.last_message || 'No messages yet'}</p>
            </button>
          ))}
          {!inboxQuery.isLoading && !inboxQuery.isError && inboxQuery.data?.items.length === 0 && (
            <p className="p-5 text-center text-sm text-slate-500">No customer accounts match.</p>
          )}
        </div>
      </section>

      <section className="flex min-h-0 flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm lg:col-span-8">
        {!selected ? (
          <div className="flex flex-1 items-center justify-center p-8 text-sm text-slate-500">Select a customer to open the chat.</div>
        ) : (
          <>
            <header className="flex items-center justify-between gap-3 border-b border-slate-200 p-4">
              <div className="min-w-0">
                <h2 className="truncate font-semibold text-slate-900">{selected.name}</h2>
                <p className="truncate text-sm text-slate-500">{selected.email}</p>
              </div>
              <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-teal-50 px-2.5 py-1 text-xs font-medium text-teal-800">
                <ShieldCheck className="h-3.5 w-3.5" /> Tenant private
              </span>
            </header>
            <div className="flex-1 space-y-3 overflow-y-auto bg-slate-50 p-4" aria-live="polite">
              {chatQuery.isLoading && <p className="text-sm text-slate-500">Loading messages...</p>}
              {chatQuery.isError && <p className="text-sm text-rose-700">Could not load chat messages.</p>}
              {!chatQuery.isLoading && messages.length === 0 && (
                <p className="rounded-lg border border-dashed border-slate-300 bg-white p-5 text-center text-sm text-slate-500">
                  This account is ready for chat. Send the first message to start.
                </p>
              )}
              {messages.map((message) => (
                <div key={message.id} className={`flex ${message.sender === 'admin' ? 'justify-end' : 'justify-start'}`}>
                  <article className={`max-w-[85%] rounded-2xl px-4 py-2.5 shadow-sm ${message.sender === 'admin' ? 'bg-teal-700 text-white' : 'border border-slate-200 bg-white text-slate-900'}`}>
                    <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide opacity-70">{message.sender === 'admin' ? 'You' : selected.name}</p>
                    <p className="whitespace-pre-wrap break-words text-sm">{message.text}</p>
                    <time className="mt-1 block text-right text-[10px] opacity-70">{new Date(message.created_at).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}</time>
                  </article>
                </div>
              ))}
            </div>
            <form onSubmit={send} className="border-t border-slate-200 bg-white p-3">
              {error && <p role="alert" className="mb-2 text-xs text-rose-700">{error}</p>}
              {!selected.email_verified && <p className="mb-2 text-xs text-amber-700">Chat opens after the customer verifies their email.</p>}
              <div className="flex items-end gap-2">
                <textarea
                  aria-label="Message customer"
                  value={draft}
                  onChange={(event) => setDraft(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' && !event.shiftKey) {
                      event.preventDefault()
                      event.currentTarget.form?.requestSubmit()
                    }
                  }}
                  maxLength={5000}
                  rows={2}
                  disabled={!selected.email_verified || sendMutation.isPending}
                  placeholder={selected.email_verified ? 'Write a message...' : 'Awaiting email verification'}
                  className="min-h-11 flex-1 resize-y rounded-lg border border-slate-200 px-3 py-2 text-sm disabled:bg-slate-50"
                />
                <button
                  type="submit"
                  disabled={!selected.email_verified || !draft.trim() || sendMutation.isPending}
                  className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                >
                  <Send className="h-4 w-4" />Send
                </button>
              </div>
              <p className="mt-2 text-[11px] text-slate-500">Messages are stored in this tenant’s customer inbox and refresh about once per second.</p>
            </form>
          </>
        )}
      </section>
    </div>
  )
}
