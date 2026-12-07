<template>
  <el-dialog
    :model-value="modelValue"
    :title="document ? document.title || document.filename : '文档查看'"
    :width="mobile ? '100%' : '78%'"
    :fullscreen="mobile"
    top="5vh"
    destroy-on-close
    class="doc-preview-dialog"
    @update:model-value="(value) => emit('update:modelValue', value)"
    @closed="cleanup"
  >
    <div v-if="document" class="doc-preview-meta">
      <el-tag size="small" effect="plain">{{ (document.file_type || '').toUpperCase() }}</el-tag>
      <el-tag v-if="document.version_label" size="small" type="info">
        {{ document.version_label }}
      </el-tag>
      <span v-if="document.doc_no">{{ document.doc_no }}</span>
      <span v-if="document.effective_date">生效 {{ formatDate(document.effective_date) }}</span>
      <span>{{ formatSize(document.size_bytes) }}</span>
    </div>

    <div v-loading="loading" class="doc-preview-body">
      <div v-if="error" class="doc-preview-state">
        <p>{{ error }}</p>
        <el-button size="small" @click="load">重新加载</el-button>
      </div>
      <template v-else-if="kind === 'pdf'">
        <iframe
          v-if="!mobile"
          :src="blobUrl"
          class="doc-preview-frame"
          title="PDF 预览"
        />
        <div v-else class="doc-preview-mobile">
          <div v-if="pdfLoading" class="doc-preview-state">
            <p>正在加载 PDF 预览…</p>
          </div>
          <div v-else-if="pdfError" class="doc-preview-state">
            <p>{{ pdfError }}</p>
            <el-button type="primary" size="small" @click="openExternal">打开原文</el-button>
            <el-button size="small" @click="download">下载原文</el-button>
          </div>
          <template v-else>
            <div class="doc-preview-toolbar">
              <el-button
                size="small"
                :disabled="pageRendering || pdfPage <= 1"
                @click="jumpToPage(pdfPage - 1)"
              >
                上一页
              </el-button>
              <span>第 {{ pdfPage }} / {{ pdfPages }} 页</span>
              <el-button
                size="small"
                :disabled="pageRendering || pdfPage >= pdfPages"
                @click="jumpToPage(pdfPage + 1)"
              >
                下一页
              </el-button>
              <el-button size="small" @click="toggleMode">
                {{ pdfMode === 'single' ? '连续滚动' : '单页模式' }}
              </el-button>
            </div>
            <div class="doc-preview-zoombar">
              <el-button
                size="small"
                circle
                :disabled="pageRendering || pdfZoom <= 0.5"
                @click="changeZoom(-0.25)"
              >
                －
              </el-button>
              <span class="doc-preview-zoomvalue">{{ Math.round(pdfZoom * 100) }}%</span>
              <el-button
                size="small"
                circle
                :disabled="pageRendering || pdfZoom >= 3"
                @click="changeZoom(0.25)"
              >
                ＋
              </el-button>
              <el-button size="small" :disabled="pageRendering" @click="resetZoom">适应</el-button>
              <span
                v-if="
                  (pdfMode === 'single' && widePage) ||
                  (pdfMode === 'continuous' && continuousHasWide)
                "
                class="doc-preview-zoomhint"
              >
                宽幅页面，可左右拖动
              </span>
            </div>
            <div
              v-if="pdfMode === 'single'"
              ref="pageContainer"
              v-loading="pageRendering"
              class="doc-preview-single"
            >
              <canvas ref="pageCanvas" class="doc-preview-single-canvas"></canvas>
            </div>
            <div
              v-else
              ref="continuousContainer"
              class="doc-preview-continuous"
              @scroll.passive="onContinuousScroll"
            >
              <div
                v-for="slot in continuousSlots"
                :key="slot.num"
                :ref="(element) => setContinuousPageRef(slot.num, element)"
                class="doc-preview-page"
                :style="{ width: `${slot.width}px`, height: `${slot.height}px` }"
              >
                <canvas
                  :ref="(element) => setContinuousCanvasRef(slot.num, element)"
                  class="doc-preview-page-canvas"
                ></canvas>
              </div>
            </div>
          </template>
        </div>
      </template>
      <div
        v-else-if="kind === 'markdown'"
        class="doc-preview-text answer-body"
        v-html="markdownHtml"
      ></div>
      <pre v-else-if="kind === 'text'" class="doc-preview-text doc-preview-pre">{{ textContent }}</pre>
      <div v-else-if="!loading" class="doc-preview-state">
        <p>该格式暂不支持在线预览，可下载后用本地软件打开。</p>
        <el-button type="primary" size="small" @click="download">下载原文</el-button>
      </div>
    </div>

    <template #footer>
      <el-button @click="close">关闭</el-button>
      <el-button type="primary" :disabled="!blobData" @click="download">下载原文</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import { previewVisibleDocument } from '../api/knowledge'
