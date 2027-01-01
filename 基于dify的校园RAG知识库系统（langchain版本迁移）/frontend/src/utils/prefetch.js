import { listConversations, listMessages, listStrategies } from '../api/chat'
import { listVisibleKbs } from '../api/knowledge'
import { getCached, queueCached } from './appCache'
import { useFrontendComponentsStore } from '../stores/frontendComponents'

const CHAT_CONVERSATIONS = 'chat:conversations'
const CHAT_KBS = 'chat:kbs'
const CHAT_STRATEGIES = 'chat:strategies'
const KB_LIST = 'kb:list'

const TTL_CONVERSATIONS = 60 * 1000
const TTL_KBS = 5 * 60 * 1000
const TTL_STRATEGIES = 30 * 60 * 1000
const THROTTLE = 30 * 1000

let warmupPromise = null
let lastWarmupAt = 0

function currentMode() {
  return import.meta.env.VITE_APP_MODE === 'admin' ? 'admin' : 'user'
}

function onWifi() {
  const connection = navigator.connection
  return Boolean(connection && connection.type === 'wifi' && !connection.saveData)
}

function prefetchChunk(loader) {
  try {
    loader().catch(() => {})
  } catch {
    // ignore
  }
}

export async function prefetchKnowledge() {
  const cached = getCached(KB_LIST)
  if (cached && !cached.stale) {
    return cached.data
  }
  const kbs = await listVisibleKbs({ silent: true })
  queueCached(KB_LIST, kbs, TTL_KBS)
  queueCached(CHAT_KBS, kbs, TTL_KBS)
  return kbs
}

export async function prefetchChat() {
  const mode = currentMode()
  const activeId = getCached('chat:active-id')?.data
  const tasks = [
    listConversations(mode === 'admin' ? 'admin' : 'user', { silent: true }).then((list) => {
      queueCached(CHAT_CONVERSATIONS, list, TTL_CONVERSATIONS)
      return list
    }),
    listStrategies({ silent: true }).then((list) => {
      queueCached(CHAT_STRATEGIES, list, TTL_STRATEGIES)
      return list
    }),
    prefetchKnowledge()
  ]
  if (activeId && !getCached(`chat:messages:${activeId}`) && onWifi()) {
    tasks.push(
      listMessages(activeId, { silent: true }).then((data) => {
        const messages = Array.isArray(data?.messages) ? data.messages.slice(-30) : []
        queueCached(`chat:messages:${activeId}`, messages, 60 * 1000)
      })
    )
  }
  await Promise.allSettled(tasks)
}

export function warmup({ force = false } = {}) {
  if (warmupPromise) {
    return warmupPromise
  }
  if (!force && Date.now() - lastWarmupAt < THROTTLE) {
    return Promise.resolve()
  }
  const store = useFrontendComponentsStore()
  store.ensureLoaded(false).catch(() => {})
  if (import.meta.env.VITE_APP_MODE === 'mobile') {
    prefetchChunk(() => import('../views/Chat.vue'))
    prefetchChunk(() => import('../views/mobile/Knowledge.vue'))
  }
  warmupPromise = Promise.allSettled([prefetchChat(), prefetchKnowledge()]).finally(() => {
    warmupPromise = null
    lastWarmupAt = Date.now()
  })
  return warmupPromise
}
