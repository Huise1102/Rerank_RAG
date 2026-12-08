<template>
  <div class="chat-layout">
    <aside class="conversation-panel" :class="{ 'mobile-open': mobilePanelOpen }">
      <div class="conversation-header">
        <el-button type="primary" style="width: 100%" @click="newConversation">新建会话</el-button>
      </div>
      <div class="conversation-list">
        <div
          v-for="item in conversations"
          :key="item.id"
          class="conversation-item"
          :class="{ active: item.id === activeId }"
          @click="openConversation(item.id)"
        >
          <span style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap">{{ item.title }}</span>
          <el-icon @click.stop="removeConversation(item)"><Delete /></el-icon>
        </div>
        <div v-if="conversations.length === 0" class="muted" style="padding: 12px">暂无历史会话</div>
      </div>
    </aside>
    <div v-if="mobilePanelOpen" class="mobile-overlay" @click="mobilePanelOpen = false" />

    <section class="chat-main">
      <div class="mobile-chat-header">
        <button class="chat-icon-btn" type="button" aria-label="返回首页" @click="goHome">
          <el-icon :size="20"><ArrowLeft /></el-icon>
        </button>
        <div class="chat-title">{{ activeTitle }}</div>
        <div class="chat-header-actions">
          <button class="chat-icon-btn" type="button" aria-label="历史会话" @click="mobilePanelOpen = true">
            <el-icon :size="19"><Clock /></el-icon>
          </button>
          <button
            v-if="componentSettings.isVisible('qa_settings')"
            class="chat-icon-btn"
            type="button"
            aria-label="问答设置"
            @click="filterDrawer = true"
          >
            <el-icon :size="19"><Filter /></el-icon>
          </button>
          <button class="chat-icon-btn" type="button" aria-label="新对话" @click="newConversation">
            <el-icon :size="19"><Plus /></el-icon>
          </button>
        </div>
      </div>
      <div class="chat-toolbar">
        <el-button class="mobile-only" link @click="mobilePanelOpen = true">会话</el-button>
        <div class="toolbar-filters">
          <el-select
            v-if="componentSettings.isVisible('qa_settings')"
            v-model="kbId"
            placeholder="全部知识库（自动）"
            clearable
            style="width: 220px"
            :disabled="sending"
            @change="onKbChange"
          >
            <el-option v-for="kb in kbList" :key="kb.id" :label="kb.name" :value="kb.id" />
          </el-select>
          <el-select
            v-if="componentSettings.isVisible('qa_settings')"
            v-model="strategyId"
            placeholder="问答策略"
            style="width: 180px"
            :disabled="sending"
          >
            <el-option v-for="item in strategies" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
          <el-tag
            v-if="componentSettings.isVisible('qa_settings') && currentStrategy"
            type="info"
          >
            {{ currentStrategy.description }}
          </el-tag>
          <span v-if="kbList.length === 0" class="muted">暂无可用的已发布知识库，请联系管理员</span>
        </div>

        <el-button
          v-if="componentSettings.isVisible('retrieval_detail')"
          link
          style="margin-left: auto"
          @click="toggleDetail"
        >
          {{ detailVisible ? '收起检索详情' : '检索详情' }}
        </el-button>
      </div>

      <div ref="messageListRef" class="message-list" @scroll="onMessageScroll">
        <div v-if="messages.length === 0" class="empty-hint">
          <div class="empty-logo">校</div>
          <p class="empty-title">你好，我是校问</p>
          <p class="muted">校内制度、办事流程，都可以问我，回答会标注出处</p>
        </div>
        <button v-if="hasEarlier" class="load-earlier" type="button" @click="loadEarlier">
          加载更早的消息
        </button>
        <div
          v-for="{ message, index } in visibleMessages"
          :key="message.uid || message.id || index"
          class="message"
          :class="message.role"
        >
          <div v-if="message.role === 'assistant'" class="message-role">
            <span>回答</span>
            <el-tag v-if="message.mode === 'deep'" size="small" type="warning">智能问答</el-tag>
            <el-tag v-if="componentSettings.isVisible('cache_badge') && message.cached" size="small" type="success">热点缓存</el-tag>
            <span v-if="componentSettings.isVisible('agent_status') && message.agentStatus" class="muted agent-status">{{ message.agentStatus }}</span>
          </div>
          <div class="bubble" :class="message.role === 'assistant' ? 'bubble-assistant' : 'bubble-user'">
            <template v-if="message.role === 'assistant'">
              <AnswerContent
                :content="message.content"
                :citations="message.citations || []"
                :pre-rendered="message.html"
                @cite="(indices) => focusCitation(index, indices)"
              />
              <span v-if="message.streaming" class="streaming-cursor">▋</span>
            </template>
            <div v-else class="user-text">{{ message.content }}</div>
            <div
              v-if="
                componentSettings.isVisible('citation_trace') &&
                message.showCitations &&
                message.citations &&
                message.citations.length
              "
              class="citation-list"
            >
              <div
                v-for="(cite, citeIndex) in message.citations"
                :id="`cite-${index}-${cite.index}`"
                :key="cite.index"
                class="citation-card citation-clickable"
                @click="handleCitationClick(cite, message.citations, citeIndex)"
              >
                <div class="citation-head">
                  <span class="citation-index">[{{ cite.index }}]</span>
                  <span>{{ cite.doc_title || cite.filename }}</span>
                  <el-tag v-if="cite.version_label" size="small" type="info">{{ cite.version_label }}</el-tag>
                  <span v-if="cite.page" class="citation-page">第 {{ cite.page }} 页</span>
                </div>
                <div class="citation-meta">
                  <span v-if="cite.article_no">{{ cite.article_no }}</span>
                  <span v-if="cite.effective_date">生效 {{ cite.effective_date }}</span>
                  <span v-if="cite.department">{{ cite.department }}</span>
                </div>
                <div class="citation-text">{{ cite.text || cite.snippet }}</div>
              </div>
            </div>
            <div
              v-if="
                componentSettings.isVisible('answer_disclaimer') &&
                message.role === 'assistant' &&
                !message.streaming
              "
              class="answer-disclaimer"
            >
              {{ message.disclaimer || disclaimerText }}
            </div>
            <div
              v-if="
                componentSettings.isVisible('message_strategy') &&
                message.role === 'assistant' &&
                message.strategy &&
                message.mode !== 'deep'
              "
              class="message-strategy"
            >
              策略：{{ message.strategy }}
            </div>
            <div v-if="message.role === 'assistant' && !message.streaming" class="message-actions">
              <el-button
                v-if="
                  componentSettings.isVisible('citation_trace') &&
                  message.citations &&
                  message.citations.length
                "
                link
                size="small"
                @click="toggleCitations(message)"
              >
                {{ message.showCitations ? '收起引用溯源' : `引用溯源 (${message.citations.length})` }}
              </el-button>
              <el-button v-if="message.id" link size="small" @click="submitFeedback(message)">反馈</el-button>
              <el-button
                v-if="message.id && message.transfer_required"
                link
                type="warning"
                size="small"
                @click="transferToHuman(message)"
              >
                转人工
              </el-button>
              <el-button
                v-if="componentSettings.isVisible('retrieval_detail') && message.id"
                link
                size="small"
                @click="showRetrieval(message)"
              >
                检索详情
              </el-button>
              <el-button
                v-if="
                  componentSettings.isVisible('decision_trace') &&
                  message.trace &&
                  message.trace.length
                "
                link
                size="small"
                @click="openTrace(message)"
              >
                决策轨迹
              </el-button>
            </div>
          </div>
        </div>
        <el-button
          v-if="showBackToBottom"
          class="back-to-bottom"
          circle
          @click="scrollToBottom(true)"
        >
          回到底部
        </el-button>
      </div>

      <div class="chat-input">
        <div class="composer">
          <el-input
            v-model="input"
            type="textarea"
            :autosize="{ minRows: isMobile ? 1 : 2, maxRows: 6 }"
            maxlength="2000"
            show-word-limit
            placeholder="给校问发送消息"
            :disabled="sending"
            @keydown.enter="handleEnter"
          />
          <div class="composer-bar">
            <div class="composer-chips">
              <button
                v-if="deepAvailable && componentSettings.isVisible('agent_switch')"
                class="composer-chip"
                :class="{ active: deepMode }"
                type="button"
                :disabled="sending"
                @click="deepMode = !deepMode"
              >
                <el-icon :size="15"><Cpu /></el-icon>
                <span>智能问答</span>
              </button>
              <button class="composer-chip" type="button" @click="openGeneralFeedback">
                <el-icon :size="15"><Warning /></el-icon>
                <span>疑难反馈</span>
              </button>
            </div>
            <div class="composer-actions">
              <button
                class="composer-mic"
                :class="{ recording }"
                type="button"
                :disabled="sending || transcribing"
                :aria-label="recording ? '停止录音' : '语音输入'"
                :title="transcribing ? '正在识别…' : recording ? '点击停止' : '语音输入'"
                @click="toggleRecording"
              >
                <el-icon :size="18">
                  <Loading v-if="transcribing" class="is-loading" />
                  <Microphone v-else />
                </el-icon>
              </button>
              <button v-if="sending" class="composer-stop" type="button" @click="stopGeneration">停止</button>
              <button
                class="composer-send"
                type="button"
                aria-label="发送"
                :disabled="sending || !input.trim()"
                @click="send"
              >
                <el-icon :size="18"><Promotion /></el-icon>
              </button>
            </div>
          </div>
        </div>
      </div>
    </section>

    <aside v-if="componentSettings.isVisible('retrieval_detail') && detailVisible" class="detail-panel">
      <div class="detail-head">
        <span>检索详情</span>
        <el-button link @click="detailVisible = false">关闭</el-button>
      </div>
      <div class="detail-body">
        <template v-if="detail">
          <div class="detail-strategy">{{ detail.strategy }}</div>
          <el-descriptions :column="1" border size="small">
            <el-descriptions-item label="向量召回">{{ detail.vector_hits }}</el-descriptions-item>
            <el-descriptions-item label="关键词召回">{{ detail.bm25_hits }}</el-descriptions-item>
            <el-descriptions-item label="融合召回">{{ detail.fused_hits }}</el-descriptions-item>
            <el-descriptions-item label="精排数量">{{ detail.reranked_hits }}</el-descriptions-item>
            <el-descriptions-item label="是否精排">{{ detail.rerank ? '是' : '否' }}</el-descriptions-item>
            <el-descriptions-item label="问答模式">
              {{ detail.mode === 'deep' ? '智能问答' : '快速问答' }}
            </el-descriptions-item>
            <el-descriptions-item label="缓存命中">{{ detail.cache?.hit ? '是' : '否' }}</el-descriptions-item>
            <el-descriptions-item v-if="detail.cache?.hit" label="缓存匹配">
              {{
                detail.cache?.match_type === 'semantic'
                  ? `语义相似 ${(detail.cache.similarity * 100).toFixed(1)}%`
                  : '精确命中'
              }}
            </el-descriptions-item>
            <el-descriptions-item label="耗时">{{ detail.duration_ms }} 毫秒</el-descriptions-item>
            <el-descriptions-item label="角色">{{ detail.role || '-' }}</el-descriptions-item>
            <el-descriptions-item label="可见范围">{{ detail.visibility_scope || '-' }}</el-descriptions-item>
            <el-descriptions-item label="命中版本">
              {{ (detail.versions || []).join('、') || '-' }}
            </el-descriptions-item>
          </el-descriptions>
          <div class="detail-sub">召回文档</div>
          <div v-for="doc in detail.documents" :key="doc.index" class="citation-card" style="margin-bottom: 8px">
            [{{ doc.index }}] {{ doc.filename }}<span v-if="doc.article_no"> {{ doc.article_no }}</span
            ><span v-if="doc.version_label">（{{ doc.version_label }}）</span
            ><span v-if="doc.page"> 第 {{ doc.page }} 页</span>
            <div style="margin-top: 4px">{{ doc.preview }}</div>
          </div>
          <div v-if="!detail.documents || detail.documents.length === 0" class="muted">本次未召回文档</div>
        </template>
        <div v-else class="muted detail-empty">
          点击回答下方的「检索详情」查看该次回答的召回过程
        </div>
      </div>
    </aside>

    <CitationSourceDialog
      v-if="citationSourceVisible"
      v-model="citationSourceVisible"
      :citation="citationSource"
      :citations="citationSourceList"
      :citation-index="citationSourceIndex"
      :mobile="isMobile"
      @update:citation-index="navigateCitation"
    />

    <el-drawer
      v-if="componentSettings.isVisible('decision_trace')"
      v-model="traceDrawer"
      title="决策轨迹"
      direction="rtl"
      size="420px"
    >
      <DecisionTrace v-if="traceMessage" :trace="traceMessage.trace" :rounds="traceMessage.rounds" />
    </el-drawer>

    <el-drawer v-model="filterDrawer" title="问答设置" direction="btt" size="50%">
      <div class="filter-panel">
        <div v-if="componentSettings.isVisible('qa_settings')" class="filter-field">
          <div class="filter-label">知识库</div>
          <el-select
            v-model="kbId"
            placeholder="全部知识库（自动）"
            clearable
            style="width: 100%"
            :disabled="sending"
            @change="onKbChange"
          >
            <el-option v-for="kb in kbList" :key="kb.id" :label="kb.name" :value="kb.id" />
          </el-select>
        </div>
        <div v-if="componentSettings.isVisible('qa_settings')" class="filter-field">
          <div class="filter-label">问答策略</div>
          <el-select v-model="strategyId" placeholder="问答策略" style="width: 100%" :disabled="sending">
            <el-option v-for="item in strategies" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </div>
      </div>
      <el-button type="primary" style="width: 100%; margin-top: 12px" @click="filterDrawer = false">
        完成
      </el-button>
    </el-drawer>

    <FeedbackDialog
      v-if="feedbackVisible"
      v-model="feedbackVisible"
      :message-id="feedbackTarget?.id || null"
      :conversation-id="activeId"
      :question="feedbackQuestion"
      @submitted="onFeedbackSubmitted"
    />
  </div>
