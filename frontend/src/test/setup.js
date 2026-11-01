import { afterEach, vi } from 'vitest'
import { config } from '@vue/test-utils'

config.global.stubs = {
  transition: false,
  'router-link': true,
}

afterEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
})
