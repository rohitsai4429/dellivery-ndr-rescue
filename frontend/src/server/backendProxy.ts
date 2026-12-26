const proxyPrefix = '/api/proxy'
const hopByHopHeaders = [
  'connection',
  'keep-alive',
  'proxy-authenticate',
  'proxy-authorization',
  'te',
  'trailer',
  'transfer-encoding',
  'upgrade',
  'host',
  'content-length',
]

function errorResponse(detail: string, status: number): Response {
  return Response.json({ detail }, { status })
}

export async function proxyToBackend(
  request: Request,
  backendOrigin: string | undefined
): Promise<Response> {
  if (!backendOrigin) {
    return errorResponse('API_BACKEND_ORIGIN is not configured', 500)
  }

  let origin: URL
  try {
    origin = new URL(backendOrigin)
  } catch {
    return errorResponse('API_BACKEND_ORIGIN must be a valid HTTPS origin', 500)
  }
  if (origin.protocol !== 'https:' || origin.origin !== backendOrigin) {
    return errorResponse(
      'API_BACKEND_ORIGIN must be an HTTPS origin without a path',
      500
    )
  }

  const requestUrl = new URL(request.url)
  const proxyPath = requestUrl.pathname.slice(proxyPrefix.length)
  let backendPath: string
  if (proxyPath === '/__health') {
    backendPath = '/health'
  } else if (proxyPath === '/__ready') {
    backendPath = '/ready'
  } else if (requestUrl.pathname === proxyPrefix) {
    backendPath = '/api'
  } else if (requestUrl.pathname.startsWith(`${proxyPrefix}/`)) {
    backendPath = `/api${proxyPath}`
  } else {
    return errorResponse('Unsupported proxy route', 404)
  }

  const headers = new Headers(request.headers)
  for (const header of hopByHopHeaders) {
    headers.delete(header)
  }

  let body: ArrayBuffer | undefined
  if (request.method !== 'GET' && request.method !== 'HEAD' && request.body) {
    body = await request.arrayBuffer()
  }

  try {
    return await fetch(new Request(`${origin.origin}${backendPath}${requestUrl.search}`, {
      method: request.method,
      headers,
      body,
      redirect: 'manual',
    }))
  } catch (error) {
    console.error('Configured backend proxy request failed', {
      path: backendPath,
      error,
    })
    return errorResponse('Configured backend is unavailable', 502)
  }
}
