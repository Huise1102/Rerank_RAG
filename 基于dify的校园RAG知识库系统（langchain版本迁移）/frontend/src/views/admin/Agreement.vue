<template>
  <div class="page">
    <div class="page-header">
      <div class="muted">
        用户登录时需勾选同意本协议。修改版本号并保存后，所有用户需要重新阅读并同意。
      </div>
      <div class="header-actions">
        <el-button :disabled="saving" @click="previewVisible = true">预览</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存并发布</el-button>
      </div>
    </div>

    <section class="panel">
      <div class="panel-head">
        <div class="panel-title">协议设置</div>
        <span class="muted">上次更新：{{ form.updated_at || '尚未发布' }}</span>
      </div>
      <el-form :model="form" label-width="90px">
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="标题">
              <el-input v-model="form.title" maxlength="200" show-word-limit />
            </el-form-item>
          </el-col>
          <el-col :span="6">
            <el-form-item label="版本">
              <el-input v-model="form.version" maxlength="40" placeholder="如 1.1" />
            </el-form-item>
          </el-col>
          <el-col :span="6">
            <el-form-item label="生效日期">
              <el-date-picker
                v-model="form.effective_date"
                type="date"
                value-format="YYYY-MM-DD"
                placeholder="选择日期"
                style="width: 100%"
              />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="正文">
          <el-input
            v-model="form.content"
            type="textarea"
            :autosize="{ minRows: 16, maxRows: 30 }"
            placeholder="支持 Markdown 格式"
          />
        </el-form-item>
        <div class="muted form-tip">
          建议保持“内部测试”说明、使用范围、信息内容规范、隐私说明等章节；修改版本号才会触发用户重新同意。
        </div>
      </el-form>
    </section>

    <section class="panel records-panel">
      <div class="panel-head">
        <div class="panel-title">
          签署记录
          <span class="count">共 {{ records.total }} 条</span>
        </div>
        <el-button size="small" :loading="recordsLoading" @click="loadRecords">刷新</el-button>
      </div>
      <el-table v-loading="recordsLoading" :data="records.items" size="small" border>
        <el-table-column prop="username" label="账号" width="140" show-overflow-tooltip />
        <el-table-column prop="display_name" label="姓名" width="140" show-overflow-tooltip />
        <el-table-column prop="agreement_version" label="协议版本" width="110" />
        <el-table-column label="端" width="90">
          <template #default="{ row }">{{ clientLabel(row.client) }}</template>
        </el-table-column>
        <el-table-column prop="ip" label="IP" width="150" show-overflow-tooltip />
        <el-table-column label="同意时间" min-width="170">
          <template #default="{ row }">{{ formatTime(row.agreed_at) }}</template>
        </el-table-column>
      </el-table>
      <div class="pager">
        <el-pagination
          v-model:current-page="records.page"
          v-model:page-size="records.page_size"
          :total="records.total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @current-change="loadRecords"
          @size-change="loadRecords"
        />
      </div>
    </section>

    <el-dialog v-model="previewVisible" title="协议预览" width="720px">
      <div class="preview-meta muted">
        版本 {{ form.version || '-' }} · 生效日期 {{ form.effective_date || '-' }}
      </div>
      <div class="preview-body" v-html="previewHtml"></div>
      <template #footer>
        <el-button @click="previewVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import {
  getAdminAgreement,
  getAgreementRecords,
  updateAdminAgreement
} from '../../api/agreements'

const form = reactive({
  title: '',
  version: '',
  effective_date: '',
  content: '',
  updated_at: ''
})
const saving = ref(false)
const previewVisible = ref(false)
const recordsLoading = ref(false)
const records = reactive({ items: [], total: 0, page: 1, page_size: 20 })

const clientLabels = { admin: '管理端', user: '用户端', mobile: '手机端' }
const previewHtml = computed(() => DOMPurify.sanitize(marked.parse(form.content || '')))

function clientLabel(client) {
  return clientLabels[client] || client
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function load() {
  const data = await getAdminAgreement()
  form.title = data.title || ''
  form.version = data.version || ''
  form.effective_date = data.effective_date || ''
  form.content = data.content || ''
  form.updated_at = data.updated_at || ''
}

async function loadRecords() {
  recordsLoading.value = true
  try {
    const data = await getAgreementRecords({
      page: records.page,
      page_size: records.page_size
    })
    records.items = data.items || []
    records.total = data.total || 0
  } finally {
    recordsLoading.value = false
  }
}

async function save() {
  if (!form.title.trim() || !form.version.trim() || !form.effective_date || !form.content.trim()) {
    ElMessage.warning('标题、版本、生效日期和正文均不能为空')
    return
  }
  saving.value = true
  try {
    const data = await updateAdminAgreement({
      title: form.title,
      version: form.version,
      effective_date: form.effective_date,
      content: form.content
    })
    form.updated_at = data.updated_at || ''
    ElMessage.success('已保存，用户下次登录需同意该版本')
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  load()
  loadRecords()
})
</script>

<style scoped>
.page {
  overflow-y: auto;
}

.panel {
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 10px;
  padding: 14px 16px;
  margin-bottom: 12px;
}

.panel-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.panel-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

.panel-title::before {
  content: '';
  width: 3px;
  height: 14px;
  border-radius: 2px;
  background: #0f9d8f;
}

.count {
  font-size: 12px;
  font-weight: 400;
  color: #9ca3af;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.form-tip {
  font-size: 12px;
  line-height: 1.6;
  margin-top: -4px;
}

.page .panel.records-panel {
  flex: none;
  min-height: 360px;
}

.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.preview-meta {
  margin-bottom: 8px;
  font-size: 12px;
}

.preview-body {
  max-height: 60vh;
  overflow-y: auto;
  line-height: 1.7;
  font-size: 14px;
  color: #303133;
  word-break: break-word;
}

.preview-body :deep(h1) {
  margin: 0 0 12px;
  font-size: 20px;
}

.preview-body :deep(h2) {
  margin: 18px 0 8px;
  font-size: 16px;
}

.preview-body :deep(p) {
  margin: 8px 0;
}

.preview-body :deep(ol),
.preview-body :deep(ul) {
  margin: 8px 0;
  padding-left: 22px;
}
</style>
