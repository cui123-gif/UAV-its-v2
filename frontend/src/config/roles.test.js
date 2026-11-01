import { describe, expect, it } from 'vitest'

import { ROLE_PRESENTATIONS } from './roles'

describe('ROLE_PRESENTATIONS', () => {
  it('offers all five fixed roles without embedding credentials', () => {
    expect(ROLE_PRESENTATIONS.map((item) => item.key)).toEqual([
      'admin', 'operator', 'reviewer', 'decision', 'viewer',
    ])
    expect(JSON.stringify(ROLE_PRESENTATIONS)).not.toMatch(/password|Passw0rd|Admin@/i)
  })
})
