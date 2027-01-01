<template>
  <div class="mobile-shell">
    <div v-if="offline" class="offline-bar">当前处于离线状态，页面可浏览，问答需联网后重试</div>

    <main class="mobile-content">
      <router-view v-slot="{ Component }">
        <keep-alive>
          <component :is="Component" />
        </keep-alive>
      </router-view>
    </main>

    <nav v-if="!isChatRoute" class="mobile-tabbar">
      <router-link to="/home" class="tab-link" aria-label="首页" title="首页">
        <el-icon :size="22"><HomeFilled /></el-icon>
      </router-link>
      <router-link to="/chat" class="tab-link" aria-label="问答" title="问答">
        <el-icon :size="22"><ChatDotRound /></el-icon>
      </router-link>
      <router-link to="/knowledge" class="tab-link" aria-label="知识库" title="知识库">
        <el-icon :size="22"><Collection /></el-icon>
      </router-link>
      <router-link to="/feedback" class="tab-link" aria-label="我的反馈" title="我的反馈">
        <el-icon :size="22"><Document /></el-icon>
      </router-link>
    </nav>

    <el-drawer v-model="accountDrawer" direction="ltr" size="80%" :with-header="false">
      <div class="account-drawer">
        <div class="account-card">
          <div class="account-avatar">{{ avatarText }}</div>
          <div class="account-info">
            <div class="account-name">{{ auth.displayName || '未登录' }}</div>
            <div class="account-role">{{ auth.isAdmin ? '管理员' : '普通用户' }}</div>
          </div>
          <button class="account-bell" type="button" aria-label="通知" @click="openFromAccount(openNotifications)">
            <el-badge :value="unread" :hidden="unread === 0" :max="99">
              <el-icon :size="20"><Bell /></el-icon>
            </el-badge>
          </button>
        </div>

        <div class="account-menu">
          <button type="button" @click="openFromAccount(openNotifications)">
            <span>通知</span>
            <span class="account-meta">{{ unread > 0 ? `${unread} 条未读` : '暂无未读' }}</span>
          </button>
          <button type="button" @click="openFromAccount(openPasswordDialog)">
            <span>修改密码</span>
            <span class="account-meta">定期更换更安全</span>
          </button>
          <button type="button" @click="isDark = !isDark">
            <span>深色模式</span>
            <span class="account-meta">{{ isDark ? '已开启' : '已关闭' }}</span>
          </button>
          <button type="button" @click="openFromAccount(checkAppUpdate)">
            <span>检查更新</span>
            <span class="account-meta">
              {{ appUpdate.currentVersion ? `当前 ${appUpdate.currentVersion}` : '获取最新版本' }}
            </span>
          </button>
        </div>

        <button class="account-logout" type="button" @click="logout">退出登录</button>
        <div class="account-footer">校问 · 校园制度问答</div>
      </div>
    </el-drawer>

    <el-drawer v-model="notificationDrawer" title="站内通知" direction="rtl" size="100%">
      <div class="notification-toolbar">
        <span class="muted">未读 {{ unread }} 条</span>
        <el-button link :disabled="unread === 0" @click="markAllRead">全部已读</el-button>
      </div>
      <div v-if="notifications.length === 0" class="muted">暂无通知</div>
      <div
        v-for="item in notifications"
        :key="item.id"
        class="notification-item"
        :class="{ unread: !item.read }"
        @click="openNotification(item)"
      >
        <div class="notification-title">{{ item.title }}</div>
        <div class="notification-content">{{ item.content }}</div>
        <div class="muted notification-time">{{ formatNotificationTime(item.created_at) }}</div>
      </div>
    </el-drawer>

    <PasswordDialog v-model="passwordDialog" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Bell, ChatDotRound, Collection, Document, HomeFilled } from '@element-plus/icons-vue'
import { useAuthStore } from '../stores/auth'
import { logout as logoutApi } from '../api/auth'
import {
  formatNotificationTime,
  useNotifications
} from '../composables/useNotifications'
import PasswordDialog from '../components/PasswordDialog.vue'
import { useTheme } from '../composables/useTheme'
import { appUpdate, checkForUpdate } from '../composables/useAppUpdate'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const { isDark } = useTheme()
const passwordDialog = ref(false)
const accountDrawer = ref(false)
const notificationDrawer = ref(false)
const isChatRoute = computed(() => route.path === '/chat')
const avatarText = computed(() => (auth.displayName || '校').slice(0, 1))
const { notifications, unread, loadNotifications, markAllRead, readOne } = useNotifications()
const offline = ref(!navigator.onLine)

function syncOnlineState() {
  offline.value = !navigator.onLine
}