</template>

<script setup>
import {
  computed,
  defineAsyncComponent,
  nextTick,
  onActivated,
  onMounted,
  onUnmounted,
  reactive,
  ref,
  shallowRef,
  watch
} from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Delete, Filter } from '@element-plus/icons-vue'
import {
  ArrowLeft,
  Clock,
  Cpu,
  Loading,
  Microphone,
  Plus,
  Promotion,
  Warning
} from '@element-plus/icons-vue'
import {
  createConversation,
  deleteConversation,
  getChatCapabilities,
  getRetrievalDetail,
  listConversations,
  listKnowledgeBases,
  listMessages,
  listStrategies,
  transcribeAudio
} from '../api/chat'
import AnswerContent from '../components/AnswerContent.vue'
import { submitTransfer } from '../api/feedback'
import { getApiBaseSync, getStoredApiBase, resetApiBase } from '../utils/server'
import { loadToken } from '../utils/authStorage'
import { getCached, queueCached, removeCached } from '../utils/appCache'
import { peekAnswerHtml, renderAnswerHtml } from '../utils/answerHtml'
import { useFrontendComponentsStore } from '../stores/frontendComponents'

const CitationSourceDialog = defineAsyncComponent(
  () => import('../components/CitationSourceDialog.vue')
)
const DecisionTrace = defineAsyncComponent(() => import('../components/DecisionTrace.vue'))
const FeedbackDialog = defineAsyncComponent(() => import('../components/FeedbackDialog.vue'))

