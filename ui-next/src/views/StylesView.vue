<script setup>
import { computed, onMounted, ref } from 'vue'
import { useAppStore, saveSettings } from '../composables/useAppStore'
import { toast, notifyError } from '../composables/useNotify'
import { invoke } from '../lib/bridge'
import Icon from '../components/Icon.vue'
import FilePicker from '../components/FilePicker.vue'
import PluginSettings from '../components/PluginSettings.vue'

const store = useAppStore()
const { metadata, settings } = store

const loading = ref(true)
const stylePlugins = ref({})
const styles = ref([])
/**
 * 合并后的样式列表。
 *
 * 设备样式与内置样式合成一个网格：设备已装的优先（带删除能力），
 * 内置样式补齐。避免"上方空状态 + 下方网格"两块割裂。
 */
const allStyles = computed(() => {
  const merged = []
  const seen = new Set()
  for (const item of styles.value) {
    const key = item.id || item.name
    if (!key || seen.has(key)) continue
    seen.add(key)
    merged.push({
      key, source: 'device',
      label: item.label || key,
      desc: item.description || '',
      preview: thumb(item),
      bytes: null,
      raw: item,
    })
  }
  for (const [key, info] of Object.entries(manifest.value)) {
    if (seen.has(key)) continue
    seen.add(key)
    merged.push({
      key, source: 'builtin',
      label: key,
      desc: info.desc || info.file || '',
      preview: info.preview ? assetBase + info.preview.replace(/^\.\//, '') : '',
      bytes: info.bytes,
      raw: info,
    })
  }
  return merged
})

/** 当前生效的样式（普通样式与待机样式是两个独立字段）。 */
const lcdStyle = computed(() => settings.lcd_style || 'default')
const idleStyle = computed(() => settings.idle_style || 'idle')
const idleEnabled = computed(() => settings.idle_enabled !== false)

/**
 * 判断是否为待机样式。
 *
 * 优先用后端 catalog 里的 idle 标记（与上游一致）；
 * 内置样式的清单没有该字段时，回落到固定名单。
 */
const BUILTIN_IDLE = new Set(['idle'])
function isIdleStyle(name) {
  const key = String(name || '')
  const fromDevice = styles.value.find((item) => (item.id || item.name) === key)
  if (fromDevice && typeof fromDevice.idle === 'boolean') return fromDevice.idle
  const info = manifest.value[key]
  if (info && typeof info.idle === 'boolean') return info.idle
  return BUILTIN_IDLE.has(key.toLowerCase())
}

/** 是否是当前选中的样式。 */
function isActive(name) {
  return lcdStyle.value === name || (idleEnabled.value && idleStyle.value === name)
}
const applying = ref('')
const assetMap = ref({})
/** 内置样式源码清单（随包分发的 19 个样式）。 */
const manifest = ref({})
/**
 * 资源基准路径。
 *
 * pywebview 用 file:// 加载页面，绝对路径 /xxx 会指向磁盘根；
 * 而纯相对路径 ./xxx 又受当前 URL 影响。用 import.meta.url 取
 * 打包后 JS 所在的 assets 目录，再回到上一级，最稳。
 */
const assetBase = new URL('../', import.meta.url).href
const viewer = ref(null)
const viewerLoading = ref(false)

async function loadManifest() {
  try {
    const res = await fetch(new URL('styles/manifest.json', assetBase).href)
    if (res.ok) manifest.value = await res.json()
  } catch { /* 清单缺失时隐藏该区块 */ }
}

/** 查看内置样式源码。 */
async function openSource(key) {
  const info = manifest.value[key]
  if (!info) return
  viewerLoading.value = true
  try {
    const res = await fetch('./styles/' + info.file)
    viewer.value = { key, file: info.file, code: res.ok ? await res.text() : '（读取失败）' }
  } catch (error) {
    notifyError(error, '读取源码失败')
    viewer.value = null
  } finally {
    viewerLoading.value = false
  }
}

/** 下载内置样式源码。 */
function downloadSource(key) {
  const info = manifest.value[key]
  if (!info) return
  const a = document.createElement('a')
  a.href = './styles/' + info.file
  a.download = info.file
  a.click()
}

async function load() {
  loading.value = true
  try {
    // 同时取样式清单与可用缩略图，缩略图缺失时用占位
    const [listRes, assetRes] = await Promise.allSettled([
      invoke('style.list'),
      invoke('style.assets'),
    ])
    if (listRes.status === 'fulfilled') {
      const data = listRes.value
      // 后端返回 { catalog: [...] }，兼容数组与 styles 两种旧结构
      styles.value = Array.isArray(data)
        ? data
        : (data?.catalog || data?.styles || [])
    }
    if (assetRes.status === 'fulfilled') {
      const a = assetRes.value
      assetMap.value = a?.assets || a || {}
    }
  } catch { /* 设备离线 */ } finally {
    loading.value = false
  }
}

onMounted(async () => {
  try {
    const data = await invoke('data.list')
    stylePlugins.value = Object.fromEntries((data.items || []).filter(p => p.boundStyle).map(p => [p.boundStyle.replace(/^style_/, '').replace(/\.py$/, ''), p.name]))
  } catch { /* 离线时保留样式浏览 */ }
  load()
  loadManifest()
})

/** 缩略图路径。 */
function thumb(item) {
  const key = item.id || item.name
  const mapped = assetMap.value?.[key]
  if (mapped) return mapped
  return './assert/style/' + key + '.png'
}

/**
 * 点选即切换。
 *
 * 与上游一致：普通样式写 lcd_style，待机样式写 idle_style；
 * 待机功能关闭时不允许选待机样式。只提交变化的那一个键，
 * 避免全量校验失败或覆盖其它未保存的设置。
 */
async function selectStyle(name) {
  const idle = isIdleStyle(name)
  if (idle && !idleEnabled.value) {
    toast.warning('待机功能已关闭，无法选择待机样式')
    return
  }
  if (applying.value) return
  applying.value = name
  try {
    await saveSettings(idle ? { idle_style: name } : { lcd_style: name })
    toast.success('已切换到 ' + name)
  } catch (error) {
    notifyError(error, '切换失败')
  } finally {
    applying.value = ''
  }
}

const uploading = ref(false)

/** 上传样式文件（.py 或 .zip）。 */
async function onPicked({ uploadId, path, fileName }) {
  if (uploading.value) return
  uploading.value = true
  try {
    const payload = uploadId ? { uploadId } : { path }
    await invoke('style.upload', payload)
    toast.success('已上传 ' + fileName)
    await load()
  } catch (error) {
    // 同名样式时会拒绝，询问是否覆盖
    if (/exist|已存在|overwrite/i.test(error?.message || '')) {
      if (window.confirm('样式已存在，是否覆盖？')) {
        try {
          const payload2 = { ...(uploadId ? { uploadId } : { path }), overwrite: true }
          await invoke('style.upload', payload2)
          toast.success('已覆盖上传')
          await load()
        } catch (e2) {
          notifyError(e2, '上传失败')
        }
      }
    } else {
      notifyError(error, '上传失败')
    }
  } finally {
    uploading.value = false
  }
}

async function remove(item) {
  const id = item.id || item.name
  if (!window.confirm('确定删除样式「' + (item.label || id) + '」？')) return
  try {
    await invoke('style.delete', { id })
    toast.success('已删除')
    await load()
  } catch (error) {
    notifyError(error, '删除失败')
  }
}
</script>

<template>
  <div class="page">
    <div class="bar">
      <p class="bar__count">共 {{ allStyles.length }} 个样式<span v-if="styles.length">（设备 {{ styles.length }} · 内置 {{ allStyles.length - styles.length }}）</span></p>
      <div class="bar__actions">
        <FilePicker
          kind="style"
          accept=".py,.zip"
          label="上传样式"
          hint="支持 .py / .zip"
          :disabled="uploading"
          @picked="onPicked"
          @error="notifyError($event, '上传失败')"
        />
        <button class="btn" :disabled="loading" @click="load">
          <Icon name="refresh" :size="14" /> 刷新
        </button>
      </div>
    </div>

    <!-- 统一样式网格：设备样式与内置样式合并展示 -->
    <div v-if="loading" class="grid">
      <div v-for="i in 8" :key="i" class="skeleton" style="height:210px;border-radius:var(--radius-lg)" />
    </div>

    <div v-else-if="!allStyles.length" class="empty">
      <Icon name="brush" :size="40" />
      <p class="empty__title">暂无样式</p>
      <p class="empty__desc">连接设备后可读取已安装的屏幕样式。</p>
    </div>

    <div v-else class="grid">
      <article
        v-for="item in allStyles"
        :key="item.key"
        class="style-card"
        :class="{
          'style-card--active': isActive(item.key),
          'style-card--disabled': isIdleStyle(item.key) && !idleEnabled,
        }"
        role="button"
        tabindex="0"
        @click="selectStyle(item.key)"
        @keydown.enter="selectStyle(item.key)"
      >
        <div class="style-card__thumb">
          <img v-if="item.preview" :src="item.preview" :alt="item.label" loading="lazy" />
          <span v-else class="style-card__placeholder">
            <Icon name="brush" :size="22" />
          </span>
          <span v-if="isActive(item.key)" class="style-card__check">
            <Icon name="check" :size="14" />
          </span>
          <span v-if="item.source === 'builtin'" class="style-card__badge u-mono">内置</span>
          <span v-else-if="item.bytes" class="style-card__badge u-mono">{{ (item.bytes / 1024).toFixed(1) }} KB</span>
        </div>
        <div class="style-card__body">
          <span class="style-card__name">{{ item.label }}</span>
          <span class="style-card__meta">{{ item.desc }}</span>
        </div>
        <div class="style-card__actions">
          <PluginSettings v-if="stylePlugins[item.key]" :name="stylePlugins[item.key]" @click.stop />
          <span v-if="isActive(item.key)" class="badge badge--ok">
            <span class="badge__dot" /> 使用中
          </span>
          <span v-else class="style-card__hint">点击应用</span>
          <button
            v-if="item.source === 'builtin'"
            class="btn btn--sm btn--ghost" title="查看源码"
            @click.stop="openSource(item.key)"
          >
            <Icon name="log" :size="13" />
          </button>
          <button
            v-if="item.source === 'builtin'"
            class="btn btn--sm btn--ghost" title="下载"
            @click.stop="downloadSource(item.key)"
          >
            <Icon name="download" :size="13" />
          </button>
          <button
            v-if="item.source === 'device'"
            class="btn btn--sm btn--ghost" title="删除"
            @click.stop="remove(item.raw)"
          >
            <Icon name="trash" :size="13" />
          </button>
        </div>
      </article>
    </div>

    <!-- 源码查看弹层 -->
    <Teleport to="body">
      <div v-if="viewer" class="overlay" @click.self="viewer = null">
        <div class="modal">
          <div class="modal__head">
            <span class="modal__title u-mono">{{ viewer.file }}</span>
            <button class="btn btn--sm btn--ghost" @click="viewer = null">
              <Icon name="close" :size="14" />
            </button>
          </div>
          <pre class="modal__code">{{ viewer.code }}</pre>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 16px; }
