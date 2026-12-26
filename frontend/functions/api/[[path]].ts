import {
  proxyToBackend,
  type PagesRequestContext,
} from '../../src/server/backendProxy'

export function onRequest({
  request,
  env,
}: PagesRequestContext): Promise<Response> {
  return proxyToBackend(request, env.API_BACKEND_ORIGIN)
}
