import { proxyToBackend } from '../frontend/src/server/backendProxy'

declare const process: {
  env: Record<string, string | undefined>
}

function backendPath(pathname: string): string | undefined {
  if (pathname === '/api/__health') return '/health'
  if (pathname === '/api/__ready') return '/ready'
  if (pathname === '/api' || pathname.startsWith('/api/')) return pathname
  return undefined
}

export const config = {
  runtime: 'edge',
}

export default async function handler(request: Request): Promise<Response> {
  const requestUrl = new URL(request.url)
  const path = backendPath(requestUrl.pathname)
  if (!path) {
    return Response.json({ detail: 'Unsupported API route' }, { status: 404 })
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