onMounted(() => {
  window.addEventListener('online', syncOnlineState)
  window.addEventListener('offline', syncOnlineState)
  window.addEventListener('open-notifications', openNotifications)
  window.addEventListener('open-account', openAccountDrawer)
})

onBeforeUnmount(() => {
  window.removeEventListener('online', syncOnlineState)
  window.removeEventListener('offline', syncOnlineState)
  window.removeEventListener('open-notifications', openNotifications)
  window.removeEventListener('open-account', openAccountDrawer)
})

function openAccountDrawer() {
  accountDrawer.value = true
}

function openFromAccount(action) {
  accountDrawer.value = false
  action()
}

function openPasswordDialog() {
  passwordDialog.value = true
}

function checkAppUpdate() {
  checkForUpdate(true)
}

async function openNotifications() {
  notificationDrawer.value = true
  await loadNotifications()
}

async function openNotification(item) {
  await readOne(item)
  if (item.link) {
    notificationDrawer.value = false
    router.push(item.link)
  }
}

async function logout() {
  try {
    await logoutApi()
  } catch {
    // 退出失败时仍然清理本地登录态
  }
  auth.clear()
  router.replace('/login')
}
</script>

<style scoped>
.mobile-shell {
  height: 100%;
  height: 100dvh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: #f5f7fa;
}

.offline-bar {
  flex: none;
  padding: 6px 12px;
  font-size: 12px;
  text-align: center;
  color: #8a5a00;
  background: #fdf6ec;
  border-bottom: 1px solid #faecd8;
}

.mobile-content {
  flex: 1;
  min-height: 0;
  display: flex;
  overflow: hidden;
}

.mobile-content > * {
  flex: 1;
  min-width: 0;
}

.mobile-tabbar {
  flex: none;
  display: flex;
  min-height: 52px;
  padding-bottom: env(safe-area-inset-bottom);
  background: #fff;
  border-top: 1px solid #e4e7ed;
}

.tab-link {
  flex: 1;
  min-height: 52px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #7b8794;
  text-decoration: none;
}

.tab-link .el-icon {
  transition: transform 0.15s ease;
}

.tab-link.router-link-active {
  color: #1f6fd0;
}

.tab-link.router-link-active .el-icon {
  transform: translateY(-1px) scale(1.08);
}

.notification-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.notification-item {
  padding: 12px;
  border-radius: 8px;
  margin-bottom: 8px;
  background: #f5f7fa;
  cursor: pointer;
}

.notification-item.unread {
  background: #ecf5ff;
}

.notification-title {
  font-weight: 600;
  margin-bottom: 4px;
}

.notification-content {
  font-size: 13px;
  color: #606266;
  line-height: 1.6;
}

.notification-time {
  font-size: 12px;
  margin-top: 4px;
}

.account-drawer {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: calc(16px + env(safe-area-inset-top)) 16px 20px;
  background: #f7f9fc;
}

.account-card {
  display: flex;
  align-items: center;
  gap: 12px;
  background: #fff;
  border-radius: 16px;
  padding: 16px;
  box-shadow: 0 6px 18px rgba(31, 59, 115, 0.06);
}

.account-avatar {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: #1f3b73;
  color: #fff;
  font-size: 20px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
}

.account-info {
  flex: 1;
  min-width: 0;
}

.account-name {
  font-size: 17px;
  font-weight: 600;
  color: #1f2d3d;
}

.account-role {
  font-size: 12px;
  color: #8a94a0;
  margin-top: 2px;
}

.account-bell {
  border: none;
  background: transparent;
  color: #4b5563;
  padding: 6px;
  cursor: pointer;
}

.account-menu {
  margin-top: 18px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  background: #fff;
  border-radius: 16px;
  padding: 6px 4px;
}

.account-menu button {
  display: flex;
  align-items: center;
  justify-content: space-between;
  border: none;
  background: transparent;
  padding: 14px 12px;
  font-size: 15px;
  color: #2c3540;
  border-radius: 10px;
  cursor: pointer;
  text-align: left;
}

.account-menu button:active {
  background: #f2f6fb;
}

.account-meta {
  font-size: 12px;
  color: #9aa4b0;
  max-width: 55%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.account-logout {
  margin-top: 18px;
  height: 46px;
  border-radius: 14px;
  border: 1px solid #f0d5d5;
  background: #fff;
  color: #d9534f;
  font-size: 15px;
  cursor: pointer;
}

.account-footer {
  margin-top: auto;
  text-align: center;
  font-size: 11px;
  color: #a8b0ba;
  padding-top: 20px;
}
</style>