import { formatDate, formatSize } from '../composables/useKnowledgeBase'

marked.setOptions({ gfm: true, breaks: true })

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  document: { type: Object, default: null },
  mobile: { type: Boolean, default: false }
})

const emit = defineEmits(['update:modelValue'])

const loading = ref(false)
const error = ref('')
const kind = ref('')
const blobUrl = ref('')
const blobData = ref(null)
const textContent = ref('')

const pageContainer = ref(null)
const pageCanvas = ref(null)
const pdfLoading = ref(false)
const pageRendering = ref(false)
const pdfError = ref('')
const pdfPage = ref(1)
const pdfPages = ref(0)
const pdfZoom = ref(1)
const widePage = ref(false)
const pdfMode = ref('single')
const continuousContainer = ref(null)
const continuousSlots = ref([])
const continuousHasWide = ref(false)

const PDFJS_CDNS = [
  'https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/legacy',
  'https://unpkg.com/pdfjs-dist@4.10.38/legacy'
]

let pdfDocument = null
let pdfLibPromise = null
let renderToken = 0
let continuousObserver = null
let continuousScrollRaf = 0
let continuousBuildToken = 0
const continuousPageRefs = new Map()
const continuousCanvasRefs = new Map()
const continuousRendered = new Set()
const continuousPending = new Set()
const continuousTasks = new Map()

const markdownHtml = computed(() => {
  try {
    return DOMPurify.sanitize(marked.parse(textContent.value || ''))
  } catch (e) {
    return ''
  }
})

async function loadPdfJs() {
  if (pdfLibPromise) {
    return pdfLibPromise
  }
  pdfLibPromise = (async () => {
    let lastError = null
    for (const base of PDFJS_CDNS) {
      try {
        const lib = await import(/* @vite-ignore */ `${base}/build/pdf.min.mjs`)
        lib.GlobalWorkerOptions.workerSrc = `${base}/build/pdf.worker.min.mjs`
        return lib
      } catch (error) {
        lastError = error
      }
    }
    pdfLibPromise = null
    throw lastError || new Error('PDF.js 加载失败')
  })()
  return pdfLibPromise
}

