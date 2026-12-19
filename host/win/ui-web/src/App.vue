<script setup>
import { t, setLocale, elementLocale } from './i18n'

import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Moon, Sunny } from '@element-plus/icons-vue'
import { invoke } from './bridge'
import AppSidebar from './components/AppSidebar.vue'
import CustomDataPage from './components/CustomDataPage.vue'
import DevicePage from './components/DevicePage.vue'
import NetworkPage from './components/NetworkPage.vue'
import GlobalLoadingOverlay from './components/GlobalLoadingOverlay.vue'
import LogsPage from './components/LogsPage.vue'
import SettingsPage from './components/SettingsPage.vue'
import StylesPage from './components/StylesPage.vue'

const loading = ref(true)
const saving = ref(false)
const activePage = ref('settings')

// 主题：默认亮色。用 localStorage 记住用户选择，
// 通过 <html data-theme="..."> 切换 CSS 变量，整个界面即时变色。
const THEME_KEY = 'omnuiwatch-theme'
const theme = ref('light')

function applyTheme(value) {
  const root = document.documentElement
  if (value === 'dark') {
    root.setAttribute('data-theme', 'dark')
  } else {
    root.removeAttribute('data-theme')
  }
}

function toggleTheme() {
  theme.value = theme.value === 'dark' ? 'light' : 'dark'
  applyTheme(theme.value)
  // 同时写入后端配置，保证重启后保留
  settings.theme = theme.value
  try {
    invoke('settings.save', { settings: { theme: theme.value } })
  } catch (err) {
    // 保存失败不影响当前主题切换
  }
}

const metadata = reactive({
  applicationName: 'OmniWatch',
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
    qqGroup: '1109488330',
    qqGroupQrDataUrl: '',
  },
})
const settings = reactive({})
const device = reactive({ connected: null })
let deviceRefreshTimer = null
let deviceRefreshPending = false

const menuItems = computed(() => [
  ['settings', t('ui.settings'), 'Setting', t('ui.configure_display_collection_connections_and_task_intervals')],
  ['device', t('ui.devices'), 'Monitor', t('ui.view_device_status_and_manage_firmware_and_sdk_updates')],
  ['network', t('ui.wireless_clients'), 'Connection', t('ui.manage_wi_fi_profiles_connection_priorities_and_client_access')],
  ['styles', t('ui.screen_styles'), 'Brush', t('ui.choose_display_and_idle_styles_preview_details_and_manage')],
  ['data', t('ui.plugins'), 'DataAnalysis', t('ui.manage_data_collection_plugins_and_their_settings')],
  ['logs', t('ui.logs'), 'Document', t('ui.view_live_application_logs')],
])

const pageTitle = computed(
  () => menuItems.value.find((item) => item[0] === activePage.value)?.[1] || '',
)
const pageDescription = computed(
  () => menuItems.value.find((item) => item[0] === activePage.value)?.[3] || '',
)

/**
 * 读取应用首屏数据。
 */
async function bootstrap() {
  loading.value = true
  try {
    const data = await invoke('app.bootstrap')
    Object.assign(metadata, data)
    Object.assign(settings, data.settings)
    setLocale(settings.locale)
    Object.assign(device, data.device)
  } catch (error) {
    ElMessage.error(error?.message || String(error))
  } finally {
    loading.value = false
  }
}

/**
 * 静默刷新全局设备连接状态，确保侧边栏与后台实时状态一致。
 */
async function refreshDeviceStatus() {
  if (deviceRefreshPending) return
  deviceRefreshPending = true
  try {
    const latestDevice = await invoke('device.status')
    Object.assign(device, latestDevice || { connected: null })
  } catch {
    // 后台进程短暂切换时保留最近一次状态，下一轮自动重试。
  } finally {
    deviceRefreshPending = false
  }
}

/**
 * 保存设置：只提交发生变化的字段。
 *
 * 全量提交时任意一项校验失败都会导致整体失败（比如改个样式却因为
 * ping_target 为空被拒），这是之前「切换样式偶发失败」的主因。
 * 改为增量提交后，样式切换只带 styles/style 等真正变化的键。
 */