.bar { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.bar__actions { display: flex; align-items: center; gap: 8px; }
.bar__count { font-size: var(--fs-sm); color: var(--text-tertiary); }

.grid {
  display: grid;
  /* 自适应列：最小 260px，铺满可用宽度，避免右侧留白 */
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 16px;
}

.style-card {
  display: flex; flex-direction: column;
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  overflow: hidden;
  transition: border-color var(--dur-fast), box-shadow var(--dur-fast), transform var(--dur-fast) var(--ease-out);
}
.style-card:hover { box-shadow: var(--shadow-md); transform: translateY(-2px); }
.style-card--active { border-color: var(--brand-400); box-shadow: 0 0 0 3px color-mix(in srgb, var(--brand-400) 14%, transparent); }

.style-card__thumb {
  aspect-ratio: 4 / 3;
  min-height: 180px;
  background: #111;
  display: grid; place-items: center;
  overflow: hidden;
}
.style-card__thumb img { width: 100%; height: 100%; object-fit: cover; }

.style-card__body { padding: 11px 13px 6px; display: flex; flex-direction: column; gap: 2px; }
.style-card__name { font-size: var(--fs-md); font-weight: 600; }
.style-card__meta { font-size: var(--fs-sm); color: var(--text-tertiary); }

.style-card__actions { display: flex; gap: 6px; padding: 6px 13px 13px; }
.style-card__actions .btn:first-child { flex: 1 1 auto; }

.hint { font-size: var(--fs-sm); color: var(--text-tertiary); margin-top: 3px; }
.card__body--flush { padding: 0; }



.preview-card {
  display: flex; flex-direction: column;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--bg-surface);
  transition: border-color var(--dur-fast), box-shadow var(--dur-fast), transform var(--dur-fast) var(--ease-out);
}
.preview-card:hover { box-shadow: var(--shadow-md); transform: translateY(-2px); }
.preview-card--active { border-color: var(--brand-400); box-shadow: 0 0 0 3px color-mix(in srgb, var(--brand-400) 14%, transparent); }

