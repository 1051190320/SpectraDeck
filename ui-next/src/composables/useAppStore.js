import { computed, reactive, ref } from 'vue'
import { invoke } from '../lib/bridge'
import { setLocale } from '../i18n'

/**
 * 全局应用状态。
 *
 * 单例：整个界面共享同一份 metadata / settings / device，
 * 页面只读，改动统一走这里的方法，避免各页各存一份导致不同步。
 */
const loading = ref(true)
const bootError = ref('')

const metadata = reactive({
  applicationName: 'SpectraDeck',
  platform: '',
  version: 'development',
  styles: [],
  taskNames: {},
  defaultTasks: [],
  customDataPanels: [],
  dataDirectory: '',
  about: {
    author: '',
    wechat: '',
    repository: '',
    qrDataUrl: '',
    qqGroup: '',
    qqGroupQrDataUrl: '',
  },
})

const settings = reactive({})
const device = reactive({ connected: null })

/** 首屏一次性拉取全部元数据。 */
export async function bootstrap() {
  loading.value = true
  bootError.value = ''
  try {
    const data = await invoke('app.bootstrap')
    Object.assign(metadata, data)
    Object.assign(settings, data.settings || {})
    setLocale(settings.locale)
    Object.assign(device, data.device || { connected: null })
  } catch (error) {
    bootError.value = error?.message || String(error)
    throw error
  } finally {
    loading.value = false
  }
}

/**
 * 保存设置。
 *
 * 局部更新：只传改动字段，后端做 merge，
 * 避免并发保存时把别的字段覆盖回旧值。
 */
export async function saveSettings(patch, options = {}) {
  Object.assign(settings, patch)
  if (options.silent) return
  await invoke('settings.save', { settings: patch })
}

/** 设备是否在线。 */
export const isDeviceOnline = computed(() => Boolean(device.connected))

export const appStore = {
  loading,
  bootError,
  metadata,
  settings,
  device,
  isDeviceOnline,
  bootstrap,
  saveSettings,
}

export function useAppStore() {
  return appStore
}
