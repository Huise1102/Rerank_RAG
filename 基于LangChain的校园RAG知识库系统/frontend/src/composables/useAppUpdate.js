// 应用内更新：读取后端发布的版本清单，原生端提示下载并安装新 APK
import { reactive } from 'vue'
import axios from 'axios'
import { ElMessage } from 'element-plus'
import { getStoredApiBase, resolveApiBase, toOrigin } from '../utils/server'

const SKIP_KEY = 'campus-rag-app-update-skip'
const AUTO_CHECK_INTERVAL = 30 * 60 * 1000
const SKIP_DURATION = 24 * 60 * 60 * 1000

export const appUpdate = reactive({
  visible: false,
  checking: false,
  currentVersion: '',
  currentCode: 0,
  info: null,
  mandatory: false
})

let initialized = false
let appStateHandle = null
let lastAutoCheck = 0
let manifestOrigin = ''

function nativePlugin(name) {
  const capacitor = window.Capacitor
  if (!capacitor?.isNativePlatform?.()) {
    return null
  }
  return capacitor.Plugins?.[name] || null
}

export function isNativeApp() {
  return Boolean(window.Capacitor?.isNativePlatform?.())
}

async function serverOrigin() {
  try {
    const stored = getStoredApiBase()
    if (stored) {
      return toOrigin(stored)
    }
    const base = await resolveApiBase()
    return toOrigin(base)
  } catch {
    return ''
  }
}

async function fetchManifest() {
  const origin = await serverOrigin()
  if (!origin) {
    return null
  }
  const endpoints = [`${origin}/api/v1/app/version`, `${origin}/download/version.json`]
  for (const url of endpoints) {
    try {
      const { data } = await axios.get(url, { timeout: 6000, params: { t: Date.now() } })
      if (data && Number(data.versionCode) > 0) {
        manifestOrigin = origin
        return data
      }
    } catch {
      // 接口不存在时继续尝试下一个地址
    }
  }
  return null
}

function resolveDownloadUrl(info) {
  const raw = String(info?.downloadUrl || '/api/v1/app/download')
  if (/^https?:\/\//i.test(raw)) {
    return raw
  }
  return `${manifestOrigin}${raw.startsWith('/') ? '' : '/'}${raw}`
}

function readSkipRecord() {
  try {
    return JSON.parse(localStorage.getItem(SKIP_KEY) || 'null')
  } catch {
    return null
  }
}

function writeSkipRecord(versionCode) {
  try {
    localStorage.setItem(SKIP_KEY, JSON.stringify({ versionCode, at: Date.now() }))
  } catch {
    // 本地存储不可用时仅本次不记录
  }
}

export async function checkForUpdate(manual = false) {
  if (!isNativeApp()) {
    if (manual) {
      ElMessage.info('网页版刷新页面即可获取最新内容')
    }
    return
  }
  if (appUpdate.checking) {
    return
  }
  appUpdate.checking = true
  try {
    const info = await fetchManifest()
    if (!info) {
      if (manual) {
        ElMessage.error('检查更新失败，请稍后重试')
      }
      return
    }
    const currentCode = Number(appUpdate.currentCode) || 0
    if (!currentCode) {
      if (manual) {
        ElMessage.warning('无法获取当前版本号')
      }
      return
    }
    if (Number(info.versionCode) <= currentCode) {
      if (manual) {
        ElMessage.success('已是最新版本')
      }
      return
    }
    const mandatory = Number(info.minSupportedCode || 0) > currentCode
    if (!manual && !mandatory) {
      const skip = readSkipRecord()
      const skipped =
        skip &&
        Number(skip.versionCode) === Number(info.versionCode) &&
        Date.now() - Number(skip.at) < SKIP_DURATION
      if (skipped) {
        return
      }
    }
    appUpdate.info = info
    appUpdate.mandatory = mandatory
    appUpdate.visible = true
  } finally {
    appUpdate.checking = false
  }
}

export function dismissUpdate() {
  if (appUpdate.mandatory) {
    return
  }
  if (appUpdate.info?.versionCode) {
    writeSkipRecord(appUpdate.info.versionCode)
  }
  appUpdate.visible = false
}

export async function openUpdateDownload() {
  const info = appUpdate.info
  if (!info) {
    return
  }
  const url = resolveDownloadUrl(info)
  try {
    const browser = nativePlugin('Browser')
    if (browser?.open) {
      await browser.open({ url })
    } else {
      window.open(url, '_blank')
    }
  } catch {
    ElMessage.error('无法打开下载页面，请稍后重试')
    return
  }
  if (!appUpdate.mandatory) {
    writeSkipRecord(info.versionCode)
  }
  appUpdate.visible = false
}

export async function initAppUpdate() {
  if (initialized) {
    return
  }
  initialized = true
  if (!isNativeApp()) {
    return
  }
  const app = nativePlugin('App')
  try {
    const info = await app?.getInfo?.()
    if (info) {
      appUpdate.currentVersion = info.version || ''
      appUpdate.currentCode = Number(info.build) || 0
    }
  } catch {
    // 读取版本失败时跳过自动检查
  }
  try {
    appStateHandle = await app?.addListener?.('appStateChange', ({ isActive }) => {
      if (!isActive || Date.now() - lastAutoCheck < AUTO_CHECK_INTERVAL) {
        return
      }
      lastAutoCheck = Date.now()
      checkForUpdate(false)
    })
  } catch {
    appStateHandle = null
  }
  lastAutoCheck = Date.now()
  checkForUpdate(false)
}

export function disposeAppUpdate() {
  appStateHandle?.remove?.()
  appStateHandle = null
}
