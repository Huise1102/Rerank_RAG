<template>
  <el-dialog
    :model-value="modelValue"
    :title="dialogTitle"
    :width="mobile ? '100%' : '82%'"
    :fullscreen="mobile"
    top="4vh"
    destroy-on-close
    class="cite-source-dialog"
    @update:model-value="(value) => emit('update:modelValue', value)"
    @closed="cleanup"
  >
    <div v-if="citation" class="cite-source-meta">
      <span class="cite-source-index">[{{ citation.index }}]</span>
      <span class="cite-source-title">{{ citation.doc_title || citation.filename }}</span>
      <el-tag v-if="citation.version_label" size="small" type="info">
        {{ citation.version_label }}
      </el-tag>
      <span v-if="citation.doc_no">文号 {{ citation.doc_no }}</span>
      <span v-if="citation.effective_date">生效 {{ citation.effective_date }}</span>
      <span v-if="citation.page">第 {{ citation.page }} 页</span>
    </div>

    <div v-loading="loading" class="cite-source-body">
      <div v-if="error" class="cite-source-state">
        <p>{{ error }}</p>
        <el-button size="small" @click="load">重新加载</el-button>
      </div>

      <template v-else-if="kind === 'pdf'">
        <div v-if="pdfLoading" class="cite-source-state">
          <p>正在定位引用原文…</p>
        </div>
        <div v-else-if="pdfError" class="cite-source-state">
          <p>{{ pdfError }}</p>
          <div class="cite-source-snippet">{{ citation.text || citation.snippet }}</div>
          <el-button type="primary" size="small" @click="openExternal">打开原文</el-button>
          <el-button size="small" @click="download">下载原文</el-button>
        </div>
        <template v-else>
          <div ref="pagesContainer" class="cite-pages">
            <section
              v-for="page in pages"
              :key="page.pageNumber"
              :ref="(element) => setPageRef(page.pageNumber, element)"
              class="cite-page"
            >
              <div class="cite-page-head">第 {{ page.pageNumber }} 页</div>
              <div class="cite-canvas-wrap">
                <canvas
                  :ref="(element) => setCanvasRef(page.pageNumber, element)"
                  class="cite-canvas"
                ></canvas>
                <div class="cite-highlight-layer">
                  <span
                    v-for="(box, boxIndex) in page.highlights"
                    :key="boxIndex"
                    class="cite-highlight"
                    :style="boxStyle(box)"
                  ></span>
                </div>
              </div>
            </section>
          </div>
          <div v-if="showLocateHint" class="cite-locate-hint">
            未能在页面文字层精确定位引用片段，已定位到第 {{ citation.page }} 页。
          </div>
        </template>
      </template>

      <div v-else-if="kind === 'text'" class="cite-source-text">{{ textContent }}</div>

      <div v-else-if="!loading" class="cite-source-state">
        <p>该格式暂不支持页面高亮，可查看引用片段或下载原文。</p>
        <div v-if="citation.text || citation.snippet" class="cite-source-snippet">
          {{ citation.text || citation.snippet }}
        </div>
        <el-button type="primary" size="small" @click="download">下载原文</el-button>
      </div>
    </div>

    <template #footer>
      <span v-if="pages.length" class="cite-source-page-hint">
        已定位：{{ pageRangeLabel }}
      </span>
      <span v-if="citations.length > 1" class="cite-source-nav">
        引用 {{ citationIndex + 1 }} / {{ citations.length }}
      </span>
      <el-button
        v-if="citations.length > 1"
        size="small"
        :disabled="citationIndex <= 0"
        @click="go(-1)"
      >
        上一处
      </el-button>
      <el-button
        v-if="citations.length > 1"
        size="small"
        :disabled="citationIndex >= citations.length - 1"
        @click="go(1)"
      >
        下一处
      </el-button>
      <el-button @click="close">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import * as pdfjsLib from 'pdfjs-dist/legacy/build/pdf.mjs'
import pdfWorkerUrl from 'pdfjs-dist/legacy/build/pdf.worker.min.mjs?url'
import { previewVisibleDocument } from '../api/knowledge'

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  citation: { type: Object, default: null },
  citations: { type: Array, default: () => [] },
  citationIndex: { type: Number, default: 0 },
  mobile: { type: Boolean, default: false }
})

const emit = defineEmits(['update:modelValue', 'update:citation-index'])