const adminMode = import.meta.env.VITE_APP_MODE === 'admin'
const appKey = adminMode ? 'admin' : 'user'
const componentSettings = useFrontendComponentsStore()
let componentRefreshTimer = null

function refreshComponentSettings() {
  componentSettings.ensureLoaded(false).catch(() => {})
}

function handleVisibilityChange() {
  if (!document.hidden) {
    refreshComponentSettings()
  }
}
const route = useRoute()
const router = useRouter()
const disclaimerText = '本回答由系统根据知识库自动生成，仅供参考，具体以正式文件为准。'

const conversations = shallowRef([])
const messages = ref([])
const kbList = shallowRef([])
const strategies = shallowRef([])
const kbId = ref(null)
const strategyId = ref(null)
const activeId = ref(null)
const input = ref('')
const sending = ref(false)
const messageListRef = ref(null)
const feedbackVisible = ref(false)
const feedbackTarget = ref(null)
const feedbackQuestion = ref('')
const detailVisible = ref(false)
const detail = ref(null)
const stickToBottom = ref(true)
const showBackToBottom = ref(false)
const mobilePanelOpen = ref(false)
const filterDrawer = ref(false)
const isMobile = ref(false)
const citationSourceVisible = ref(false)
const citationSource = ref(null)
const citationSourceList = ref([])
const citationSourceIndex = ref(0)
const abortController = ref(null)
const deepMode = ref(false)
const deepAvailable = ref(false)
const deepKbId = ref(null)
const traceDrawer = ref(false)
const traceMessage = ref(null)
const recording = ref(false)
const transcribing = ref(false)
let mediaRecorder = null
let recordChunks = []
let recordTimer = null
let voiceDisposed = false
const MAX_RECORD_MS = 60000

const CACHE_CONVERSATIONS = 'chat:conversations'
const CACHE_ACTIVE_ID = 'chat:active-id'
const CACHE_KBS = 'chat:kbs'
const CACHE_STRATEGIES = 'chat:strategies'
const CACHE_KB_ID = 'chat:kb-id'
const CACHE_CAPABILITIES = 'chat:capabilities'
const TTL_CONVERSATIONS = 60 * 1000
const TTL_KBS = 5 * 60 * 1000
const TTL_STRATEGIES = 30 * 60 * 1000
const TTL_CAPABILITIES = 10 * 60 * 1000
const TTL_DEEP_KB = 24 * 60 * 60 * 1000
const MESSAGE_LIMIT = 30
const VISIBLE_PAGE = 20

if (typeof performance !== 'undefined') {
  performance.mark('chat:setup-start')
}

const cachedConversations = getCached(CACHE_CONVERSATIONS)
if (Array.isArray(cachedConversations?.data)) {
  conversations.value = cachedConversations.data
}
const cachedKbs = getCached(CACHE_KBS)
if (Array.isArray(cachedKbs?.data)) {
  kbList.value = cachedKbs.data
}
const cachedStrategies = getCached(CACHE_STRATEGIES)
if (Array.isArray(cachedStrategies?.data)) {
  strategies.value = cachedStrategies.data
}
const cachedKbId = getCached(CACHE_KB_ID)
if (cachedKbId?.data !== undefined) {
  kbId.value = cachedKbId.data
}
const cachedCapabilities = getCached(CACHE_CAPABILITIES)
if (cachedCapabilities?.data) {
  deepAvailable.value = Boolean(cachedCapabilities.data.deepAvailable)
  deepKbId.value = cachedCapabilities.data.deepKbId || null
}
const cachedActiveId = getCached(CACHE_ACTIVE_ID)
if (cachedActiveId?.data !== undefined) {
  activeId.value = cachedActiveId.data
}
if (activeId.value) {
  const cachedMessages = getCached(`chat:messages:${activeId.value}`)
  if (Array.isArray(cachedMessages?.data)) {
    messages.value = cachedMessages.data.map(normalizeCachedMessage)
  }
}
if (!strategyId.value) {
  const preferred = strategies.value.find((item) => item.is_default) || strategies.value[0]
  if (preferred) {
    strategyId.value = preferred.id
  }
}