async function renderCurrentPage(resetScroll = false) {
  if (!pdfDocument || pageRendering.value) {
    return
  }
  const canvas = pageCanvas.value
  const container = pageContainer.value
  if (!canvas || !container) {
    return
  }
  const token = ++renderToken
  pageRendering.value = true
  try {
    const page = await pdfDocument.getPage(pdfPage.value)
    const baseViewport = page.getViewport({ scale: 1 })
    const availWidth = container.clientWidth > 40 ? container.clientWidth - 12 : window.innerWidth - 24
    const availHeight =
      container.clientHeight > 40 ? container.clientHeight - 12 : window.innerHeight * 0.6
    const isWide = baseViewport.width > baseViewport.height * 1.15
    widePage.value = isWide
    const fitWidth = availWidth / baseViewport.width
    const fitHeight = availHeight / baseViewport.height
    // 宽幅页面按高度铺满，允许左右拖动；普通页面按宽度铺满
    const fitScale = isWide ? fitHeight : fitWidth
    const scale = Math.max(0.2, fitScale * pdfZoom.value)
    const viewport = page.getViewport({ scale })
    const context = canvas.getContext('2d')
    if (!context) {
      throw new Error('无法创建画布')
    }
    const dpr = Math.min(2, Math.max(1, window.devicePixelRatio || 1))
    canvas.width = Math.floor(viewport.width * dpr)
    canvas.height = Math.floor(viewport.height * dpr)
    canvas.style.width = `${Math.floor(viewport.width)}px`
    canvas.style.height = `${Math.floor(viewport.height)}px`
    const task = page.render({
      canvasContext: context,
      viewport,
      transform: dpr > 1 ? [dpr, 0, 0, dpr, 0, 0] : null
    })
    try {
      await task.promise
    } catch (error) {
      if (error?.name !== 'RenderingCancelledException') {
        throw error
      }
    }
    if (resetScroll) {
      container.scrollTo({ top: 0, left: 0 })
    }
  } catch (error) {
    // 单页渲染失败时保留画布，切换页面会重新尝试
  } finally {
    if (token === renderToken) {
      pageRendering.value = false
    }
  }
}

async function changeZoom(delta) {
  const next = Math.min(3, Math.max(0.5, Math.round((pdfZoom.value + delta) * 100) / 100))
  if (next === pdfZoom.value) {
    return
  }
  pdfZoom.value = next
  if (pdfMode.value === 'continuous') {
    const page = pdfPage.value
    await buildContinuousPages()
    await nextTick()
    scrollToContinuousPage(page)
    return
  }
  renderCurrentPage()
}

async function resetZoom() {
  if (pdfZoom.value === 1) {
    return
  }
  pdfZoom.value = 1
  if (pdfMode.value === 'continuous') {
    const page = pdfPage.value
    await buildContinuousPages()
    await nextTick()
    scrollToContinuousPage(page)
    return
  }
  renderCurrentPage()
}

async function toggleMode() {
  const target = pdfMode.value === 'single' ? 'continuous' : 'single'
  pdfMode.value = target
  await nextTick()
  if (target === 'continuous') {
    await buildContinuousPages()
    await nextTick()
    scrollToContinuousPage(pdfPage.value)
    return
  }
  teardownContinuous()
  await nextTick()
  renderCurrentPage(true)
}

function stopContinuousRendering() {
  continuousBuildToken += 1
  if (continuousObserver) {
    continuousObserver.disconnect()
    continuousObserver = null
  }
  if (continuousScrollRaf) {
    cancelAnimationFrame(continuousScrollRaf)
    continuousScrollRaf = 0
  }
  continuousRendered.clear()
  continuousPending.clear()
  for (const task of continuousTasks.values()) {
    try {
      task.cancel()
    } catch (error) {
      // 渲染任务可能已经结束
    }
  }
  continuousTasks.clear()
  return continuousBuildToken
}

function teardownContinuous() {
  stopContinuousRendering()
  continuousPageRefs.clear()
  continuousCanvasRefs.clear()
  continuousSlots.value = []
  continuousHasWide.value = false
}

async function buildContinuousPages() {
  if (!pdfDocument || pdfMode.value !== 'continuous') {
    return
  }
  const container = continuousContainer.value
  if (!container) {
    return
  }
  const token = stopContinuousRendering()
  const availWidth = container.clientWidth > 40 ? container.clientWidth - 12 : window.innerWidth - 24
  const availHeight =
    container.clientHeight > 40 ? container.clientHeight - 12 : window.innerHeight * 0.6
  const slots = []
  let hasWide = false
  for (let num = 1; num <= pdfDocument.numPages; num += 1) {
    const page = await pdfDocument.getPage(num)
    if (token !== continuousBuildToken) {
      return
    }
    const base = page.getViewport({ scale: 1 })
    const isWide = base.width > base.height * 1.15
    hasWide = hasWide || isWide
    const fitScale = isWide ? availHeight / base.height : availWidth / base.width
    const scale = Math.max(0.2, fitScale * pdfZoom.value)
    slots.push({
      num,
      width: Math.floor(base.width * scale),
      height: Math.floor(base.height * scale)
    })
  }
  if (token !== continuousBuildToken) {
    return
  }
  continuousHasWide.value = hasWide
  continuousSlots.value = slots
  await nextTick()
  if (token !== continuousBuildToken) {
    return
  }
  setupContinuousObserver()
  renderContinuousPage(pdfPage.value)
}

