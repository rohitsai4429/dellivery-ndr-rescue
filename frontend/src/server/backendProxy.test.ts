import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { proxyToBackend } from './backendProxy'
import { onRequest as onExactApiRequest } from '../../functions/api'
import { onRequest as onApiRequest } from '../../functions/api/[[path]]'
import { onRequest as onHealthRequest } from '../../functions/health'
import { onRequest as onReadyRequest } from '../../functions/ready'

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
        headers: {
          'set-cookie': 'session=value; HttpOnly; SameSite=Lax',
          'access-control-allow-origin': 'https://frontend.example',
          'access-control-allow-credentials': 'true',
        },
      })
    )
    const request = new Request(
      'https://frontend.example/api/customer/auth/me?source=demo',
      {
        method: 'POST',
        headers: {
          cookie: 'session=incoming',
          'content-type': 'application/json',
          host: 'frontend.example',
          'x-operations-key': 'tenant-key',
        },
        body: JSON.stringify({ enabled: true }),
      }
    )

    const response = await proxyToBackend(request, 'https://api.example')

    expect(response.status).toBe(201)
    expect(response.headers.get('set-cookie')).toContain('session=value')
    expect(response.headers.get('access-control-allow-origin')).toBe(
      'https://frontend.example'
    )
    expect(response.headers.get('access-control-allow-credentials')).toBe('true')
    expect(fetchMock).toHaveBeenCalledOnce()
    const forwardedRequest = fetchMock.mock.calls[0][0] as Request
    expect(forwardedRequest.url).toBe(
      'https://api.example/api/customer/auth/me?source=demo'
    )
    expect(forwardedRequest.headers.get('cookie')).toBe('session=incoming')
    expect(forwardedRequest.headers.get('x-operations-key')).toBe('tenant-key')
    expect(forwardedRequest.headers.get('host')).toBeNull()
    expect(await forwardedRequest.json()).toEqual({ enabled: true })
  })

  it.each([
    ['/api', '/api'],
    ['/api/', '/api/'],
    ['/api/customer/auth/me', '/api/customer/auth/me'],
    ['/health', '/health'],
    ['/ready', '/ready'],
  ])('forwards %s to backend %s', async (path, backendPath) => {
    const fetchMock = vi.mocked(fetch)
    fetchMock.mockResolvedValue(new Response('ok'))

    await proxyToBackend(
      new Request(`https://frontend.example${path}`),
      'https://api.example'
    )

    const forwardedRequest = fetchMock.mock.calls[0][0] as Request
    expect(new URL(forwardedRequest.url).pathname).toBe(backendPath)
  })

  it.each(['OPTIONS', 'PUT', 'DELETE'])(
    'preserves the %s request method',
    async (method) => {
      const fetchMock = vi.mocked(fetch)
      fetchMock.mockResolvedValue(new Response(null, { status: 204 }))

      await proxyToBackend(
        new Request('https://frontend.example/api/orders', { method }),
        'https://api.example'
      )

      const forwardedRequest = fetchMock.mock.calls[0][0] as Request
      expect(forwardedRequest.method).toBe(method)
    }
  )

  it('uses the Pages runtime binding for API, health, and readiness routes', async () => {
    const fetchMock = vi.mocked(fetch)
    fetchMock.mockResolvedValue(new Response('ok'))
    const env = { API_BACKEND_ORIGIN: 'https://api.example' }

    await onExactApiRequest({
      request: new Request('https://frontend.example/api'),
      env,
    })
    await onApiRequest({
      request: new Request('https://frontend.example/api/orders'),
      env,
    })
    await onHealthRequest({
      request: new Request('https://frontend.example/health'),
      env,
    })
    await onReadyRequest({
      request: new Request('https://frontend.example/ready'),
      env,
    })

    expect(
      fetchMock.mock.calls.map(([request]) =>
        new URL((request as Request).url).pathname
      )
    ).toEqual(['/api', '/api/orders', '/health', '/ready'])
  })

  it('rejects missing or non-HTTPS backend origins and surfaces upstream failures', async () => {
    const fetchMock = vi.mocked(fetch)
    const request = new Request('https://frontend.example/api/shipments')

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

  it('rejects unsupported routes and backend origins containing paths', async () => {
    const fetchMock = vi.mocked(fetch)

    expect(
      (
        await proxyToBackend(
          new Request('https://frontend.example/other'),
          'https://api.example'
        )
      ).status
    ).toBe(404)
    expect(
      (
        await proxyToBackend(
          new Request('https://frontend.example/api'),
          'https://api.example/path'
        )
      ).status
    ).toBe(500)
    expect(fetchMock).not.toHaveBeenCalled()
  })
})