const visibleCount = ref(VISIBLE_PAGE)
const visibleMessages = computed(() => {
  const total = messages.value.length
  const start = Math.max(0, total - visibleCount.value)
  return messages.value.slice(start).map((message, offset) => ({
    message,
    index: start + offset
  }))
})
const hasEarlier = computed(() => messages.value.length > visibleCount.value)

function normalizeCachedMessage(item, index) {
  return {
    id: item.id ?? null,
    uid: item.uid || item.id || `cache-${index}`,
    role: item.role,
    content: item.content || '',
    citations: item.citations || [],
    trace: item.agent_trace || item.trace || [],
    showCitations: false,
    strategy:
      item.strategy ||
      (item.strategy_id
        ? strategies.value.find((preset) => preset.id === item.strategy_id)?.name
        : '') ||
      '',
    disclaimer: item.disclaimer || '',
    transfer_required: Boolean(item.transfer_required),
    mode: item.mode || 'fast',
    cached: Boolean(item.cached),
    rounds: item.rounds || 0,
    html: item.html || peekAnswerHtml(item.content || '', item.citations || [])
  }
}

function loadEarlier() {
  const element = messageListRef.value
  const before = element ? element.scrollHeight - element.scrollTop : 0
  visibleCount.value += VISIBLE_PAGE
  nextTick(() => {
    if (!element) return
    element.scrollTop = element.scrollHeight - before
  })
}

function resetVisibleCount() {
  visibleCount.value = Math.min(VISIBLE_PAGE, messages.value.length || VISIBLE_PAGE)
}

const currentStrategy = computed(() => strategies.value.find((item) => item.id === strategyId.value))
const activeTitle = computed(
  () => conversations.value.find((item) => item.id === activeId.value)?.title || '校问'
)

function toggleCitations(message) {
  if (!componentSettings.isVisible('citation_trace')) {
    return
  }
  message.showCitations = !message.showCitations
}

function focusCitation(messageIndex, indices) {
  const message = messages.value[messageIndex]
  if (!message) {
    return
  }
  if (!componentSettings.isVisible('citation_trace')) {
    const list = message.citations || []
    const citeIndex = list.findIndex((item) => item.index === indices[0])
    const cite = citeIndex >= 0 ? list[citeIndex] : null
    if (cite) {
      handleCitationClick(cite, list, citeIndex)
    }
    return
  }
  message.showCitations = true
  nextTick(() => {
    const target = document.getElementById(`cite-${messageIndex}-${indices[0]}`)
    if (!target) {
      return
    }
    target.scrollIntoView({ behavior: 'smooth', block: 'center' })
    target.classList.add('citation-active')
    window.setTimeout(() => target.classList.remove('citation-active'), 1600)
  })
}

function onMessageScroll() {
  const element = messageListRef.value
  if (!element) {
    return
  }
  stickToBottom.value = element.scrollHeight - element.scrollTop - element.clientHeight < 80
  showBackToBottom.value = !stickToBottom.value
}

function scrollToBottom(force = false) {
  nextTick(() => {
    const element = messageListRef.value
    if (!element || (!force && !stickToBottom.value)) {
      return
    }
    element.scrollTop = element.scrollHeight
    stickToBottom.value = true
    showBackToBottom.value = false
  })
}

function handleCitationClick(cite, list = null, index = -1) {
  const sourceList = Array.isArray(list) && list.length ? list : [cite]
  let sourceIndex = index
  if (
    sourceIndex < 0 ||
    sourceIndex >= sourceList.length ||
    sourceList[sourceIndex] !== cite
  ) {
    sourceIndex = sourceList.findIndex(
      (item) => item === cite || (item.index && item.index === cite?.index)
    )
  }
  citationSourceList.value = sourceList
  citationSourceIndex.value = Math.max(0, sourceIndex)
  citationSource.value = sourceList[citationSourceIndex.value] || cite
  citationSourceVisible.value = true
}

function navigateCitation(index) {
  const list = citationSourceList.value
  if (!list.length) {
    return
  }
  const next = Math.max(0, Math.min(list.length - 1, Number(index)))
  citationSourceIndex.value = next
  citationSource.value = list[next]
}

function stopGeneration() {
  if (abortController.value) {
    abortController.value.abort()
  }
}

function updateViewport() {
  isMobile.value = window.innerWidth < 768
  if (!isMobile.value) {
    mobilePanelOpen.value = false
  }
}

let capabilityPromise = null
let lastCapabilityKey = ''
let lastCapabilityAt = 0
let allowCapabilityWatch = false

function persistCapabilities() {
  queueCached(
    CACHE_CAPABILITIES,
    { deepAvailable: deepAvailable.value, deepKbId: deepKbId.value },
    deepAvailable.value ? TTL_DEEP_KB : TTL_CAPABILITIES
  )
}

async function refreshCapabilities({ silent = true } = {}) {
  if (capabilityPromise) {
    return capabilityPromise
  }
  const targetKbId = kbId.value
  let candidates = []
  if (targetKbId) {
    candidates = [targetKbId]
  } else if (deepKbId.value) {
    candidates = [deepKbId.value]
  } else {
    candidates = kbList.value.slice(0, 2).map((item) => item.id)
  }
  if (!candidates.length) {
    return
  }
  const capabilityKey = `${targetKbId || ''}|${deepKbId.value || ''}|${candidates.join(',')}`
  if (
    lastCapabilityKey === capabilityKey &&
    Date.now() - lastCapabilityAt < TTL_CAPABILITIES
  ) {
    return
  }
  capabilityPromise = (async () => {
    let foundId = null
    for (const id of candidates) {
      try {
        const data = await getChatCapabilities(id, { silent })
        if (data.deep_enabled) {
          foundId = id
          break
        }
      } catch {
        // 单个知识库检测失败不影响其它候选
      }
    }
    if (foundId) {
      deepKbId.value = foundId
      deepAvailable.value = true
    } else if (targetKbId) {
      deepKbId.value = null
      deepAvailable.value = false
      deepMode.value = false
    }
    persistCapabilities()
  })().finally(() => {
    lastCapabilityKey = capabilityKey
    lastCapabilityAt = Date.now()
    capabilityPromise = null
  })
  return capabilityPromise
}

