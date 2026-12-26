import { FormEvent, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { MessageCircle, Send } from 'lucide-react'
import { api } from '../lib/api'

export function CustomerAccountChatPanel() {
  const queryClient = useQueryClient()
  const [draft, setDraft] = useState('')
  const [error, setError] = useState('')
  const messagesQuery = useQuery({
    queryKey: ['customerSupportMessages'],
    queryFn: api.customerSupportMessages,
    refetchInterval: 1000,
    refetchIntervalInBackground: true,
    refetchOnReconnect: true,
    refetchOnWindowFocus: true,
  })
  const sendMutation = useMutation({
    mutationFn: () => api.customerSendSupportMessage(draft.trim()),
    onSuccess: () => {
      setDraft('')
      setError('')
      void queryClient.invalidateQueries({ queryKey: ['customerSupportMessages'] })
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : 'Message could not be sent.'),
  })
  const messages = messagesQuery.data?.items || []

  const send = (event: FormEvent) => {
    event.preventDefault()
    if (!draft.trim() || sendMutation.isPending) return
    sendMutation.mutate()
  }

  return (
    <section className="mt-6 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      <header className="flex items-center gap-3 border-b border-slate-200 p-4">
        <MessageCircle className="h-5 w-5 text-teal-700" />
        <div>
          <h2 className="font-semibold text-slate-900">Chat with support</h2>
          <p className="text-xs text-slate-500">Replies appear here automatically.</p>
        </div>
      </header>
      <div className="max-h-80 min-h-28 space-y-3 overflow-y-auto bg-slate-50 p-4" aria-live="polite">
        {messagesQuery.isLoading && <p className="text-sm text-slate-500">Loading messages...</p>}
        {messagesQuery.isError && <p className="text-sm text-rose-700">Unable to load support chat.</p>}
        {!messagesQuery.isLoading && messages.length === 0 && (
          <p className="py-5 text-center text-sm text-slate-500">Send a message to start a conversation with support.</p>
        )}
        {messages.map((message) => (
          <div key={message.id} className={`flex ${message.sender === 'customer' ? 'justify-end' : 'justify-start'}`}>
            <article className={`max-w-[85%] rounded-2xl px-4 py-2.5 shadow-sm ${message.sender === 'customer' ? 'bg-teal-700 text-white' : 'border border-slate-200 bg-white text-slate-900'}`}>
              <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide opacity-70">{message.sender === 'customer' ? 'You' : 'Support'}</p>
              <p className="whitespace-pre-wrap break-words text-sm">{message.text}</p>
              <time className="mt-1 block text-right text-[10px] opacity-70">{new Date(message.created_at).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}</time>
            </article>
          </div>
        ))}
      </div>
      <form onSubmit={send} className="border-t border-slate-200 p-3">
        {error && <p role="alert" className="mb-2 text-xs text-rose-700">{error}</p>}
        <div className="flex items-end gap-2">
          <textarea
            aria-label="Message support"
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
            disabled={sendMutation.isPending}
            placeholder="Write a message..."
            className="min-h-11 flex-1 resize-y rounded-lg border border-slate-200 px-3 py-2 text-sm"
          />
          <button type="submit" disabled={!draft.trim() || sendMutation.isPending} className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">
            <Send className="h-4 w-4" />Send
          </button>
        </div>
      </form>
    </section>
  )
}
