<script setup>
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useAppStore } from '../composables/useAppStore'
import { toast, notifyError } from '../composables/useNotify'
import { invoke } from '../lib/bridge'
import Icon from '../components/Icon.vue'

const store = useAppStore()
const { metadata, device } = store

/**
 * 三类更新目标。
 * backend 期望的 category 值：firmware / sdk / application
 */
const CATEGORIES = [
  { key: 'firmware', label: '设备固件', desc: '开发板上的 SpectraDeck 固件' },
  { key: 'sdk', label: '设备 SDK', desc: 'MicroPython 固件包（含驱动）' },
  { key: 'application', label: '上位机程序', desc: '当前运行的这个控制中心' },
]

/** 每类的检查 / 安装状态。 */
const state = reactive({
  firmware: { loading: false, installing: false, result: null, error: '', progress: 0, status: 'idle', message: '' },
  sdk: { loading: false, installing: false, result: null, error: '', progress: 0, status: 'idle', message: '' },
  application: { loading: false, installing: false, result: null, error: '', progress: 0, status: 'idle', message: '' },
})

/** 当前版本号。 */
function currentVersion(key) {
  if (key === 'firmware') return device.firmware || device.firmware_version || '未连接'
  if (key === 'sdk') return device.sdk_version || device.firmware || '未连接'
  return metadata.version || 'development'
}

/** 检查单类更新。 */
async function check(key) {
  const s = state[key]
  if (s.loading) return
  s.loading = true
  s.error = ''
  try {
    s.result = await invoke('update.check', { category: key })
  } catch (error) {
    s.error = error?.message || String(error)
    s.result = null
  } finally {
    s.loading = false
  }
}

/** 检查全部。 */
async function checkAll() {
  await Promise.all(Object.keys(state).map(check))
}

const installing = ref('')
/** 安装 / 下载更新。 */
async function install(key) {
  const s = state[key]
  if (installing.value) return
  installing.value = key
  s.installing = true
  try {
    await invoke('update.install', { category: key })
    s.status = 'running'
    s.message = key === 'application' ? '已开始下载，请稍候' : '更新任务已启动'
    toast.success(s.message)
  } catch (error) {
    notifyError(error, '更新失败')
    s.status = 'idle'
  } finally {
    s.installing = false
    installing.value = ''
  }
}

/** 轮询进行中的任务状态。 */
async function pollStatus() {
  const busy = Object.keys(state).some((k) => state[k].status === 'running')
  if (!busy) return
  try {
    const statuses = await invoke('update.status')
    for (const [key, info] of Object.entries(statuses || {})) {
      if (!state[key]) continue
      if (typeof info.progress === 'number') state[key].progress = info.progress
      if (info.status) state[key].status = info.status
      if (info.message) state[key].message = info.message
      if (info.status === 'success') toast.success((CATEGORIES.find(c=>c.key===key)||{}).label + ' 更新完成')
    }
  } catch { /* 无任务时后端可能抛错，忽略 */ }
}

let timer = null
onMounted(() => {
  checkAll()
  timer = setInterval(pollStatus, 1500)
})
onBeforeUnmount(() => { if (timer) clearInterval(timer) })
</script>

