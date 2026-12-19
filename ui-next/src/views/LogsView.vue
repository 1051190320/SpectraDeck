<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { toast, notifyError } from '../composables/useNotify'
import { invoke } from '../lib/bridge'
import { copyText } from '../lib/bridge'
import Icon from '../components/Icon.vue'

const lines = ref([])
const autoScroll = ref(true)
const paused = ref(false)
const filter = ref('')
const level = ref('all')
const scroller = ref(null)

const LEVELS = [
  { id: 'all', label: '全部' },
  { id: 'INFO', label: 'INFO' },
  { id: 'WARNING', label: 'WARN' },
  { id: 'ERROR', label: 'ERROR' },
  { id: 'DEBUG', label: 'DEBUG' },
]

/** 过滤后的日志行。 */
const visible = computed(() => {
  const kw = filter.value.trim().toLowerCase()
  return lines.value.filter((line) => {
    if (level.value !== 'all' && !line.includes(level.value)) return false
    if (kw && !line.toLowerCase().includes(kw)) return false
    return true
  })
})

async function pull() {
  if (paused.value) return
  try {
    const data = await invoke('log.read')
    const text = typeof data === 'string' ? data : (data?.text || '')
    if (text) {
      const next = text.split('\n').filter(Boolean)
      // 只追加新行，避免整表重绘
      if (next.length >= lines.value.length) lines.value = next
      else lines.value = next
      if (autoScroll.value) {
        await nextTick()
        if (scroller.value) scroller.value.scrollTop = scroller.value.scrollHeight
      }
    }
  } catch { /* 设备离线时忽略 */ }
}

let timer = null
onMounted(() => {
  pull()
  timer = setInterval(pull, 1500)
})
onBeforeUnmount(() => { if (timer) clearInterval(timer) })

async function clear() {
  try {
    await invoke('log.clear')
    lines.value = []
    toast.success('日志已清空')
  } catch (error) {
    notifyError(error, '清空失败')
  }
}

async function copyAll() {
  try {
    await copyText(visible.value.join('\n'))
    toast.success('已复制 ' + visible.value.length + ' 行')
  } catch (error) {
    notifyError(error, '复制失败')
  }
}

async function exportLog() {
  try {
    await invoke('log.export')
    toast.success('已导出')
  } catch (error) {
    notifyError(error, '导出失败')
  }
}

/** 按级别着色。 */
function lineClass(line) {
  if (line.includes('[ERROR]')) return 'log-line--err'
  if (line.includes('[WARNING]')) return 'log-line--warn'
  if (line.includes('[DEBUG]')) return 'log-line--debug'
  return ''
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <div class="segmented">
        <button
          v-for="lv in LEVELS"
          :key="lv.id"
          class="segmented__item"
          :class="{ 'segmented__item--active': level === lv.id }"
          @click="level = lv.id"
        >
          {{ lv.label }}
        </button>
      </div>
      <input v-model="filter" class="input toolbar__search" placeholder="搜索日志…" />
      <button class="btn" :class="{ 'btn--primary': paused }" @click="paused = !paused">
        {{ paused ? '继续' : '暂停' }}
      </button>
      <button class="btn btn--ghost" title="复制" @click="copyAll"><Icon name="copy" :size="14" /></button>
      <button class="btn btn--ghost" title="导出" @click="exportLog"><Icon name="download" :size="14" /></button>
      <button class="btn btn--ghost btn--danger" title="清空" @click="clear"><Icon name="trash" :size="14" /></button>
    </div>

    <div class="console">
      <div ref="scroller" class="console__scroll u-scroll">
        <div v-if="!visible.length" class="console__empty">暂无日志</div>
        <div
          v-for="(line, i) in visible"
          :key="i"
          class="log-line"
          :class="lineClass(line)"
        >{{ line }}</div>
      </div>
      <div class="console__foot">
        <label class="console__auto">
          <input v-model="autoScroll" type="checkbox" /> 自动滚动
        </label>
        <span class="console__count u-mono">{{ visible.length }} / {{ lines.length }} 行</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; height: 100%; min-height: 0; }

.toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.toolbar__search { flex: 1 1 200px; max-width: 320px; height: 30px; }

.segmented { display: inline-flex; padding: 2px; gap: 2px; background: var(--bg-sunken); border-radius: var(--radius-sm); }
.segmented__item {
  height: 24px; padding: 0 9px; border-radius: var(--radius-xs);
  font-size: var(--fs-sm); font-weight: 500; color: var(--text-secondary);
}
.segmented__item--active { background: var(--bg-surface); color: var(--brand-600); box-shadow: var(--shadow-sm); }
[data-theme="dark"] .segmented__item--active { color: var(--brand-300); }

.console {
  flex: 1 1 auto; display: flex; flex-direction: column;
  background: var(--bg-sunken);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  overflow: hidden;
  min-height: 0;
}

.console__scroll { flex: 1 1 auto; padding: 10px 0; min-height: 0; }

.console__empty { padding: 40px; text-align: center; color: var(--text-tertiary); font-size: var(--fs-base); }

.log-line {
  padding: 1px 14px;
  font-family: var(--font-mono);
  font-size: var(--fs-sm);
  line-height: 1.65;
  color: var(--text-secondary);
  white-space: pre-wrap;
  word-break: break-all;
}
.log-line:hover { background: var(--bg-hover); }
.log-line--err { color: var(--err-500); }
.log-line--warn { color: var(--warn-500); }
.log-line--debug { color: var(--text-tertiary); }

.console__foot {
  display: flex; align-items: center; justify-content: space-between;
  padding: 7px 14px;
  border-top: 1px solid var(--border-subtle);
  background: var(--bg-surface);
  font-size: var(--fs-sm);
  color: var(--text-tertiary);
}
.console__auto { display: flex; align-items: center; gap: 6px; cursor: pointer; }
.console__count { font-size: var(--fs-xs); }
</style>
