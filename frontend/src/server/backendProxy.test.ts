import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { proxyToBackend } from './backendProxy'

describe('proxyToBackend', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('forwards API requests, cookies, query strings, and responses to the configured HTTPS origin', async () => {
    const fetchMock = vi.mocked(fetch)
    fetchMock.mockResolvedValue(
      new Response('ok', {
        status: 201,
        headers: { 'set-cookie': 'session=value; HttpOnly; SameSite=Lax' },
      })
    )
    const request = new Request(
      'https://frontend.example/api/proxy/customer/auth/me?source=demo',
      {
        method: 'POST',
        headers: {
          cookie: 'session=incoming',
          'content-type': 'application/json',
          host: 'frontend.example',
        },
        body: JSON.stringify({ enabled: true }),
      }
    )

    const response = await proxyToBackend(request, 'https://api.example')

    expect(response.status).toBe(201)
    expect(response.headers.get('set-cookie')).toContain('session=value')
    expect(fetchMock).toHaveBeenCalledOnce()
    const forwardedRequest = fetchMock.mock.calls[0][0] as Request
    expect(forwardedRequest.url).toBe(
      'https://api.example/api/customer/auth/me?source=demo'
    )
    expect(forwardedRequest.headers.get('cookie')).toBe('session=incoming')
    expect(forwardedRequest.headers.get('host')).toBeNull()
    expect(await forwardedRequest.json()).toEqual({ enabled: true })
  })

  it.each([
    ['/api/proxy/__health', '/health'],
    ['/api/proxy/__ready', '/ready'],
  ])('maps %s to backend %s', async (proxyPath, backendPath) => {
    const fetchMock = vi.mocked(fetch)
    fetchMock.mockResolvedValue(new Response('ok'))

    await proxyToBackend(
      new Request(`https://frontend.example${proxyPath}`),
      'https://api.example'
    )

    const forwardedRequest = fetchMock.mock.calls[0][0] as Request
    expect(new URL(forwardedRequest.url).pathname).toBe(backendPath)
  })

  it('rejects missing or non-HTTPS backend origins and surfaces upstream failures', async () => {
    const fetchMock = vi.mocked(fetch)
    const request = new Request('https://frontend.example/api/proxy/shipments')

    expect((await proxyToBackend(request, undefined)).status).toBe(500)
    expect((await proxyToBackend(request, 'http://api.example')).status).toBe(500)
    expect(fetchMock).not.toHaveBeenCalled()

    fetchMock.mockRejectedValue(new Error('connection refused'))
    const response = await proxyToBackend(request, 'https://api.example')

    expect(response.status).toBe(502)
    await expect(response.json()).resolves.toEqual({
      detail: 'Configured backend is unavailable',
    })
  })
})