<template>
  <div class="page">
    <div class="bar">
      <p class="bar__hint">检查并安装固件、SDK 与上位机更新</p>
      <button class="btn" @click="checkAll">
        <Icon name="refresh" :size="14" /> 全部检查
      </button>
    </div>

    <article v-for="cat in CATEGORIES" :key="cat.key" class="card">
      <div class="card__head">
        <div>
          <h2 class="card__title">{{ cat.label }}</h2>
          <p class="hint">{{ cat.desc }}</p>
        </div>
        <span
          class="badge"
          :class="{
            'badge--ok': state[cat.key].result && !state[cat.key].result.updateAvailable,
            'badge--warn': state[cat.key].result?.updateAvailable,
            'badge--err': state[cat.key].error,
          }"
        >
          <template v-if="state[cat.key].loading">检查中…</template>
          <template v-else-if="state[cat.key].error">检查失败</template>
          <template v-else-if="!state[cat.key].result">未检查</template>
          <template v-else-if="state[cat.key].result.updateAvailable">有新版本</template>
          <template v-else-if="!state[cat.key].result?.assetAvailable">暂无发布资源</template>
          <template v-else>已是最新</template>
        </span>
      </div>

      <div class="card__body">
        <dl class="facts">
          <div class="facts__row">
            <dt>当前版本</dt>
            <dd class="u-mono">{{ state[cat.key].result?.currentVersion || currentVersion(cat.key) }}</dd>
          </div>
          <div class="facts__row">
            <dt>最新版本</dt>
            <dd class="u-mono">{{ state[cat.key].result?.latestVersion || '—' }}</dd>
          </div>
        </dl>

        <p v-if="state[cat.key].result?.message" class="msg">{{ state[cat.key].result.message }}</p>
        <p v-if="state[cat.key].error" class="msg msg--err">{{ state[cat.key].error }}</p>

        <div v-if="state[cat.key].status === 'running' || state[cat.key].progress > 0" class="progress">
          <div class="progress__bar">
            <div class="progress__fill" :style="{ width: state[cat.key].progress + '%' }" />
          </div>
          <span class="progress__text u-mono">{{ state[cat.key].progress }}%</span>
        </div>

        <p v-if="state[cat.key].message" class="msg">{{ state[cat.key].message }}</p>

        <details v-if="state[cat.key].result?.releaseNotes" class="notes">
          <summary>更新说明</summary>
          <pre class="notes__body">{{ state[cat.key].result.releaseNotes }}</pre>
        </details>

        <div class="actions">
          <button class="btn" :disabled="state[cat.key].loading" @click="check(cat.key)">
            {{ state[cat.key].loading ? '检查中…' : '检查更新' }}
          </button>
          <button
            class="btn btn--primary"
            :disabled="!state[cat.key].result?.updateAvailable || Boolean(installing)"
            @click="install(cat.key)"
          >
            <Icon name="download" :size="14" />
            {{ cat.key === 'application' ? '下载更新' : '开始更新' }}
          </button>
        </div>
      </div>
    </article>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 16px; max-width: 860px; }
.bar { display: flex; align-items: center; justify-content: space-between; }
.bar__hint { font-size: var(--fs-sm); color: var(--text-tertiary); }
.hint { font-size: var(--fs-sm); color: var(--text-tertiary); margin-top: 3px; }

.facts { display: flex; flex-direction: column; gap: 8px; margin: 0 0 14px; }
.facts__row { display: flex; gap: 16px; font-size: var(--fs-base); }
.facts__row dt { width: 72px; flex: 0 0 auto; color: var(--text-tertiary); }
.facts__row dd { margin: 0; }

.msg { font-size: var(--fs-sm); color: var(--text-secondary); margin: 10px 0 0; line-height: 1.5; }
.msg--err { color: var(--err-500); }

.progress { display: flex; align-items: center; gap: 10px; margin-top: 12px; }
.progress__bar {
  flex: 1 1 auto; height: 6px; border-radius: 3px;
  background: var(--bg-sunken); overflow: hidden;
}
.progress__fill {
  height: 100%; background: var(--brand-500);
  border-radius: 3px;
  transition: width var(--dur-base) var(--ease-out);
}
.progress__text { font-size: var(--fs-sm); font-weight: 600; color: var(--brand-600); min-width: 40px; text-align: right; }

.notes { margin-top: 12px; }
.notes summary {
  cursor: pointer; font-size: var(--fs-sm); color: var(--text-secondary);
  padding: 5px 0; user-select: none;
}
.notes__body {
  margin: 6px 0 0; padding: 10px 12px;
  background: var(--bg-sunken); border-radius: var(--radius-sm);
  font-family: var(--font-mono); font-size: var(--fs-sm);
  white-space: pre-wrap; word-break: break-word;
  max-height: 220px; overflow-y: auto;
  color: var(--text-secondary); line-height: 1.6;
}

.actions { display: flex; gap: 8px; margin-top: 14px; }
</style>
