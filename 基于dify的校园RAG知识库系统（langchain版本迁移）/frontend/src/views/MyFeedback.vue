<template>
  <div class="page" style="height: 100%; overflow-y: auto; padding-top: calc(12px + env(safe-area-inset-top))">
    <div class="page-header">
      <div>
        <div class="page-title">我的反馈</div>
        <p class="page-sub">查看疑难提交与转人工工单的处理进度，1 个工作日内首次响应。</p>
      </div>
      <el-button plain @click="load">刷新</el-button>
    </div>
    <section class="feedback-panel">
      <el-table class="feedback-table" :data="items" size="small" border>
        <el-table-column prop="ticket_no" label="工单号" width="190" />
        <el-table-column label="来源" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.kind === 'transfer' ? 'warning' : 'info'">
              {{ row.kind === 'transfer' ? '转人工' : '反馈' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="feedback_type" label="类型" width="140" />
        <el-table-column prop="description" label="问题描述" show-overflow-tooltip />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="提交时间" width="180">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="100">
          <template #default="{ row }">
            <el-button link type="primary" @click="showDetail(row)">查看</el-button>
          </template>
        </el-table-column>
      </el-table>
    </section>

    <div class="feedback-cards">
      <button v-for="row in items" :key="row.id" class="feedback-card" type="button" @click="showDetail(row)">
        <div class="fc-head">
          <el-tag size="small" :type="row.kind === 'transfer' ? 'warning' : 'info'">
            {{ row.kind === 'transfer' ? '转人工' : '反馈' }}
          </el-tag>
          <el-tag size="small" :type="statusType(row.status)">{{ statusLabel(row.status) }}</el-tag>
          <span class="fc-time">{{ formatTime(row.created_at) }}</span>
        </div>
        <div class="fc-type">{{ row.feedback_type }}</div>
        <div class="fc-desc">{{ row.description }}</div>
        <div class="fc-foot">
          <span>{{ row.ticket_no }}</span>
          <span class="fc-more">查看 ›</span>
        </div>
      </button>
    </div>

    <div v-if="items.length === 0" class="empty-hint">暂无反馈记录</div>

    <el-dialog v-model="detailVisible" title="反馈详情" width="min(680px, 92%)">
      <div v-if="detail">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="工单号">{{ detail.ticket_no }}</el-descriptions-item>
          <el-descriptions-item label="状态">{{ statusLabel(detail.status) }}</el-descriptions-item>
          <el-descriptions-item label="类型">{{ detail.feedback_type }}</el-descriptions-item>
          <el-descriptions-item label="提交时间">{{ formatTime(detail.created_at) }}</el-descriptions-item>
          <el-descriptions-item label="知识库">{{ detail.kb_name || '未关联' }}</el-descriptions-item>
          <el-descriptions-item label="策略">{{ detail.strategy || '未记录' }}</el-descriptions-item>
          <el-descriptions-item label="首次响应">{{ formatTime(detail.first_response_at) || '待响应' }}</el-descriptions-item>
          <el-descriptions-item label="转办说明">{{ detail.transfer_reason || '无' }}</el-descriptions-item>
        </el-descriptions>
        <p class="muted">人工转办承诺：1 个工作日内首次响应，3 个工作日内办结。</p>

        <h4>问题描述</h4>
        <p class="detail-text">{{ detail.description }}</p>
        <h4 v-if="detail.expected_answer">期望答案</h4>
        <p v-if="detail.expected_answer" class="detail-text">{{ detail.expected_answer }}</p>
        <h4>原问题</h4>
        <p class="detail-text">{{ detail.question_snapshot || '无' }}</p>
        <h4>系统答案</h4>
        <p class="detail-text">{{ detail.answer_snapshot || '无' }}</p>
        <h4>管理员回复</h4>
        <p class="detail-text">{{ detail.reply || '暂无回复' }}</p>
        <p v-if="detail.reject_reason" class="muted">驳回原因：{{ detail.reject_reason }}</p>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { onActivated, ref } from 'vue'
import { myFeedback, myFeedbackDetail } from '../api/feedback'

const items = ref([])
const detailVisible = ref(false)
const detail = ref(null)

const statusMap = {
  pending: ['待处理', 'warning'],
  processing: ['处理中', 'primary'],
  replied: ['已回复', 'success'],
  resolved: ['已解决', 'success'],
  rejected: ['已驳回', 'danger']
}

function statusLabel(status) {
  return statusMap[status]?.[0] || status
}

function statusType(status) {
  return statusMap[status]?.[1] || 'info'
}

function formatTime(value) {
  return value ? String(value).replace('T', ' ').slice(0, 16) : ''
}

async function load() {
  items.value = await myFeedback()
}

async function showDetail(row) {
  detail.value = await myFeedbackDetail(row.id)
  detailVisible.value = true
}

onActivated(load)
</script>

<style scoped>
.page {
  background: linear-gradient(180deg, #eef4ff 0%, #f7f9fc 280px, #f7f9fc 100%);
}

.page .page-title {
  font-size: 22px;
  color: #1f2d3d;
}

.page-sub {
  margin: 6px 0 0;
  color: #8a94a0;
  font-size: 13px;
  line-height: 1.6;
}

@media (min-width: 768px) {
  .feedback-panel {
    padding: 4px;
    border: 1px solid #eef2f8;
    border-radius: 16px;
    background: #fff;
    box-shadow: 0 4px 18px rgba(31, 59, 115, 0.05);
    overflow: hidden;
  }

  .feedback-table :deep(.el-table__header th.el-table__cell) {
    background: #f7f9fc;
    color: #7a8797;
    font-weight: 500;
  }

  .feedback-table :deep(.el-table__cell) {
    padding: 9px 0;
  }

  .feedback-table :deep(.el-table__row:hover > td.el-table__cell) {
    background: #f7faff;
  }
}

.detail-text {
  background: #f7f8fa;
  padding: 10px 12px;
  border-radius: 6px;
  white-space: pre-wrap;
  line-height: 1.7;
}

.feedback-cards {
  display: none;
}

@media (max-width: 767px) {
  .feedback-table {
    display: none;
  }

  .feedback-cards {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding-bottom: 16px;
  }

  .feedback-card {
    width: 100%;
    text-align: left;
    background: #fff;
    border: 1px solid #e6edf7;
    border-radius: 14px;
    padding: 14px;
    cursor: pointer;
  }

  .feedback-card:active {
    background: #f7faff;
  }

  .fc-head {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .fc-time {
    margin-left: auto;
    font-size: 12px;
    color: #9aa4b0;
  }

  .fc-type {
    margin-top: 10px;
    font-size: 15px;
    font-weight: 600;
    color: #1f2d3d;
  }

  .fc-desc {
    margin-top: 6px;
    font-size: 13px;
    color: #5b6673;
    line-height: 1.6;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }

  .fc-foot {
    margin-top: 10px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 12px;
    color: #9aa4b0;
  }

  .fc-more {
    color: #1f6fd0;
  }
}
</style>
