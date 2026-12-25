import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import {
  Check,
  ChevronLeft,
  ChevronRight,
  LoaderCircle,
  PackagePlus,
  RefreshCw,
  Search,
  Send,
  ShieldCheck,
  UserRoundPlus,
  Users,
} from 'lucide-react'
import { api } from '../lib/api'
import { formatReason } from '../lib/utils'
import { StatusBadge } from '../components/StatusBadge'

const PAGE_SIZE = 25

export function CustomersPage() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [search, setSearch] = useState('')
  const [shipmentSearch, setShipmentSearch] = useState('')
  const [selectedId, setSelectedId] = useState('')
  const [page, setPage] = useState(1)
  const [associateEmail, setAssociateEmail] = useState('')
  const [ownershipConfirmed, setOwnershipConfirmed] = useState(false)
  const [ownershipBasis, setOwnershipBasis] = useState('verified_email')
  const [notice, setNotice] = useState<{ error: boolean; text: string } | null>(null)

  useEffect(() => setPage(1), [search])

  const customersQuery = useQuery({
    queryKey: ['operationsCustomers', search, page],
    queryFn: () => api.operationsCustomers(search, page, PAGE_SIZE),
    refetchInterval: 3000,
    refetchOnReconnect: true,
    refetchOnWindowFocus: true,
    refetchIntervalInBackground: true,
  })
  useEffect(() => {
    if (!selectedId && customersQuery.data?.items.length) setSelectedId(customersQuery.data.items[0].id)
    if (selectedId && customersQuery.data && !customersQuery.data.items.some((item) => item.id === selectedId)) {
      setSelectedId(customersQuery.data.items[0]?.id || '')
    }
  }, [customersQuery.data, selectedId])

  const selectedCustomer = customersQuery.data?.items.find((item) => item.id === selectedId)
  const assignedQuery = useQuery({
    queryKey: ['operationsCustomerShipments', selectedId],
    queryFn: () => api.operationsCustomerShipments(selectedId),
    enabled: Boolean(selectedId),
    refetchInterval: 3000,
    refetchOnReconnect: true,
  })
  const unassignedQuery = useQuery({
    queryKey: ['unassignedCustomerShipments', shipmentSearch],
    queryFn: () => api.unassignedCustomerShipments(shipmentSearch),
    enabled: Boolean(selectedId),
  })

  const invalidateAssignments = () => {
    void queryClient.invalidateQueries({ queryKey: ['operationsCustomers'] })
    void queryClient.invalidateQueries({ queryKey: ['operationsCustomerShipments', selectedId] })
    void queryClient.invalidateQueries({ queryKey: ['unassignedCustomerShipments'] })
    void queryClient.invalidateQueries({ queryKey: ['shipments'] })
    void queryClient.invalidateQueries({ queryKey: ['metrics'] })
  }
  const associateMutation = useMutation({
    mutationFn: () => api.associateCustomer(associateEmail.trim()),
    onSuccess: () => {
      setSearch(associateEmail.trim())
      setPage(1)
      setNotice({ error: false, text: 'Verified account associated with this operations tenant.' })
      void queryClient.invalidateQueries({ queryKey: ['operationsCustomers'] })
    },
    onError: (error) => setNotice({ error: true, text: error instanceof Error ? error.message : 'Customer association failed.' }),
  })
  const assignMutation = useMutation({
    mutationFn: (shipmentId: string) => api.assignCustomerShipment(shipmentId, selectedId, ownershipBasis),
    onSuccess: () => {
      setNotice({ error: false, text: 'Shipment assignment recorded in the shipment timeline.' })
      invalidateAssignments()
    },
    onError: (error) => setNotice({ error: true, text: error instanceof Error ? error.message : 'Shipment assignment failed.' }),
  })
  const syntheticMutation = useMutation({
    mutationFn: () => api.createCustomerSyntheticShipments(selectedId),
    onSuccess: (result) => {
      setNotice({ error: false, text: `${result.items.length} synthetic NDR shipments are assigned. They are marked simulated.` })
      invalidateAssignments()
    },
    onError: (error) => setNotice({ error: true, text: error instanceof Error ? error.message : 'Synthetic shipments could not be created.' }),
  })
  const outreachMutation = useMutation({
    mutationFn: (shipmentId: string) => api.startShipmentConversation(shipmentId),
    onSuccess: (result) => {
      setNotice({ error: false, text: 'AI outreach started. The customer can open the conversation from their portal.' })
      invalidateAssignments()
      navigate(`/conversations?selected=${result.conversation_id}`)
    },
    onError: (error) => setNotice({ error: true, text: error instanceof Error ? error.message : 'AI outreach could not be started.' }),
  })

  const total = customersQuery.data?.total || 0
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE))

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Customer Accounts</h2>
          <p className="mt-1 text-sm text-slate-600">Tenant-owned accounts are listed whether or not they have shipments.</p>
        </div>
        <button onClick={() => void customersQuery.refetch()} disabled={customersQuery.isFetching} className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 disabled:opacity-60">
          <RefreshCw className={`h-4 w-4 ${customersQuery.isFetching ? 'animate-spin' : ''}`} />Refresh customers
        </button>
      </header>
      {notice && <div role="status" className={`rounded-lg p-3 text-sm ${notice.error ? 'bg-rose-50 text-rose-800' : 'bg-emerald-50 text-emerald-800'}`}>{notice.text}</div>}

      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex items-center gap-2"><UserRoundPlus className="h-4 w-4 text-teal-700" /><h3 className="text-sm font-semibold text-slate-900">Associate a verified account</h3></div>
        <p className="mt-1 text-xs text-slate-500">For multi-tenant signups, enter the exact email the customer verified. The server associates only that verified, currently unassigned account with this tenant.</p>
        <form className="mt-3 flex flex-wrap items-center gap-3" onSubmit={(event) => { event.preventDefault(); associateMutation.mutate() }}>
          <input type="email" aria-label="Verified customer email to associate" value={associateEmail} onChange={(event) => setAssociateEmail(event.target.value)} placeholder="Verified customer email" required className="min-w-[240px] flex-1 rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <label className="flex items-center gap-2 text-xs text-slate-600"><input type="checkbox" checked={ownershipConfirmed} onChange={(event) => setOwnershipConfirmed(event.target.checked)} />I confirmed this customer’s verified email.</label>
          <button type="submit" disabled={!ownershipConfirmed || associateMutation.isPending} className="rounded-lg bg-teal-700 px-3 py-2 text-sm font-semibold text-white disabled:opacity-50">Associate account</button>
        </form>
      </section>

      <div className="grid gap-5 xl:grid-cols-[minmax(260px,0.8fr)_minmax(0,2fr)]">
        <section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="border-b border-slate-100 p-4">
            <label className="relative block">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input aria-label="Search customers by name or email" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search name or email" className="w-full rounded-lg border border-slate-200 py-2 pl-9 pr-3 text-sm" />
            </label>
            <p className="mt-2 text-xs text-slate-500">{total.toLocaleString('en-IN')} account(s)</p>
          </div>
          <div className="max-h-[60vh] divide-y divide-slate-100 overflow-auto">
            {customersQuery.isLoading && <p className="p-4 text-sm text-slate-500">Loading customer accounts...</p>}
            {customersQuery.isError && <div className="p-4 text-sm text-rose-700"><p>Could not load customer accounts.</p><button onClick={() => void customersQuery.refetch()} className="mt-2 underline">Try again</button></div>}
            {customersQuery.data?.items.map((customer) => (
              <button key={customer.id} onClick={() => { setSelectedId(customer.id); setNotice(null) }} className={`w-full p-4 text-left hover:bg-slate-50 ${selectedId === customer.id ? 'bg-teal-50 ring-1 ring-inset ring-teal-200' : ''}`}>
                <div className="flex items-start justify-between gap-2"><span className="font-semibold text-slate-900">{customer.name}</span><span className={`text-xs ${customer.email_verified ? 'text-emerald-700' : 'text-amber-700'}`}>{customer.email_verified ? 'Verified' : 'Pending verification'}</span></div>
                <p className="mt-1 break-all text-sm text-slate-600">{customer.email}</p>
                <p className="mt-2 text-xs text-slate-500">{customer.assigned_shipment_count} shipment(s) · {customer.active_conversation_count} active conversation(s)</p>
              </button>
            ))}
            {!customersQuery.isLoading && !customersQuery.isError && customersQuery.data?.items.length === 0 && <p className="p-5 text-sm text-slate-500">No customer accounts match this tenant and search.</p>}
          </div>
          <div className="flex items-center justify-between border-t border-slate-100 p-3 text-xs text-slate-600">
            <button aria-label="Previous customer page" onClick={() => setPage((value) => Math.max(1, value - 1))} disabled={page <= 1} className="inline-flex items-center gap-1 disabled:opacity-40"><ChevronLeft className="h-4 w-4" />Previous</button>
            <span>Page {page} of {pageCount}</span>
            <button aria-label="Next customer page" onClick={() => setPage((value) => Math.min(pageCount, value + 1))} disabled={page >= pageCount} className="inline-flex items-center gap-1 disabled:opacity-40">Next<ChevronRight className="h-4 w-4" /></button>
          </div>
        </section>

        <div className="space-y-5">
          {selectedCustomer ? <>
            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wide text-teal-700">Customer details</p>
                  <h3 className="mt-1 text-lg font-bold text-slate-950">{selectedCustomer.name}</h3>
                  <p className="text-sm text-slate-600">{selectedCustomer.email}</p>
                </div>
                <button onClick={() => syntheticMutation.mutate()} disabled={syntheticMutation.isPending || !selectedCustomer.email_verified} className="inline-flex items-center gap-2 rounded-lg bg-indigo-700 px-3 py-2 text-sm font-semibold text-white disabled:opacity-60">
                  {syntheticMutation.isPending ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <PackagePlus className="h-4 w-4" />}Create five synthetic NDRs
                </button>
              </div>
              <dl className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <div><dt className="text-xs text-slate-500">Registration date</dt><dd className="text-sm font-medium text-slate-800">{new Date(selectedCustomer.created_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}</dd></div>
                <div><dt className="text-xs text-slate-500">Verification</dt><dd className="text-sm font-medium text-slate-800">{selectedCustomer.email_verified ? 'Verified' : 'Pending verification'}</dd></div>
                <div><dt className="text-xs text-slate-500">Account status</dt><dd className="text-sm font-medium capitalize text-slate-800">{selectedCustomer.account_status.replace('_', ' ')}</dd></div>
                <div><dt className="text-xs text-slate-500">Assigned shipments</dt><dd className="text-sm font-medium text-slate-800">{selectedCustomer.assigned_shipment_count}</dd></div>
                <div><dt className="text-xs text-slate-500">Active conversations</dt><dd className="text-sm font-medium text-slate-800">{selectedCustomer.active_conversation_count}</dd></div>
              </dl>
              <p className="mt-3 text-xs text-slate-500">Synthetic creation is available only in local mock TMS mode.</p>
            </section>

            <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
              <div className="border-b border-slate-100 p-4"><h3 className="font-semibold text-slate-900">Assigned shipments</h3><p className="mt-1 text-xs text-slate-500">Only this tenant’s shipments assigned to the selected customer appear here.</p></div>
              {assignedQuery.isError && <p className="p-4 text-sm text-rose-700">Could not load this customer’s assigned shipments. <button onClick={() => void assignedQuery.refetch()} className="underline">Try again</button></p>}
              <div className="divide-y divide-slate-100">
                {assignedQuery.isLoading && <p className="p-4 text-sm text-slate-500">Loading assigned shipments...</p>}
                {assignedQuery.data?.items.map((shipment) => (
                  <article key={shipment.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
                    <div className="min-w-[200px] flex-1"><div className="flex flex-wrap items-center gap-2"><span className="font-semibold text-slate-900">{shipment.awb}</span><StatusBadge status={shipment.status} /><span className="text-xs text-slate-500">{formatReason(shipment.ndr_reason)}</span></div><p className="mt-1 text-xs text-slate-500">{shipment.brand_name} · {shipment.conversation_status} · {shipment.handler} handler</p></div>
                    {shipment.conversation_id ? <Link to={`/conversations?selected=${shipment.conversation_id}`} className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50">Open conversation</Link> : <button onClick={() => outreachMutation.mutate(shipment.id)} disabled={outreachMutation.isPending || shipment.opted_out} className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-3 py-2 text-xs font-semibold text-white disabled:opacity-50"><Send className="h-3.5 w-3.5" />Start AI outreach</button>}
                  </article>
                ))}
                {!assignedQuery.isLoading && !assignedQuery.isError && assignedQuery.data?.items.length === 0 && <p className="p-6 text-center text-sm text-slate-500">No shipments are assigned to this customer.</p>}
              </div>
            </section>

            <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
              <div className="border-b border-slate-100 p-4"><h3 className="font-semibold text-slate-900">Eligible unassigned shipments</h3><p className="mt-1 text-xs text-slate-500">Assignment requires operator confirmation against trusted recipient ownership information.</p></div>
              <div className="space-y-3 p-4">
                <input aria-label="Search unassigned shipments by AWB" value={shipmentSearch} onChange={(event) => setShipmentSearch(event.target.value)} placeholder="Search unassigned shipments by AWB" className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
                <div className="flex flex-wrap items-center gap-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-950">
                  <label className="flex items-start gap-2"><input type="checkbox" checked={ownershipConfirmed} onChange={(event) => setOwnershipConfirmed(event.target.checked)} className="mt-0.5" /><span>I verified this recipient against the trusted shipment ownership record.</span></label>
                  <label className="ml-auto text-xs">Match basis <select value={ownershipBasis} onChange={(event) => setOwnershipBasis(event.target.value)} className="ml-2 rounded border border-amber-200 bg-white px-2 py-1"><option value="verified_email">Verified email</option><option value="verified_phone">Verified phone</option><option value="order_reference">Order reference</option></select></label>
                </div>
                <div className="divide-y divide-slate-100 rounded-lg border border-slate-100">
                  {unassignedQuery.isLoading && <p className="p-4 text-sm text-slate-500">Loading eligible shipments...</p>}
                  {unassignedQuery.isError && <p className="p-4 text-sm text-rose-700">Could not load eligible shipments. <button onClick={() => void unassignedQuery.refetch()} className="underline">Try again</button></p>}
                  {unassignedQuery.data?.items.map((shipment) => <div key={shipment.id} className="flex flex-wrap items-center justify-between gap-2 p-3"><div><span className="font-semibold text-slate-900">{shipment.awb}</span><span className="ml-2 text-xs text-slate-500">{formatReason(shipment.ndr_reason)}</span>{shipment.synthetic && <span className="ml-2 rounded bg-indigo-50 px-2 py-0.5 text-[10px] font-semibold uppercase text-indigo-700">Synthetic</span>}</div><button onClick={() => assignMutation.mutate(shipment.id)} disabled={!ownershipConfirmed || assignMutation.isPending || !selectedCustomer.email_verified} className="inline-flex items-center gap-1 rounded-lg border border-teal-200 px-3 py-1.5 text-xs font-semibold text-teal-800 disabled:opacity-40"><Check className="h-3.5 w-3.5" />Assign to customer</button></div>)}
                  {!unassignedQuery.isLoading && !unassignedQuery.isError && unassignedQuery.data?.items.length === 0 && <p className="p-4 text-center text-sm text-slate-500">No eligible unassigned shipments match.</p>}
                </div>
              </div>
            </section>
          </> : <section className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500"><Users className="mx-auto mb-3 h-7 w-7" />Select a customer account to manage details and assignments.</section>}
        </div>
      </div>
    </div>
  )
}
