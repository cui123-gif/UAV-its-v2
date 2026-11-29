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

export const tokenStore = {
  get: () => localStorage.getItem('uav_access') || '',
  set: (t) => localStorage.setItem('uav_access', t),
  getRefresh: () => localStorage.getItem('uav_refresh') || '',
  setRefresh: (t) => localStorage.setItem('uav_refresh', t),
  clear: () => {
    localStorage.removeItem('uav_access')
    localStorage.removeItem('uav_refresh')
    localStorage.removeItem('uav_user')
  },
}

request.interceptors.request.use((cfg) => {
  const t = tokenStore.get()
  if (t) cfg.headers.Authorization = `Bearer ${t}`
  return cfg
})

let refreshing = false
let waiters = []

request.interceptors.response.use(
  (res) => res.data,
  async (err) => {
    const status = err.response?.status
    const detail = formatApiError(err.response?.data?.detail || err.message)
    const cfg = err.config || {}

    // access 过期：用 refresh 换一对新令牌后重放一次
    if (status === 401 && !cfg._retry && tokenStore.getRefresh()) {
      cfg._retry = true
      if (refreshing) {
        await new Promise((r) => waiters.push(r))
        return request(cfg)
      }
      refreshing = true
      try {
        const data = await axios.post('/api/auth/refresh', {
          refresh_token: tokenStore.getRefresh(),
        })
        tokenStore.set(data.data.access_token)
        tokenStore.setRefresh(data.data.refresh_token)
        waiters.forEach((r) => r())
        waiters = []
        return request(cfg)
      } catch (e) {
        tokenStore.clear()
        location.href = '/login'
        return Promise.reject(e)
      } finally {
        refreshing = false
      }
    }
    if (status === 403) ElMessage.error(`无权限：${detail}`)
    else if (status && status >= 500) ElMessage.error(`服务异常：${detail}`)
    else if (status !== 401) ElMessage.error(detail)
    return Promise.reject(err)
  }
)

export default request
