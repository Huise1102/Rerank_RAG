import { defineStore } from 'pinia'
import { getRuntimeFrontendComponents } from '../api/frontendComponents'
import { getCached, queueCached } from '../utils/appCache'

const CACHE_NAME = 'components'
const CACHE_TTL = 10 * 60 * 1000

const MODE =
  import.meta.env.VITE_APP_MODE === 'mobile'
    ? 'mobile'
    : import.meta.env.VITE_APP_MODE === 'admin'
      ? 'admin'
      : 'user'

const FALLBACK = {
  citation_trace: true,
  retrieval_detail: true,
  decision_trace: true,
  answer_disclaimer: true,
  message_strategy: true,
  cache_badge: true,
  agent_status: true,
  qa_settings: true,
  agent_switch: true
}

let loadingPromise = null

function initialState() {
  const cached = getCached(CACHE_NAME)
  const cachedItems = cached?.data?.items
  return {
    mode: MODE,
    items: cachedItems ? { ...FALLBACK, ...cachedItems } : { ...FALLBACK },
    loaded: Boolean(cachedItems),
    loadedAt: cached?.t || 0,
    loading: false,
    error: ''
  }
}

export const useFrontendComponentsStore = defineStore('frontendComponents', {
  state: () => initialState(),
  getters: {
    isVisible: (state) => (key) => state.items[key] !== false
  },
  actions: {
    async ensureLoaded(force = false) {
      if (loadingPromise) {
        return loadingPromise
      }
      if (!force && this.loaded && Date.now() - this.loadedAt < CACHE_TTL) {
        return
      }
      this.loading = true
      loadingPromise = getRuntimeFrontendComponents(this.mode, { silent: true })
        .then((data) => {
          this.items = { ...FALLBACK, ...(data?.items || {}) }
          this.loaded = true
          this.loadedAt = Date.now()
          this.error = ''
          queueCached(CACHE_NAME, { items: data?.items || {} }, CACHE_TTL)
        })
        .catch(() => {
          if (!this.loaded) {
            this.items = { ...FALLBACK }
          }
          this.error = '前端组件配置加载失败，已按默认展示'
        })
        .finally(() => {
          this.loading = false
          loadingPromise = null
        })
      return loadingPromise
    },
    applyRuntimeItems(items) {
      this.items = { ...FALLBACK, ...(items || {}) }
      this.loaded = true
      this.loadedAt = Date.now()
      this.error = ''
      queueCached(CACHE_NAME, { items: items || {} }, CACHE_TTL)
    }
  }
})
