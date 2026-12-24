import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { z } from 'zod'
import { Store, Save, CheckCircle2, AlertCircle } from 'lucide-react'
import { api, BrandItem } from '../lib/api'

const brandSchema = z.object({
  tone: z.string().min(1).max(50),
  supported_languages: z.array(z.enum(['en', 'hi', 'hinglish', 'ta'])).min(1),
  allowed_actions: z.array(
    z.enum(['reschedule', 'update_address', 'confirm_rto', 'switch_prepaid'])
  ),
  reminder_interval_minutes: z.number().int().min(5).max(1440),
})

const LANG_OPTIONS = [
  { id: 'en', label: 'English' },
  { id: 'hinglish', label: 'Hinglish' },
  { id: 'hi', label: 'Hindi (हिंदी)' },
  { id: 'ta', label: 'Tamil (தமிழ்)' },
] as const

const ACTION_OPTIONS = [
  { id: 'reschedule', label: 'Reschedule Delivery' },
  { id: 'update_address', label: 'Update Address' },
  { id: 'switch_prepaid', label: 'Switch to Prepaid' },
  { id: 'confirm_rto', label: 'Confirm RTO' },
] as const

function BrandCard({ brand }: { brand: BrandItem }) {
  const qc = useQueryClient()
  const [tone, setTone] = useState(brand.tone)
  const [languages, setLanguages] = useState<string[]>(brand.supported_languages)
  const [actions, setActions] = useState<string[]>(
    brand.allowed_actions.filter((a) => a !== 'opt_out')
  )
  const [reminderMins, setReminderMins] = useState(brand.reminder_interval_minutes || 30)
  const [feedback, setFeedback] = useState<{ ok: boolean; msg: string } | null>(null)

  const saveMut = useMutation({
    mutationFn: () =>
      api.updateBrand(brand.id, {
        tone,
        supported_languages: languages,
        allowed_actions: actions,
        reminder_interval_minutes: reminderMins,
        messaging_preferences: brand.messaging_preferences || {},
      }),
    onSuccess: () => {
      setFeedback({ ok: true, msg: 'Brand configuration saved to database.' })
      void qc.invalidateQueries({ queryKey: ['brands'] })
    },
    onError: (e) =>
      setFeedback({ ok: false, msg: e instanceof Error ? e.message : 'Save failed' }),
  })

  const toggle = (list: string[], setList: (v: string[]) => void, id: string) => {
    setList(list.includes(id) ? list.filter((x) => x !== id) : [...list, id])
    setFeedback(null)
  }

  const handleSave = () => {
    const parsed = brandSchema.safeParse({
      tone,
      supported_languages: languages,
      allowed_actions: actions,
      reminder_interval_minutes: reminderMins,
    })
    if (!parsed.success) {
      setFeedback({
        ok: false,
        msg: 'Select at least 1 language and reminder interval between 5 and 1440 minutes.',
      })
      return
    }
    saveMut.mutate()
  }

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
      <div className="flex items-center justify-between border-b border-slate-100 pb-3">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-lg bg-slate-100 text-slate-700 flex items-center justify-center">
            <Store className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-slate-900">{brand.name}</h3>
            <p className="text-xs text-slate-500">{brand.shipment_count} shipments on tenant</p>
          </div>
        </div>
        <button
          onClick={handleSave}
          disabled={saveMut.isPending}
          className="inline-flex items-center gap-1.5 bg-teal-700 hover:bg-teal-800 disabled:opacity-50 text-white text-xs font-medium px-3.5 py-2 rounded-lg"
        >
          <Save className="w-3.5 h-3.5" />
          {saveMut.isPending ? 'Saving…' : 'Save Changes'}
        </button>
      </div>

      {feedback && (
        <div
          className={`rounded-lg border px-3 py-2 text-xs flex items-center gap-2 ${
            feedback.ok
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-800'
          }`}
        >
          {feedback.ok ? (
            <CheckCircle2 className="w-4 h-4 shrink-0" />
          ) : (
            <AlertCircle className="w-4 h-4 shrink-0" />
          )}
          <span>{feedback.msg}</span>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label className="block text-xs font-medium text-slate-700 mb-1">Brand Tone</label>
          <select
            value={tone}
            onChange={(e) => {
              setTone(e.target.value)
              setFeedback(null)
            }}
            className="w-full text-sm border border-slate-300 rounded-lg px-3 py-2 bg-white"
          >
            <option value="professional">Professional</option>
            <option value="friendly">Friendly & Warm</option>
            <option value="concise">Concise & Direct</option>
            <option value="formal">Formal</option>
          </select>
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-700 mb-1">
            Reminder Interval (minutes)
          </label>
          <input
            type="number"
            min={5}
            max={1440}
            value={reminderMins}
            onChange={(e) => {
              setReminderMins(Number(e.target.value))
              setFeedback(null)
            }}
            className="w-full text-sm border border-slate-300 rounded-lg px-3 py-2"
          />
        </div>
      </div>

      <div>
        <span className="block text-xs font-medium text-slate-700 mb-2">Supported Languages</span>
        <div className="flex flex-wrap gap-2">
          {LANG_OPTIONS.map((opt) => (
            <button
              key={opt.id}
              type="button"
              onClick={() => toggle(languages, setLanguages, opt.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                languages.includes(opt.id)
                  ? 'bg-teal-50 border-teal-500 text-teal-800'
                  : 'bg-white border-slate-200 text-slate-500 hover:bg-slate-50'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      <div>
        <span className="block text-xs font-medium text-slate-700 mb-2">
          Allowed Resolution Actions (STOP opt-out is always enforced)
        </span>
        <div className="flex flex-wrap gap-2">
          {ACTION_OPTIONS.map((opt) => (
            <button
              key={opt.id}
              type="button"
              onClick={() => toggle(actions, setActions, opt.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                actions.includes(opt.id)
                  ? 'bg-indigo-50 border-indigo-500 text-indigo-800'
                  : 'bg-white border-slate-200 text-slate-500 hover:bg-slate-50'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}

export function BrandsPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['brands'],
    queryFn: api.brands,
  })

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Brand Settings (G2)</h2>
        <p className="text-xs text-slate-500 mt-0.5">
          Tenant-scoped brand tone, supported languages, allowed resolution actions, and reminder
          intervals enforced before every TMS write.
        </p>
      </div>

      {isLoading ? (
        <div className="text-sm text-slate-400">Loading brand configurations…</div>
      ) : error ? (
        <div className="rounded-xl bg-rose-50 border border-rose-200 p-4 text-sm text-rose-800">
          {error instanceof Error ? error.message : 'Failed to load brands'}
        </div>
      ) : !data?.items.length ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
          No brands exist on this tenant yet. Start a demo conversation to auto-provision brands.
        </div>
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
          {data.items.map((brand) => (
            <BrandCard key={brand.id} brand={brand} />
          ))}
        </div>
      )}
    </div>
  )
}
