import { expect, it, vi } from 'vitest'
import { formatApiError, formatRequestError, tokenStore } from './request'

it('isolates all three identities and logout by browser tab', () => {
  const tabs = ['operator', 'reviewer', 'decision'].map(() => {
    const values = new Map()
    return { setItem: values.set.bind(values), removeItem: values.delete.bind(values), getItem: values.get.bind(values) }
  })
  try {
    tabs.forEach((tab, index) => {
      vi.stubGlobal('sessionStorage', tab)
      tokenStore.set('access-' + index)
      tokenStore.setRefresh('refresh-' + index)
    })
    tokenStore.clear()
    expect(tokenStore.get()).toBe('')
    tabs.slice(0, 2).forEach((tab, index) => {
      vi.stubGlobal('sessionStorage', tab)
      expect(tokenStore.get()).toBe('access-' + index)
      expect(tokenStore.getRefresh()).toBe('refresh-' + index)
    })
    expect(localStorage.getItem('uav_access')).toBeNull()
  } finally { vi.unstubAllGlobals() }
})

it('shows the state-machine message from structured 409 responses', () => {
  expect(formatApiError({ message: '任务状态已变化', allowed_actions: ['pause'] }))
    .toBe('任务状态已变化（允许：pause）')
})

it('distinguishes missing workflow list APIs from missing records', () => {
  const error = (url) => ({config: {url}, response: {status: 404, data: {detail: 'Not Found'}}})
  expect(formatRequestError(error('/reviews/submissions'))).toContain('重启后端服务')
  expect(formatRequestError(error('/maintenance-manuals/candidates'))).toContain('重启后端服务')
  expect(formatRequestError(error('/maintenance-manuals/123'))).toBe('Not Found')
})
