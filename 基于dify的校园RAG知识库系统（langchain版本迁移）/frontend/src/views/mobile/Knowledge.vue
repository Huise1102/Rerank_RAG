<template>
  <div ref="pageRef" class="m-kb-page">
    <template v-if="showList">
      <div class="m-kb-head">
        <div>
          <div class="m-kb-title">知识库</div>
          <div class="m-kb-sub">按部门与主题查找制度文件</div>
        </div>
        <el-button link type="primary" @click="goChat">去问答</el-button>
      </div>

      <el-input
        v-model="kbKeyword"
        class="m-kb-search"
        placeholder="搜索知识库名称或部门"
        clearable
      >
        <template #prefix>
          <el-icon><Search /></el-icon>
        </template>
      </el-input>

      <div v-if="loading" class="m-kb-loading">
        <el-icon class="is-loading" :size="22"><Loading /></el-icon>
        <span>正在加载知识库…</span>
      </div>

      <template v-else>
        <button
          v-for="kb in filteredKbs"
          :key="kb.id"
          type="button"
          class="m-kb-card"
          @click="openKb(kb)"
        >
          <div class="m-kb-card-top">
            <span class="m-kb-card-name">{{ kb.name }}</span>
            <el-tag
              size="small"
              :type="kb.visibility === 'public' ? 'success' : 'warning'"
              effect="light"
            >
              {{ visibilityLabel(kb.visibility) }}
            </el-tag>
          </div>
          <p class="m-kb-card-desc">{{ kb.description || '暂无描述' }}</p>
          <div class="m-kb-card-foot">
            <span>{{ kb.department_name || '全校' }}</span>
            <span v-if="kb.document_count != null">· {{ kb.document_count }} 篇</span>
            <span v-if="kb.chunk_count != null">· {{ kb.chunk_count }} 片段</span>
            <span class="m-kb-card-arrow">›</span>
          </div>
        </button>

        <div v-if="filteredKbs.length === 0" class="m-kb-empty">
          {{ kbs.length ? '没有匹配的知识库' : (error || '暂无可查看的知识库，请联系管理员发布知识库或检查账号权限。') }}
        </div>

        <el-collapse v-if="kbs.length" v-model="introOpen" class="m-kb-intro">
          <el-collapse-item title="知识库说明" name="intro">
            <p>
              知识库是问答系统回答问题的权威依据。系统会自动解析制度文件、切分条款并建立混合索引，
              提问时检索最相关的片段，再生成带原文出处的回答。
            </p>
            <div class="m-kb-intro-item">
              <strong>只收录生效内容</strong>
              <span>展示已发布且处于生效期的当前版本。</span>
            </div>
            <div class="m-kb-intro-item">
              <strong>按身份控制范围</strong>
              <span>全校公开知识库所有人可见，部门知识库仅本部门成员可见。</span>
            </div>
            <div class="m-kb-intro-item">
              <strong>原文随时核对</strong>
              <span>点击文档即可查看原文，回答中也会标注来源。</span>
            </div>
          </el-collapse-item>
        </el-collapse>
      </template>
    </template>

    <template v-else>
      <button class="m-kb-back" type="button" @click="backToList">‹ 返回知识库</button>

      <template v-if="detail && detail.id === selectedId">
        <section class="m-kb-summary">
          <div class="m-kb-summary-head">
            <h2>{{ detail.name }}</h2>
            <el-tag
              size="small"
              :type="detail.visibility === 'public' ? 'success' : 'warning'"
              effect="light"
            >
              {{ visibilityLabel(detail.visibility) }}
            </el-tag>
          </div>
          <p class="m-kb-desc">{{ detail.description || '该知识库暂无详细描述。' }}</p>

          <div class="m-kb-stats">
            <div class="m-kb-stat">
              <strong>{{ detail.document_count ?? documents.length }}</strong>
              <span>文档</span>
            </div>
            <div class="m-kb-stat">
              <strong>{{ detail.chunk_count ?? 0 }}</strong>
              <span>知识片段</span>
            </div>
            <div class="m-kb-stat">
              <strong>{{ detail.review_cycle_days || '-' }}</strong>
              <span>复核天数</span>
            </div>
          </div>

          <el-collapse v-model="metaOpen" class="m-kb-meta-collapse">
            <el-collapse-item title="知识库信息" name="meta">
              <div class="m-kb-meta">
                <div class="m-kb-meta-row">
                  <span>归属部门</span>
                  <strong>{{ detail.department_name || '全校' }}</strong>
                </div>
                <div class="m-kb-meta-row">
                  <span>责任人</span>
                  <strong>{{ detail.owner_name || '未设置' }}</strong>
                </div>
                <div class="m-kb-meta-row">
                  <span>分块策略</span>
                  <strong>{{ strategyLabel(detail.chunk_strategy) }}</strong>
                </div>
                <div class="m-kb-meta-row">
                  <span>最近更新</span>
                  <strong>{{ formatDateTime(detail.updated_at) }}</strong>
                </div>
              </div>
            </el-collapse-item>
          </el-collapse>
        </section>

        <div class="m-kb-section-head">
          <span>收录文档</span>
          <small>生效版本 · {{ filteredDocs.length }} 篇</small>
        </div>

        <el-input
          v-model="docKeyword"
          class="m-doc-search"
          placeholder="搜索文档名称或文号"
          clearable
        >
          <template #prefix>
            <el-icon><Search /></el-icon>
          </template>
        </el-input>

        <button
          v-for="doc in visibleDocs"
          :key="doc.id"
          type="button"
          class="m-doc-card"
          @click="openPreview(doc)"
        >
          <div class="m-doc-card-head">
            <span class="m-doc-title">{{ doc.title }}</span>
            <el-tag size="small" effect="plain">{{ (doc.file_type || '').toUpperCase() }}</el-tag>
          </div>
          <div class="m-doc-meta">
            <span v-if="doc.doc_no">{{ doc.doc_no }}</span>
            <span v-if="doc.version_label">{{ doc.version_label }}</span>
            <span>生效 {{ formatDate(doc.effective_date) }}</span>
          </div>
          <div class="m-doc-foot">
            <span>{{ formatSize(doc.size_bytes) }}</span>
            <span class="m-doc-action">查看原文 ›</span>
          </div>
        </button>

        <div v-if="filteredDocs.length === 0" class="m-kb-empty">
          {{ documents.length ? '没有匹配的文档' : '该知识库暂无可查看的文档' }}
        </div>

        <button v-if="hasMoreDocs" class="m-doc-more" type="button" @click="docLimit += 20">
          加载更多（剩余 {{ filteredDocs.length - visibleDocs.length }} 篇）
        </button>

        <p class="m-kb-note">
          文档内容由各责任部门维护。如发现内容有误或未覆盖，可在问答页提交疑难反馈。
        </p>
      </template>

      <div v-else class="m-kb-loading">
        <el-icon class="is-loading" :size="22"><Loading /></el-icon>
        <span>正在加载知识库…</span>
      </div>
    </template>

    <DocumentPreviewDialog
      v-if="previewVisible"
      v-model="previewVisible"
      :document="previewDocument"
      :mobile="true"
    />
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, onActivated, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Loading, Search } from '@element-plus/icons-vue'
const DocumentPreviewDialog = defineAsyncComponent(
  () => import('../../components/DocumentPreviewDialog.vue')
)
import {
  formatDate,
  formatDateTime,
  formatSize,
  strategyLabel,
  useKnowledgeBase,
  visibilityLabel
} from '../../composables/useKnowledgeBase'

