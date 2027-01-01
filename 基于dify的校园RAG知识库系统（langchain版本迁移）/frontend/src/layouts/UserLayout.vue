<template>
  <div class="user-shell">
    <header class="user-header">
      <div class="brand-block">
        <span class="brand-mark">校</span>
        <span class="brand-text">校问</span>
        <span class="brand-sub">校园制度问答</span>
      </div>

      <nav class="user-nav">
        <router-link to="/chat" class="nav-item">问答</router-link>
        <router-link to="/knowledge" class="nav-item">知识库</router-link>
        <router-link to="/feedback" class="nav-item">我的反馈</router-link>
      </nav>

      <div class="header-actions">
        <el-badge :value="unread" :hidden="unread === 0" :max="99">
          <button class="icon-btn" type="button" aria-label="通知" @click="openNotifications">
            <el-icon :size="19"><Bell /></el-icon>
          </button>
        </el-badge>
        <el-dropdown trigger="click">
          <button class="account-btn" type="button">
            <span class="account-avatar">{{ avatarText }}</span>
            <span class="account-name">{{ auth.displayName || '未登录' }}</span>
            <el-icon :size="12"><ArrowDown /></el-icon>
          </button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item v-if="auth.isAdmin" @click="gotoAdmin">返回管理端</el-dropdown-item>
              <el-dropdown-item @click="passwordDialog = true">修改密码</el-dropdown-item>
              <el-dropdown-item divided @click="logout">退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </header>
    <div class="user-body">
      <router-view v-slot="{ Component }">
        <keep-alive>
          <component :is="Component" />
        </keep-alive>
      </router-view>
    </div>

    <button
      class="theme-fab"
      type="button"
      :title="isDark ? '切换到浅色模式' : '切换到深色模式'"
      @click="isDark = !isDark"
    >
      <el-icon :size="18"><component :is="isDark ? Sunny : Moon" /></el-icon>
    </button>

    <el-drawer v-model="notificationDrawer" title="站内通知" direction="rtl" size="380px">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px">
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
        <div class="muted" style="font-size: 12px; margin-top: 4px">{{ formatTime(item.created_at) }}</div>
      </div>
    </el-drawer>

    <PasswordDialog v-model="passwordDialog" />
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowDown, Bell, Moon, Sunny } from '@element-plus/icons-vue'
import { useAuthStore } from '../stores/auth'
import { logout as logoutApi } from '../api/auth'
import {
  formatNotificationTime,
  useNotifications
} from '../composables/useNotifications'
import PasswordDialog from '../components/PasswordDialog.vue'
import { useTheme } from '../composables/useTheme'

const auth = useAuthStore()
const router = useRouter()
const { isDark } = useTheme()
const passwordDialog = ref(false)
const notificationDrawer = ref(false)
const avatarText = computed(() => (auth.displayName || '校').slice(0, 1))
const { notifications, unread, loadNotifications, markAllRead, readOne } = useNotifications()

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

function formatTime(value) {
  return formatNotificationTime(value)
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

function gotoAdmin() {
  window.open(import.meta.env.VITE_ADMIN_URL || 'http://127.0.0.1:5174', '_blank')
}
</script>

<style scoped>
.user-shell {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: linear-gradient(180deg, #eef4ff 0%, #f7f9fc 44%, #f7f9fc 100%);
}

.user-header {
  flex: none;
  height: 62px;
  padding: 0 28px;
  display: flex;
  align-items: center;
  gap: 26px;
  background: rgba(255, 255, 255, 0.9);
  border-bottom: 1px solid rgba(31, 59, 115, 0.08);
  backdrop-filter: blur(12px);
  color: #1f2d3d;
  position: relative;
  z-index: 20;
}

.brand-block {
  display: flex;
  align-items: center;
  gap: 10px;
}

.brand-mark {
  width: 34px;
  height: 34px;
  border-radius: 11px;
  background: linear-gradient(135deg, #3a7bc8, #1f3b73);
  color: #fff;
  font-size: 17px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 4px 12px rgba(31, 59, 115, 0.22);
}

.brand-text {
  font-family: "LXGW WenKai Title", "Noto Serif SC", serif;
  font-size: 22px;
  letter-spacing: 2px;
  color: #1f2d3d;
}

.brand-sub {
  padding-left: 10px;
  border-left: 1px solid #e2e9f3;
  font-size: 12px;
  color: #93a0b0;
}

.user-nav {
  display: flex;
  align-items: center;
  gap: 4px;
}

.nav-item {
  padding: 8px 16px;
  border-radius: 999px;
  color: #5b6673;
  text-decoration: none;
  font-family: "Microsoft YaHei", "PingFang SC", Arial, sans-serif;
  font-size: 15px;
  line-height: 1;
  transition: background-color 0.18s, color 0.18s;
}

.nav-item:hover {
  background: #eef4fd;
  color: #1f6fd0;
}

.nav-item.router-link-active {
  background: #e8f1ff;
  color: #1f6fd0;
  font-weight: 600;
}

.header-actions {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 14px;
}

.icon-btn {
  width: 38px;
  height: 38px;
  padding: 0;
  border: none;
  border-radius: 50%;
  background: transparent;
  color: #4b5563;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background-color 0.18s, color 0.18s;
}

.icon-btn:hover {
  background: #eef4fd;
  color: #1f6fd0;
}

.account-btn {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 12px 4px 4px;
  border: 1px solid #e6edf7;
  border-radius: 999px;
  background: #fff;
  color: #3b4653;
  cursor: pointer;
  transition: border-color 0.18s, box-shadow 0.18s;
}

.account-btn:hover {
  border-color: #c7ddf6;
  box-shadow: 0 4px 14px rgba(31, 59, 115, 0.08);
}

.account-avatar {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: #1f3b73;
  color: #fff;
  font-size: 13px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.account-name {
  max-width: 110px;
  overflow: hidden;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.user-body {
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.theme-fab {
  position: fixed;
  left: 12px;
  bottom: 12px;
  z-index: 30;
  width: 34px;
  height: 34px;
  padding: 0;
  border: 1px solid #e4e7ed;
  border-radius: 10px;
  background: #fff;
  color: #606266;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.08);
  transition: background-color 0.2s, color 0.2s;
}

.theme-fab:hover {
  background: #f2f6fc;
  color: #1f6fd0;
}

.notification-item {
  padding: 12px 14px;
  border-radius: 12px;
  cursor: pointer;
  margin-bottom: 8px;
  background: #f7f9fc;
}

.notification-item.unread {
  background: #e8f1ff;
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

@media (max-width: 1100px) {
  .brand-sub {
    display: none;
  }

  .account-name {
    display: none;
  }
}

@media (max-width: 900px) {
  .user-header {
    gap: 12px;
    padding: 0 16px;
  }

  .user-nav .nav-item {
    padding: 8px 10px;
  }
}
</style>
