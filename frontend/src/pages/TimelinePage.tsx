import { FormEvent, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import {
  GitCommitHorizontal,
  MapPin,
  CheckCircle2,
  XCircle,
  MessageSquare,
  Bell,
  Hand,
  Ban,
  AlertTriangle,
  PhoneCall,
  Send,
  Package,
} from 'lucide-react'
import { api } from '../lib/api'
import { formatDateTime } from '../lib/utils'
import { StatusBadge } from '../components/StatusBadge'

function eventIcon(type: string) {
  if (type.includes('OPTED_OUT')) return Ban
  if (type.includes('TAKEOVER') || type.includes('HUMAN')) return Hand
  if (type.includes('REMINDER')) return Bell
  if (type.includes('VOICE')) return PhoneCall
  if (type.includes('UNCERTAIN') || type.includes('FAILED')) return AlertTriangle
  if (type.includes('COMPLETED') || type.includes('RECONCILED') || type.includes('RESOLVED'))
    return CheckCircle2
  if (type.includes('MESSAGE') || type.includes('CONVERSATION')) return MessageSquare
  if (type.includes('PREPARED')) return Send
  return Package
}

export function TimelinePage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [shipmentId, setShipmentId] = useState(searchParams.get('shipmentId') || '')
  const [pincode, setPincode] = useState('')
  const [pinToCheck, setPinToCheck] = useState<string | null>(null)

  const shipmentsQuery = useQuery({
    queryKey: ['shipmentsForTimeline'],
    queryFn: () => api.shipments({ page: 1, limit: 50 }),
  })

  const effectiveId = shipmentId || shipmentsQuery.data?.items[0]?.id || ''

  const timelineQuery = useQuery({
    queryKey: ['timeline', effectiveId],
    queryFn: () => api.timeline(effectiveId),
    enabled: Boolean(effectiveId),
  })

  const pincodeQuery = useQuery({
    queryKey: ['pincodeCheck', pinToCheck],
    queryFn: () => api.checkPincode(pinToCheck!),
    enabled: Boolean(pinToCheck),
  })

  const onCheckPin = (e: FormEvent) => {
    e.preventDefault()
    if (pincode.trim()) setPinToCheck(pincode.trim())
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      {/* Timeline column */}
      <div className="lg:col-span-8 space-y-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <GitCommitHorizontal className="w-4 h-4 text-teal-700" />
            <h2 className="text-base font-semibold text-slate-900">Shipment Timeline</h2>
          </div>
          <select
            value={effectiveId}
            onChange={(e) => {
              setShipmentId(e.target.value)
              setSearchParams({ shipmentId: e.target.value })
            }}
            className="text-sm border border-slate-200 rounded-lg px-3 py-1.5 bg-white min-w-[240px]"
          >
            {shipmentsQuery.data?.items.map((s) => (
              <option key={s.id} value={s.id}>
                {s.awb} — {s.brand_name} ({s.status})
              </option>
            ))}
          </select>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
          {timelineQuery.isLoading ? (
            <p className="text-sm text-slate-400">Loading timeline events…</p>
          ) : !timelineQuery.data?.events.length ? (
            <p className="text-sm text-slate-400">No persisted timeline events for this shipment.</p>
          ) : (
            <>
              <div className="flex items-center justify-between pb-4 mb-5 border-b border-slate-100">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    {timelineQuery.data.awb}
                  </h3>
                  <p className="text-xs text-slate-500">
                    {timelineQuery.data.events.length} persisted events (PII-safe metadata)
                  </p>
                </div>
                <StatusBadge status={timelineQuery.data.status} />
              </div>

              <ol className="relative border-l-2 border-slate-200 ml-3 space-y-5">
                {timelineQuery.data.events.map((ev) => {
                  const Icon = eventIcon(ev.event_type)
                  return (
                    <li key={ev.id} className="ml-6">
                      <span className="absolute -left-3 flex items-center justify-center w-6 h-6 rounded-full bg-white border-2 border-teal-600 text-teal-700">
                        <Icon className="w-3 h-3" />
                      </span>
                      <div className="bg-slate-50 rounded-lg border border-slate-200/80 p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-slate-900">
                            {ev.event_type.replace(/_/g, ' ')}
                          </span>
                          <span className="text-[11px] text-slate-500">
                            {formatDateTime(ev.created_at)}
                          </span>
                        </div>
                        <p className="text-xs text-slate-700 mt-1">{ev.description}</p>
                        {ev.details && Object.keys(ev.details).length > 0 && (
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            {Object.entries(ev.details).map(([k, v]) => (
                              <span
                                key={k}
                                className="text-[10px] font-mono bg-white border border-slate-200 text-slate-600 px-1.5 py-0.5 rounded"
                              >
                                {k}: {String(v)}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </li>
                  )
                })}
              </ol>
            </>
          )}
        </div>
      </div>

      {/* Bonus: Pincode Serviceability Verifier */}
      <div className="lg:col-span-4 space-y-4">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center gap-2 mb-1">
            <MapPin className="w-4 h-4 text-teal-700" />
            <h3 className="text-sm font-semibold text-slate-900">Pincode Serviceability Check</h3>
          </div>
          <p className="text-xs text-slate-500 mb-4">
            Bonus feature. Validates 6-digit Indian pincode format locally and checks delivery
            serviceability via the active TMS provider.
          </p>

          <form onSubmit={onCheckPin} className="flex gap-2">
            <input
              type="text"
              value={pincode}
              onChange={(e) => setPincode(e.target.value)}
              placeholder="e.g. 560001 or 999999"
              maxLength={6}
              className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
            <button
              type="submit"
              className="bg-teal-700 hover:bg-teal-800 text-white text-xs font-medium px-4 py-2 rounded-lg"
            >
              Verify
            </button>
          </form>

          {pincodeQuery.isFetching && (
            <p className="text-xs text-slate-400 mt-3">Checking serviceability…</p>
          )}

          {pincodeQuery.data && (
            <div
              className={`mt-4 rounded-lg border p-3.5 text-xs ${
                pincodeQuery.data.serviceable
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                  : 'bg-rose-50 border-rose-200 text-rose-900'
              }`}
            >
              <div className="flex items-center gap-2 font-semibold">
                {pincodeQuery.data.serviceable ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                ) : (
                  <XCircle className="w-4 h-4 text-rose-600" />
                )}
                <span>
                  {pincodeQuery.data.pincode} —{' '}
                  {pincodeQuery.data.serviceable ? 'Serviceable' : 'Not Serviceable'}
                </span>
              </div>
              {pincodeQuery.data.reason && <p className="mt-1">{pincodeQuery.data.reason}</p>}
              {pincodeQuery.data.simulated && (
                <p className="mt-1.5 text-[10px] uppercase font-semibold tracking-wide opacity-80">
                  Simulated local mock check
                </p>
              )}
            </div>
          )}

          <div className="mt-4 pt-3 border-t border-slate-100 text-[11px] text-slate-500">
            Try <button onClick={() => { setPincode('560001'); setPinToCheck('560001') }} className="text-teal-700 underline">560001</button> (serviceable) or{' '}
            <button onClick={() => { setPincode('999999'); setPinToCheck('999999') }} className="text-teal-700 underline">999999</button> (unserviceable).
          </div>
        </div>
      </div>
    </div>
  )
}
