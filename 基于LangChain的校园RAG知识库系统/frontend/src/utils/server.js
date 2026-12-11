// 后端地址解析：优先使用同步地址，后台再做可选探测。
// 业务请求不再为每个请求探测 /health/live，只有显式发现或用户保存时才探测。
const STORAGE_KEY = 'rag_server_api_base'
const SESSION_KEY = 'rag_session_api_base'
const ENV_BASE = (import.meta.env.VITE_API_BASE_URL || '').trim()
const FALLBACK_ORIGINS = ['http://192.168.0.103:8004', 'http://10.66.117.114:8004']
const PROBE_TIMEOUT = 800
const VALIDATE_TIMEOUT = 2500
const DISCOVERY_TTL = 10 * 60 * 1000

let discoveryPromise = null
let discoveredAt = 0

function parseAddress(input) {
  let value = String(input || '').trim()
  if (!value) return null
  if (!/^https?:\/\//i.test(value)) value = `http://${value}`
  let url
  try {
    url = new URL(value)
  } catch {
    return null
  }
  const isIp = /^\d{1,3}(\.\d{1,3}){3}$/.test(url.hostname)
  if (!url.port && isIp) url.port = '8004'
  return url
}

export function toApiBase(input) {
  const url = parseAddress(input)
  return url ? `${url.protocol}//${url.host}/api/v1` : ''
}

export function toOrigin(input) {
  const url = parseAddress(input)
  return url ? `${url.protocol}//${url.host}` : ''
}

function originOf(apiBase) {
  return String(apiBase || '').replace(/\/api\/v1\/?$/, '')
}

export function getStoredApiBase() {
  return localStorage.getItem(STORAGE_KEY) || ''
}

export function getServerLabel() {
  const stored = getStoredApiBase()
  return stored ? originOf(stored) : '自动检测'
}

function candidateOrigins() {
  const list = []
  if (ENV_BASE && ENV_BASE.startsWith('http')) list.push(toOrigin(ENV_BASE))
  if (typeof window !== 'undefined') {
    const { protocol, hostname } = window.location
    if ((protocol === 'http:' || protocol === 'https:') && hostname) {
      list.push(`${protocol}//${hostname}:8004`)
    }
  }
  list.push('http://127.0.0.1:8004')
  list.push(...FALLBACK_ORIGINS)
  return [...new Set(list.filter(Boolean))]
}

function sessionBase() {
  try {
    return sessionStorage.getItem(SESSION_KEY) || ''
  } catch {
    return ''
  }
}

function setSessionBase(base) {
  try {
    sessionStorage.setItem(SESSION_KEY, base)
  } catch {
    // ignore
  }
}

function clearSessionBase() {
  try {
    sessionStorage.removeItem(SESSION_KEY)
  } catch {
    // ignore
  }
}

async function probeStatus(origin, path, timeout = PROBE_TIMEOUT) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeout)
  try {
    const response = await fetch(`${origin}${path}`, {
      signal: controller.signal,
      cache: 'no-store'
    })
    return response.status
  } catch {
    return 0
  } finally {
    clearTimeout(timer)
  }
}

async function probeOrigin(origin, timeout = PROBE_TIMEOUT) {
  // 优先使用轻量存活接口；旧版本后端没有该接口时回退到 /health
  const live = await probeStatus(origin, '/health/live', timeout)
  if (live >= 200 && live < 300) return true
  if (live === 404) {
    const legacy = await probeStatus(origin, '/health', timeout)
    return legacy >= 200 && legacy < 300
  }
  return false
}

export function getApiBaseSync() {
  // 启动时显式指定的后端地址优先，避免浏览器残留的本地地址覆盖云端配置
  if (/^https?:\/\//i.test(ENV_BASE)) return ENV_BASE
  const stored = getStoredApiBase()
  if (stored) return stored
  const session = sessionBase()
  if (session) return session
  if (/^https?:\/\//i.test(ENV_BASE)) return ENV_BASE
  if (typeof window !== 'undefined') {
    if (ENV_BASE.startsWith('/')) return `${window.location.origin}${ENV_BASE}`
    return `${window.location.origin}/api/v1`
  }
  return ''
}

export async function discoverApiBase() {
  if (discoveryPromise) return discoveryPromise
  if (sessionBase() && Date.now() - discoveredAt < DISCOVERY_TTL) {
    return sessionBase()
  }
  discoveryPromise = (async () => {
    const origins = candidateOrigins()
    const attempts = origins.map(async (origin) => {
      if (await probeOrigin(origin, PROBE_TIMEOUT)) {
        return `${origin}/api/v1`
      }
      throw new Error('unreachable')
    })
    try {
      const base = await Promise.any(attempts)
      setSessionBase(base)
      discoveredAt = Date.now()
      return base
    } catch {
      return getApiBaseSync() || `${origins[0] || 'http://127.0.0.1:8004'}/api/v1`
    }
  })().finally(() => {
    discoveryPromise = null
  })
  return discoveryPromise
}

export async function resolveApiBase() {
  if (/^https?:\/\//i.test(ENV_BASE)) return ENV_BASE
  const stored = getStoredApiBase()
  if (stored) return stored
  const session = sessionBase()
  if (session) return session
  if (/^https?:\/\//i.test(ENV_BASE)) return ENV_BASE
  return discoverApiBase()
}

export function resetApiBase() {
  clearSessionBase()
  discoveredAt = 0
  discoveryPromise = null
}

export async function saveServerOverride(input) {
  const apiBase = toApiBase(input)
  if (!apiBase) throw new Error('地址格式不正确')
  const origin = originOf(apiBase)
  if (!(await probeOrigin(origin, VALIDATE_TIMEOUT))) {
    throw new Error('无法连接该地址，请确认后端已启动且手机与电脑在同一网络')
  }
  localStorage.setItem(STORAGE_KEY, apiBase)
  setSessionBase(apiBase)
  discoveredAt = Date.now()
  return apiBase
}

export function clearServerOverride() {
  localStorage.removeItem(STORAGE_KEY)
  resetApiBase()
}