const router = useRouter()
const pageRef = ref(null)
const introOpen = ref([])
const metaOpen = ref([])
const showList = ref(true)
const selectedId = ref(null)
const kbKeyword = ref('')
const docKeyword = ref('')
const docLimit = ref(20)

const {
  kbs,
  detail,
  documents,
  loading,
  error,
  previewVisible,
  previewDocument,
  load,
  selectKb,
  openPreview
} = useKnowledgeBase()

const filteredKbs = computed(() => {
  const keyword = kbKeyword.value.trim().toLowerCase()
  if (!keyword) {
    return kbs.value
  }
  return kbs.value.filter((kb) =>
    [kb.name, kb.description, kb.department_name]
      .filter(Boolean)
      .some((text) => String(text).toLowerCase().includes(keyword))
  )
})

const filteredDocs = computed(() => {
  const keyword = docKeyword.value.trim().toLowerCase()
  if (!keyword) {
    return documents.value
  }
  return documents.value.filter((doc) =>
    [doc.title, doc.filename, doc.doc_no]
      .filter(Boolean)
      .some((text) => String(text).toLowerCase().includes(keyword))
  )
})

const visibleDocs = computed(() => filteredDocs.value.slice(0, docLimit.value))
const hasMoreDocs = computed(() => filteredDocs.value.length > docLimit.value)