const loading = ref(false)
const error = ref('')
const kind = ref('')
const textContent = ref('')
const blobUrl = ref('')
const blobData = ref(null)

const pdfLoading = ref(false)
const pdfError = ref('')
const pages = ref([])
const showLocateHint = ref(false)
const targetPage = ref(1)
const pagesContainer = ref(null)

const pageRefs = new Map()
const canvasRefs = new Map()

let pdfLib = null
let pdfDocument = null
let renderToken = 0
let loadedDocumentId = ''
let loadSeq = 0

async function loadPdfJs() {
  return pdfjsLib
}

const dialogTitle = computed(() => {
  const title = props.citation?.doc_title || props.citation?.filename || '引用原文'
  return `引用原文 · ${title}`
})

const pageRangeLabel = computed(() => {
  if (!pages.value.length) {
    return ''
  }
  const first = pages.value[0].pageNumber
  const last = pages.value[pages.value.length - 1].pageNumber
  return first === last ? `第 ${first} 页` : `第 ${first}–${last} 页`
})

const IGNORABLE = /[\s\u3000，。；：、！？,.!?;:（）()\[\]【】《》“”"'‘’—－-]/

function normalizeText(value) {
  return String(value || '')
    .toLowerCase()
    .split('')
    .filter((char) => !IGNORABLE.test(char))
    .join('')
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

function boxStyle(box) {
  return {
    left: `${box.left}px`,
    top: `${box.top}px`,
    width: `${box.width}px`,
    height: `${box.height}px`
  }
}

function mergeRects(rects) {
  const sorted = [...rects].sort((a, b) => a.top - b.top || a.left - b.left)
  const lines = []
  for (const rect of sorted) {
    const line = lines.find((item) => Math.abs(item.top - rect.top) < Math.max(4, rect.height * 0.55))
    if (!line) {
      lines.push({
        top: rect.top,
        left: rect.left,
        right: rect.left + rect.width,
        bottom: rect.top + rect.height
      })
      continue
    }
    line.top = Math.min(line.top, rect.top)
    line.left = Math.min(line.left, rect.left)
    line.right = Math.max(line.right, rect.left + rect.width)
    line.bottom = Math.max(line.bottom, rect.top + rect.height)
  }
  return lines.map((line) => ({
    left: line.left,
    top: line.top,
    width: Math.max(1, line.right - line.left),
    height: Math.max(1, line.bottom - line.top)
  }))
}

function findMatch(pageText, citation) {
  const candidates = [
    normalizeText(citation.text || citation.snippet),
    normalizeText(citation.text || citation.snippet).slice(0, 80),
    normalizeText(citation.text || citation.snippet).slice(0, 40),
    normalizeText(citation.article_no)
  ].filter((item) => item.length >= 6)

  for (const candidate of candidates) {
    const index = pageText.indexOf(candidate)
    if (index >= 0) {
      return { index, length: candidate.length }
    }
  }
  return null
}

async function buildHighlights(page, viewport, citation) {
  if (!citation || !pdfLib) {
    return []
  }
  const content = await page.getTextContent({ includeMarkedContent: false })
  const chars = []

  for (const item of content.items) {
    if (!item?.str) {
      continue
    }
    const transform = pdfLib.Util.transform(viewport.transform, item.transform)
    const fontHeight = Math.abs(transform[3]) || (item.height || 12) * viewport.scale
    const itemWidth = (item.width || 0) * viewport.scale
    const itemLeft = transform[4]
    const itemTop = transform[5] - fontHeight
    const length = item.str.length

    for (let index = 0; index < length; index += 1) {
      const char = item.str[index]
      if (IGNORABLE.test(char)) {
        continue
      }
      chars.push({
        char: char.toLowerCase(),
        left: itemLeft + (itemWidth * index) / length,
        top: itemTop,
        width: itemWidth / length,
        height: fontHeight * 1.12
      })
    }
  }

  const pageText = chars.map((item) => item.char).join('')
  const match = findMatch(pageText, citation)
  if (!match) {
    return []
  }

  const matched = chars.slice(match.index, match.index + match.length)
  return mergeRects(
    matched
      .filter((item) => Number.isFinite(item.left) && Number.isFinite(item.top))
      .map((item) => ({
        left: item.left,
        top: item.top,
        width: Math.max(1, item.width),
        height: Math.max(1, item.height)
      }))
  )
}

async function renderPage(page, token) {
  if (!pdfDocument) {
    return
  }
  const canvas = canvasRefs.get(page.pageNumber)
  const pageElement = pageRefs.get(page.pageNumber)
  const wrapper = pageElement?.querySelector('.cite-canvas-wrap')
  if (!canvas || !wrapper) {
    return
  }

  const pdfPage = await pdfDocument.getPage(page.pageNumber)
  const baseViewport = pdfPage.getViewport({ scale: 1 })
  const containerWidth = pageElement.clientWidth || wrapper.clientWidth || 640
  const scale = Math.min(
    2.2,
    Math.max(0.6, (containerWidth - 16) / baseViewport.width)
  )
  const viewport = pdfPage.getViewport({ scale })
  const context = canvas.getContext('2d')
  if (!context) {
    throw new Error('无法创建画布')
  }

  const maxPixelWidth = 2200
  const ratio = Math.max(
    1,
    Math.min(3, window.devicePixelRatio || 1, maxPixelWidth / viewport.width)
  )
  canvas.width = Math.floor(viewport.width * ratio)
  canvas.height = Math.floor(viewport.height * ratio)
  canvas.style.width = `${Math.floor(viewport.width)}px`
  canvas.style.maxWidth = '100%'
  canvas.style.height = 'auto'

  const task = pdfPage.render({
    canvasContext: context,
    viewport,
    transform: ratio > 1 ? [ratio, 0, 0, ratio, 0, 0] : null
  })
  try {
    await task.promise
  } catch (renderError) {
    if (renderError?.name !== 'RenderingCancelledException') {
      throw renderError
    }
  }

  if (token !== renderToken || !props.modelValue) {
    return
  }

  page.highlights = await buildHighlights(pdfPage, viewport, props.citation)
  showLocateHint.value = pages.value.some((item) => item.highlights.length > 0) === false
}

function resetPdf() {
  renderToken += 1
  if (pdfDocument) {
    pdfDocument.destroy()
    pdfDocument = null
  }
  pdfLoading.value = false
  pdfError.value = ''
  pages.value = []
  showLocateHint.value = false
  targetPage.value = 1
  pageRefs.clear()
  canvasRefs.clear()
}

async function loadPdf(blob) {
  resetPdf()
  pdfLoading.value = true
  pdfError.value = ''
  try {
    const lib = await loadPdfJs()
    pdfLib = lib
    const data = new Uint8Array(await blob.arrayBuffer())
    const document = await lib.getDocument({ data }).promise
    if (!props.modelValue) {
      document.destroy()
      return
    }

    pdfDocument = document
    const requestedPage = Number(props.citation?.page)
    const center = Number.isFinite(requestedPage) && requestedPage > 0 ? requestedPage : 1
    let start = Math.max(1, Math.min(center - 1, document.numPages - 2))
    const end = Math.min(document.numPages, start + 2)
    if (end - start < 2) {
      start = Math.max(1, end - 2)
    }

    targetPage.value = Math.min(Math.max(center, start), end)
    pages.value = Array.from({ length: end - start + 1 }, (_, index) => ({
      pageNumber: start + index,
      highlights: []
    }))
    showLocateHint.value = false

    // 先退出加载占位，等 canvas 挂载后再渲染，避免首屏空白
    pdfLoading.value = false
    await nextTick()

    const token = ++renderToken
    for (const page of pages.value) {
      if (token !== renderToken || !props.modelValue) {
        return
      }
      await renderPage(page, token)
    }
    await nextTick()
    const targetElement = pageRefs.get(targetPage.value)
    if (targetElement && pagesContainer.value) {
      pagesContainer.value.scrollTop = targetElement.offsetTop
    }
  } catch (error) {
    if (props.modelValue) {
      pdfError.value = '引用原文加载失败，可打开原文或下载查看'
    }
  } finally {
    pdfLoading.value = false
  }
}

async function load() {
  const documentId = props.citation?.document_id
  if (!documentId) {
    error.value = '这条引用没有关联可预览的文档'
    loading.value = false
    return
  }

  const canReuse = documentId === loadedDocumentId && blobData.value
  if (!canReuse) {
    cleanup()
  } else {
    resetPdf()
    error.value = ''
    loading.value = false
  }
  const seq = ++loadSeq
  loading.value = true
  try {
    const blob = canReuse ? blobData.value : await previewVisibleDocument(documentId)
    if (seq !== loadSeq || !props.modelValue || props.citation?.document_id !== documentId) {
      return
    }
    blobData.value = blob
    loadedDocumentId = documentId
    const filename = String(props.citation.filename || '')
    let isPdf =
      String(blob.type || '').toLowerCase().includes('pdf') || /\.pdf$/i.test(filename)
    if (!isPdf) {
      try {
        isPdf = (await blob.slice(0, 5).text()).startsWith('%PDF-')
      } catch {
        isPdf = false
      }
    }
    if (isPdf) {
      if (!blobUrl.value) {
        blobUrl.value = URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }))
      }
      kind.value = 'pdf'
      loading.value = false
      await loadPdf(blob)
    } else {
      textContent.value = await blob.text()
      kind.value = 'text'
    }
  } catch (error) {
    if (seq === loadSeq && props.modelValue && props.citation?.document_id === documentId) {
      error.value = '引用原文加载失败，可能无查看权限或文件不存在'
    }
  } finally {
    if (seq === loadSeq) {
      loading.value = false
    }
  }
}

