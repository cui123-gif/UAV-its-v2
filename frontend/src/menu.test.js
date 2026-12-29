import { describe, expect, it } from 'vitest'

import { menuOfRole } from './menu'

describe('role menus', () => {
  it('limits the read-only role to dynamic view, workload, screen and campus satellite map', () => {
    const items = menuOfRole('viewer')
    expect(items.map((item) => item.path)).toEqual(['/home', '/workload', '/screen', '/campus-map'])
    expect(items[0].title).toBe('动态查看')
    expect(items.some((item) => item.path === '/sandbox-laoshan' || item.path === '/sandbox')).toBe(false)
    expect(items.at(-1).title).toBe('校园卫星地图')
  })

  it('keeps each role on its own workflow stage', () => {
    const adminMenus = menuOfRole('admin')
    expect(adminMenus.map((item) => item.path || item.key)).toEqual(['/home', 'system'])

    const operatorMenus = menuOfRole('operator')
    expect(operatorMenus.map((item) => item.path || item.key)).toEqual([
      '/home', 'inspection', '/video-inspections',
      '/detections', '/review-submissions',
    ])
    expect(operatorMenus[1].children.map((item) => item.path)).toEqual([
      '/tasks', '/routes', '/devices', '/roads', '/images',
    ])

    const reviewerMenus = menuOfRole('reviewer')
    expect(reviewerMenus.map((item) => item.path || item.key)).toEqual([
      '/home', '/review', '/review-submissions', '/maintenance-manuals',
    ])
    expect(reviewerMenus.some(item => item.path === '/video-inspections')).toBe(false)

    const decisionMenus = menuOfRole('decision')
    expect(decisionMenus.map((item) => item.path || item.key)).toEqual([
      '/home', '/assessments', '/orders', '/report',
    ])
  })
})
