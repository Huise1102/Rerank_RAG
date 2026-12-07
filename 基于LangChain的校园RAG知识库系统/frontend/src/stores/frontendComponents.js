import { defineStore } from 'pinia'
import { getRuntimeFrontendComponents } from '../api/frontendComponents'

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
  strategy_selector: true,
  agent_switch: true,
  kb_selector: true
}

export const useFrontendComponentsStore = defineStore('frontendComponents', {
  state: () => ({
    mode: MODE,
    items: { ...FALLBACK },
    loaded: false,
    loading: false,
    error: ''
  }),
  getters: {
    isVisible: (state) => (key) => state.items[key] !== false
  },
  actions: {
    async ensureLoaded(force = false) {
      if (this.loading) {
        return
      }
      if (this.loaded && !force) {
        return
      }
      this.loading = true
      try {
        const data = await getRuntimeFrontendComponents(this.mode)
        this.items = { ...FALLBACK, ...(data?.items || {}) }
        this.loaded = true
        this.error = ''
      } catch (error) {
        this.items = { ...FALLBACK }
        this.loaded = false
        this.error = '前端组件配置加载失败，已按默认展示'
      } finally {
        this.loading = false
      }
    },
    applyRuntimeItems(items) {
      this.items = { ...FALLBACK, ...(items || {}) }
      this.loaded = true
      this.error = ''
    }
  }
})
