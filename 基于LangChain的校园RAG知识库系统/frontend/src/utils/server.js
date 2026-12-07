// 后端地址解析：优先使用用户手动设置的地址，否则在已知地址中自动探测可用后端。
const STORAGE_KEY = 'rag_server_api_base'
const ENV_BASE = (import.meta.env.VITE_API_BASE_URL || '').trim()
const FALLBACK_ORIGINS = ['http://192.168.0.103:8004', 'http://10.66.117.114:8004']
const PROBE_TIMEOUT = 2500
const CACHE_TTL = 30000

let cachedBase = ''
let cachedAt = 0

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

async function probeStatus(origin, path) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), PROBE_TIMEOUT)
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

async function probeOrigin(origin) {
  // 优先使用轻量存活接口；旧版本后端没有该接口时回退到 /health
  const live = await probeStatus(origin, '/health/live')
  if (live >= 200 && live < 300) return true
  if (live === 404) {
    const legacy = await probeStatus(origin, '/health')
    return legacy >= 200 && legacy < 300
  }
  return false
}

export async function resolveApiBase() {
  const stored = getStoredApiBase()
  if (stored) {
    if (await probeOrigin(originOf(stored))) return stored
    localStorage.removeItem(STORAGE_KEY)
  }
  if (cachedBase && Date.now() - cachedAt < CACHE_TTL) return cachedBase

  const origins = candidateOrigins()
  const results = await Promise.all(origins.map(async (origin) => ((await probeOrigin(origin)) ? origin : '')))
  const hit = results.find(Boolean)
  cachedBase = hit ? `${hit}/api/v1` : ENV_BASE || `${origins[0] || 'http://127.0.0.1:8004'}/api/v1`
  cachedAt = Date.now()
  return cachedBase
}

export function resetApiBase() {
  cachedBase = ''
  cachedAt = 0
}

export async function saveServerOverride(input) {
  const apiBase = toApiBase(input)
  if (!apiBase) throw new Error('地址格式不正确')
  const origin = originOf(apiBase)
  if (!(await probeOrigin(origin))) {
    throw new Error('无法连接该地址，请确认后端已启动且手机与电脑在同一网络')
  }
  localStorage.setItem(STORAGE_KEY, apiBase)
  cachedBase = apiBase
  cachedAt = Date.now()
  return apiBase
}

export function clearServerOverride() {
  localStorage.removeItem(STORAGE_KEY)
  resetApiBase()
}
