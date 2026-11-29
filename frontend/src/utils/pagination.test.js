import { describe, expect, it } from 'vitest'

import { DEFAULT_PAGE_SIZE, normalizeListResponse } from './pagination'

describe('列表响应归一化', () => {
  it('分页信封转换为统一结构', () => {
    const result = normalizeListResponse({
      items: [{ id: 1 }, { id: 2 }], total: 42, page: 2, page_size: 20, pages: 3,
    })
    expect(result).toEqual({
      items: [{ id: 1 }, { id: 2 }], total: 42, page: 2, pageSize: 20, pages: 3, paginated: true,
    })
  })

  it('旧数组响应保持兼容', () => {
    const rows = [{ id: 1 }, { id: 2 }, { id: 3 }]
    const result = normalizeListResponse(rows)
    expect(result.items).toBe(rows)
    expect(result.total).toBe(3)
    expect(result.page).toBe(1)
    expect(result.paginated).toBe(false)
  })

  it('空列表与异常输入不会抛错', () => {
    expect(normalizeListResponse([])).toMatchObject({ items: [], total: 0, pages: 0 })
    expect(normalizeListResponse(null)).toMatchObject({ items: [], total: 0, paginated: true })
    expect(normalizeListResponse({ items: null, total: 0 }).items).toEqual([])
    expect(normalizeListResponse(undefined).pageSize).toBe(DEFAULT_PAGE_SIZE)
  })
})