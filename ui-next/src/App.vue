<script setup>
import { computed, markRaw, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useAppStore, bootstrap } from './composables/useAppStore'
import { invoke } from './lib/bridge'
import { t } from './i18n'
import SideBar from './components/SideBar.vue'
import TopBar from './components/TopBar.vue'
import ToastHost from './components/ToastHost.vue'
import Icon from './components/Icon.vue'

import SettingsView from './views/SettingsView.vue'
import DeviceView from './views/DeviceView.vue'
import NetworkView from './views/NetworkView.vue'
import StylesView from './views/StylesView.vue'
import DataView from './views/DataView.vue'
import LogsView from './views/LogsView.vue'
import UpdateView from './views/UpdateView.vue'
import MarketView from './views/MarketView.vue'

const store = useAppStore()
const { metadata, settings, device, loading, bootError } = store

const THEME_KEY = 'spectradeck-theme'
const COLLAPSE_KEY = 'spectradeck-sidebar-collapsed'

const activeView = ref('settings')
const workspaceHome = ref(true)
const theme = ref('light')
const collapsed = ref(false)
const mobileNav = ref(false)

/**
 * 功能开关。
 *
 * 插件市场依赖外部站点且协议仍在演进，前端暂时关闭入口；
 * 代码保留，后续把 marketEnabled 置 true 即可恢复。
 */
const FEATURES = { market: false }

/** 导航项。标签走 i18n，未翻译时回落到内置中文。 */
/**
 * 取翻译并兜底。
 *
 * vue-i18n 在键缺失时返回键名本身（如 "ui.update"），
 * 直接用在界面上会露出内部标识，这里统一兜底成中文。
 */
function label(key, fallback) {
  const value = t(key)
  return !value || value === key ? fallback : value
}

const navItems = computed(() => [
  { id: 'settings', icon: 'settings', label: label('ui.settings', '设置') },
  { id: 'device', icon: 'monitor', label: label('ui.devices', '设备') },
  { id: 'network', icon: 'wifi', label: label('ui.wireless_clients', '无线与客户端') },
  { id: 'styles', icon: 'brush', label: label('ui.screen_styles', '屏幕样式') },
  { id: 'data', icon: 'plugin', label: label('ui.plugins', '插件') },
  // 市场入口暂时关闭（FEATURES.market 打开后恢复）
  ...(FEATURES.market ? [{ id: 'market', icon: 'store', label: label('ui.plugin_market', '插件市场') }] : []),
  { id: 'update', icon: 'download', label: label('ui.updates', '更新') },
  { id: 'logs', icon: 'log', label: label('ui.logs', '日志') },
])

// markRaw：组件定义不需要响应式代理，
// 否则 <component :is> 在切页时可能复用旧实例导致内容不刷新。
const VIEWS = markRaw({
  settings: SettingsView,
  device: DeviceView,
  network: NetworkView,
  styles: StylesView,
  data: DataView,
  logs: LogsView,
  update: UpdateView,
  market: MarketView,
})

const currentView = computed(() => VIEWS[activeView.value] || SettingsView)
const currentMeta = computed(() => navItems.value.find((i) => i.id === activeView.value) || {})

/** 应用主题。 */
function applyTheme(value) {
  const root = document.documentElement
  if (value === 'dark') root.setAttribute('data-theme', 'dark')
  else root.removeAttribute('data-theme')
}

/** 切换主题并持久化到后端配置。 */
async function toggleTheme() {
  theme.value = theme.value === 'dark' ? 'light' : 'dark'
  applyTheme(theme.value)
  try {
    localStorage.setItem(THEME_KEY, theme.value)
  } catch { /* 隐私模式下可能不可写 */ }
  try {
    await invoke('settings.save', { settings: { theme: theme.value } })
    settings.theme = theme.value
  } catch { /* 保存失败不影响当前显示 */ }
}

function toggleSidebar() {
  collapsed.value = !collapsed.value
  try {
    localStorage.setItem(COLLAPSE_KEY, collapsed.value ? '1' : '0')
  } catch { /* 忽略 */ }
}

function selectView(id) {
  workspaceHome.value = false
  activeView.value = id
  mobileNav.value = false
}

/** 重新拉取首屏数据。 */
async function refresh() {
  try {
    await bootstrap()
    if (settings.theme) {
      theme.value = settings.theme === 'dark' ? 'dark' : 'light'
      applyTheme(theme.value)
    }
  } catch { /* bootstrap 内部已记录错误 */ }
}

onMounted(async () => {
  // 主题优先级：后端配置 > 本地缓存 > 亮色默认
  let saved = 'light'
  try {
    saved = localStorage.getItem(THEME_KEY) || 'light'
  } catch { /* 忽略 */ }
  theme.value = saved === 'dark' ? 'dark' : 'light'
  applyTheme(theme.value)

  try {
    collapsed.value = localStorage.getItem(COLLAPSE_KEY) === '1'
  } catch { /* 忽略 */ }

  window.addEventListener('spectradeck:navigate', onNavigate)

  await refresh()
})

