import axios from 'axios'
import { ElMessage } from 'element-plus'

const request = axios.create({ baseURL: '/api', timeout: 20000 })

export function formatApiError(detail) {
  if (typeof detail === 'string') return detail
  if (detail && typeof detail === 'object') {
    const message = detail.message || detail.detail || '请求失败'
    const allowed = Array.isArray(detail.allowed_actions) ? detail.allowed_actions : []
    return allowed.length ? `${message}（允许：${allowed.join('、')}）` : message
  }
  return '请求失败'
}

// A list endpoint must exist even when it has no records. A 404 here is
// generally a frontend/backend version mismatch, not an empty result.
export function formatRequestError(err) {
  const path = err.config?.url?.split('?')[0]
  if (err.response?.status === 404 &&
      (path === '/reviews/submissions' || path === '/maintenance-manuals/candidates')) {
    return '当前后端未提供此接口，请更新或重启后端服务后重试。'
  }
  return formatApiError(err.response?.data?.detail || err.message)
}

// Retire pre-upgrade credentials without copying a different tab's identity.
for (const key of ['uav_access', 'uav_refresh', 'uav_user']) localStorage.removeItem(key)

export const tokenStore = {
  get: () => sessionStorage.getItem('uav_access') || '',
  set: (t) => sessionStorage.setItem('uav_access', t),
  getRefresh: () => sessionStorage.getItem('uav_refresh') || '',
  setRefresh: (t) => sessionStorage.setItem('uav_refresh', t),
  clear: () => {
    sessionStorage.removeItem('uav_access')
    sessionStorage.removeItem('uav_refresh')
    sessionStorage.removeItem('uav_user')
  },
}

request.interceptors.request.use((cfg) => {
  const t = tokenStore.get()
  if (t) cfg.headers.Authorization = `Bearer ${t}`
  return cfg
})

const refreshes = new Map()

request.interceptors.response.use(
  (res) => res.data,
  async (err) => {
    const status = err.response?.status
    const detail = formatRequestError(err)
    const cfg = err.config || {}

    // access 过期：用 refresh 换一对新令牌后重放一次
    const refresh = tokenStore.getRefresh()
    if (status === 401 && !cfg._retry && refresh && !cfg.url?.startsWith('/auth/login')
        && cfg.headers?.Authorization === `Bearer ${tokenStore.get()}`) {
      cfg._retry = true
      if (!refreshes.has(refresh)) {
        const pending = axios.post('/api/auth/refresh', { refresh_token: refresh }, { timeout: 20000 })
          .then(({ data }) => {
            if (tokenStore.getRefresh() !== refresh) throw new Error('会话已切换')
            tokenStore.set(data.access_token)
            tokenStore.setRefresh(data.refresh_token)
            return data.access_token
          })
          .catch((error) => {
            if (tokenStore.getRefresh() === refresh) {
              tokenStore.clear()
              location.href = '/login'
            }
            throw error
          })
          .finally(() => refreshes.delete(refresh))
        refreshes.set(refresh, pending)
      }
      const access = await refreshes.get(refresh)
      if (tokenStore.get() === access) return request(cfg)
    }
    if (status === 403) ElMessage.error(`无权限：${detail}`)
    else if (status && status >= 500) ElMessage.error(`服务异常：${detail}`)
    else if (status !== 401) ElMessage.error(detail)
    return Promise.reject(err)
  }
)

export default request
