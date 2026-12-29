import { describe, expect, it } from 'vitest'

import { normalizeWorkloadRows, sumWorkloadRows } from './workload'

describe('daily workload rows', () => {
  it('normalizes counts and totals without inventing invalid values', () => {
    const rows = normalizeWorkloadRows([
      { date: '2026-11-29', label: '11-29', completed_tasks: '2', images: 8, detections: null, orders: -1 },
      { date: '' },
    ])

    expect(rows).toEqual([
      { date: '2026-11-29', label: '11-29', completed_tasks: 2, images: 8, detections: 0, orders: 0, total: 10 },
    ])
    expect(sumWorkloadRows(rows)).toMatchObject({ completed_tasks: 2, images: 8, detections: 0, orders: 0, total: 10 })
    expect(sumWorkloadRows(normalizeWorkloadRows(null))).toMatchObject({ total: 0 })
  })
})
