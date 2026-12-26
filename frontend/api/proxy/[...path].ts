import { proxyToBackend } from '../../src/server/backendProxy'

declare const process: {
  env: Record<string, string | undefined>
}

export default {
  fetch(request: Request) {
    return proxyToBackend(request, process.env.API_BACKEND_ORIGIN)
  },
}