function scheduleCapabilities() {
  const run = () => {
    refreshCapabilities({ silent: true }).catch(() => {})
  }
  if (typeof window !== 'undefined' && 'requestIdleCallback' in window) {
    window.requestIdleCallback(run, { timeout: 1500 })
    return
  }
  setTimeout(run, 0)
}

watch(kbId, () => {
  queueCached(CACHE_KB_ID, kbId.value, TTL_DEEP_KB)
  if (!allowCapabilityWatch) {
    return
  }
  deepMode.value = false
  scheduleCapabilities()
})

watch(
  () => componentSettings.items.qa_settings,
  (visible) => {
    if (!visible) {
      kbId.value = null
      const preferred = strategies.value.find((item) => item.is_default) || strategies.value[0]
      strategyId.value = preferred ? preferred.id : null
    }
  }
)

watch(
  () => componentSettings.items.retrieval_detail,
  (visible) => {
    if (!visible) {
      detailVisible.value = false
      detail.value = null
    }
  }
)

watch(
  () => componentSettings.items.decision_trace,
  (visible) => {
    if (!visible) {
      traceDrawer.value = false
      traceMessage.value = null
    }
  }
)

watch(
  () => componentSettings.items.citation_trace,
  (visible) => {
    if (!visible) {
      citationSourceVisible.value = false
    }
  }
)

function openTrace(message) {
  if (!componentSettings.isVisible('decision_trace')) {
    return
  }
  traceMessage.value = message
  traceDrawer.value = true
}

function agentStatusText(step) {
  if (step.action === 'intent') {
    return step.intent === 'chat' ? '识别为日常交流，直接回答' : '识别为制度问答，准备检索'
  }
  if (step.action === 'retrieve') {
    return `第 ${step.round} 轮检索：${step.query || ''}`
  }
  if (step.action === 'answer') {
    return '正在整理答案'
  }
  if (step.action === 'clarify') {
    return '需要补充信息'
  }
  return '正在回退快速问答'
}

function applyKbs(list) {
  kbList.value = Array.isArray(list) ? list : []
  queueCached(CACHE_KBS, kbList.value, TTL_KBS)
}

function applyStrategies(list) {
  strategies.value = Array.isArray(list) ? list : []
  queueCached(CACHE_STRATEGIES, strategies.value, TTL_STRATEGIES)
  const preferred = strategies.value.find((item) => item.is_default) || strategies.value[0]
  if (!strategyId.value || !strategies.value.some((item) => item.id === strategyId.value)) {
    strategyId.value = preferred ? preferred.id : null
  }
}

async function loadBaseData({ silent = true } = {}) {
  const [kbs, strategyList] = await Promise.all([
    listKnowledgeBases(adminMode ? 'admin' : 'user', { silent }),
    listStrategies({ silent })
  ])
  applyKbs(kbs)
  applyStrategies(strategyList)
}

async function loadConversations({ silent = true } = {}) {
  const list = await listConversations(appKey, { silent })
  conversations.value = Array.isArray(list) ? list : []
  queueCached(CACHE_CONVERSATIONS, conversations.value, TTL_CONVERSATIONS)
}

function normalizeServerMessage(item) {
  return normalizeCachedMessage({
    id: item.id,
    uid: item.id,
    role: item.role,
    content: item.content,
    citations: item.citations || [],
    agent_trace: item.agent_trace || [],
    strategy_id: item.strategy_id,
    disclaimer: item.disclaimer,
    transfer_required: item.transfer_required,
    mode: item.mode,
    cached: item.cached,
    rounds: item.rounds
  })
}

function serializeMessages() {
  return messages.value
    .filter((message) => !message.streaming && message.content)
    .slice(-MESSAGE_LIMIT)
    .map((message) => ({
      id: message.id ?? null,
      uid: message.uid || message.id || null,
      role: message.role,
      content: message.content,
      citations: message.citations || [],
      agent_trace: message.trace || [],
      strategy_id: message.strategy_id || null,
      strategy: message.strategy || '',
      disclaimer: message.disclaimer || '',
      transfer_required: Boolean(message.transfer_required),
      mode: message.mode || 'fast',
      cached: Boolean(message.cached),
      rounds: message.rounds || 0,
      html: message.html || ''
    }))
}

let messageCacheTimer = null

function scheduleCacheMessages(conversationId = activeId.value) {
  if (!conversationId) return
  clearTimeout(messageCacheTimer)
  messageCacheTimer = setTimeout(() => {
    queueCached(`chat:messages:${conversationId}`, serializeMessages(), 60 * 1000)
  }, 250)
}

function prepareCachedHtml() {
  if (typeof window === 'undefined') return
  const run = () => {
    let changed = false
    for (const message of messages.value.slice(-MESSAGE_LIMIT)) {
      if (message.role === 'assistant' && !message.html && message.content && !message.streaming) {
        message.html = renderAnswerHtml(message.content, message.citations || [])
        changed = true
      }
    }
    if (changed) {
      scheduleCacheMessages()
    }
  }
  if ('requestIdleCallback' in window) {
    window.requestIdleCallback(run, { timeout: 1200 })
    return
  }
  setTimeout(run, 0)
}

async function openConversation(id, { useCache = true, silent = true } = {}) {
  activeId.value = id
  queueCached(CACHE_ACTIVE_ID, id, TTL_DEEP_KB)
  mobilePanelOpen.value = false
  detail.value = null
  detailVisible.value = false
  const conversation = conversations.value.find((item) => item.id === id)
  if (componentSettings.isVisible('qa_settings')) {
    const nextKb = conversation?.kb_id || null
    if (nextKb !== kbId.value) {
      kbId.value = nextKb
    }
  } else {
    kbId.value = null
  }
  const cachedMessages = useCache ? getCached(`chat:messages:${id}`) : null
  if (Array.isArray(cachedMessages?.data)) {
    messages.value = cachedMessages.data.map(normalizeCachedMessage)
    resetVisibleCount()
    stickToBottom.value = true
    scrollToBottom(true)
  } else {
    messages.value = []
    resetVisibleCount()
  }
  try {
    const data = await listMessages(id, { silent })
    if (activeId.value !== id || sending.value) {
      return
    }
    messages.value = Array.isArray(data.messages) ? data.messages.map(normalizeServerMessage) : []
    resetVisibleCount()
    if (componentSettings.isVisible('qa_settings')) {
      kbId.value = data.conversation?.kb_id || null
    }
    prepareCachedHtml()
    scheduleCacheMessages(id)
    scheduleCapabilities()
    stickToBottom.value = true
    scrollToBottom(true)
  } catch {
    if (!Array.isArray(cachedMessages?.data)) {
      messages.value = []
    }
  }
}

