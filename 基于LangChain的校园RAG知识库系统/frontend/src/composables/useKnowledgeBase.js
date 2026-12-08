import { computed, ref } from 'vue'
import {
  getVisibleKb,
  listVisibleKbDocuments,
  listVisibleKbs
} from '../api/knowledge'
import { getCached, queueCached } from '../utils/appCache'

const LIST_NAME = 'kb:list'
const ACTIVE_NAME = 'kb:active-id'
const LIST_TTL = 5 * 60 * 1000
const DETAIL_TTL = 10 * 60 * 1000
const DOCS_TTL = 10 * 60 * 1000
const DOC_LIMIT = 200

const VISIBILITY_LABELS = {
  public: '全校公开',
  department: '部门内部',
  departments: '指定部门',
  admin_only: '仅管理员'
}

const STRATEGY_LABELS = {
  clause: '条款优先',
  recursive: '递归长度',
  fixed: '固定长度'
}

export function visibilityLabel(value) {
  return VISIBILITY_LABELS[value] || value || '-'
}

export function strategyLabel(value) {
  return STRATEGY_LABELS[value] || value || '-'
}

export function formatDate(value) {
  if (!value) {
    return '-'
  }
  return String(value).replace('T', ' ').slice(0, 10)
}

export function formatDateTime(value) {
  if (!value) {
    return '-'
  }
  return String(value).replace('T', ' ').slice(0, 16)
}

export function formatSize(bytes) {
  const size = Number(bytes || 0)
  if (size <= 0) {
    return '-'
  }
  if (size < 1024) {
    return `${size} B`
  }
  if (size < 1024 * 1024) {
    return `${(size / 1024).toFixed(1)} KB`
  }
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

/**
 * 用户端知识库页面共用的数据逻辑。
 * 只调用用户可读接口，不包含任何新增、修改、删除操作。
 */
export function useKnowledgeBase() {
  const listEntry = getCached(LIST_NAME)
  const savedActive = getCached(ACTIVE_NAME)?.data ?? null
  const detailEntry = savedActive ? getCached(`kb:detail:${savedActive}`) : null
  const docsEntry = savedActive ? getCached(`kb:docs:${savedActive}`) : null
  const kbs = ref(Array.isArray(listEntry?.data) ? listEntry.data : [])
  const activeKbId = ref(savedActive)
  const detail = ref(detailEntry?.data || null)
  const documents = ref(Array.isArray(docsEntry?.data) ? docsEntry.data : [])
  const loading = ref(!listEntry?.data)
  const detailLoading = ref(false)
  const error = ref('')
  const previewVisible = ref(false)
  const previewDocument = ref(null)

  const activeKb = computed(
    () => kbs.value.find((item) => item.id === activeKbId.value) || null
  )

  let loadPromise = null
  let detailToken = 0

  function applyList(list, { cache = true } = {}) {
    kbs.value = Array.isArray(list) ? list : []
    if (cache) {
      queueCached(LIST_NAME, kbs.value, LIST_TTL)
    }
    if (!kbs.value.length) {
      activeKbId.value = null
      detail.value = null
      documents.value = []
      return
    }
    if (!kbs.value.some((item) => item.id === activeKbId.value)) {
      activeKbId.value = kbs.value[0].id
    }
    queueCached(ACTIVE_NAME, activeKbId.value, 24 * 60 * 60 * 1000)
  }

  async function selectKb(id, { silent = true } = {}) {
    if (!id) {
      activeKbId.value = null
      detail.value = null
      documents.value = []
      return
    }
    activeKbId.value = id
    queueCached(ACTIVE_NAME, id, 24 * 60 * 60 * 1000)
    const token = ++detailToken
    const cachedDetail = getCached(`kb:detail:${id}`)
    const cachedDocs = getCached(`kb:docs:${id}`)
    if (cachedDetail?.data) {
      detail.value = cachedDetail.data
    }
    if (Array.isArray(cachedDocs?.data)) {
      documents.value = cachedDocs.data
    }
    detailLoading.value = !cachedDetail?.data
    error.value = ''
    try {
      const [kbDetail, kbDocuments] = await Promise.all([
        getVisibleKb(id, { silent }),
        listVisibleKbDocuments(id, { silent })
      ])
      if (token !== detailToken || activeKbId.value !== id) {
        return
      }
      detail.value = kbDetail
      documents.value = Array.isArray(kbDocuments) ? kbDocuments : []
      queueCached(`kb:detail:${id}`, kbDetail, DETAIL_TTL)
      queueCached(`kb:docs:${id}`, documents.value.slice(0, DOC_LIMIT), DOCS_TTL)
    } catch {
      if (token === detailToken && activeKbId.value === id && !cachedDetail?.data) {
        detail.value = null
        documents.value = []
        error.value = '知识库详情加载失败，请稍后重试'
      }
    } finally {
      if (token === detailToken) {
        detailLoading.value = false
      }
    }
  }

  async function load({ silent = true, ifStale = false, maxAgeMs = LIST_TTL } = {}) {
    const cached = getCached(LIST_NAME)
    if (ifStale && cached && !cached.stale && cached.t && Date.now() - cached.t < maxAgeMs) {
      return
    }
    if (cached?.data?.length) {
      applyList(cached.data, { cache: false })
      loading.value = false
    } else {
      loading.value = true
    }
    if (loadPromise) {
      return loadPromise
    }
    loadPromise = (async () => {
      try {
        const list = await listVisibleKbs({ silent })
        applyList(list)
        const target = activeKbId.value || kbs.value[0]?.id
        if (target) {
          await selectKb(target, { silent })
        }
      } catch {
        if (!kbs.value.length) {
          error.value = '知识库目录加载失败，请稍后重试'
        }
      } finally {
        loading.value = false
        loadPromise = null
      }
    })()
    return loadPromise
  }

  function openPreview(document) {
    if (!document) {
      return
    }
    previewDocument.value = document
    previewVisible.value = true
  }

  return {
    kbs,
    activeKb,
    activeKbId,
    detail,
    documents,
    loading,
    detailLoading,
    error,
    previewVisible,
    previewDocument,
    load,
    selectKb,
    openPreview
  }
}
