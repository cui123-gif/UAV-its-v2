import { beforeEach, describe, expect, it, vi } from 'vitest'

const feeds = vi.hoisted(() => ({
  stats: vi.fn(), tasks: vi.fn(), detections: vi.fn(), orders: vi.fn(), roads: vi.fn(), routes: vi.fn(),
}))

vi.mock('@/api/business', () => ({
  dashboardApi: { stats: feeds.stats }, tasksApi: { list: feeds.tasks },
  detectionsApi: { list: feeds.detections }, ordersApi: { list: feeds.orders },
  roadsApi: { list: feeds.roads }, routesApi: { list: feeds.routes },
}))

import { createDemoScreenData, loadScreenData } from './screenData'

describe('read-only inspection screen data', () => {
  beforeEach(() => {
    Object.values(feeds).forEach((feed) => feed.mockReset().mockResolvedValue({ items: [], total: 0 }))
    feeds.stats.mockResolvedValue({
      cards: [{ label: '检出病害', value: 132 }],
      generated_at: '2026-11-29 10:00:00',
      trends: [{ key: 'inspection_tasks', labels: ['11-28', '11-29'], values: [1, 4] }],
      distributions: [{ key: 'risk_levels', items: [{ label: 'III级', value: 2 }] }],
    })
  })

  it('preserves official totals and leaves detections without valid GPS off the map', async () => {
    feeds.detections.mockResolvedValue({ total: 132, items: [
      { id: 1, cls: 'pothole', cls_name: '坑槽', level: 3, conf: 0.92, video_job_id: 8, frame_index: 0,
        image: { gps_lat: 30.6, gps_lng: 104.1, shoot_time: '2026-11-29T09:00:00' } },
      { id: 2, cls: 'pothole', cls_name: '坑槽', image: { gps_lat: null, gps_lng: '' } },
    ] })
    const data = await loadScreenData()
    expect(data.metrics.detections).toBe(132)
    expect(data.metrics.highRisk).toBe(2)
    expect(data.sampled.detections).toBe(2)
    expect(data.categories).toEqual([expect.objectContaining({ key: 'pothole', count: 2 })])
    expect(data.points).toEqual([expect.objectContaining({ id: 1, lat: 30.6, lng: 104.1, conf: 0.92 })])
    expect(data.trend.at(-1)).toMatchObject({ key: '2026-11-29', tasks: 4, findings: 1 })
    expect(data.activity[0]).toMatchObject({ kind: 'detection', pointId: 1, to: '/detections?job_id=8&frame=0&level=3' })
  })

  it('reports failed feeds separately and offers demo data only when requested', async () => {
    feeds.stats.mockRejectedValue(new Error('offline'))
    feeds.detections.mockRejectedValue(new Error('offline'))
    const data = await loadScreenData()
    expect(data).toMatchObject({ mode: 'live', unavailable: ['stats', 'detections'], points: [],
      metrics: { detections: null, routes: 0, highRisk: null } })
    const demo = createDemoScreenData()
    expect(demo.mode).toBe('demo')
    expect(demo.categories.length).toBeGreaterThanOrEqual(4)
    expect(demo.points.length).toBeGreaterThanOrEqual(5)
    expect(demo.points.map(({ id }) => id)).toContain(demo.activity.find(({ kind }) => kind === 'detection').pointId)
  })
})
