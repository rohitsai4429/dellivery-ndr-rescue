import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import vercelProxy from '../../../api/proxy/[...path]'
import frontendVercelProxy from '../../api/proxy/[...path]'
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
    vi.unstubAllEnvs()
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

  it('normalizes Vercel rewrites and forwards cookies, bodies, query, and response headers', async () => {
    const fetchMock = vi.mocked(fetch)
    vi.stubEnv('API_BACKEND_ORIGIN', 'https://api.example')
    fetchMock.mockResolvedValue(
      new Response('created', {
        status: 201,
        headers: {
          'set-cookie': 'session=next; HttpOnly; SameSite=Lax',
          'access-control-allow-origin': 'https://frontend.example',
        },
      })
    )
    const request = new Request(
      'https://frontend.example/api/proxy/customer/auth/me?from=vercel',
      {
        method: 'POST',
        headers: {
          cookie: 'session=current',
          'content-type': 'application/json',
          'x-operations-key': 'tenant-key',
        },
        body: JSON.stringify({ confirm: true }),
      }
    )

    const response = await vercelProxy(request)

    expect(response.status).toBe(201)
    expect(response.headers.get('set-cookie')).toContain('session=next')
    expect(response.headers.get('access-control-allow-origin')).toBe(
      'https://frontend.example'
    )
    const forwardedRequest = fetchMock.mock.calls[0][0] as Request
    expect(forwardedRequest.url).toBe(
      'https://api.example/api/customer/auth/me?from=vercel'
    )
    expect(forwardedRequest.method).toBe('POST')
    expect(forwardedRequest.headers.get('cookie')).toBe('session=current')
    expect(forwardedRequest.headers.get('x-operations-key')).toBe('tenant-key')
    await expect(forwardedRequest.json()).resolves.toEqual({ confirm: true })
  })

  it.each(['POST', 'GET', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'HEAD'])(
    'routes %s /api/auth/login requests to the backend without changing method',
    async (method) => {
      const fetchMock = vi.mocked(fetch)
      vi.stubEnv('API_BACKEND_ORIGIN', 'https://api.example')
      fetchMock.mockResolvedValue(new Response(null, { status: 204 }))
      const hasBody = ['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)
      const request = new Request(
        'https://frontend.example/api/proxy/auth/login?source=vercel',
        {
          method,
          ...(hasBody ? { body: '{"test":true}' } : {}),
        }
      )

      const response = await vercelProxy(request)

      expect(response.status).toBe(204)
      const forwardedRequest = fetchMock.mock.calls[0][0] as Request
      expect(forwardedRequest.url).toBe(
        'https://api.example/api/auth/login?source=vercel'
      )
      expect(forwardedRequest.method).toBe(method)
    }
  )

  it.each([
    ['POST', '/api/proxy/auth/login', '/api/auth/login'],
    ['GET', '/api/proxy/auth/me', '/api/auth/me'],
  ])(
    'forwards %s %s through both Vercel project roots',
    async (method, path, backendPath) => {
      const fetchMock = vi.mocked(fetch)
      vi.stubEnv('API_BACKEND_ORIGIN', 'https://api.example')
      fetchMock.mockResolvedValue(
        new Response('{"authenticated":false}', {
          status: method === 'GET' ? 401 : 200,
          headers: {
            'content-type': 'application/json',
            'set-cookie': 'session=next; Path=/; HttpOnly; Secure; SameSite=Lax',
          },
        })
      )
      const hasBody = method === 'POST'
      const request = new Request(
        `https://frontend.example${path}?source=vercel`,
        {
          method,
          headers: { cookie: 'session=existing' },
          ...(hasBody ? { body: '{"api_key":"test"}' } : {}),
        }
      )

      const handlers = [vercelProxy, frontendVercelProxy]
      for (const handler of handlers) {
        const response = await handler(request.clone())
        expect(response.status).toBe(method === 'GET' ? 401 : 200)
        expect(response.headers.get('set-cookie')).toBe(
          'session=next; Path=/; HttpOnly; Secure; SameSite=Lax'
        )
      }

      expect(fetchMock).toHaveBeenCalledTimes(handlers.length)
      for (const [forwardedRequest] of fetchMock.mock.calls) {
        const forwarded = forwardedRequest as Request
        expect(forwarded.url).toBe(
          `https://api.example${backendPath}?source=vercel`
        )
        expect(forwarded.method).toBe(method)
        expect(forwarded.headers.get('cookie')).toBe('session=existing')
        if (hasBody) {
          await expect(forwarded.clone().json()).resolves.toEqual({
            api_key: 'test',
          })
        }
      }
    }
  )

  it.each([
    ['/api/proxy/__health', '/health'],
    ['/api/proxy/__ready', '/ready'],
    ['/api/proxy/__root', '/api'],
    ['/api/proxy', '/api'],
    ['/api/proxy/', '/api'],
  ])('maps Vercel rewrite %s to backend %s', async (path, backendPath) => {
    const fetchMock = vi.mocked(fetch)
    vi.stubEnv('API_BACKEND_ORIGIN', 'https://api.example')
    fetchMock.mockResolvedValue(new Response('ok'))

    await vercelProxy(new Request(`https://frontend.example${path}`))

    const forwardedRequest = fetchMock.mock.calls[0][0] as Request
    expect(new URL(forwardedRequest.url).pathname).toBe(backendPath)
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