.preview-card__thumb {
  position: relative;
  aspect-ratio: 4 / 3;
  background: #0b1020;
  display: grid; place-items: center;
  overflow: hidden;
  padding: 0; border: 0; cursor: zoom-in;
}
.preview-card__thumb img {
  width: 100%; height: 100%;
  object-fit: contain;
  image-rendering: pixelated;
  transition: transform var(--dur-base) var(--ease-out);
}
.preview-card__thumb:hover img { transform: scale(1.04); }

.preview-card__placeholder { color: var(--text-tertiary); }

.preview-card__badge {
  position: absolute; right: 6px; bottom: 6px;
  padding: 1px 6px; border-radius: var(--radius-xs);
  background: rgba(0, 0, 0, .6);
  color: #cfe3ff; font-size: 10px;
}

.preview-card__body { padding: 9px 11px 4px; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.preview-card__name { font-size: var(--fs-md); font-weight: 600; }
.preview-card__desc {
  font-size: var(--fs-sm); color: var(--text-tertiary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}

.preview-card__actions { display: flex; gap: 6px; padding: 4px 11px 11px; }
.preview-card__actions .btn:first-child { flex: 1 1 auto; }

.src-list { list-style: none; margin: 0; padding: 0; }
.src-list__item {
  display: flex; align-items: center; gap: 12px;
  padding: 10px 20px;
  border-bottom: 1px solid var(--border-subtle);
  transition: background var(--dur-fast);
}
.src-list__item:last-child { border-bottom: none; }
.src-list__item:hover { background: var(--bg-hover); }
.src-list__icon { color: var(--text-tertiary); flex: 0 0 auto; }
.src-list__body { flex: 1 1 auto; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.src-list__name { font-size: var(--fs-base); font-weight: 550; }
.src-list__desc { font-size: var(--fs-sm); color: var(--text-tertiary); }
.src-list__size { font-size: var(--fs-sm); color: var(--text-tertiary); flex: 0 0 auto; }

.overlay {
  position: fixed; inset: 0; z-index: 9500;
  background: rgba(0, 0, 0, .55);
  display: grid; place-items: center;
  padding: 40px;
}
.modal {
  width: min(900px, 100%); max-height: 80vh;
  display: flex; flex-direction: column;
  background: var(--bg-surface);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-xl);
  overflow: hidden;
}
.modal__head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 10px 16px;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--bg-sunken);
}
.modal__title { font-size: var(--fs-base); font-weight: 600; }
.modal__code {
  margin: 0; padding: 16px; overflow: auto; flex: 1 1 auto;
  font-family: var(--font-mono); font-size: var(--fs-sm);
  line-height: 1.65; color: var(--text-secondary);
  white-space: pre; tab-size: 4;
}

