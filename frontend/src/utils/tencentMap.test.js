import { afterEach, describe, expect, it, vi } from 'vitest'
import { loadTencentMaps } from './tencentMap'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

describe('Tencent Maps SDK loader', () => {
  it('reports the missing developer key without requesting a third-party script', async () => {
    vi.stubEnv('VITE_TENCENT_MAP_KEY', '')
    await expect(loadTencentMaps()).rejects.toThrow('VITE_TENCENT_MAP_KEY')
    expect(document.querySelector('script[src^="https://map.qq.com/api/gljs"]')).toBeNull()
  })

  it('shares a single SDK request and retries after a failed load', async () => {
    const selector = 'script[src^="https://map.qq.com/api/gljs"]'
    const failed = loadTencentMaps('browser-key')
    expect(loadTencentMaps('browser-key')).toBe(failed)
    const script = document.querySelector(selector)
    expect([...document.querySelectorAll(selector)]).toHaveLength(1)
    const query = new URL(script.src).searchParams
    expect(query.get('key')).toBe('browser-key')
    expect(query.get('v')).toBe('1.exp')
    script.dispatchEvent(new Event('error'))
    await expect(failed).rejects.toThrow('腾讯地图')
    expect(document.querySelector(selector)).toBeNull()

    const retried = loadTencentMaps('browser-key')
    const retryScript = document.querySelector(selector)
    const sdk = { Map: vi.fn() }
    vi.stubGlobal('TMap', sdk)
    globalThis[new URL(retryScript.src).searchParams.get('callback')]()
    await expect(retried).resolves.toBe(sdk)
    retryScript.remove()
  })
})
