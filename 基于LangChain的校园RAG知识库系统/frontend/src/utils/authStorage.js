// 登录态存储：移动端写入 localStorage 以便重启 App 后保持登录，其余端仍用会话级存储。
const TOKEN_KEY = 'rag_access_token'
const USER_KEY = 'rag_auth_user'
const persistent = import.meta.env.VITE_APP_MODE === 'mobile'

function storage() {
  return persistent ? localStorage : sessionStorage
}

export function loadToken() {
  migrateLegacy()
  return storage().getItem(TOKEN_KEY) || ''
}

export function loadUser() {
  try {
    return JSON.parse(storage().getItem(USER_KEY) || 'null')
  } catch {
    return null
  }
}

export function saveAuth(token, user) {
  storage().setItem(TOKEN_KEY, token)
  storage().setItem(USER_KEY, JSON.stringify(user))
}

export function saveUser(user) {
  storage().setItem(USER_KEY, JSON.stringify(user))
}

export function clearAuth() {
  storage().removeItem(TOKEN_KEY)
  storage().removeItem(USER_KEY)
  // 清理旧版本使用的键，避免残留
  localStorage.removeItem('token')
  localStorage.removeItem('user')
  sessionStorage.removeItem('token')
  sessionStorage.removeItem('user')
  sessionStorage.removeItem(TOKEN_KEY)
  sessionStorage.removeItem(USER_KEY)
}

function migrateLegacy() {
  if (!persistent) return
  if (localStorage.getItem(TOKEN_KEY)) return
  const token = sessionStorage.getItem('token')
  if (!token) return
  localStorage.setItem(TOKEN_KEY, token)
  const user = sessionStorage.getItem('user')
  if (user) localStorage.setItem(USER_KEY, user)
  sessionStorage.removeItem('token')
  sessionStorage.removeItem('user')
}
