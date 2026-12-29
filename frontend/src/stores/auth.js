import { defineStore } from 'pinia'
import { authApi, metaApi, tokenStore } from '@/api'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    user: JSON.parse(sessionStorage.getItem('uav_user') || 'null'),
    perms: [],
    dict: { categories: [], levels: [], roles: [] },
    demoLoginEnabled: false,
  }),
  getters: {
    isLogin: (s) => !!s.user,
    role: (s) => s.user?.role || '',
    roleName: (s) => s.user?.role_name || '',
    can: (s) => (perm) => s.perms.includes(perm),
  },
  actions: {
    async login(username, password) {
      const data = await authApi.login({ username, password })
      tokenStore.set(data.access_token)
      tokenStore.setRefresh(data.refresh_token)
      await this.loadMe()
      return this.user
    },
    async demoLogin(role) {
      const data = await authApi.demoLogin(role)
      tokenStore.set(data.access_token)
      tokenStore.setRefresh(data.refresh_token)
      await this.loadMe()
      return this.user
    },
    async loadCapabilities() {
      try {
        const health = await authApi.health()
        this.demoLoginEnabled = health.capabilities?.demo_login === true
      } catch {
        this.demoLoginEnabled = false
      }
      return this.demoLoginEnabled
    },
    async loadMe() {
      const me = await authApi.me()
      // 初始密码未修改时后端仅放行 recovery 接口，权限接口会返回 403，
      // 此时先落地用户信息，由 MainLayout 弹窗强制改密，改完后再拉权限。
      if (me.must_change_password) {
        this.user = me
        this.perms = []
        sessionStorage.setItem('uav_user', JSON.stringify(this.user))
        return this.user
      }
      const perms = await metaApi.myPerms()
      this.user = { ...me, role_name: perms.role_name }
      this.perms = perms.perms
      sessionStorage.setItem('uav_user', JSON.stringify(this.user))
      return this.user
    },
    async loadDict() {
      const [categories, levels, roles] = await Promise.all([
        metaApi.categories(),
        metaApi.levels(),
        metaApi.roles(),
      ])
      this.dict = { categories, levels, roles }
    },
    logout() {
      const refresh = tokenStore.getRefresh()
      if (refresh) authApi.logout({ refresh_token: refresh }).catch(() => {})
      tokenStore.clear()
      this.user = null
      this.perms = []
    },
  },
})