function setupContinuousObserver() {
  const container = continuousContainer.value
  if (!container) {
    return
  }
  if (typeof IntersectionObserver === 'undefined') {
    for (const slot of continuousSlots.value) {
      renderContinuousPage(slot.num)
    }
    return
  }
  continuousObserver = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) {
          continue
        }
        const num = Number(entry.target.getAttribute('data-page'))
        if (num) {
          renderContinuousPage(num)
        }
      }
    },
    { root: container, rootMargin: '120% 0px' }
  )
  for (const [num, element] of continuousPageRefs) {
    element.setAttribute('data-page', String(num))
    continuousObserver.observe(element)
  }
}

function setContinuousPageRef(num, element) {
  if (element) {
    continuousPageRefs.set(num, element)
    if (continuousObserver) {
      element.setAttribute('data-page', String(num))
      continuousObserver.observe(element)
    }
  } else {
    continuousPageRefs.delete(num)
  }
}

function setContinuousCanvasRef(num, element) {
  if (element) {
    continuousCanvasRefs.set(num, element)
  } else {
    continuousCanvasRefs.delete(num)
  }
}

async function renderContinuousPage(num) {
  if (!pdfDocument || continuousRendered.has(num) || continuousPending.has(num)) {
    return
  }
  const slot = continuousSlots.value.find((item) => item.num === num)
  const canvas = continuousCanvasRefs.get(num)
  if (!slot || !canvas) {
    return
  }
  continuousPending.add(num)
  const token = continuousBuildToken
  try {
    const page = await pdfDocument.getPage(num)
    if (token !== continuousBuildToken) {
      return
    }
    const base = page.getViewport({ scale: 1 })
    const scale = slot.width / base.width
    const viewport = page.getViewport({ scale })
    const context = canvas.getContext('2d')
    if (!context) {
      throw new Error('无法创建画布')
    }
    const dpr = Math.min(1.75, Math.max(1, window.devicePixelRatio || 1))
    canvas.width = Math.floor(viewport.width * dpr)
    canvas.height = Math.floor(viewport.height * dpr)
    const task = page.render({
      canvasContext: context,
      viewport,
      transform: dpr > 1 ? [dpr, 0, 0, dpr, 0, 0] : null
    })
    continuousTasks.set(num, task)
    try {
      await task.promise
    } catch (error) {
      if (error?.name !== 'RenderingCancelledException') {
        throw error
      }
    } finally {
      if (continuousTasks.get(num) === task) {
        continuousTasks.delete(num)
      }
    }
    if (token === continuousBuildToken) {
      continuousRendered.add(num)
    }
  } catch (error) {
    // 单页渲染失败时保留空白占位，滚动回该页会重试
  } finally {
    continuousPending.delete(num)
  }
}

function scrollToContinuousPage(num, smooth = false) {
  const container = continuousContainer.value
  const element = continuousPageRefs.get(num)
  if (!container || !element) {
    return
  }
  container.scrollTo({
    top: Math.max(0, element.offsetTop - 6),
    behavior: smooth ? 'smooth' : 'auto'
  })
}

