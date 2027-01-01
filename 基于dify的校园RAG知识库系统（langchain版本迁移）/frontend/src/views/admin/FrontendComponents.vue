<template>
  <div class="page">
    <div class="page-header">
      <div class="muted">
        控制问答页额外展示内容。开关只影响界面展示，不改变检索、生成、权限和日志。
      </div>
      <div class="header-actions">
        <el-tag v-if="dirty" type="warning" size="small">有未保存修改</el-tag>
        <el-button :disabled="saving" @click="restoreDefaults">恢复默认</el-button>
        <el-button type="primary" :loading="saving" :disabled="!dirty" @click="save">保存</el-button>
      </div>
    </div>

    <section class="panel">
      <div class="panel-head">
        <div class="panel-title">
          组件列表
          <span class="count">共 {{ filteredItems.length }} 个</span>
        </div>
      </div>

      <div class="filter-bar">
        <el-input
          v-model="filters.keyword"
          placeholder="搜索名称、key 或说明"
          clearable
          style="width: 240px"
        />
        <el-select v-model="filters.client" placeholder="适用端" clearable style="width: 130px">
          <el-option label="管理端" value="admin" />
          <el-option label="用户端" value="user" />
          <el-option label="手机端" value="mobile" />
        </el-select>
        <el-select v-model="filters.status" placeholder="状态" clearable style="width: 130px">
          <el-option label="至少一端启用" value="enabled" />
          <el-option label="全部停用" value="disabled" />
        </el-select>
      </div>

      <div class="table-wrap">
        <el-table
          v-loading="loading"
          :data="filteredItems"
          size="small"
          border
          height="100%"
          table-layout="fixed"
        >
        <el-table-column label="组件" min-width="200">
          <template #default="{ row }">
            <div class="component-name">{{ row.name }}</div>
            <div class="component-key">{{ row.key }}</div>
            <el-tag size="small" type="info">{{ row.category }}</el-tag>
            <el-tag v-if="row.policy === 'recommended_on'" size="small" type="warning">
              建议常开
            </el-tag>
            <el-tag v-if="row.policy === 'locked'" size="small" type="danger">锁定</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="适用端" width="150">
          <template #default="{ row }">
            <el-tag
              v-for="client in row.clients"
              :key="client"
              size="small"
              style="margin-right: 4px"
            >
              {{ clientLabel(client) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="location" label="出现位置" width="190" show-overflow-tooltip />
        <el-table-column label="管理端" width="85" align="center">
          <template #default="{ row }">
            <el-switch
              v-if="supports(row, 'admin')"
              v-model="row.enabled.admin"
              :disabled="row.policy === 'locked'"
            />
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="用户端" width="85" align="center">
          <template #default="{ row }">
            <el-switch
              v-if="supports(row, 'user')"
              v-model="row.enabled.user"
              :disabled="row.policy === 'locked'"
            />
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="手机端" width="85" align="center">
          <template #default="{ row }">
            <el-switch
              v-if="supports(row, 'mobile')"
              v-model="row.enabled.mobile"
              :disabled="row.policy === 'locked'"
            />
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="80">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">说明</el-button>
          </template>
        </el-table-column>
      </el-table>
      </div>

      <div class="footer-note">
        更新时间：{{ updatedAt || '尚未保存' }}。开关只影响客户端展示，不改变后端行为。
      </div>
    </section>

    <el-drawer
      v-model="detailVisible"
      :title="`组件说明 · ${current?.name || ''}`"
      size="420px"
    >
      <template v-if="current">
        <el-alert
          v-if="current.policy === 'recommended_on'"
          title="合规建议保持开启"
          type="warning"
          :closable="false"
          show-icon
          style="margin-bottom: 16px"
        />
        <div class="detail-block">
          <div class="detail-label">它是什么</div>
          <p>{{ current.description }}</p>
        </div>
        <div class="detail-block">
          <div class="detail-label">在哪里出现</div>
          <p>{{ current.location }}</p>
        </div>
        <div class="detail-block">
          <div class="detail-label">关闭后会发生什么</div>
          <p>{{ current.off_behavior }}</p>
        </div>
        <div class="detail-block">
          <div class="detail-label">适用端与当前状态</div>
          <div v-for="client in current.clients" :key="client" class="detail-status">
            <span>{{ clientLabel(client) }}</span>
            <el-tag size="small" :type="current.enabled[client] ? 'success' : 'info'">
              {{ current.enabled[client] ? '展示' : '隐藏' }}
            </el-tag>
          </div>
        </div>
        <div class="detail-block">
          <div class="detail-label">边界</div>
          <p>只控制界面展示，不影响检索、生成、权限判断和日志。隐藏不等于无权访问。</p>
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { onBeforeRouteLeave } from 'vue-router'
import {
  getAdminFrontendComponents,
  resetAdminFrontendComponents,
  updateAdminFrontendComponents
} from '../../api/frontendComponents'
import { useFrontendComponentsStore } from '../../stores/frontendComponents'

const componentStore = useFrontendComponentsStore()
const items = ref([])
const baseline = ref({})
const updatedAt = ref('')
const loading = ref(false)
const saving = ref(false)
const detailVisible = ref(false)
const current = ref(null)
const filters = reactive({ keyword: '', client: '', status: '' })

const clientLabels = { admin: '管理端', user: '用户端', mobile: '手机端' }

function clientLabel(client) {
  return clientLabels[client] || client
}

function supports(row, client) {
  return (row.clients || []).includes(client)
}

const enabledSnapshot = computed(() => {
  const snapshot = {}
  for (const row of items.value) {
    snapshot[row.key] = {}
    for (const client of row.clients || []) {
      snapshot[row.key][client] = Boolean(row.enabled?.[client])
    }
  }
  return snapshot
})

const dirty = computed(
  () => JSON.stringify(enabledSnapshot.value) !== JSON.stringify(baseline.value)
)

const filteredItems = computed(() => {
  const keyword = filters.keyword.trim().toLowerCase()
  return items.value.filter((row) => {
    if (keyword) {
      const haystack = [
        row.name,
        row.key,
        row.description,
        row.location,
        row.off_behavior
      ]
        .join(' ')
        .toLowerCase()
      if (!haystack.includes(keyword)) {
        return false
      }
    }
    if (filters.client && !supports(row, filters.client)) {
      return false
    }
    const enabledValues = Object.values(row.enabled || {})
    if (filters.status === 'enabled' && !enabledValues.some(Boolean)) {
      return false
    }
    if (filters.status === 'disabled' && enabledValues.some(Boolean)) {
      return false
    }
    return true
  })
})

function applyPayload(payload) {
  items.value = (payload.items || []).map((row) => ({
    ...row,
    enabled: { ...(row.enabled || {}) }
  }))
  baseline.value = JSON.parse(JSON.stringify(enabledSnapshot.value))
  updatedAt.value = payload.updated_at || ''
}

async function load() {
  loading.value = true
  try {
    const data = await getAdminFrontendComponents()
    applyPayload(data)
  } finally {
    loading.value = false
  }
}

function changedItems() {
  const changes = {}
  for (const row of items.value) {
    for (const client of row.clients || []) {
      const before = baseline.value?.[row.key]?.[client]
      const after = Boolean(row.enabled?.[client])
      if (before !== after) {
        changes[row.key] = changes[row.key] || {}
        changes[row.key][client] = after
      }
    }
  }
  return changes
}

async function save() {
  const changes = changedItems()
  if (!Object.keys(changes).length) {
    ElMessage.info('没有需要保存的修改')
    return
  }
  if (
    changes.answer_disclaimer &&
    Object.values(changes.answer_disclaimer).some((value) => value === false)
  ) {
    try {
      await ElMessageBox.confirm(
        '关闭回答免责声明会移除合规提示，确定保存？',
        '合规提示',
        { type: 'warning' }
      )
    } catch {
      return
    }
  }
  saving.value = true
  try {
    const data = await updateAdminFrontendComponents(changes)
    applyPayload(data)
    await componentStore.ensureLoaded(true)
    ElMessage.success('已保存')
  } finally {
    saving.value = false
  }
}

async function restoreDefaults() {
  try {
    await ElMessageBox.confirm('恢复默认会打开所有组件，确定继续？', '恢复默认', {
      type: 'warning'
    })
  } catch {
    return
  }
  saving.value = true
  try {
    const data = await resetAdminFrontendComponents()
    applyPayload(data)
    await componentStore.ensureLoaded(true)
    ElMessage.success('已恢复默认')
  } finally {
    saving.value = false
  }
}

function openDetail(row) {
  current.value = row
  detailVisible.value = true
}

onMounted(load)

onBeforeRouteLeave(async () => {
  if (!dirty.value) {
    return true
  }
  try {
    await ElMessageBox.confirm('有未保存的修改，确定离开？', '未保存', {
      type: 'warning'
    })
    return true
  } catch {
    return false
  }
})
</script>

<style scoped>
.panel {
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 10px;
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.panel-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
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

.table-wrap {
  flex: 1;
  min-height: 0;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.filter-bar {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}

.component-name {
  font-weight: 600;
}

.component-key {
  color: #909399;
  font-size: 12px;
  margin-bottom: 4px;
}

.footer-note {
  margin-top: 12px;
  color: #909399;
  font-size: 12px;
}

.detail-block {
  margin-bottom: 18px;
}

.detail-label {
  font-weight: 600;
  margin-bottom: 6px;
}

.detail-block p {
  margin: 0;
  color: #606266;
  line-height: 1.7;
}

.detail-status {
  display: flex;
  justify-content: space-between;
  padding: 6px 0;
  border-bottom: 1px solid #f0f0f0;
}
</style>