/* ---- 选中 / 禁用态 ---- */
.style-card--disabled,
.preview-card--disabled {
  opacity: .45;
  cursor: not-allowed;
}
.style-card--disabled:hover,
.preview-card--disabled:hover { transform: none; box-shadow: none; }

.style-card { cursor: pointer; }
.preview-card { cursor: pointer; }

.style-card__check,
.preview-card__check {
  position: absolute;
  top: 7px; left: 7px;
  width: 22px; height: 22px;
  border-radius: 50%;
  background: var(--ok-500);
  color: #fff;
  display: grid;
  place-items: center;
  box-shadow: 0 2px 6px rgba(16, 185, 129, .45);
}

.style-card__thumb { position: relative; }
.preview-card__thumb { position: relative; }

.style-card__hint,
.preview-card__hint {
  font-size: var(--fs-sm);
  color: var(--text-tertiary);
  margin-left: auto;
}

.style-card__actions .badge,
.preview-card__actions .badge { margin-right: auto; }


/* ---- 合并网格后新增 ---- */
.style-card__placeholder {
  display: grid;
  place-items: center;
  width: 100%;
  height: 100%;
  color: var(--text-tertiary);
}

.style-card__badge {
  position: absolute;
  right: 7px;
  bottom: 7px;
  padding: 1px 7px;
  border-radius: var(--radius-xs);
  background: rgba(0, 0, 0, .62);
  color: #cfe3ff;
  font-size: 10px;
  line-height: 1.5;
}

</style>