function scrollTop() {
  if (pageRef.value) {
    pageRef.value.scrollTop = 0
  }
}

function goChat() {
  router.push('/chat')
}

function openKb(kb) {
  docKeyword.value = ''
  docLimit.value = 20
  selectedId.value = kb.id
  showList.value = false
  scrollTop()
  selectKb(kb.id)
}

function backToList() {
  showList.value = true
  scrollTop()
}

watch(docKeyword, () => {
  docLimit.value = 20
})

onActivated(() => {
  showList.value = true
  load({ ifStale: true })
})
</script>

<style scoped>
.m-kb-page {
  flex: 1;
  min-width: 0;
  overflow-y: auto;
  padding: calc(12px + env(safe-area-inset-top)) 12px calc(18px + env(safe-area-inset-bottom));
  -webkit-overflow-scrolling: touch;
}

.m-kb-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.m-kb-title {
  color: #1f2d3d;
  font-size: 20px;
  font-weight: 600;
}

.m-kb-sub {
  margin-top: 4px;
  color: #909399;
  font-size: 12px;
}

.m-kb-search {
  margin-bottom: 12px;
}

.m-kb-search :deep(.el-input__wrapper),
.m-doc-search :deep(.el-input__wrapper) {
  border-radius: 10px;
  box-shadow: none;
  background: #fff;
  border: 1px solid #e4e7ed;
}

.m-kb-card {
  display: block;
  width: 100%;
  margin-bottom: 10px;
  padding: 14px;
  border: 1px solid #ebeef5;
  border-radius: 12px;
  background: #fff;
  text-align: left;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(31, 45, 61, 0.04);
}

.m-kb-card:active {
  background: #f5f9ff;
}

.m-kb-card-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.m-kb-card-name {
  color: #1f2d3d;
  font-size: 15px;
  font-weight: 600;
  line-height: 1.45;
}

.m-kb-card-desc {
  margin: 6px 0 0;
  color: #7a8797;
  font-size: 12px;
  line-height: 1.6;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.m-kb-card-foot {
  display: flex;
  align-items: center;
  gap: 2px;
  margin-top: 10px;
  color: #a0aaba;
  font-size: 11px;
}

.m-kb-card-arrow {
  margin-left: auto;
  color: #c0c8d2;
  font-size: 16px;
  line-height: 1;
}

.m-kb-back {
  margin-bottom: 10px;
  padding: 4px 0;
  border: none;
  background: transparent;
  color: #1f6fd0;
  font-size: 13px;
  cursor: pointer;
}

.m-kb-intro {
  margin-top: 14px;
  border: 1px solid #dbe7f6;
  border-radius: 10px;
  background: #f3f8ff;
  overflow: hidden;
}

.m-kb-intro :deep(.el-collapse-item__header) {
  padding: 0 12px;
  border: none;
  background: transparent;
  color: #1f2d3d;
  font-size: 14px;
  font-weight: 600;
}

.m-kb-intro :deep(.el-collapse-item__wrap) {
  border: none;
  background: transparent;
}

.m-kb-intro :deep(.el-collapse-item__content) {
  padding: 0 12px 12px;
}

.m-kb-intro p {
  margin: 0 0 10px;
  color: #5c6b7f;
  font-size: 13px;
  line-height: 1.75;
}

.m-kb-intro-item {
  margin-top: 8px;
  padding: 8px 10px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.75);
}

