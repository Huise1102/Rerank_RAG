<template>
  <transition name="maintenance-slide">
    <div v-if="visible" class="maintenance-banner" role="alert">
      <span class="maintenance-dot"></span>
      <span class="maintenance-text">系统正在维护中，暂时无法使用，请稍后重试</span>
      <button class="maintenance-retry" type="button" :disabled="checking" @click="checkNow">
        {{ checking ? '检测中…' : '重试' }}
      </button>
    </div>
  </transition>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import axios from 'axios'
import { getStoredApiBase, resolveApiBase, toOrigin } from '../utils/server'

const POLL_INTERVAL = 15000
const RETRY_INTERVAL = 8000
const HEALTH_TIMEOUT = 20000
const FAILURE_THRESHOLD = 4
const HEALTH_PATH = '/health/live'
const ENV_BASE = (import.meta.env.VITE_API_BASE_URL || '').trim()

const visible = ref(false)
const checking = ref(false)
let timer = null
let disposed = false
let failures = 0

async function currentOrigin() {
  if (ENV_BASE) return toOrigin(ENV_BASE)
  const stored = getStoredApiBase()
  if (stored) return toOrigin(stored)
  return toOrigin(await resolveApiBase())
}

async function checkHealth() {
  checking.value = true
  try {
    const origin = await currentOrigin()
    // 使用轻量存活接口，避免与文档预览等请求争抢资源导致误判
    await axios.get(`${origin}${HEALTH_PATH}`, { timeout: HEALTH_TIMEOUT })
    failures = 0
    visible.value = false
  } catch (error) {
    const status = error?.response?.status
    if (status && status < 500) {
      // 后端有明确响应（包括旧版本没有 /health/live 的 404），说明服务可访问
      failures = 0
      visible.value = false
    } else {
      // 连续多次超时或 5xx 才提示，避免云隧道抖动、大文件预览占满连接时误报
      failures += 1
      visible.value = failures >= FAILURE_THRESHOLD
    }
  } finally {
    checking.value = false
  }
}

async function loop() {
  await checkHealth()
  if (disposed) return
  timer = setTimeout(loop, visible.value ? RETRY_INTERVAL : POLL_INTERVAL)
}

async function checkNow() {
  if (checking.value) return
  clearTimeout(timer)
  await loop()
}

onMounted(loop)

onBeforeUnmount(() => {
  disposed = true
  clearTimeout(timer)
})
</script>

<style scoped>
.maintenance-banner {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  z-index: 4000;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: calc(10px + env(safe-area-inset-top)) 16px 10px;
  background: #fff4e5;
  border-bottom: 1px solid #f3c98b;
  color: #8a4b08;
  font-size: 13px;
  line-height: 1.4;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.12);
}

.maintenance-dot {
  flex: none;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #e6a23c;
  animation: maintenance-blink 1.2s ease-in-out infinite;
}

.maintenance-text {
  flex: 1;
  min-width: 0;
}

.maintenance-retry {
  flex: none;
  padding: 3px 10px;
  border: 1px solid #e6a23c;
  border-radius: 4px;
  background: #fff;
  color: #b88230;
  font-size: 12px;
  cursor: pointer;
}

.maintenance-retry:disabled {
  opacity: 0.6;
  cursor: default;
}

.maintenance-slide-enter-active,
.maintenance-slide-leave-active {
  transition: transform 0.2s ease, opacity 0.2s ease;
}

.maintenance-slide-enter-from,
.maintenance-slide-leave-to {
  transform: translateY(-100%);
  opacity: 0;
}

@keyframes maintenance-blink {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.35;
  }
}
</style>
