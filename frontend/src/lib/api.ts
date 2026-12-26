export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(path, {
    credentials: 'include',
    cache: 'no-store',
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  })
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const body = await res.json()
      if (typeof body?.detail === 'string') {
        detail = body.detail
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(detail, res.status)
  }
  return res.json() as Promise<T>
}

export const api = {
  // Auth
  me: () => request<{ authenticated: boolean; tenant_id_prefix: string; tms_mode: string }>('/api/auth/me'),
  login: (api_key: string) =>
    request<{ authenticated: boolean; tenant_id_prefix: string }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ api_key }),
    }),
  logout: () => request<{ authenticated: boolean }>('/api/auth/logout', { method: 'POST' }),
  customerMe: () =>
    request<{ authenticated: boolean; customer_id: string; name: string; email: string; tms_mode: string }>('/api/customer/me'),
  customerLogin: (email: string, password: string) =>
    request<CustomerOtpResponse>('/api/customer/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  customerRegister: (email: string, password: string, name: string) =>
    request<CustomerOtpResponse>('/api/customer/auth/register', { method: 'POST', body: JSON.stringify({ email, password, name }) }),
  customerGoogle: (credential: string, confirm_account_link = false) =>
    request<CustomerOtpResponse | { link_confirmation_required: true }>('/api/customer/auth/google', { method: 'POST', body: JSON.stringify({ credential, confirm_account_link }) }),
  customerVerifyOtp: (challenge_id: string, code: string, purpose: 'verify' | 'login') =>
    request<{ authenticated: boolean; customer_id: string; name: string }>('/api/customer/auth/otp/verify', { method: 'POST', body: JSON.stringify({ challenge_id, code, purpose }) }),
  customerResendOtp: (email: string) =>
    request<{ message: string }>('/api/customer/auth/otp/resend', { method: 'POST', body: JSON.stringify({ email }) }),
  customerForgotPassword: (email: string) =>
    request<{ message: string; challenge_id: string }>('/api/customer/auth/forgot-password', { method: 'POST', body: JSON.stringify({ email }) }),
  customerResetPassword: (challenge_id: string, code: string, password: string) =>
    request<{ password_reset: boolean }>('/api/customer/auth/reset-password', { method: 'POST', body: JSON.stringify({ challenge_id, code, password }) }),
  customerLogout: () =>
    request<{ authenticated: boolean }>('/api/customer/auth/logout', { method: 'POST' }),
  customerShipments: () =>
    request<{ items: CustomerShipment[] }>('/api/customer/shipments'),
  customerSupportMessages: () =>
    request<{ items: CustomerChatMessage[] }>('/api/customer/chat/messages'),
  customerSendSupportMessage: (text: string) =>
    request<CustomerChatMessage>('/api/customer/chat/messages', {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
  customerConversation: (id: string) =>
    request<CustomerConversation>(`/api/customer/conversations/${id}`),
  customerSend: (id: string, text: string) =>
    request<{ messages: { text: string }[]; status: string; human_takeover: boolean; shipment_status: string }>(
      `/api/customer/conversations/${id}/messages`,
      { method: 'POST', body: JSON.stringify({ text }) }
    ),

  // Tenant-scoped customer and shipment ownership administration
  operationsCustomers: (search = '', page = 1, limit = 25) => {
    const qs = new URLSearchParams()
    if (search.trim()) qs.set('search', search.trim())
    qs.set('page', String(page))
    qs.set('limit', String(limit))
    return request<{ items: OperationsCustomer[]; page: number; limit: number; total: number }>(`/api/operations/customers?${qs.toString()}`)
  },
  operationsCustomerChats: (search = '', page = 1, limit = 25) => {
    const qs = new URLSearchParams()
    if (search.trim()) qs.set('search', search.trim())
    qs.set('page', String(page))
    qs.set('limit', String(limit))
    return request<{ items: CustomerChatInboxItem[]; page: number; limit: number; total: number }>(`/api/operations/customer-chat?${qs.toString()}`)
  },
  operationsCustomerChatMessages: (customerId: string) =>
    request<{ customer: Pick<CustomerChatInboxItem, 'id' | 'name' | 'email' | 'email_verified'>; items: CustomerChatMessage[] }>(`/api/operations/customer-chat/${customerId}/messages`),
  operationsSendCustomerChatMessage: (customerId: string, text: string) =>
    request<CustomerChatMessage>(`/api/operations/customer-chat/${customerId}/messages`, {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
  associateCustomer: (email: string) =>
    request<{ associated: boolean }>('/api/operations/customers/associate', {
      method: 'POST',
      body: JSON.stringify({ email, ownership_confirmed: true }),
    }),
  operationsCustomerShipments: (customerId: string) =>
    request<{ items: AssignedCustomerShipment[] }>(`/api/operations/customers/${customerId}/shipments`),
  unassignedCustomerShipments: (search = '') => {
    const qs = new URLSearchParams()
    if (search.trim()) qs.set('search', search.trim())
    return request<{ items: UnassignedCustomerShipment[] }>(`/api/operations/customers/unassigned-shipments?${qs.toString()}`)
  },
  assignCustomerShipment: (shipmentId: string, customerId: string, ownershipBasis: string) =>
    request<{ assigned: boolean; changed: boolean }>(`/api/operations/shipments/${shipmentId}/assign-customer`, {
      method: 'POST',
      body: JSON.stringify({ customer_id: customerId, ownership_basis: ownershipBasis, ownership_confirmed: true }),
    }),
  createCustomerSyntheticShipments: (customerId: string) =>
    request<{ items: UnassignedCustomerShipment[]; simulated: boolean }>(`/api/operations/customers/${customerId}/synthetic-shipments`, { method: 'POST' }),

  // Isolated Demo Customer Chat (no ops key required)
  demoShipments: () =>
    request<{ items: DemoShipment[]; tms_mode: string }>('/api/demo/shipments?limit=25'),
  demoStart: (awb: string) =>
    request<{ conversation_id: string; messages: { text: string }[]; simulated: boolean }>(
      '/api/demo/conversations',
      { method: 'POST', body: JSON.stringify({ awb }) }
    ),
  demoGet: (id: string) => request<DemoConversation>(`/api/demo/conversations/${id}`),
  demoSend: (id: string, text: string) =>
    request<{
      messages: { text: string }[]
      status: string
      language: string
      human_takeover: boolean
      pending_action: string | null
      payment_link: { url: string; simulated?: boolean } | null
    }>(`/api/demo/conversations/${id}/messages`, {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),

  // Operations
  metrics: (params: { date_from?: string; date_to?: string } = {}) => {
    const qs = new URLSearchParams()
    if (params.date_from) qs.set('date_from', params.date_from)
    if (params.date_to) qs.set('date_to', params.date_to)
    const suffix = qs.size ? `?${qs.toString()}` : ''
    return request<MetricsResponse>(`/api/operations/metrics${suffix}`)
  },
  shipments: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '') qs.set(k, String(v))
    })
    return request<PaginatedShipments>(`/api/operations/shipments?${qs.toString()}`)
  },
  shipmentDetail: (id: string) => request<ShipmentDetail>(`/api/operations/shipments/${id}`),
  startShipmentConversation: (id: string) =>
    request<{ conversation_id: string; messages: { text: string }[] }>(
      `/api/operations/shipments/${id}/start-conversation`,
      { method: 'POST' }
    ),
  timeline: (shipmentId: string) =>
    request<TimelineResponse>(`/api/operations/shipments/${shipmentId}/timeline`),
  checkPincode: (pincode: string) =>
    request<PincodeCheck>(`/api/operations/pincodes/${encodeURIComponent(pincode)}`),

  conversations: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '') qs.set(k, String(v))
    })
    return request<PaginatedConversations>(`/api/operations/conversations?${qs.toString()}`)
  },
  conversationDetail: (id: string) =>
    request<ConversationDetail>(`/api/operations/conversations/${id}`),
  takeover: (id: string) =>
    request<{ conversation_id: string; human_takeover: boolean }>(
      `/api/operations/conversations/${id}/takeover`,
      { method: 'POST' }
    ),
  humanReply: (id: string, text: string) =>
    request<{ conversation_id: string; message_id: string; status: string }>(
      `/api/operations/conversations/${id}/reply`,
      { method: 'POST', body: JSON.stringify({ text }) }
    ),
  resumeAI: (id: string) =>
    request<{ conversation_id: string; human_takeover: boolean }>(
      `/api/operations/conversations/${id}/resume`,
      { method: 'POST' }
    ),
  resolveConversation: (id: string) =>
    request<{ conversation_id: string; status: string }>(
      `/api/operations/conversations/${id}/resolve`,
      { method: 'POST' }
    ),
  triggerVoiceEscalation: (id: string) =>
    request<{
      call_id: string
      simulated: boolean
      status: string
      outcome: string
      transcript_summary: string
    }>(`/api/operations/conversations/${id}/voice-escalation`, { method: 'POST' }),

  escalations: () =>
    request<{ items: EscalationItem[]; total: number }>('/api/operations/escalations'),
  uncertainActions: () =>
    request<{ items: UncertainAction[]; total: number }>('/api/operations/actions/uncertain'),
  reconcileAction: (actionId: string) =>
    request<{ status: string; reconciled: boolean }>(`/api/operations/actions/${actionId}/reconcile`, {
      method: 'POST',
    }),

  brands: () => request<{ items: BrandItem[] }>('/api/operations/brands'),
  updateBrand: (id: string, payload: BrandUpdatePayload) =>
    request<BrandItem>(`/api/operations/brands/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  systemHealth: () => request<SystemHealthResponse>('/api/operations/system/health'),
  evaluations: () =>
    request<{ reports: { name: string; data: EvalReport }[] }>('/api/operations/evaluations'),
}

export interface CustomerOtpResponse {
  otp_required: true
  challenge_id: string
  purpose: 'verify' | 'login'
  email?: string
  expires_in_seconds: number
  resend_after_seconds: number
}

export interface CustomerShipment {
  id: string
  awb: string
  brand_name: string
  status: string
  ndr_reason: string
  preferred_language: string | null
  opted_out: boolean
  scheduled_delivery: string | null
  delivery_slot: string | null
  conversation_id: string | null
  handler: 'AI' | 'Human'
  conversation_status: string
}

export interface CustomerChatMessage {
  id: string
  sender: 'admin' | 'customer'
  text: string
  created_at: string
}

export interface CustomerChatInboxItem {
  id: string
  name: string
  email: string
  email_verified: boolean
  message_count: number
  last_message: string | null
  last_message_at: string | null
}

export interface CustomerConversation {
  conversation_id: string
  awb: string
  status: string
  human_takeover: boolean
  language: string
  pending_action: string | null
  messages: { id: string; sender: string; text: string; created_at: string }[]
}

export interface OperationsCustomer {
  id: string
  name: string
  email: string
  email_verified: boolean
  verified_at: string | null
  created_at: string
  assigned_shipment_count: number
  active_conversation_count: number
  account_status: 'active' | 'pending_verification'
}

export interface AssignedCustomerShipment {
  id: string
  awb: string
  brand_name: string
  status: string
  ndr_reason: string
  preferred_language: string | null
  opted_out: boolean
  conversation_id: string | null
  conversation_status: string
  handler: 'AI' | 'Human'
}

export interface UnassignedCustomerShipment {
  id: string
  awb: string
  ndr_reason: string
  status: string
  synthetic: boolean
}

export interface DemoShipment {
  awb: string
  brand: string
  reason_code: string
  preferred_language: string
  city: string
  status: string
  payment_mode: string
  simulated: boolean
}

export interface DemoConversation {
  conversation_id: string
  awb: string
  ndr_reason: string
  language: string
  status: string
  human_takeover: boolean
  opted_out: boolean
  pending_action: string | null
  payment_link: { url: string; simulated?: boolean } | null
  messages: { id: string; sender: string; text: string; created_at: string }[]
}

export interface MetricsResponse {
  total_ndr_shipments: number
  contacted_shipments: number
  resolved_conversations: number
  reattempts_scheduled: number
  address_updates_completed: number
  prepaid_conversions: number
  confirmed_rtos: number
  opt_outs: number
  pending_shipments: number
  escalated_conversations: number
  uncertain_actions: number
  median_resolution_minutes: number | null
  average_resolution_minutes: number | null
  rescue_actions_initiated: number
  actual_rescued_percentage: number | null
  actual_rescued_note: string
  ndr_reason_distribution: { name: string; value: number }[]
  conversation_status_distribution: { name: string; value: number }[]
  language_distribution: { name: string; value: number }[]
  brand_breakdown: {
    brand: string
    total: number
    pending: number
    rescued_actions: number
    rto: number
  }[]
  resolution_trend: { date: string; started: number; resolved: number; escalated: number }[]
  recent_activity: {
    id: string
    shipment_id: string
    awb: string
    event_type: string
    description: string
    created_at: string
  }[]
  cost_analytics: {
    estimated_llm_cost_inr: number
    estimated_communication_cost_inr: number
    estimated_voice_cost_inr: number
    estimated_total_cost_inr: number
    estimated_cost_per_conversation_inr: number | null
    estimated_cost_per_action_inr: number | null
    estimated_avoided_rto_cost_low_inr: number
    estimated_avoided_rto_cost_high_inr: number
    assumptions: {
      rto_cost_range_inr: number[]
      whatsapp_message_inr: number
      voice_call_inr: number
      note: string
    }
  }
  data_freshness: string
}

export interface ShipmentItem {
  id: string
  awb: string
  brand_id: string | null
  brand_name: string
  status: string
  ndr_reason: string
  preferred_language: string | null
  opted_out: boolean
  created_at: string
  latest_conversation_id: string | null
  conversation_status: string | null
  human_takeover: boolean
  latest_activity_at: string
}

export interface PaginatedShipments {
  items: ShipmentItem[]
  page: number
  limit: number
  total: number
}

export interface ShipmentDetail {
  id: string
  awb: string
  brand_id: string | null
  brand_name: string
  status: string
  ndr_reason: string
  preferred_language: string | null
  opted_out: boolean
  created_at: string
  conversations: {
    id: string
    status: string
    language: string
    human_takeover: boolean
    reminder_count: number
    created_at: string
    resolved_at: string | null
  }[]
  actions: {
    id: string
    action_type: string
    status: string
    retry_count: number
    payload_summary: Record<string, unknown>
    updated_at: string
  }[]
}

export interface ConversationItem {
  id: string
  shipment_id: string
  awb: string
  ndr_reason: string
  shipment_status: string
  language: string
  status: string
  human_takeover: boolean
  opted_out: boolean
  reminder_count: number
  pending_action: string | null
  confirmation_received: boolean
  created_at: string
  resolved_at: string | null
}

export interface PaginatedConversations {
  items: ConversationItem[]
  page: number
  limit: number
  total: number
}

export interface ConversationDetail {
  id: string
  shipment_id: string
  awb: string
  ndr_reason: string
  shipment_status: string
  brand_name: string
  language: string
  status: string
  human_takeover: boolean
  opted_out: boolean
  reminder_count: number
  reminder_due_at: string | null
  pending_action: string | null
  pending_payload: Record<string, unknown>
  confirmation_received: boolean
  intent: string | null
  validation_errors: string[]
  payment_link: { url: string; simulated?: boolean } | null
  active_action: { id: string; action_type: string; status: string; updated_at: string } | null
  voice_calls: {
    id: string
    status: string
    simulated: boolean
    outcome: string | null
    language: string
    created_at: string
  }[]
  messages: { id: string; sender: string; text: string; created_at: string }[]
}

export interface EscalationItem {
  conversation_id: string
  shipment_id: string
  awb: string
  ndr_reason: string
  reminder_count: number
  language: string
  created_at: string
}

export interface UncertainAction {
  id: string
  shipment_id: string
  awb: string
  action_type: string
  status: string
  retry_count: number
  updated_at: string
}

export interface BrandItem {
  id: string
  name: string
  tone: string
  supported_languages: string[]
  allowed_actions: string[]
  reminder_interval_minutes: number
  messaging_preferences: Record<string, unknown>
  shipment_count: number
}

export interface BrandUpdatePayload {
  tone: string
  supported_languages: string[]
  allowed_actions: string[]
  reminder_interval_minutes: number
  messaging_preferences: Record<string, unknown>
}

export interface TimelineResponse {
  shipment_id: string
  awb: string
  status: string
  provider_timeline?: unknown[] | null
  events: {
    id: string
    event_type: string
    description: string
    details: Record<string, unknown>
    created_at: string
  }[]
}

export interface PincodeCheck {
  pincode: string
  valid_format: boolean
  serviceable: boolean
  simulated: boolean
  reason?: string | null
}

export interface SystemHealthResponse {
  backend_status: string
  version: string
  environment: string
  database_connected: boolean
  active_tms_provider: string
  mock_tms_status: string
  official_sandbox_status: string
  official_sandbox_note: string
  llm_provider: string
  llm_model: string
  llm_configured: boolean
  llm_status: string
  llm_last_checked_at: string | null
  llm_last_error: string | null
  llm_multi_provider?: {
    primary_provider: string
    secondary_provider: string | null
    active_mode: string
    deterministic_fallback_enabled: boolean
    deterministic_fallback_count: number
    total_llm_successes: number
    total_fallbacks: number
    providers: Record<
      string,
      {
        provider: string
        model: string
        configured: boolean
        status: string
        circuit_state: string
        consecutive_failures: number
        success_count: number
        failure_count: number
        fallback_in_count: number
        fallback_out_count: number
        last_error: string | null
        last_latency_ms: number | null
        last_checked_at: string | null
        estimated_input_tokens: number
        estimated_output_tokens: number
        estimated_cost_inr: number
      }
    >
  }
  encryption_keyring_count: number
  fingerprint_key_configured: boolean
  pending_actions: number
  uncertain_actions: number
  scheduler: {
    last_run_at: string | null
    last_processed_count: number
    last_error: string | null
    running: boolean
  }
  voice_provider: string
  voice_simulated: boolean
  recent_errors: { event_type: string; description: string; created_at: string }[]
  checked_at: string
}

export interface EvalReport {
  mode: string
  generated_at: string
  external_llm_used: boolean
  llm_model: string | null
  checked: number
  correct: number
  accuracy: number
  safety_compliance: { passed: number; total: number; rate: number }
  field_accuracy: {
    passed: number
    total: number
    rate: number
    by_field: Record<string, { passed: number; total: number }>
  }
  languages: Record<string, { checked: number; correct: number }>
  reasons: Record<string, { checked: number; correct: number }>
  error_categories: Record<string, number>
  latency_ms: { p50: number | null; p95: number | null; max: number | null }
  llm_usage: {
    calls: number
    errors: number
    estimated_input_tokens: number
    estimated_output_tokens: number
    estimated_llm_cost_inr: number
  }
  cost_estimates: {
    total_cost_inr: number
    per_conversation_inr: number | null
    per_rescue_action_inr: number | null
    whatsapp_message_inr: number
    note: string
  }
  failures: {
    conversation_id: string
    language: string
    reason_code: string
    expected: string
    actual: string
  }[]
}
