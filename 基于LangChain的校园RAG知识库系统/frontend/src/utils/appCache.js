import { loadUser } from './authStorage'
import { getStoredApiBase } from './server'

const PREFIX = 'ragcache:v1'
const MAX_BYTES = 1.5 * 1024 * 1024
const ITEM_LIMIT = 400 * 1024

function currentMode() {
  return import.meta.env.VITE_APP_MODE || 'user'
}

function currentUserId() {
  const user = loadUser()
  return user?.id ?? null
}

function normalizeOrigin(value) {
  return String(value || '').replace(/\/api\/v1\/?$/, '')
}

function currentOrigin() {
  const stored = getStoredApiBase()
  if (stored) return normalizeOrigin(stored)
  const env = (import.meta.env.VITE_API_BASE_URL || '').trim()
  if (/^https?:\/\//i.test(env)) return normalizeOrigin(env)
  if (typeof window !== 'undefined') return window.location.origin
  return ''
}

function prefixFor(userId = currentUserId()) {
  if (!userId) return ''
  return `${PREFIX}:${currentMode()}:${userId}:${currentOrigin()}:`
}

function idle(fn) {
  if (typeof window !== 'undefined' && 'requestIdleCallback' in window) {
    window.requestIdleCallback(fn, { timeout: 1000 })
    return
  }
  setTimeout(fn, 0)
}

function prune(prefix) {
  const keys = []
  let total = 0
  for (let index = 0; index < localStorage.length; index += 1) {
    const key = localStorage.key(index)
    if (!key || !key.startsWith(prefix)) continue
    const raw = localStorage.getItem(key) || ''
    const size = key.length + raw.length
    let time = 0
    let expired = false
    try {
      const entry = JSON.parse(raw)
      time = Number(entry?.t) || 0
      expired = typeof entry?.e === 'number' && Date.now() > entry.e
    } catch {
      expired = true
    }
    keys.push({ key, size, time, expired })
    total += size
  }
  keys.sort((a, b) => Number(b.expired) - Number(a.expired) || a.time - b.time)
  for (const item of keys) {
    if (total <= MAX_BYTES) break
    localStorage.removeItem(item.key)
    total -= item.size
  }
}

export function getCached(name) {
  const prefix = prefixFor()
  if (!prefix) return null
  try {
    const raw = localStorage.getItem(prefix + name)
    if (!raw) return null
    const entry = JSON.parse(raw)
    if (!entry || typeof entry.t !== 'number') return null
    return {
      data: entry.d,
      t: entry.t,
      stale: typeof entry.e === 'number' && Date.now() > entry.e
    }
  } catch {
    return null
  }
}

export function getFreshCached(name) {
  const entry = getCached(name)
  return entry && !entry.stale ? entry.data : null
}

export function setCached(name, data, ttlMs) {
  const prefix = prefixFor()
  if (!prefix || data === undefined) return
  let raw
  try {
    raw = JSON.stringify({
      t: Date.now(),
      e: Date.now() + Math.max(0, Number(ttlMs) || 0),
      d: data
    })
  } catch {
    return
  }
  if (raw.length > ITEM_LIMIT) return
  try {
    localStorage.setItem(prefix + name, raw)
    prune(prefix)
  } catch {
    // 本地存储已满或不可用时，放弃本次缓存，不影响页面
  }
}

export function queueCached(name, data, ttlMs) {
  idle(() => setCached(name, data, ttlMs))
}

export function removeCached(name) {
  const prefix = prefixFor()
  if (!prefix) return
  try {
    localStorage.removeItem(prefix + name)
  } catch {
    // ignore
  }
}

export function clearUserCache(userId = currentUserId()) {
  if (!userId) return
  const marker = `:${userId}:`
  try {
    for (let index = localStorage.length - 1; index >= 0; index -= 1) {
      const key = localStorage.key(index)
      if (key && key.startsWith(PREFIX) && key.includes(marker)) {
        localStorage.removeItem(key)
      }
    }
  } catch {
    // ignore
  }
}

export function clearCurrentUserCache() {
  clearUserCache()
}
