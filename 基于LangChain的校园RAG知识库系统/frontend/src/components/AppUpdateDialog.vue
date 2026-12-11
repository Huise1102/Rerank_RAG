<template>
  <el-dialog
    :model-value="appUpdate.visible"
    :title="dialogTitle"
    width="86%"
    align-center
    class="app-update-dialog"
    :close-on-click-modal="false"
    :close-on-press-escape="!appUpdate.mandatory"
    :show-close="!appUpdate.mandatory"
    @update:model-value="onVisibleChange"
  >
    <div class="update-version">
      <span class="update-current">当前 {{ appUpdate.currentVersion || '未知' }}</span>
      <span class="update-arrow">→</span>
      <span class="update-latest">{{ appUpdate.info?.versionName || '' }}</span>
    </div>
    <div class="update-changelog">
      {{ appUpdate.info?.changelog || '修复已知问题，优化使用体验。' }}
    </div>
    <p v-if="appUpdate.mandatory" class="update-tip">此版本为必要更新，完成更新后才能继续使用。</p>

    <template #footer>
      <el-button v-if="!appUpdate.mandatory" @click="dismissUpdate">稍后</el-button>
      <el-button type="primary" :loading="opening" @click="onUpdate">立即更新</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  appUpdate,
  checkForUpdate,
  dismissUpdate,
  disposeAppUpdate,
  initAppUpdate,
  openUpdateDownload
} from '../composables/useAppUpdate'

const opening = ref(false)

const dialogTitle = computed(() => {
  const version = appUpdate.info?.versionName
  return version ? `发现新版本 ${version}` : '发现新版本'
})

function onVisibleChange(value) {
  if (!value) {
    dismissUpdate()
  }
}

async function onUpdate() {
  if (opening.value) {
    return
  }
  opening.value = true
  try {
    await openUpdateDownload()
  } finally {
    opening.value = false
  }
}

onMounted(() => {
  initAppUpdate()
})

onBeforeUnmount(() => {
  disposeAppUpdate()
})

defineExpose({ checkForUpdate })
</script>

<style scoped>
.update-version {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 15px;
  font-weight: 600;
  color: #1f2d3d;
  margin-bottom: 12px;
}

.update-current {
  color: #8a94a0;
  font-weight: 400;
}

.update-arrow {
  color: #b6bec8;
}

.update-latest {
  color: #1f6fd0;
}

.update-changelog {
  white-space: pre-wrap;
  font-size: 14px;
  line-height: 1.7;
  color: #4b5563;
  max-height: 42vh;
  overflow-y: auto;
}

.update-tip {
  margin: 12px 0 0;
  font-size: 13px;
  color: #c45656;
}
</style>