async function saveSettings(changedKeys) {
  saving.value = true
  try {
    const payload = JSON.parse(JSON.stringify(settings))
    const keys = Array.isArray(changedKeys) && changedKeys.length
      ? changedKeys.filter((key) => key in payload)
      : null
    const outgoing = keys ? Object.fromEntries(keys.map((k) => [k, payload[k]])) : payload
    await invoke('settings.save', { settings: outgoing })
    setLocale(settings.locale)
    ElMessage.success(t('ui.settings_saved_and_applied'))
  } catch (error) {
    ElMessage.error(error?.message || String(error))
  } finally {
    saving.value = false
  }
}

/**
 * 切换当前功能页面。
 */
function navigate(page) {
  activePage.value = page
}

/**
 * 更新设备返回的样式目录。
 */
function updateStyleCatalog(catalog) {
  if (!Array.isArray(catalog)) return
  metadata.styles = catalog
  settings.styles = catalog
}

/**
 * 响应托盘菜单对已打开窗口的导航请求。
 */
function handleExternalNavigation(event) {
  navigate(event.detail || 'settings')
}

/**
 * 实时采用设备物理按键选择的屏幕样式。
 */
function handleDeviceConfigChange(event) {
  const key = String(event.detail?.key || '').trim()
  if (key && Object.prototype.hasOwnProperty.call(settings, key)) {
    settings[key] = event.detail.value
  }
}

onMounted(async () => {
  applyTheme(theme.value)
  window.__omniwatchConfigChangeReady = true
  window.addEventListener('omniwatch:navigate', handleExternalNavigation)
  window.addEventListener('omniwatch:config-change', handleDeviceConfigChange)
  await bootstrap()
  // 后端配置里保存了主题，优先用它（比 localStorage 可靠）
  if (settings.theme === 'dark' || settings.theme === 'light') {
    theme.value = settings.theme
    applyTheme(theme.value)
  }
  deviceRefreshTimer = window.setInterval(refreshDeviceStatus, 1000)
})

onBeforeUnmount(() => {
  window.__omniwatchConfigChangeReady = false
  window.removeEventListener('omniwatch:navigate', handleExternalNavigation)
  window.removeEventListener('omniwatch:config-change', handleDeviceConfigChange)
  if (deviceRefreshTimer !== null) window.clearInterval(deviceRefreshTimer)
})
</script>

<template>
  <el-config-provider :locale="elementLocale">
  <GlobalLoadingOverlay />
  <el-container class="shell" v-loading="loading">
    <AppSidebar
      :active-page="activePage"
      :application-name="metadata.applicationName"
      :version="metadata.version"
      :device="device"
      :menu-items="menuItems"
      @navigate="navigate"
    />

    <el-container>
      <el-header v-if="activePage !== 'market'" class="topbar">
        <div>
          <h1>{{ pageTitle }}</h1>
          <p>{{ pageDescription }}</p>
        </div>
        <div class="topbar-actions">
          <el-tooltip :content="theme === 'dark' ? '切换到亮色' : '切换到暗色'" placement="bottom">
            <el-button circle class="theme-toggle" @click="toggleTheme">
              <el-icon v-if="theme === 'dark'"><Sunny /></el-icon>
              <el-icon v-else><Moon /></el-icon>
            </el-button>
          </el-tooltip>
          <el-tooltip :content="'刷新'" placement="bottom">
            <el-button circle @click="bootstrap">
              <el-icon><Refresh /></el-icon>
            </el-button>
          </el-tooltip>
        </div>
      </el-header>

      <el-main class="content" :class="{ 'market-content': activePage === 'market' }">
        <SettingsPage
          v-if="activePage === 'settings'"
          :metadata="metadata"
          :settings="settings"
          :saving="saving"
          @save="saveSettings"
        />
        <DevicePage
          v-else-if="activePage === 'device'"
          :device="device"
          :settings="settings"
          :saving="saving"
          @save="saveSettings"
        />
        <StylesPage
          v-else-if="activePage === 'styles'"
          :styles="metadata.styles"
          :settings="settings"
          :saving="saving"
          @save="saveSettings"
          @catalog-updated="updateStyleCatalog"
        />
        <CustomDataPage
          v-else-if="activePage === 'data'"
          @plugins-changed="bootstrap"
          @catalog-updated="updateStyleCatalog"
        />
        <NetworkPage v-else-if="activePage === 'network'" />
        <LogsPage v-else-if="activePage === 'logs'" />
      </el-main>
    </el-container>
  </el-container>
  </el-config-provider>
</template>
