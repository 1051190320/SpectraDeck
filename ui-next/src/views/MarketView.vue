<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useAppStore } from '../composables/useAppStore'
import { toast, notifyError } from '../composables/useNotify'
import { invoke } from '../lib/bridge'
import Icon from '../components/Icon.vue'

const store = useAppStore()
const { settings, metadata } = store

const frame = ref(null)
const installed = ref([])
const inventoryReady = ref(false)
const installing = ref('')
const loadFailed = ref(false)

/** 市场地址：优先后端配置，开发模式下允许环境变量覆盖。 */
const marketUrl = computed(() => {
  const raw = String(settings.market_url || '').trim()
  if (!raw) return ''
  try {
    const url = new URL(raw)
    if (!['http:', 'https:'].includes(url.protocol)) return ''
    url.searchParams.set('embed', '1')
    url.searchParams.set('theme', settings.theme === 'dark' ? 'dark' : 'light')
    return url.toString()
  } catch {
    return ''
  }
})

const origin = computed(() => {
  if (!marketUrl.value) return ''
  try { return new URL(marketUrl.value).origin } catch { return '' }
})

/** 读取已装插件清单，供市场页做"已安装"标记。 */
async function loadInventory() {
  try {
    const result = await invoke('data.list')
    const items = result?.items || result?.plugins || (Array.isArray(result) ? result : [])
    installed.value = items.map((item) => ({
      id: item.id || item.key,
      name: item.name || item.label || item.id,
    }))
  } catch {
    installed.value = []
  } finally {
    inventoryReady.value = true
    pushContext()
  }
}

/** 把宿主身份与已装清单推给 iframe。 */
function pushContext() {
  if (!frame.value?.contentWindow || !marketUrl.value || !inventoryReady.value) return
  try {
    frame.value.contentWindow.postMessage({
      type: 'spectradeck:context',
      channel: 'monitor',
      theme: settings.theme === 'dark' ? 'dark' : 'light',
      version: metadata.version,
      installed: installed.value,
    }, origin.value)
  } catch { /* 跨域或未加载完成，忽略 */ }
}

/** 处理市场页发来的安装请求。 */
async function onMessage(event) {
  if (!origin.value || event.origin !== origin.value) return
  const data = event.data
  if (!data || typeof data !== 'object') return

  if (data.type === 'spectradeck:install') {
    const payload = data.payload || {}
    const name = String(payload.pluginName || '未命名插件')
    if (installing.value) return
    installing.value = name
    toast.info('开始安装 ' + name)
    try {
      await invoke('market.install', {
        pluginName: name,
        pluginType: payload.pluginType === 'style' ? 'style' : 'plugin',
        downloadUrl: String(payload.downloadUrl || ''),
      })
      toast.success(name + ' 安装成功')
      await loadInventory()
      // 拉一次安装状态确认，部分市场返回异步结果
      try {
        const st = await invoke('market.installStatus')
        if (st?.message) toast.info(st.message)
      } catch { /* 无状态接口时忽略 */ }
    } catch (error) {
      notifyError(error, '安装失败')
    } finally {
      installing.value = ''
    }
    return
  }

  if (data.type === 'spectradeck:ready') {
    pushContext()
  }
}

onMounted(() => {
  loadInventory()
  window.addEventListener('message', onMessage)
})
onBeforeUnmount(() => {
  window.removeEventListener('message', onMessage)
})

function onLoad() {
  loadFailed.value = false
  pushContext()
}

function reload() {
  loadFailed.value = false
  loadInventory()
  if (frame.value) {
    try { frame.value.contentWindow.location.reload() } catch { /* 跨域不可重载 */ }
  }
}
</script>

<template>
  <div class="page">
    <!-- 未配置地址 -->
    <div v-if="!marketUrl" class="empty">
      <Icon name="plugin" :size="40" />
      <p class="empty__title">未配置插件市场地址</p>
      <p class="empty__desc">
        请到「设置」页填写以 http:// 或 https:// 开头的市场地址。
      </p>
    </div>

    <!-- 加载失败 -->
    <div v-else-if="loadFailed" class="empty">
      <Icon name="alert" :size="40" />
      <p class="empty__title">市场页面加载失败</p>
      <p class="empty__desc">{{ marketUrl }}</p>
      <button class="btn btn--primary" @click="reload">重试</button>
    </div>

    <!-- iframe 容器 -->
    <div v-else class="frame-wrap">
      <div class="frame-bar">
        <span class="frame-bar__url u-mono u-truncate">{{ marketUrl }}</span>
        <span v-if="installing" class="badge badge--brand">
          <span class="badge__dot badge__dot--pulse" /> 正在安装 {{ installing }}
        </span>
        <button class="btn btn--sm btn--ghost" title="刷新" @click="reload">
          <Icon name="refresh" :size="13" />
        </button>
      </div>
      <iframe
        ref="frame"
        class="frame"
        :src="marketUrl"
        sandbox="allow-scripts allow-same-origin allow-forms allow-popups download"
        referrerpolicy="strict-origin-when-cross-origin"
        @load="onLoad"
        @error="loadFailed = true"
      />
    </div>
  </div>
</template>

<style scoped>
.page { height: 100%; display: flex; flex-direction: column; min-height: 0; }

.frame-wrap {
  flex: 1 1 auto;
  display: flex;
  flex-direction: column;
  min-height: 0;
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  overflow: hidden;
}

.frame-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--bg-sunken);
  flex: 0 0 auto;
}
.frame-bar__url { flex: 1 1 auto; font-size: var(--fs-sm); color: var(--text-tertiary); }

.frame { flex: 1 1 auto; width: 100%; border: 0; min-height: 0; background: var(--bg-surface); }
</style>
