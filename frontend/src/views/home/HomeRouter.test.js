import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import HomeRouter from './HomeRouter.vue'

const { auth } = vi.hoisted(() => ({ auth: { role: 'viewer' } }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => auth }))

const stubs = {
  ViewerHome: { template: '<div>巡检动态查看</div>' },
  DecisionHome: { template: '<div>养护决策闭环</div>' },
  AdminHome: { template: '<div>系统管理</div>' },
  ReviewerHome: { template: '<div>结果复核</div>' },
  RoleCockpit: { props: ['role'], template: '<div>{{ role }} 工作台</div>' },
}

describe('role-specific home page', () => {
  it('opens the dynamic viewer home for the read-only role', async () => {
    auth.role = 'viewer'
    const wrapper = mount(HomeRouter, { global: { stubs } })
    await vi.waitFor(() => expect(wrapper.text()).toBe('巡检动态查看'))
    wrapper.unmount()
  })

  it('keeps the role cockpit for operational roles', async () => {
    auth.role = 'operator'
    const wrapper = mount(HomeRouter, { global: { stubs } })
    await vi.waitFor(() => expect(wrapper.text()).toBe('operator 工作台'))
    wrapper.unmount()
  })

  it('opens dedicated stages for review, decision and system governance', async () => {
    for (const [role, title] of [['reviewer', '结果复核'], ['decision', '养护决策闭环'], ['admin', '系统管理']]) {
      auth.role = role
      const wrapper = mount(HomeRouter, { global: { stubs } })
      await vi.waitFor(() => expect(wrapper.text()).toBe(title))
      wrapper.unmount()
    }
  })
})
