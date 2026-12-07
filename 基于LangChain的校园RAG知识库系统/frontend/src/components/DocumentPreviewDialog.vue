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
              <el-button size="small" :disabled="pdfPage <= 1" @click="jumpToPage(pdfPage - 1)">
                上一页
              </el-button>
              <span>第 {{ pdfPage }} / {{ pdfPages }} 页</span>
              <el-button size="small" :disabled="pdfPage >= pdfPages" @click="jumpToPage(pdfPage + 1)">
                下一页
              </el-button>
            </div>
            <div ref="pagesContainer" class="doc-preview-pages" @scroll.passive="onScroll">
              <div
                v-for="slot in pageSlots"
                :key="slot.num"
                :ref="(element) => setPageRef(slot.num, element)"
                class="doc-preview-page"
                :style="{ aspectRatio: `${slot.w} / ${slot.h}` }"
              >
                <canvas
                  :ref="(element) => setCanvasRef(slot.num, element)"
                  class="doc-preview-canvas"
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

const pagesContainer = ref(null)
const pageSlots = ref([])
const pdfLoading = ref(false)
const pdfError = ref('')
const pdfPage = ref(1)
const pdfPages = ref(0)

const PDFJS_CDNS = [
  'https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/legacy',
  'https://unpkg.com/pdfjs-dist@4.10.38/legacy'
]

// 只渲染视口附近的页面，远离视口的页面释放画布，避免长文档占满内存
const RENDER_BUFFER = 1.5
const KEEP_BUFFER = 4

let pdfDocument = null
let pdfLibPromise = null
let scrollRaf = 0
const pageRefs = new Map()
const canvasRefs = new Map()
const renderedPages = new Set()
const pendingPages = new Set()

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

function setPageRef(pageNumber, element) {
  if (element) {
    pageRefs.set(pageNumber, element)
  } else {
    pageRefs.delete(pageNumber)
  }
}

function setCanvasRef(pageNumber, element) {
  if (element) {
    canvasRefs.set(pageNumber, element)
  } else {
    canvasRefs.delete(pageNumber)
  }
}

async function renderPageInto(pageNumber) {
  if (!pdfDocument || renderedPages.has(pageNumber) || pendingPages.has(pageNumber)) {
    return
  }
  const canvas = canvasRefs.get(pageNumber)
  const slot = pageRefs.get(pageNumber)
  if (!canvas || !slot) {
    return
  }
  pendingPages.add(pageNumber)
  try {
    const page = await pdfDocument.getPage(pageNumber)
    const baseViewport = page.getViewport({ scale: 1 })
    const width = slot.clientWidth || window.innerWidth
    const scale = Math.min(2.4, Math.max(0.4, (width - 2) / baseViewport.width))
    const viewport = page.getViewport({ scale })
    const context = canvas.getContext('2d')
    if (!context) {
      throw new Error('无法创建画布')
    }
    const dpr = Math.min(2, Math.max(1, window.devicePixelRatio || 1))
    canvas.width = Math.floor(viewport.width * dpr)
    canvas.height = Math.floor(viewport.height * dpr)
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
    // 用真实页面比例校正占位高度，减少翻页时的跳动
    slot.style.aspectRatio = `${Math.round(baseViewport.width)} / ${Math.round(baseViewport.height)}`
    renderedPages.add(pageNumber)
  } catch (error) {
    // 渲染失败保留占位，滚动回该页时会再次尝试
  } finally {
    pendingPages.delete(pageNumber)
  }
}

function releasePage(pageNumber) {
  const canvas = canvasRefs.get(pageNumber)
  if (canvas) {
    canvas.width = 0
    canvas.height = 0
  }
  renderedPages.delete(pageNumber)
}

function updateActivePage() {
  const container = pagesContainer.value
  if (!container) {
    return
  }
  const probe = container.scrollTop + container.clientHeight * 0.4
  let current = pdfPage.value
  for (const slot of pageSlots.value) {
    const element = pageRefs.get(slot.num)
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
}

function renderVisiblePages() {
  const container = pagesContainer.value
  if (!container || !pdfDocument) {
    return
  }
  const height = container.clientHeight || 1
  const top = container.scrollTop
  const renderMin = top - height * RENDER_BUFFER
  const renderMax = top + height * (1 + RENDER_BUFFER)
  const keepMin = top - height * KEEP_BUFFER
  const keepMax = top + height * (1 + KEEP_BUFFER)
  for (const slot of pageSlots.value) {
    const element = pageRefs.get(slot.num)
    if (!element) {
      continue
    }
    const slotTop = element.offsetTop
    const slotBottom = slotTop + element.offsetHeight
    const inRender = slotBottom >= renderMin && slotTop <= renderMax
    if (inRender) {
      if (!renderedPages.has(slot.num)) {
        renderPageInto(slot.num)
      }
    } else if (renderedPages.has(slot.num) && (slotBottom < keepMin || slotTop > keepMax)) {
      releasePage(slot.num)
    }
  }
  updateActivePage()
}

function onScroll() {
  if (scrollRaf) {
    return
  }
  scrollRaf = requestAnimationFrame(() => {
    scrollRaf = 0
    renderVisiblePages()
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
    const firstPage = await doc.getPage(1)
    const baseViewport = firstPage.getViewport({ scale: 1 })
    pageSlots.value = Array.from({ length: doc.numPages }, (_, index) => ({
      num: index + 1,
      w: Math.round(baseViewport.width),
      h: Math.round(baseViewport.height)
    }))
    // 先让加载占位退出，确保画布挂载后再按视口渲染
    pdfLoading.value = false
    await nextTick()
    renderVisiblePages()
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
  const container = pagesContainer.value
  const element = pageRefs.get(target)
  if (!container || !element) {
    return
  }
  container.scrollTo({ top: Math.max(0, element.offsetTop - 6), behavior: 'smooth' })
  pdfPage.value = target
}

function destroyPdf() {
  if (scrollRaf) {
    cancelAnimationFrame(scrollRaf)
    scrollRaf = 0
  }
  if (pdfDocument) {
    pdfDocument.destroy()
    pdfDocument = null
  }
  pageSlots.value = []
  pageRefs.clear()
  canvasRefs.clear()
  renderedPages.clear()
  pendingPages.clear()
  pdfLoading.value = false
  pdfError.value = ''
  pdfPage.value = 1
  pdfPages.value = 0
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
    }
  }
)

function handleResize() {
  if (!props.mobile || !pdfDocument) {
    return
  }
  for (const pageNumber of Array.from(renderedPages)) {
    releasePage(pageNumber)
  }
  renderVisiblePages()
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
  gap: 12px;
  color: #606266;
  font-size: 13px;
}

.doc-preview-pages {
  position: relative;
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  padding: 6px;
  border-radius: 6px;
  background: #eef1f5;
}

.doc-preview-page {
  position: relative;
  width: 100%;
  margin: 0 auto 10px;
  overflow: hidden;
  background: #ffffff;
  box-shadow: 0 1px 6px rgba(0, 0, 0, 0.08);
}

.doc-preview-page:last-child {
  margin-bottom: 0;
}

.doc-preview-canvas {
  position: absolute;
  inset: 0;
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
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
