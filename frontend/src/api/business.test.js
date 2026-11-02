import { describe, expect, it, vi } from 'vitest'

const { post } = vi.hoisted(() => ({ post: vi.fn() }))
vi.mock('./request', () => ({ default: { get: vi.fn(), post, put: vi.fn(), delete: vi.fn() } }))

import { videoInspectionsApi } from './business'

describe('video API transport', () => {
  it('overrides the common 20 second timeout for large flight videos', () => {
    const form = new FormData()
    videoInspectionsApi.upload(form, vi.fn())
    expect(post.mock.calls[0][2].timeout).toBeGreaterThanOrEqual(30 * 60 * 1000)
  })
})