function onContinuousScroll() {
  if (continuousScrollRaf) {
    return
  }
  continuousScrollRaf = requestAnimationFrame(() => {
    continuousScrollRaf = 0
    const container = continuousContainer.value
    if (!container) {
      return
    }
    const probe = container.scrollTop + container.clientHeight * 0.4
    let current = pdfPage.value
    for (const slot of continuousSlots.value) {
      const element = continuousPageRefs.get(slot.num)
      if (!element) {
        continue
      }
      if (element.offsetTop <= probe && element.offsetTop + element.offsetHeight > probe) {
        current = slot.num
        break
      }
    }
    if (current !== pdfPage.value) {
      pdfPage.value = current
    }
    const keepFrom = container.scrollTop - container.clientHeight * 2
    const keepTo = container.scrollTop + container.clientHeight * 3
    for (const num of Array.from(continuousRendered)) {
      const element = continuousPageRefs.get(num)
      if (!element) {
        continue
      }
      if (element.offsetTop + element.offsetHeight < keepFrom || element.offsetTop > keepTo) {
        const canvas = continuousCanvasRefs.get(num)
        if (canvas) {
          canvas.width = 0
          canvas.height = 0
        }
        continuousRendered.delete(num)
      }
    }
  })
}

async function renderPdf() {
  if (!props.mobile || kind.value !== 'pdf' || !blobData.value) {
    return
  }
  pdfLoading.value = true
  pdfError.value = ''
  try {
    const lib = await loadPdfJs()
    const data = new Uint8Array(await blobData.value.arrayBuffer())
    const doc = await lib.getDocument({ data }).promise
    if (!props.modelValue) {
      doc.destroy()
      return
    }
    pdfDocument = doc
    pdfPages.value = doc.numPages
    pdfPage.value = 1
    // 先让加载占位退出，确保画布挂载后再渲染
    pdfLoading.value = false
    await nextTick()
    if (pdfMode.value === 'continuous') {
      await buildContinuousPages()
    } else {
      await renderCurrentPage(true)
    }
  } catch (error) {
    if (props.modelValue) {
      pdfError.value = 'PDF 预览加载失败，可打开原文或下载查看'
    }
  } finally {
    pdfLoading.value = false
  }
}

function jumpToPage(target) {
  if (target < 1 || target > pdfPages.value) {
    return
  }
  if (pdfMode.value === 'continuous') {
    pdfPage.value = target
    scrollToContinuousPage(target, true)
    return
  }
  if (pageRendering.value) {
    return
  }
  pdfPage.value = target
  renderCurrentPage(true)
}

function destroyPdf() {
  renderToken += 1
  teardownContinuous()
  if (pdfDocument) {
    pdfDocument.destroy()
    pdfDocument = null
  }
  pdfLoading.value = false
  pageRendering.value = false
  pdfError.value = ''
  pdfPage.value = 1
  pdfPages.value = 0
  pdfZoom.value = 1
  widePage.value = false
}

function revokeUrl() {
  if (blobUrl.value) {
    URL.revokeObjectURL(blobUrl.value)
    blobUrl.value = ''
  }
}

function cleanup() {
  destroyPdf()
  revokeUrl()
  blobData.value = null
  textContent.value = ''
  kind.value = ''
  error.value = ''
  loading.value = false
}

async function load() {
  if (!props.document?.id) {
    return
  }
  const currentId = props.document.id
  cleanup()
  loading.value = true
  try {
    const blob = await previewVisibleDocument(currentId)
    if (!props.modelValue || props.document?.id !== currentId) {
      return
    }
    blobData.value = blob
    const fileType = String(props.document.file_type || '').toLowerCase()
    if (fileType === 'pdf') {
      blobUrl.value = URL.createObjectURL(
        new Blob([blob], { type: 'application/pdf' })
      )
      kind.value = 'pdf'
      if (props.mobile) {
        await renderPdf()
      }
    } else if (fileType === 'md') {
      textContent.value = await blob.text()
      kind.value = 'markdown'
    } else if (fileType === 'txt') {
      textContent.value = await blob.text()
      kind.value = 'text'
    } else {
      kind.value = 'unsupported'
    }
  } catch (e) {
    if (props.modelValue && props.document?.id === currentId) {
      error.value = '文档加载失败，可能无查看权限或文件不存在'
    }
  } finally {
    if (props.document?.id === currentId) {
      loading.value = false
    }
  }
}

