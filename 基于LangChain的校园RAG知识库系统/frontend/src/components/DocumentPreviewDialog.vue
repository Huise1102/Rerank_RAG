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
              <el-button size="small" :disabled="pdfPage <= 1" @click="changePdfPage(-1)">
                上一页
              </el-button>
              <span>第 {{ pdfPage }} / {{ pdfPages }} 页</span>
              <el-button size="small" :disabled="pdfPage >= pdfPages" @click="changePdfPage(1)">
                下一页
              </el-button>
            </div>
            <div class="doc-preview-canvas-wrap">
              <canvas ref="pdfCanvas" class="doc-preview-canvas"></canvas>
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
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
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

const pdfCanvas = ref(null)
const pdfLoading = ref(false)
const pdfError = ref('')
const pdfPage = ref(1)
const pdfPages = ref(0)

const PDFJS_CDNS = [
  'https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/legacy',
  'https://unpkg.com/pdfjs-dist@4.10.38/legacy'
]

let pdfDocument = null
let pdfRenderTask = null
let pdfLibPromise = null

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

async function renderPdfPage(pageNumber) {
  if (!pdfDocument || !pdfCanvas.value) {
    return
  }
  if (pdfRenderTask) {
    pdfRenderTask.cancel()
    pdfRenderTask = null
  }
  const page = await pdfDocument.getPage(pageNumber)
  const baseViewport = page.getViewport({ scale: 1 })
  const containerWidth = pdfCanvas.value.parentElement?.clientWidth || window.innerWidth
  const scale = Math.min(2.5, Math.max(0.5, (containerWidth - 24) / baseViewport.width))
  const viewport = page.getViewport({ scale })
  const canvas = pdfCanvas.value
  const context = canvas.getContext('2d')
  if (!context) {
    throw new Error('无法创建画布')
  }
  const ratio = Math.min(3, Math.max(1, window.devicePixelRatio || 1))
  canvas.width = Math.floor(viewport.width * ratio)
  canvas.height = Math.floor(viewport.height * ratio)
  canvas.style.width = '100%'
  canvas.style.maxWidth = `${Math.floor(viewport.width)}px`
  canvas.style.height = 'auto'
  pdfRenderTask = page.render({
    canvasContext: context,
    viewport,
    transform: ratio > 1 ? [ratio, 0, 0, ratio, 0, 0] : null
  })
  try {
    await pdfRenderTask.promise
  } catch (error) {
    if (error?.name !== 'RenderingCancelledException') {
      throw error
    }
  } finally {
    pdfRenderTask = null
  }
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
    // 先让加载占位退出，确保 canvas 已经挂载，再渲染第一页
    pdfLoading.value = false
    await nextTick()
    await renderPdfPage(1)
  } catch (error) {
    if (props.modelValue) {
      pdfError.value = 'PDF 预览加载失败，可打开原文或下载查看'
    }
  } finally {
    pdfLoading.value = false
  }
}

async function changePdfPage(delta) {
  const target = pdfPage.value + delta
  if (target < 1 || target > pdfPages.value) {
    return
  }
  pdfPage.value = target
  try {
    await renderPdfPage(target)
  } catch (error) {
    pdfError.value = 'PDF 页面加载失败，可打开原文或下载查看'
  }
}

function destroyPdf() {
  if (pdfRenderTask) {
    try {
      pdfRenderTask.cancel()
    } catch {
      // 取消渲染无需处理
    }
    pdfRenderTask = null
  }
  if (pdfDocument) {
    pdfDocument.destroy()
    pdfDocument = null
  }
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

onBeforeUnmount(destroyPdf)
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
}

.doc-preview-body {
  min-height: 160px;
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
  flex-direction: column;
  gap: 10px;
}

.doc-preview-toolbar {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  color: #606266;
  font-size: 13px;
}

.doc-preview-canvas-wrap {
  max-height: 65vh;
  overflow: auto;
  padding: 8px;
  border-radius: 6px;
  background: #f5f7fa;
  text-align: center;
}

.doc-preview-canvas {
  display: block;
  margin: 0 auto;
  max-width: 100%;
  height: auto;
  background: #ffffff;
  box-shadow: 0 1px 6px rgba(0, 0, 0, 0.08);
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