function cleanup() {
  loadSeq += 1
  resetPdf()
  if (blobUrl.value) {
    URL.revokeObjectURL(blobUrl.value)
    blobUrl.value = ''
  }
  blobData.value = null
  loadedDocumentId = ''
  textContent.value = ''
  kind.value = ''
  error.value = ''
  loading.value = false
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
  link.download = props.citation?.filename || props.citation?.doc_title || 'document'
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function close() {
  emit('update:modelValue', false)
}

function go(offset) {
  const next = props.citationIndex + offset
  if (next >= 0 && next < props.citations.length) {
    emit('update:citation-index', next)
  }
}

watch(
  [
    () => props.modelValue,
    () => props.citationIndex,
    () => props.citation?.document_id,
    () => props.citation?.page
  ],
  ([visible]) => {
    if (visible) {
      load()
    }
  },
  { immediate: true }
)

onBeforeUnmount(cleanup)
</script>

<style scoped>
.cite-source-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 12px;
  color: #606266;
  font-size: 13px;
}

.cite-source-index {
  color: #409eff;
  font-weight: 600;
}

.cite-source-title {
  color: #303133;
  font-weight: 600;
}

.cite-source-body {
  min-height: 180px;
}

.cite-source-state {
  padding: 48px 16px;
  text-align: center;
  color: #909399;
}

