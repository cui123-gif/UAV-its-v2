import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

const post = vi.fn()
const get = vi.fn()

vi.mock('@/api', () => ({
  authApi: {
    demoLogin: (role) => post(role),
    me: () => get('/me'),
  },
  metaApi: { myPerms: () => get('/perms') },
  tokenStore: {
    set: vi.fn(), setRefresh: vi.fn(), clear: vi.fn(), getRefresh: vi.fn(),
  },
}))

import { useAuthStore } from './auth'

describe('auth demo login', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    post.mockReset()
    get.mockReset()
  })

  it('sends only the selected role and loads the real server identity', async () => {
    post.mockResolvedValue({ access_token: 'access', refresh_token: 'refresh' })
    get.mockResolvedValueOnce({ id: 8, username: 'viewer01', role: 'viewer' })
      .mockResolvedValueOnce({ role_name: '只读用户', perms: [] })

    const store = useAuthStore()
    const user = await store.demoLogin('viewer')

    expect(post).toHaveBeenCalledWith('viewer')
    expect(user.username).toBe('viewer01')
    expect(user.role).toBe('viewer')
  })
})
