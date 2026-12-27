import { proxyToBackend } from '../../frontend/src/server/backendProxy'

declare const process: {
  env: Record<string, string | undefined>
}

const proxyPrefix = '/api/proxy'

export const config = {
  runtime: 'edge',
}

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

export default async function handler(request: Request): Promise<Response> {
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

  return proxyToBackend(normalizedRequest, process.env.API_BACKEND_ORIGIN)
}