async function refreshActiveMessages() {
  const id = activeId.value
  if (!id || sending.value) return
  try {
    const data = await listMessages(id, { silent: true })
    if (activeId.value !== id || sending.value) {
      return
    }
    messages.value = Array.isArray(data.messages) ? data.messages.map(normalizeServerMessage) : []
    resetVisibleCount()
    if (componentSettings.isVisible('qa_settings')) {
      kbId.value = data.conversation?.kb_id || null
    }
    prepareCachedHtml()
    scheduleCacheMessages(id)
    if (stickToBottom.value) {
      scrollToBottom(true)
    }
  } catch {
    // 保留本地缓存
  }
}

function newConversation() {
  activeId.value = null
  removeCached(CACHE_ACTIVE_ID)
  messages.value = []
  resetVisibleCount()
  input.value = ''
  detail.value = null
  detailVisible.value = false
  mobilePanelOpen.value = false
}

function onKbChange() {
  activeId.value = null
  removeCached(CACHE_ACTIVE_ID)
  messages.value = []
  resetVisibleCount()
  detail.value = null
  detailVisible.value = false
  deepMode.value = false
}

async function removeConversation(item) {
  try {
    await ElMessageBox.confirm(`确认删除会话「${item.title}」？`, '删除会话', { type: 'warning' })
  } catch {
    return
  }
  await deleteConversation(item.id)
  removeCached(`chat:messages:${item.id}`)
  if (activeId.value === item.id) {
    newConversation()
  }
  await loadConversations({ silent: false })
  ElMessage.success('会话已删除')
}

function handleEnter(event) {
  /* 输入法组合状态下的回车用于确认候选词，不触发发送 */
  if (event.isComposing || event.shiftKey) return
  event.preventDefault()
  send()
}

function pickAudioMime() {
  if (typeof MediaRecorder === 'undefined') return ''
  const candidates = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg']
  return candidates.find((type) => MediaRecorder.isTypeSupported(type)) || ''
}

async function toggleRecording() {
  if (recording.value) {
    mediaRecorder?.stop()
    return
  }
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
    ElMessage.warning('当前浏览器不支持录音，请使用 Chrome/Edge 或 HTTPS 访问')
    return
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    const mimeType = pickAudioMime()
    const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream)
    recordChunks = []
    recorder.ondataavailable = (event) => {
      if (event.data && event.data.size) recordChunks.push(event.data)
    }
    recorder.onstop = async () => {
      stream.getTracks().forEach((track) => track.stop())
      recording.value = false
      clearTimeout(recordTimer)
      const blob = new Blob(recordChunks, { type: recorder.mimeType || mimeType || 'audio/webm' })
      recordChunks = []
      mediaRecorder = null
      if (voiceDisposed || blob.size < 1024) return
      await uploadRecording(blob, recorder.mimeType || mimeType)
    }
    recorder.start()
    mediaRecorder = recorder
    recording.value = true
    recordTimer = setTimeout(() => {
      if (recording.value) mediaRecorder?.stop()
    }, MAX_RECORD_MS)
  } catch (error) {
    ElMessage.error('无法访问麦克风，请检查浏览器权限')
  }
}

async function uploadRecording(blob, mimeType) {
  const type = mimeType || blob.type || ''
  const ext = type.includes('mp4') ? 'm4a' : type.includes('ogg') ? 'ogg' : 'webm'
  transcribing.value = true
  try {
    const data = await transcribeAudio(
      new File([blob], `voice.${ext}`, { type: blob.type || 'audio/webm' })
    )
    const text = String(data?.text || '').trim()
    if (!text) {
      ElMessage.warning('没有识别到内容，请再说一次')
      return
    }
    input.value = `${input.value}${text}`.slice(0, 2000)
  } catch (error) {
    if (!error?.response) ElMessage.error('语音识别失败，请检查网络')
  } finally {
    transcribing.value = false
  }
}

function goHome() {
  router.push('/home')
}

async function send() {
  const question = input.value.trim()
  if (!question) {
    ElMessage.warning('请输入问题')
    return
  }
  if (sending.value) {
    return
  }
  input.value = ''
  sending.value = true
  messages.value.push({ role: 'user', content: question, uid: `local-${Date.now()}` })
  const assistant = reactive({
    role: 'assistant',
    uid: `assistant-${Date.now()}`,
    content: '',
    citations: [],
    showCitations: false,
    streaming: true,
    id: null,
    strategy: '',
    disclaimer: '',
    transfer_required: false,
    mode: deepMode.value ? 'deep' : 'fast',
    cached: false,
    trace: [],
    rounds: 0,
    html: '',
    agentStatus: deepMode.value ? '正在分析问题' : ''
  })
  messages.value.push(assistant)
  stickToBottom.value = true
  scrollToBottom(true)

  const token = loadToken()
  abortController.value = new AbortController()
  let response
  try {
    const apiBase = getApiBaseSync() || '/api/v1'
    response = await fetch(`${apiBase}/chat/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`
      },
      signal: abortController.value.signal,
      body: JSON.stringify({
        question,
        kb_id: deepMode.value ? kbId.value || deepKbId.value : kbId.value,
        conversation_id: activeId.value,
        strategy_id: strategyId.value,
        mode: deepMode.value ? 'deep' : 'fast',
        app_key: appKey
      })
    })
  } catch (error) {
    assistant.streaming = false
    if (error?.name !== 'AbortError' && !getStoredApiBase()) resetApiBase()
    assistant.content = error?.name === 'AbortError' ? '已停止生成' : '无法连接后端服务，请稍后重试'
    sending.value = false
    abortController.value = null
    return
  }

  if (!response.ok) {
    let message = '回答失败，请稍后重试'
    try {
      const payload = await response.json()
      message = payload.detail || message
    } catch {
      // 响应体不是 JSON 时使用默认提示
    }
    assistant.streaming = false
    assistant.content = message
    sending.value = false
    return
  }

  let reader
  try {
    reader = response.body?.getReader()
    if (!reader) {
      throw new Error('流式响应不可用')
    }
  } catch (error) {
    assistant.streaming = false
    assistant.content = '服务返回异常，请稍后重试'
    sending.value = false
    abortController.value = null
    return
  }
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let index = buffer.indexOf('\n\n')
      while (index >= 0) {
        const chunk = buffer.slice(0, index).trim()
        buffer = buffer.slice(index + 2)
        if (chunk.startsWith('data:')) {
          const payload = JSON.parse(chunk.slice(5).trim())
          handleEvent(payload, assistant)
        }
        index = buffer.indexOf('\n\n')
      }
      scrollToBottom()
    }
  } catch (error) {
    if (error?.name === 'AbortError') {
      assistant.content += assistant.content ? '\n已停止生成' : '已停止生成'
    } else {
      assistant.content += '\n连接中断，请重试'
    }
  } finally {
    assistant.streaming = false
    sending.value = false
    abortController.value = null
    await loadConversations({ silent: true })
    scheduleCacheMessages()
    scrollToBottom()
  }
}