function openExternal() {
  if (!blobUrl.value) {
    return
  }
  const opened = window.open(blobUrl.value, '_blank')
  if (!opened) {
    download()
  }
}

function download() {
  if (!blobData.value) {
    return
  }
  const url = URL.createObjectURL(blobData.value)
  const link = document.createElement('a')
  link.href = url
  link.download = props.document?.filename || props.document?.title || 'document'
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function close() {
  emit('update:modelValue', false)
}

watch(
  [() => props.modelValue, () => props.document?.id],
  ([visible]) => {
    if (visible) {
      load()
    } else {
      destroyPdf()
    }
  }
)

function handleResize() {
  if (!props.mobile || !pdfDocument) {
    return
  }
  if (pdfMode.value === 'continuous') {
    const page = pdfPage.value
    buildContinuousPages().then(() => scrollToContinuousPage(page))
    return
  }
  renderCurrentPage()
}

onMounted(() => {
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  destroyPdf()
})
</script>

<style scoped>
.doc-preview-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 12px;
  color: #606266;
  font-size: 13px;
  flex: none;
}

.doc-preview-body {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
}

.doc-preview-frame {
  width: 100%;
  height: 68vh;
  border: none;
  border-radius: 6px;
  background: #f5f7fa;
}

.doc-preview-mobile {
  display: flex;
  flex: 1;
  min-height: 0;
  flex-direction: column;
  gap: 8px;
}

.doc-preview-toolbar {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 12px;
  color: #606266;
  font-size: 13px;
}

.doc-preview-zoombar {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 8px;
  color: #606266;
  font-size: 13px;
}

.doc-preview-zoomvalue {
  min-width: 48px;
  text-align: center;
  font-variant-numeric: tabular-nums;
}

.doc-preview-zoomhint {
  color: #8a94a6;
  font-size: 12px;
}

.doc-preview-single {
  position: relative;
  flex: 1;
  min-height: 0;
  display: block;
  overflow: auto;
  -webkit-overflow-scrolling: touch;
  padding: 6px;
  border-radius: 6px;
  background: #eef1f5;
}

.doc-preview-single-canvas {
  display: block;
  margin: 0 auto;
  background: #ffffff;
  box-shadow: 0 1px 6px rgba(0, 0, 0, 0.12);
}

.doc-preview-continuous {
  position: relative;
  flex: 1;
  min-height: 0;
  overflow: auto;
  -webkit-overflow-scrolling: touch;
  padding: 6px;
  border-radius: 6px;
  background: #eef1f5;
}

.doc-preview-page {
  position: relative;
  margin: 0 auto 10px;
  overflow: hidden;
  background: #ffffff;
  box-shadow: 0 1px 6px rgba(0, 0, 0, 0.1);
}

.doc-preview-page:last-child {
  margin-bottom: 0;
}

.doc-preview-page-canvas {
  display: block;
  width: 100%;
  height: 100%;
  background: #ffffff;
}

.doc-preview-text {
  max-height: 68vh;
  overflow-y: auto;
  padding: 16px 18px;
  border-radius: 6px;
  background: #f7f8fa;
  line-height: 1.8;
  font-size: 14px;
}

.doc-preview-pre {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: "Microsoft YaHei", "PingFang SC", Arial, sans-serif;
}

.doc-preview-state {
  padding: 48px 16px;
  text-align: center;
  color: #909399;
}

.doc-preview-state p {
  margin: 0 0 14px;
}
</style>

<style>
/* 手机全屏时让文档区域填满屏幕，只滚动文档本身 */
.doc-preview-dialog.is-fullscreen {
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.doc-preview-dialog.is-fullscreen .el-dialog__header {
  flex: none;
}

.doc-preview-dialog.is-fullscreen .el-dialog__body {
  display: flex;
  flex: 1;
  min-height: 0;
  flex-direction: column;
  overflow: hidden;
}

.doc-preview-dialog.is-fullscreen .el-dialog__footer {
  flex: none;
}
</style>
