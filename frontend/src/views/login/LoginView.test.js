import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import LoginView from './LoginView.vue'
import { ROLE_PRESENTATIONS } from '@/config/roles'

const auth = {
  demoLoginEnabled: true,
  isLogin: false,
  loadCapabilities: vi.fn().mockResolvedValue(true),
  demoLogin: vi.fn().mockResolvedValue({ username: 'operator01', real_name: '张巡检' }),
  login: vi.fn(),
}
const replace = vi.fn()

vi.mock('@/stores/auth', () => ({ useAuthStore: () => auth }))
vi.mock('vue-router', () => ({ useRouter: () => ({ replace }) }))

const stubs = {
  'el-form': { template: '<form><slot /></form>', methods: { validate(cb) { cb(true) } } },
  'el-form-item': { template: '<label><slot /></label>' },
  'el-input': { props: ['modelValue'], template: '<input :value="modelValue" />' },
  'el-button': { template: '<button><slot /></button>' },
}

describe('enterprise role login', () => {
  beforeEach(() => vi.clearAllMocks())

  it('exposes a username selector and a separate dev one-click action without passwords', async () => {
    expect(ROLE_PRESENTATIONS.every((role) => role.username)).toBe(true)
    expect(ROLE_PRESENTATIONS.some((role) => Object.hasOwn(role, 'password'))).toBe(false)

    const wrapper = mount(LoginView, { global: { stubs } })
    await wrapper.vm.$nextTick()

    expect(wrapper.text()).toContain('企业安全接入')
    expect(wrapper.findAll('.role-login-card__use')).toHaveLength(5)
    expect(wrapper.findAll('.role-login-card__demo')).toHaveLength(5)

    await wrapper.findAll('.role-login-card__use')[1].trigger('click')
    expect(wrapper.find('input').element.value).toBe('operator01')
    expect(wrapper.html()).not.toContain('UavOps#2026!R4k')
  })
})