.m-kb-intro-item strong {
  display: block;
  color: #1f2d3d;
  font-size: 12px;
}

.m-kb-intro-item span {
  color: #7a8797;
  font-size: 12px;
  line-height: 1.6;
}

.m-kb-loading {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 60px 12px;
  color: #909399;
  font-size: 13px;
}

.m-kb-summary {
  padding: 14px;
  border-radius: 12px;
  background: #fff;
  box-shadow: 0 2px 10px rgba(31, 45, 61, 0.05);
}

.m-kb-summary-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.m-kb-summary-head h2 {
  margin: 0;
  color: #1f2d3d;
  font-size: 17px;
  line-height: 1.4;
}

.m-kb-desc {
  margin: 8px 0 12px;
  color: #5c6b7f;
  font-size: 13px;
  line-height: 1.75;
  white-space: pre-wrap;
}

.m-kb-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin-bottom: 4px;
}

.m-kb-stat {
  padding: 10px 8px;
  border-radius: 9px;
  background: #f7f9fc;
  text-align: center;
}

.m-kb-stat strong {
  display: block;
  color: #1f6fd0;
  font-size: 19px;
  line-height: 1.2;
}

.m-kb-stat span {
  color: #909399;
  font-size: 11px;
}

.m-kb-meta-collapse {
  margin-top: 6px;
  border: none;
}

.m-kb-meta-collapse :deep(.el-collapse-item__header) {
  height: 36px;
  border-bottom: none;
  color: #7a8797;
  font-size: 12px;
}

.m-kb-meta-collapse :deep(.el-collapse-item__wrap) {
  border-bottom: none;
}

.m-kb-meta-collapse :deep(.el-collapse-item__content) {
  padding-bottom: 0;
}

.m-kb-meta-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  padding: 4px 0;
  font-size: 12px;
}

.m-kb-meta-row span {
  flex: none;
  color: #a0aaba;
}

.m-kb-meta-row strong {
  overflow: hidden;
  color: #303133;
  font-weight: 500;
  text-align: right;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.m-kb-section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  margin: 16px 2px 8px;
}

.m-kb-section-head span {
  color: #1f2d3d;
  font-size: 14px;
  font-weight: 600;
}

.m-kb-section-head small {
  color: #a0aaba;
  font-size: 11px;
}

.m-doc-search {
  margin-bottom: 8px;
}

.m-doc-card {
  display: block;
  width: 100%;
  margin-bottom: 8px;
  padding: 12px;
  border: 1px solid #ebeef5;
  border-radius: 10px;
  background: #fff;
  text-align: left;
  cursor: pointer;
}

.m-doc-card:active {
  background: #f5f9ff;
}

.m-doc-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.m-doc-title {
  color: #1f2d3d;
  font-size: 14px;
  font-weight: 600;
  line-height: 1.5;
}

.m-doc-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  margin-top: 6px;
  color: #7a8797;
  font-size: 11px;
}

.m-doc-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 8px;
  color: #a0aaba;
  font-size: 11px;
}

.m-doc-action {
  color: #1f6fd0;
  font-weight: 600;
}

.m-doc-more {
  display: block;
  width: 100%;
  margin: 4px 0 8px;
  padding: 10px;
  border: 1px dashed #c9d8ea;
  border-radius: 10px;
  background: #f7faff;
  color: #1f6fd0;
  font-size: 12px;
  cursor: pointer;
}

.m-kb-empty {
  padding: 48px 16px;
  color: #909399;
  font-size: 13px;
  line-height: 1.8;
  text-align: center;
}

.m-kb-note {
  margin: 12px 2px 0;
  color: #a0aaba;
  font-size: 11px;
  line-height: 1.7;
}
</style>
