import axios from 'axios'
import { ElMessage } from 'element-plus'
import { getApiBaseSync, getStoredApiBase, resolveApiBase, resetApiBase } from '../utils/server'
import { clearAuth, loadToken, loadUser } from '../utils/authStorage'
import { clearCurrentUserCache } from '../utils/appCache'

const request = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  timeout: 60000
})

const inflightGets = new Map()

request.interceptors.request.use(async (config) => {
  const syncBase = getApiBaseSync()
  config.baseURL = syncBase || (await resolveApiBase())
  const token = loadToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

request.interceptors.response.use(
  (response) => response.data,
  (error) => {
    if (!error.response && !getStoredApiBase()) {
      resetApiBase()
    }
    const status = error.response?.status
    const detail = error.response?.data?.detail
    const isLoginRequest = String(error.config?.url || '').includes('/auth/login')
    const silent = Boolean(error.config?.silent)
    if (status === 401) {
      clearCurrentUserCache()
      clearAuth()
      if (window.location.pathname !== '/login') {
        window.location.href = '/login'
      }
    } else if (silent) {
      // 后台刷新失败时保留缓存，不打断用户
    } else if (isLoginRequest && (status === 403 || status === 429)) {
      // 登录页自行展示失败原因，避免重复提示
    } else if (status === 403) {
      ElMessage.error(detail || '无权限访问')
    } else if (detail) {
      ElMessage.error(String(detail).slice(0, 120))
    } else if (status !== undefined) {
      ElMessage.error(`请求失败，状态码 ${status}`)
    }
    return Promise.reject(error)
  }
)

export function dedupeGet(url, config = {}) {
  const user = loadUser()
  const key = `${getApiBaseSync()}|${user?.id || ''}|${url}|${JSON.stringify(config.params || {})}`
  const existing = inflightGets.get(key)
  if (existing) return existing
  const promise = request.get(url, config).finally(() => {
    inflightGets.delete(key)
  })
  inflightGets.set(key, promise)
  return promise
}

export default request
