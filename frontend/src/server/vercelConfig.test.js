import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const rootConfig = JSON.parse(
  readFileSync(resolve(process.cwd(), '..', 'vercel.json'), 'utf8')
)
const frontendConfig = JSON.parse(
  readFileSync(resolve(process.cwd(), 'vercel.json'), 'utf8')
)

describe('Vercel project-root configurations', () => {
  it('keep API and health rewrites before the SPA fallback for either root', () => {
    expect(rootConfig.rewrites).toEqual(frontendConfig.rewrites)
    expect(rootConfig.rewrites.map(({ source }) => source)).toEqual([
      '/api',
      '/api/:path*',
      '/health',
      '/ready',
      '/(.*)',
    ])
  })
})
