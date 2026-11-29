import { expect, it } from 'vitest'
import { formatApiError } from './request'

it('shows the state-machine message from structured 409 responses', () => {
  expect(formatApiError({ message: '任务状态已变化', allowed_actions: ['pause'] }))
    .toBe('任务状态已变化（允许：pause）')
})
