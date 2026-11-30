import { defineStore } from 'pinia'
import { getMe } from '../api/auth'
import { clearAuth, loadToken, loadUser, saveAuth, saveUser } from '../utils/authStorage'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: loadToken(),
    user: loadUser()
  }),
  getters: {
    isAdmin: (state) => state.user?.role === 'admin',
    displayName: (state) => state.user?.display_name || state.user?.username || ''
  },
  actions: {
    setAuth(token, user) {
      this.token = token
      this.user = user
      saveAuth(token, user)
    },
    clear() {
      this.token = ''
      this.user = null
      clearAuth()
    },
    async refresh() {
      const user = await getMe()
      this.user = user
      saveUser(user)
      return user
    }
  }
})
