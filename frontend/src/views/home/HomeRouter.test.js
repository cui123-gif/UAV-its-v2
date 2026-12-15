import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import HomeRouter from './HomeRouter.vue'

const { auth } = vi.hoisted(() => ({ auth: { role: 'viewer' } }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => auth }))

const stubs = {
  ReportScreen: { template: '<div>巡检态势大屏</div>' },
  RoleCockpit: { props: ['role'], template: '<div>{{ role }} 工作台</div>' },
}

describe('role-specific home page', () => {
  it('opens the inspection screen for the read-only role', async () => {
    auth.role = 'viewer'
    const wrapper = mount(HomeRouter, { global: { stubs } })
    await vi.waitFor(() => expect(wrapper.text()).toBe('巡检态势大屏'))
    wrapper.unmount()
  })

  it('keeps the role cockpit for operational roles', async () => {
    auth.role = 'operator'
    const wrapper = mount(HomeRouter, { global: { stubs } })
    await vi.waitFor(() => expect(wrapper.text()).toBe('operator 工作台'))
    wrapper.unmount()
  })
})
