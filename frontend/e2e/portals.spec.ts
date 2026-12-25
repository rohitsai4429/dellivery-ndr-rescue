import { expect, test } from '@playwright/test'

test('customer chat works without operator credentials', async ({ page }) => {
  let sentText: string | null = null
  await page.route('**/api/auth/me', (route) =>
    route.fulfill({ status: 401, json: { detail: 'Not authenticated' } })
  )
  await page.route('**/api/demo/shipments**', (route) =>
    route.fulfill({
      status: 200,
      json: {
        items: [
          {
            awb: 'DLV-E2E-001',
            brand: 'E2E Brand',
            reason_code: 'FUTURE_DELIVERY_REQUESTED',
            preferred_language: 'en',
            city: 'Bengaluru',
            status: 'NDR_PENDING',
            payment_mode: 'COD',
            simulated: true,
          },
        ],
        tms_mode: 'mock',
      },
    })
  )
  await page.route('**/api/demo/conversations', (route) =>
    route.fulfill({
      status: 200,
      json: {
        conversation_id: 'e2e-conversation',
        messages: [{ text: 'Hello, how can I help with this delivery?' }],
        simulated: true,
      },
    })
  )
  await page.route('**/api/demo/conversations/e2e-conversation', (route) => {
    const messages = [
      {
        id: 'initial-message',
        sender: 'agent',
        text: 'Hello, how can I help with this delivery?',
        created_at: '2026-01-01T00:00:00Z',
      },
    ]
    if (sentText) {
      messages.push(
        {
          id: 'customer-message',
          sender: 'customer',
          text: sentText,
          created_at: '2026-01-01T00:01:00Z',
        },
        {
          id: 'agent-reply',
          sender: 'agent',
          text: `Received: ${sentText}`,
          created_at: '2026-01-01T00:02:00Z',
        }
      )
    }
    return route.fulfill({
      status: 200,
      json: {
        conversation_id: 'e2e-conversation',
        awb: 'DLV-E2E-001',
        ndr_reason: 'FUTURE_DELIVERY_REQUESTED',
        language: 'en',
        status: 'active',
        human_takeover: false,
        opted_out: false,
        pending_action: null,
        payment_link: null,
        messages,
      },
    })
  })
  await page.route('**/api/demo/conversations/e2e-conversation/messages', async (route) => {
    const body = route.request().postDataJSON() as { text: string }
    sentText = body.text
    await route.fulfill({
      status: 200,
      json: {
        messages: [{ text: `Received: ${body.text}` }],
        status: 'active',
        language: 'en',
        human_takeover: false,
        pending_action: null,
        payment_link: null,
      },
    })
  })

  await page.goto('/chat')
  await page.getByRole('button', { name: /DLV-E2E-001/ }).click()
  await expect(page.getByText('Hello, how can I help with this delivery?')).toBeVisible()

  await page.getByPlaceholder(/Type a message in English/).fill('Please deliver tomorrow')
  await page.getByRole('button', { name: 'Send message' }).click()
  await expect(page.getByText('Received: Please deliver tomorrow')).toBeVisible()
})

test('customer chat restores a saved session and polls for operator replies', async ({ page }) => {
  let operatorReplyAvailable = false
  await page.route('**/api/auth/me', (route) =>
    route.fulfill({ status: 401, json: { detail: 'Not authenticated' } })
  )
  await page.route('**/api/demo/shipments**', (route) =>
    route.fulfill({ status: 200, json: { items: [], tms_mode: 'mock' } })
  )
  await page.route('**/api/demo/conversations/e2e-conversation', (route) =>
    route.fulfill({
      status: 200,
      json: {
        conversation_id: 'e2e-conversation',
        awb: 'DLV-E2E-001',
        ndr_reason: 'FUTURE_DELIVERY_REQUESTED',
        language: 'en',
        status: 'active',
        human_takeover: true,
        opted_out: false,
        pending_action: null,
        payment_link: null,
        messages: [
          {
            id: 'initial-message',
            sender: 'agent',
            text: 'Hello, how can I help with this delivery?',
            created_at: '2026-01-01T00:00:00Z',
          },
          ...(operatorReplyAvailable
            ? [
                {
                  id: 'operator-message',
                  sender: 'human',
                  text: 'I can help arrange another delivery attempt.',
                  created_at: '2026-01-01T00:01:00Z',
                },
              ]
            : []),
        ],
      },
    })
  )

  await page.goto('/chat?conversationId=e2e-conversation')
  await expect(page.getByText('Hello, how can I help with this delivery?')).toBeVisible()
  await page.reload()
  await expect(page.getByText('Hello, how can I help with this delivery?')).toBeVisible()

  operatorReplyAvailable = true
  await expect(
    page.getByText('I can help arrange another delivery attempt.')
  ).toBeVisible({ timeout: 10000 })
})

test('operator login gate opens the shipment console', async ({ page }) => {
  await page.route('**/api/auth/me', (route) =>
    route.fulfill({ status: 401, json: { detail: 'Not authenticated' } })
  )
  await page.route('**/api/auth/login', (route) =>
    route.fulfill({
      status: 200,
      json: { authenticated: true, tenant_id_prefix: 'tenant-test' },
    })
  )
  await page.route('**/api/operations/shipments**', (route) =>
    route.fulfill({
      status: 200,
      json: { items: [], page: 1, limit: 15, total: 0 },
    })
  )

  await page.goto('/shipments')
  await page.getByLabel('Tenant Operations Key').fill('test-operations-key')
  await page.getByRole('button', { name: 'Sign in to Operations Console' }).click()
  await expect(page.getByRole('heading', { name: 'NDR Shipment Management' })).toBeVisible()
  await expect(page.getByPlaceholder('Search by AWB...')).toBeVisible()
})
