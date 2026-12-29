import { beforeEach, describe, expect, it, vi } from 'vitest'

const { auth } = vi.hoisted(() => ({ auth: { isLogin: true, role: 'admin', perms: [], loadMe: vi.fn() } }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => auth }))

import router, { authorizeRoute } from './index'

describe('authenticated route hydration', () => {
  beforeEach(() => { sessionStorage.setItem('uav_access', 'test-token'); auth.perms = []; auth.loadMe.mockReset().mockImplementation(async () => { auth.perms = ['base:write'] }) })

  it('restores permissions when a logged-in page is refreshed', async () => {
    const result = await authorizeRoute({ meta: { roles: ['admin'] } }, auth)
    expect(result).toBe(true)
    expect(auth.loadMe).toHaveBeenCalledOnce()
    expect(auth.perms).toContain('base:write')
  })

  it('refreshes current role before each protected navigation', async () => {
    auth.perms = ['user:manage']
    auth.role = 'admin'
    auth.loadMe.mockImplementation(async () => {
      auth.role = 'viewer'
      auth.perms = []
    })
    const result = await authorizeRoute({ meta: { roles: ['admin'] } }, auth)
    expect(auth.loadMe).toHaveBeenCalledOnce()
    expect(result).toEqual({ name: '403' })
  })

  it('separates operational detection, review and maintenance routes', () => {
    for (const path of ['/images', '/video-inspections']) {
      expect(router.resolve(path).meta.roles).toEqual(['operator'])
    }
    expect(router.resolve('/detections').meta.roles).not.toContain('reviewer')
    expect(router.resolve('/review').meta.roles).toEqual(['reviewer'])
    expect(router.resolve('/maintenance-manuals').meta.roles).toEqual(['reviewer'])
    expect(router.resolve('/review-submissions').meta.roles).toContain('operator')
    expect(router.resolve('/assessments').meta.roles).not.toContain('reviewer')
    expect(router.resolve('/orders').meta.roles).toEqual(['decision'])
    expect(router.resolve('/map').name).not.toBe('map')
  })

  it('limits the read-only role to viewer routes', () => {
    for (const path of ['/workload', '/screen', '/campus-map']) {
      expect(router.resolve(path).meta.roles).toEqual(['viewer'])
    }
    expect(router.resolve('/sandbox').matched.at(-1).redirect).toBe('/campus-map')
    expect(router.resolve('/sandbox-laoshan').matched.at(-1).redirect).toBe('/campus-map')
    expect(router.resolve('/trajectory').name).not.toBe('viewer-trajectory')
    for (const path of [
      '/tasks', '/tasks/1', '/images', '/video-inspections', '/detections',
      '/assessments', '/orders', '/report',
    ]) {
      expect(router.resolve(path).meta.roles).not.toContain('viewer')
    }
  })
})
