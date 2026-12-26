import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { App } from './App'
import { formatINR, formatLanguage, formatReason } from './lib/utils'

beforeEach(() => {
  vi.stubEnv('VITE_COMPETITION_DEMO_MODE', 'false')
  localStorage.removeItem('dellivery-theme')
  localStorage.removeItem('dellivery-sidebar-collapsed')
  document.documentElement.classList.remove('dark')
  vi.restoreAllMocks()
  globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input)
    if (url.includes('/api/auth/me')) {
      return new Response(JSON.stringify({ detail: 'Not authenticated' }), {
        status: 401,
        headers: { 'Content-Type': 'application/json' },
      })
    }
    if (url.includes('/api/demo/shipments')) {
      return new Response(
        JSON.stringify({
          items: [
            {
              awb: 'DLV-DEMO-001',
              brand: 'boAt',
              reason_code: 'CUSTOMER_NOT_REACHABLE',
              preferred_language: 'en',
              city: 'Bengaluru',
              status: 'NDR_PENDING',
              payment_mode: 'COD',
              simulated: true,
            },
          ],
          tms_mode: 'mock',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    }
    return new Response(JSON.stringify({}), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })
  }) as unknown as typeof fetch
})

describe('Dellivery NDR Rescue AI Frontend', () => {
  it('formats utility helpers cleanly', () => {
    expect(formatReason('CUSTOMER_NOT_REACHABLE')).toBe('Customer Not Reachable')
    expect(formatLanguage('hi')).toBe('Hindi (हिंदी)')
    expect(formatLanguage('ta')).toBe('Tamil (தமிழ்)')
    expect(formatINR(150)).toContain('150.00')
  })

  it('renders separate portal choices when unauthenticated', async () => {
    window.history.pushState({}, '', '/')
    render(<App />)
    await waitFor(() => {
      expect(screen.getByText('Administrator Login')).toBeInTheDocument()
    })
    expect(screen.getByText('Customer Login')).toBeInTheDocument()
  })

  it('shows the persistent simulated-TMS disclosure in competition demo mode', () => {
    vi.stubEnv('VITE_COMPETITION_DEMO_MODE', 'true')
    window.history.pushState({}, '', '/')
    render(<App />)

    expect(screen.getByRole('status')).toHaveTextContent(
      'DEMO MODE — SIMULATED TMS DATA'
    )
    expect(screen.getByText(/no carrier is updated/i)).toBeInTheDocument()
  })

  it('renders isolated customer chat demo without admin login', async () => {
    window.history.pushState({}, '', '/chat')
    render(<App />)
    await waitFor(() => {
      expect(screen.getByText('DLV-DEMO-001')).toBeInTheDocument()
    })
    expect(screen.getByText('Simulated')).toBeInTheDocument()
    expect(screen.getByText(/Select a shipment to begin/i)).toBeInTheDocument()
  })

  it('switches themes and remembers the selected mode', async () => {
    window.history.pushState({}, '', '/chat')
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: 'Switch to dark mode' }))
    await waitFor(() => {
      expect(document.documentElement).toHaveClass('dark')
      expect(localStorage.getItem('dellivery-theme')).toBe('dark')
    })
  })

  it('collapses the navigation and remembers the setting', async () => {
    window.history.pushState({}, '', '/chat')
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: 'Collapse navigation' }))
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Expand navigation' })).toBeInTheDocument()
      expect(localStorage.getItem('dellivery-sidebar-collapsed')).toBe('true')
    })
  })
})
