import { beforeEach, describe, expect, it, vi } from 'vitest'

const { auth } = vi.hoisted(() => ({ auth: { isLogin: true, role: 'admin', perms: [], loadMe: vi.fn() } }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => auth }))

import { authorizeRoute } from './index'

describe('authenticated route hydration', () => {
  beforeEach(() => { localStorage.setItem('uav_access', 'test-token'); auth.perms = []; auth.loadMe.mockReset().mockImplementation(async () => { auth.perms = ['base:write'] }) })

  it('restores permissions when a logged-in page is refreshed', async () => {
    const result = await authorizeRoute({ meta: { roles: ['admin'] } }, auth)
    expect(result).toBe(true)
    expect(auth.loadMe).toHaveBeenCalledOnce()
    expect(auth.perms).toContain('base:write')
  })
})