function finalizeAssistant(assistant) {
  const run = () => {
    assistant.html = renderAnswerHtml(assistant.content, assistant.citations || [])
    scheduleCacheMessages()
  }
  if (typeof window !== 'undefined' && 'requestIdleCallback' in window) {
    window.requestIdleCallback(run, { timeout: 1000 })
    return
  }
  setTimeout(run, 0)
}

function handleEvent(payload, assistant) {
  if (payload.event === 'meta') {
    activeId.value = payload.conversation_id
    queueCached(CACHE_ACTIVE_ID, activeId.value, TTL_DEEP_KB)
    assistant.strategy = payload.strategy
    assistant.mode = payload.mode || assistant.mode
    assistant.transfer_required = Boolean(payload.transfer_required)
  } else if (payload.event === 'status') {
    assistant.agentStatus = payload.text || ''
  } else if (payload.event === 'delta') {
    assistant.content += payload.content
  } else if (payload.event === 'citations') {
    assistant.citations = payload.citations || []
  } else if (payload.event === 'agent_step') {
    const step = payload.step || {}
    assistant.trace = [...(assistant.trace || []), step]
    assistant.rounds = step.round || assistant.rounds
    assistant.agentStatus = agentStatusText(step)
  } else if (payload.event === 'done') {
    assistant.id = payload.message_id
    assistant.streaming = false
    assistant.disclaimer = payload.disclaimer || ''
    assistant.transfer_required = Boolean(payload.transfer_required)
    assistant.cached = Boolean(payload.cached)
    assistant.mode = payload.mode || assistant.mode
    assistant.agentStatus = ''
    if (payload.agent_trace) {
      assistant.trace = payload.agent_trace
    }
    if (payload.agent_rounds) {
      assistant.rounds = payload.agent_rounds
    }
    finalizeAssistant(assistant)
  } else if (payload.event === 'error') {
    assistant.content += `\n${payload.detail}`
    assistant.streaming = false
  }
}

function submitFeedback(message) {
  feedbackTarget.value = message
  const index = messages.value.indexOf(message)
  const previous = index > 0 ? messages.value[index - 1] : null
  feedbackQuestion.value = previous?.role === 'user' ? previous.content : ''
  feedbackVisible.value = true
}

function openGeneralFeedback() {
  feedbackTarget.value = null
  feedbackQuestion.value = ''
  feedbackVisible.value = true
}

async function onFeedbackSubmitted() {
  await loadConversations()
}

async function transferToHuman(message) {
  let reason = ''
  try {
    const result = await ElMessageBox.prompt('请补充需要人工处理的问题说明', '转人工', {
      inputPlaceholder: '例如：该问题涉及个人具体情况，需要教务处确认',
      inputType: 'textarea',
      confirmButtonText: '提交转办',
      cancelButtonText: '取消'
    })
    reason = result.value || ''
  } catch {
    return
  }
  try {
    const created = await submitTransfer({
      assistant_message_id: message.id,
      reason: reason || '用户申请转人工',
      conversation_id: activeId.value
    })
    ElMessage.success(`已转办，工单号 ${created.ticket_no}`)
    message.transfer_required = false
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '转办失败，请稍后重试')
  }
}

async function showRetrieval(message) {
  if (!componentSettings.isVisible('retrieval_detail')) {
    return
  }
  detail.value = null
  detailVisible.value = true
  const data = await getRetrievalDetail(message.id)
  detail.value = data.detail
}

async function toggleDetail() {
  if (!componentSettings.isVisible('retrieval_detail')) {
    return
  }
  if (detailVisible.value) {
    detailVisible.value = false
    return
  }
  detailVisible.value = true
  if (detail.value) {
    return
  }
  const last = [...messages.value].reverse().find((item) => item.role === 'assistant' && item.id)
  if (last) {
    const data = await getRetrievalDetail(last.id)
    detail.value = data.detail
  }
}

let readyPromise = null
let revalidatePromise = null
let lastRevalidateAt = 0
let consuming = false

function reconcileActiveConversation() {
  if (!conversations.value.length) {
    if (activeId.value) {
      activeId.value = null
      removeCached(CACHE_ACTIVE_ID)
      messages.value = []
      resetVisibleCount()
    }
    return
  }
  if (activeId.value && !conversations.value.some((item) => item.id === activeId.value)) {
    activeId.value = null
    removeCached(CACHE_ACTIVE_ID)
    messages.value = []
    resetVisibleCount()
  }
}

function ensureReady() {
  if (!readyPromise) {
    readyPromise = (async () => {
      await Promise.allSettled([
        loadBaseData({ silent: true }),
        loadConversations({ silent: true })
      ])
      reconcileActiveConversation()
      if (conversations.value.length > 0 && !activeId.value) {
        await openConversation(conversations.value[0].id, { useCache: true, silent: true })
      }
      scheduleCapabilities()
    })()
  }
  return readyPromise
}

async function revalidate({ force = false } = {}) {
  if (revalidatePromise) {
    return revalidatePromise
  }
  if (!force && Date.now() - lastRevalidateAt < 60000) {
    return
  }
  revalidatePromise = (async () => {
    await Promise.allSettled([
      loadBaseData({ silent: true }),
      loadConversations({ silent: true })
    ])
    reconcileActiveConversation()
    if (activeId.value && !sending.value) {
      refreshActiveMessages()
    } else if (!activeId.value && conversations.value.length && messages.value.length === 0) {
      openConversation(conversations.value[0].id, { useCache: true, silent: true })
    }
    scheduleCapabilities()
  })().finally(() => {
    revalidatePromise = null
    lastRevalidateAt = Date.now()
  })
  return revalidatePromise
}

async function consumePendingQuestion() {
  const question = String(route.query.q || '').trim()
  if (!question || consuming) return
  consuming = true
  try {
    if (!strategies.value.length && !kbList.value.length) {
      await ensureReady()
    }
    const query = { ...route.query }
    delete query.q
    await router.replace({ path: route.path, query })
    input.value = question
    await send()
  } finally {
    consuming = false
  }
}

