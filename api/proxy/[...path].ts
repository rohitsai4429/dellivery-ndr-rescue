import { handleVercelProxy } from '../../frontend/src/server/vercelProxy'

declare const process: {
  env: Record<string, string | undefined>
}

export const config = {
  runtime: 'edge',
}

export default function handler(request: Request): Promise<Response> {
  return handleVercelProxy(request, process.env.API_BACKEND_ORIGIN)
}
