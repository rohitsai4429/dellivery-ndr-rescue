import { proxyToBackend } from './backendProxy'

const proxyPrefix = '/api/proxy'

function backendPath(pathname: string): string | undefined {
  if (pathname === `${proxyPrefix}/__health`) {
    return '/health'
  }
  if (pathname === `${proxyPrefix}/__ready`) {
    return '/ready'
  }
  if (pathname === `${proxyPrefix}/__root`) {
    return '/api'
  }
  if (pathname === proxyPrefix || pathname === `${proxyPrefix}/`) {
    return '/api'
  }
  if (pathname.startsWith(`${proxyPrefix}/`)) {
    return `/api${pathname.slice(proxyPrefix.length)}`
  }
  return undefined
}

export async function handleVercelProxy(
  request: Request,
  backendOrigin: string | undefined
): Promise<Response> {
  const requestUrl = new URL(request.url)
  const path = backendPath(requestUrl.pathname)
  if (!path) {
    return Response.json({ detail: 'Unsupported proxy route' }, { status: 404 })
  }

  let body: ArrayBuffer | undefined
  if (request.method !== 'GET' && request.method !== 'HEAD' && request.body) {
    body = await request.arrayBuffer()
  }

  const normalizedRequest = new Request(
    `${requestUrl.origin}${path}${requestUrl.search}`,
    {
      method: request.method,
      headers: request.headers,
      body,
    }
  )

  return proxyToBackend(normalizedRequest, backendOrigin)
}