function markFirstPaint() {
  if (typeof performance === 'undefined') return
  try {
    performance.mark('chat:first-paint')
    performance.measure('chat:setup-to-paint', 'chat:setup-start', 'chat:first-paint')
    if (import.meta.env.DEV) {
      const entry = performance.getEntriesByName('chat:setup-to-paint').pop()
      if (entry) {
        console.debug(`[perf] 问答页首帧 ${entry.duration.toFixed(1)}ms`)
      }
    }
  } catch {
    // 性能标记失败不影响页面
  }
}

onMounted(() => {
  updateViewport()
  window.addEventListener('resize', updateViewport)
  document.addEventListener('visibilitychange', handleVisibilityChange)
  componentRefreshTimer = setInterval(refreshComponentSettings, 60000)
  allowCapabilityWatch = true
  componentSettings.ensureLoaded(false).catch(() => {})
  if (messages.value.length) {
    stickToBottom.value = true
    scrollToBottom(true)
  }
  revalidate({ force: true }).catch(() => {})
  consumePendingQuestion().catch(() => ElMessage.error('加载基础数据失败'))
  nextTick(() => {
    requestAnimationFrame(markFirstPaint)
  })
})

onActivated(() => {
  componentSettings.ensureLoaded(false).catch(() => {})
  revalidate().catch(() => {})
  consumePendingQuestion().catch(() => ElMessage.error('加载基础数据失败'))
  if (messages.value.length) {
    scrollToBottom()
  }
})

onUnmounted(() => {
  window.removeEventListener('resize', updateViewport)
  document.removeEventListener('visibilitychange', handleVisibilityChange)
  if (componentRefreshTimer) {
    clearInterval(componentRefreshTimer)
    componentRefreshTimer = null
  }
  if (abortController.value) {
    abortController.value.abort()
  }
  clearTimeout(messageCacheTimer)
  voiceDisposed = true
  clearTimeout(recordTimer)
  if (mediaRecorder && mediaRecorder.state === 'recording') {
    mediaRecorder.stop()
  }
})
</script>

<style scoped>
.streaming-cursor {
  color: #1f6fd0;
  margin-left: 2px;
}

.message {
  content-visibility: auto;
  contain-intrinsic-size: auto 220px;
}

.load-earlier {
  display: block;
  margin: 6px auto 16px;
  padding: 4px 12px;
  border: none;
  background: transparent;
  color: #5b7ea8;
  font-size: 13px;
  cursor: pointer;
}

.detail-panel {
  width: 360px;
  flex: none;
  border-left: 1px solid #e4e7ed;
  background: #fff;
  display: flex;
  flex-direction: column;
  height: 100%;
}

.detail-head {
  height: 48px;
  flex: none;
  padding: 0 16px;
  border-bottom: 1px solid #ebeef5;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
}

.detail-body {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
}

.detail-strategy {
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 10px;
}

.detail-sub {
  margin: 16px 0 8px;
  font-size: 13px;
  font-weight: 600;
}

.detail-empty {
  padding: 32px 0;
  text-align: center;
}

.message-strategy {
  margin-top: 8px;
  font-size: 12px;
  color: #909399;
}

.answer-disclaimer {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px dashed #e4e7ed;
  font-size: 12px;
  color: #909399;
}

.citation-meta {
  display: flex;
  gap: 10px;
  margin-top: 4px;
  font-size: 12px;
  color: #606266;
}

.citation-clickable {
  cursor: pointer;
}

.citation-clickable:hover {
  border-color: #1f6fd0;
}

/* PC 端布局：对话内容居中收窄，视觉与移动端保持一致 */
@media (min-width: 768px) {
  .conversation-panel {
    width: 248px;
    border-right: 1px solid rgba(31, 59, 115, 0.08);
    background: rgba(255, 255, 255, 0.72);
  }

  .conversation-header {
    padding: 16px 14px 12px;
    border-bottom: none;
  }

  .conversation-list {
    padding: 4px 10px 14px;
  }

  .conversation-item {
    border-radius: 10px;
    padding: 10px 12px;
  }

  .conversation-item.active {
    background: #e8f1ff;
    color: #1f6fd0;
    font-weight: 600;
  }

  .chat-main {
    background: linear-gradient(180deg, #eef4ff 0%, #f7f9fc 46%, #f7f9fc 100%);
  }

  .chat-toolbar {
    width: 100%;
    max-width: 1180px;
    margin: 0 auto;
    padding: 16px 24px 6px;
    background: transparent;
    border-bottom: none;
    gap: 10px;
  }

  .message-list {
    padding: 12px 24px 0;
  }

  .message-list > .message,
  .message-list > .empty-hint {
    width: 100%;
    max-width: 1120px;
    margin-left: auto;
    margin-right: auto;
  }

  .message {
    margin-bottom: 26px;
  }

  .message-role {
    margin-bottom: 8px;
  }

  .empty-hint {
    margin-top: 14vh;
  }

  .empty-logo {
    border-radius: 22px;
    background: linear-gradient(135deg, #3a7bc8, #1f3b73);
  }

  .bubble {
    max-width: 82%;
    border-radius: 16px;
    box-shadow: 0 2px 12px rgba(31, 59, 115, 0.06);
  }

  .bubble-assistant {
    max-width: 100%;
    border-radius: 0;
    box-shadow: none;
  }

  .message.user .bubble {
    border-radius: 18px 18px 6px 18px;
    padding: 12px 16px;
  }

  .citation-card {
    border: 1px solid #e6edf7;
    border-left: 3px solid #7aa7e0;
    border-radius: 10px;
    background: #fff;
    padding: 10px 14px;
  }

  .chat-input {
    padding: 8px 24px 20px;
    background: transparent;
  }

  .composer {
    max-width: 1120px;
    margin: 0 auto;
    padding: 10px 12px 10px 16px;
    border-color: #e2ebf7;
    border-radius: 22px;
    box-shadow: 0 10px 30px rgba(31, 59, 115, 0.1);
  }

  .composer-send {
    width: 40px;
    height: 40px;
  }

  .back-to-bottom {
    position: sticky;
    bottom: 16px;
    float: none;
    display: flex;
    margin: -8px auto 0;
  }

  .detail-panel {
    border-left: 1px solid rgba(31, 59, 115, 0.08);
    box-shadow: -8px 0 24px rgba(31, 59, 115, 0.05);
  }
}
</style>
