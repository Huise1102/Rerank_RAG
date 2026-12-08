<template>
  <div class="home-page">
    <section class="hero">
      <button class="menu-entry" type="button" aria-label="菜单" @click="openAccount">
        <span class="bar"></span>
        <span class="bar"></span>
        <span class="bar"></span>
      </button>
      <div class="top-title">校问</div>
      <div class="ask-box">
        <textarea
          v-model="question"
          rows="1"
          class="ask-input"
          placeholder="输入问题，例如：二等奖学金需要什么条件？"
          @keydown.enter.exact.prevent="ask()"
        />
        <button class="ask-send" type="button" :disabled="!question.trim()" aria-label="提问" @click="ask()">
          <el-icon :size="20"><Promotion /></el-icon>
        </button>
      </div>
    </section>

    <section class="entries" @touchstart.passive="() => warmup()">
      <button v-for="item in entries" :key="item.label" class="entry" type="button" @click="item.action">
        <span class="entry-icon" :class="item.color">
          <el-icon :size="22"><component :is="item.icon" /></el-icon>
        </span>
        <span class="entry-label">{{ item.label }}</span>
      </button>
    </section>

    <section class="hot">
      <div class="section-title">大家都在问</div>
      <div class="hot-list" @touchstart.passive="() => warmup()">
        <button v-for="item in hotQuestions" :key="item" class="hot-item" type="button" @click="ask(item)">
          {{ item }}
        </button>
      </div>
    </section>
  </div>
</template>

<script setup>
import { onActivated, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Bell, ChatDotRound, Collection, Document, Promotion } from '@element-plus/icons-vue'
import { warmup } from '../../utils/prefetch'

const router = useRouter()
const question = ref('')

function scheduleWarmup() {
  if (typeof window !== 'undefined' && 'requestIdleCallback' in window) {
    window.requestIdleCallback(() => warmup(), { timeout: 1200 })
    return
  }
  setTimeout(() => warmup(), 0)
}

onMounted(scheduleWarmup)
onActivated(scheduleWarmup)

const hotQuestions = [
  '二等奖学金需要什么条件？',
  '学生请假需要哪些手续？',
  '教师绩效工资如何计算？'
]

const entries = [
  { label: '快速问答', icon: ChatDotRound, color: 'blue', action: () => { warmup(); router.push('/chat') } },
  { label: '知识库', icon: Collection, color: 'green', action: () => { warmup(); router.push('/knowledge') } },
  { label: '我的反馈', icon: Document, color: 'orange', action: () => { warmup(); router.push('/feedback') } },
  { label: '通知', icon: Bell, color: 'purple', action: () => window.dispatchEvent(new CustomEvent('open-notifications')) }
]

function openAccount() {
  window.dispatchEvent(new CustomEvent('open-account'))
}

function ask(text) {
  const value = String(text ?? question.value).trim()
  if (!value) {
    ElMessage.warning('请输入问题')
    return
  }
  question.value = ''
  warmup()
  router.push({ path: '/chat', query: { q: value } })
}
</script>

<style scoped>
.home-page {
  position: relative;
  flex: 1;
  overflow-y: auto;
  padding: 0 16px 24px;
  background: linear-gradient(180deg, #eef4ff 0%, #f7f9fc 42%, #f7f9fc 100%);
  -webkit-overflow-scrolling: touch;
}

.top-title {
  position: absolute;
  top: 33dvh;
  left: 50%;
  transform: translate(-50%, -50%);
  font-family: "LXGW WenKai Title", "Noto Serif SC", serif;
  font-size: 46px;
  font-weight: 400;
  color: #1f2d3d;
  letter-spacing: 2px;
  white-space: nowrap;
}

.menu-entry {
  position: absolute;
  left: 16px;
  top: calc(16px + env(safe-area-inset-top));
  width: 44px;
  height: 44px;
  border-radius: 50%;
  border: none;
  background: #fff;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(31, 59, 115, 0.08);
  z-index: 2;
}

.bar {
  display: block;
  width: 18px;
  height: 2px;
  border-radius: 2px;
  background: #1f2d3d;
}

.hero {
  padding: 0;
}

.ask-box {
  margin-top: calc(33dvh + 40px);
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding: 10px 10px 10px 14px;
  background: #fff;
  border-radius: 16px;
  box-shadow: 0 8px 24px rgba(31, 59, 115, 0.08);
  border: 1px solid #e6edf7;
}

.ask-input {
  flex: 1;
  border: none;
  outline: none;
  resize: none;
  font-size: 15px;
  line-height: 1.6;
  max-height: 96px;
  padding: 4px 0;
  background: transparent;
  color: #1f2d3d;
}

.ask-input::placeholder {
  color: #a8b0ba;
}

.ask-send {
  flex: none;
  width: 40px;
  height: 40px;
  border-radius: 12px;
  border: none;
  background: #1f6fd0;
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.ask-send:disabled {
  background: #c7d7ea;
}

.entries {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 4px;
  margin-top: 20px;
}

.entry {
  border: none;
  background: transparent;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 4px 0;
  cursor: pointer;
}

.entry-icon {
  width: 46px;
  height: 46px;
  border-radius: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.entry-icon.blue {
  background: #e8f1ff;
  color: #1f6fd0;
}

.entry-icon.green {
  background: #e6f7ee;
  color: #18a058;
}

.entry-icon.orange {
  background: #fff2e6;
  color: #e6792c;
}

.entry-icon.purple {
  background: #f0ecff;
  color: #6f5bd8;
}

.entry-icon.gray {
  background: #eef1f5;
  color: #5c6b7a;
}

.entry-label {
  font-size: 12px;
  color: #4b5563;
}

.hot {
  margin-top: 22px;
}

.section-title {
  font-size: 13px;
  font-weight: 500;
  color: #8a94a0;
  margin-bottom: 8px;
}

.hot-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.hot-item {
  text-align: left;
  border: 1px solid #e6edf7;
  background: #fff;
  color: #3b4653;
  font-size: 13px;
  padding: 10px 12px;
  border-radius: 12px;
  cursor: pointer;
}

.hot-item:active {
  background: #f2f7ff;
}
</style>