.cite-source-state p {
  margin: 0 0 14px;
}

.cite-pages {
  position: relative;
  max-height: 66vh;
  overflow-y: auto;
  padding: 8px;
  border-radius: 8px;
  background: #f5f7fa;
}

.cite-page {
  margin-bottom: 16px;
  text-align: center;
}

.cite-page:last-child {
  margin-bottom: 0;
}

.cite-page-head {
  margin-bottom: 6px;
  color: #606266;
  font-size: 12px;
  text-align: center;
}

.cite-canvas-wrap {
  position: relative;
  display: inline-block;
  max-width: 100%;
  margin: 0 auto;
}

.cite-canvas {
  display: block;
  max-width: 100%;
  height: auto;
  background: #ffffff;
  box-shadow: 0 1px 6px rgba(0, 0, 0, 0.08);
}

.cite-highlight-layer {
  position: absolute;
  inset: 0;
  pointer-events: none;
}

.cite-highlight {
  position: absolute;
  border: 1px solid rgba(230, 162, 0, 0.9);
  border-radius: 2px;
  background: rgba(255, 214, 102, 0.35);
  box-sizing: border-box;
}

.cite-locate-hint {
  margin: 10px 0 0;
  padding: 8px 12px;
  border-radius: 6px;
  background: #fdf6ec;
  color: #b88230;
  font-size: 12px;
  line-height: 1.6;
}

.cite-source-snippet {
  margin-top: 12px;
  padding: 12px 14px;
  border-left: 3px solid #409eff;
  border-radius: 4px;
  background: #f4f8ff;
  color: #303133;
  font-size: 13px;
  line-height: 1.8;
  white-space: pre-wrap;
  word-break: break-word;
}

.cite-source-text {
  max-height: 66vh;
  overflow-y: auto;
  padding: 16px 18px;
  border-radius: 6px;
  background: #f7f8fa;
  line-height: 1.8;
  font-size: 14px;
  white-space: pre-wrap;
  word-break: break-word;
}

.cite-source-page-hint {
  margin-right: 12px;
  color: #909399;
  font-size: 12px;
}

.cite-source-nav {
  margin-right: 12px;
  color: #409eff;
  font-size: 12px;
}
</style>