// 托盘/其他入口可能改设置，跟随同步主题
watch(() => settings.theme, (value) => {
  if (!value) return
  const next = value === 'dark' ? 'dark' : 'light'
  if (next !== theme.value) {
    theme.value = next
    applyTheme(next)
  }
})

/**
 * 监听外部导航请求。
 *
 * 托盘菜单、Windows 通知等原生入口通过 dispatchEvent 发这个事件，
 * 页面收到后切到对应视图（与上游协议保持一致）。
 */
function onNavigate(event) {
  const page = event?.detail
  if (typeof page === 'string' && VIEWS[page]) {
    workspaceHome.value = false
    activeView.value = page
  }
}

let pollTimer = null
onMounted(() => {
  // 每 5 秒刷新设备在线状态，用于侧栏指示灯
  pollTimer = setInterval(async () => {
    try {
      const status = await invoke('device.status')
      if (status) Object.assign(device, status)
    } catch { /* 离线时后端会抛错，属正常 */ }
  }, 5000)
})
onBeforeUnmount(() => {
  if (pollTimer) clearInterval(pollTimer)
  window.removeEventListener('spectradeck:navigate', onNavigate)
})
</script>

<template>
  <div class="shell">
    <SideBar
      v-if="!workspaceHome"
      :items="navItems"
      :active="activeView"
      :collapsed="collapsed"
      :online="Boolean(device.connected)"
      @select="selectView"
      @toggle="toggleSidebar"
      @about="selectView('settings')"
    />

    <div class="shell__main">
      <TopBar
        :title="workspaceHome ? '工作台' : currentMeta.label || ''"
        :description="currentMeta.desc || ''"
        :theme="theme"
        :version="metadata.version"
        :online="Boolean(device.connected)"
        @toggle-theme="toggleTheme"
        @refresh="refresh"
        @open-menu="toggleSidebar"
      />

      <main class="shell__content u-scroll">
        <section v-if="workspaceHome" class="workspace">
          <p class="workspace__eyebrow">WORKSPACE</p>
          <h1>你的工作台</h1>
          <p>选择一个项目，开始工作。</p>
          <button class="workspace__project" @click="selectView(activeView)">
            <Icon name="monitor" :size="30" />
            <strong>SpectraDeck</strong>
            <span>设备监控 · 屏幕样式 · 固件开发</span>
            <span class="workspace__open">进入项目 →</span>
          </button>
        </section>
        <button v-else class="btn workspace__back" @click="workspaceHome = true">← 返回工作台</button>
        <div v-if="!workspaceHome && loading" class="boot">
          <div class="boot__spinner" />
          <p class="boot__text">正在加载…</p>
        </div>

        <div v-else-if="!workspaceHome && bootError" class="boot boot--error">
          <Icon name="alert" :size="34" />
          <p class="boot__title">启动失败</p>
          <p class="boot__text">{{ bootError }}</p>
          <button class="btn btn--primary" @click="refresh">重试</button>
        </div>

        <component v-else-if="!workspaceHome" :is="currentView" :key="activeView" />
      </main>
    </div>

    <ToastHost />
  </div>
</template>

<style scoped>
.shell {
  display: flex;
  height: 100%;
  background: var(--bg-app);
}

.shell__main {
  flex: 1 1 auto;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.shell__content {
  flex: 1 1 auto;
  padding: 20px;
  min-height: 0;
}

.workspace { max-width: 900px; margin: 32px auto; color: var(--text-primary); }
.workspace h1 { margin: 8px 0; font-size: 30px; }
.workspace p { color: var(--text-tertiary); }
.workspace__eyebrow { font-size: 12px; letter-spacing: .16em; }
.workspace__project { display: flex; flex-direction: column; align-items: flex-start; gap: 14px; margin-top: 28px; padding: 26px; width: 100%; max-width: 380px; background: var(--bg-card, var(--bg-app)); color: inherit; border: 1px solid var(--border-default); border-radius: 16px; text-align: left; cursor: pointer; }
.workspace__project:hover { border-color: var(--brand-500); }
.workspace__project strong { font-size: 22px; }
.workspace__project span { font-size: 14px; }
.workspace__open { color: var(--brand-500); margin-top: 10px; }
.workspace__back { margin-bottom: 16px; }
/* 启动态 */
.boot {
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 14px;
  color: var(--text-tertiary);
}
.boot--error { color: var(--err-500); }

.boot__spinner {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  border: 3px solid var(--border-default);
  border-top-color: var(--brand-500);
  animation: spin .8s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

.boot__title { font-size: var(--fs-lg); font-weight: 650; }
.boot__text { font-size: var(--fs-base); max-width: 460px; text-align: center; line-height: 1.6; }
</style>
