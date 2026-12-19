<script setup>
import { onMounted, ref } from 'vue'
import { toast, notifyError } from '../composables/useNotify'
import { invoke } from '../lib/bridge'
import Icon from '../components/Icon.vue'
import FilePicker from '../components/FilePicker.vue'
import PluginSettings from '../components/PluginSettings.vue'

const loading = ref(true)
const plugins = ref([])
const busy = ref('')

async function load() {
  loading.value = true
  try {
    const data = await invoke('data.list')
    plugins.value = Array.isArray(data) ? data : (data?.items || data?.plugins || [])
  } catch { /* 忽略 */ } finally {
    loading.value = false
  }
}

onMounted(load)

async function toggle(item) {
  const id = item.name || item.id || item.key
  busy.value = id
  try {
    await invoke('data.setEnabled', { name: id, enabled: !item.enabled })
    item.enabled = !item.enabled
    toast.success(item.enabled ? '已启用' : '已停用')
  } catch (error) {
    notifyError(error, '切换失败')
  } finally {
    busy.value = ''
  }
}

async function test(item) {
  const id = item.name || item.id || item.key
  busy.value = id
  try {
    const result = await invoke('data.test', { name: id })
    toast.success('测试通过' + (result?.message ? '：' + result.message : ''))
  } catch (error) {
    notifyError(error, '测试失败')
  } finally {
    busy.value = ''
  }
}

const importing = ref(false)

/**
 * 导入插件包。
 *
 * 后端 data.import 接受 sourcePath（本地路径）或 uploadId（HTTP 模式）。
 * 同名插件会返回 requiresOverwrite，此时提示用户确认后带 overwrite 重试。
 */
async function onPicked({ uploadId, path, fileName }) {
  if (importing.value) return
  importing.value = true
  try {
    const base = uploadId ? { uploadId } : { sourcePath: path }
    const result = await invoke('data.import', base)

    if (result?.requiresOverwrite) {
      const names = (result.conflicts || []).map((c) => c.name || c.key).join('、')
      if (!window.confirm(`以下插件已存在：${names}\n\n是否覆盖安装？`)) {
        toast.info('已取消导入')
        return
      }
      const again = await invoke('data.import', { ...base, overwrite: true })
      toast.success('已覆盖安装：' + (again?.chineseName || again?.name || fileName))
    } else if (result?.cancelled) {
      toast.info('已取消')
    } else {
      toast.success('已导入：' + (result?.chineseName || result?.name || fileName))
    }
    await load()
  } catch (error) {
    notifyError(error, '导入失败')
  } finally {
    importing.value = false
  }
}

/** 从本地目录导入（需原生对话框）。 */
async function importDirectory() {
  if (importing.value) return
  importing.value = true
  try {
    const result = await invoke('data.importDirectory', {})
    if (result?.cancelled) return
    toast.success('已导入：' + (result?.chineseName || result?.name || '插件'))
    await load()
  } catch (error) {
    notifyError(error, '导入失败')
  } finally {
    importing.value = false
  }
}

/** 查看插件详情。 */
const detail = ref(null)
async function showDetail(item) {
  const id = item.name || item.id || item.key
  try {
    detail.value = { name: id, data: await invoke('data.detail', { name: id }) }
  } catch (error) {
    notifyError(error, '读取详情失败')
  }
}

/** 执行插件自定义动作。 */
async function runAction(item, action) {
  const id = item.name || item.id || item.key
  try {
    const result = await invoke('data.invokeAction', { name: id, action })
    toast.success('已执行' + (result?.message ? '：' + result.message : ''))
    await load()
  } catch (error) {
    notifyError(error, '执行失败')
  }
}

/** 安装插件依赖。 */
async function installDeps(item) {
  const id = item.name || item.id || item.key
  busy.value = id
  try {
    await invoke('data.installDependencies', { name: id })
    toast.success('依赖已安装')
    await load()
  } catch (error) {
    notifyError(error, '安装依赖失败')
  } finally {
    busy.value = ''
  }
}

/** 同步进度。 */
const syncProgress = ref(0)

/** 查询同步进度（同步进行时轮询）。 */
async function pollSyncProgress() {
  try {
    const st = await invoke('data.syncStyleProgress')
    if (typeof st?.progress === 'number') syncProgress.value = st.progress
    if (st?.status === 'success') syncProgress.value = 100
  } catch { /* 无同步任务时忽略 */ }
}

/** 同步插件样式到设备。 */
async function syncStyle(item) {
  const id = item.name || item.id || item.key
  busy.value = id
  try {
    await invoke('data.syncStyle', { name: id })
    syncProgress.value = 0
    for (let i = 0; i < 20; i++) {
      await new Promise((r) => setTimeout(r, 500))
      await pollSyncProgress()
      if (syncProgress.value >= 100) break
    }
    toast.success('样式已同步')
    await load()
  } catch (error) {
    notifyError(error, '同步失败')
  } finally {
    busy.value = ''
  }
}

async function remove(item) {
  const id = item.name || item.id || item.key
  if (!window.confirm('确定删除插件「' + (item.name || id) + '」？')) return
  try {
    await invoke('data.delete', { name: id })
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
      <p class="bar__count">已安装 {{ plugins.length }} 个插件</p>
      <div class="bar__actions">
        <FilePicker
          kind="plugin"
          accept=".zip"
          label="导入插件包"
          hint=".zip，含 plugin.json"
          :disabled="importing"
          @picked="onPicked"
          @error="notifyError($event, '读取失败')"
        />
        <button class="btn" :disabled="importing" title="从本地目录导入" @click="importDirectory">
          <Icon name="folder" :size="14" /> 从目录
        </button>
        <button class="btn" :disabled="loading" @click="load">
          <Icon name="refresh" :size="14" /> 刷新
        </button>
      </div>
    </div>

    <div v-if="loading" class="list-skeleton">
      <div v-for="i in 3" :key="i" class="skeleton" style="height:76px" />
    </div>

    <div v-else-if="!plugins.length" class="empty">
      <Icon name="plugin" :size="40" />
      <p class="empty__title">暂无插件</p>
      <p class="empty__desc">插件用于采集额外的系统数据并推送到设备。</p>
    </div>

    <div v-else class="stack">
      <article v-for="item in plugins" :key="item.name || item.id || item.key" class="plugin">
        <div class="plugin__icon" :class="{ 'plugin__icon--on': item.enabled }">
          <Icon name="plugin" :size="18" />
        </div>
        <div class="plugin__body">
          <div class="plugin__head">
            <span class="plugin__name">{{ item.name || item.label || item.id }}</span>
            <span class="badge" :class="item.enabled ? 'badge--ok' : ''">
              {{ item.enabled ? '已启用' : '已停用' }}
            </span>
          </div>
          <p class="plugin__desc">{{ item.description || item.desc || '无描述' }}</p>
        </div>
        <div class="plugin__actions">
          <PluginSettings :name="item.name || item.key" />
          <button class="btn btn--sm btn--ghost" title="详情" @click="showDetail(item)">详情</button>
          <button class="btn btn--sm btn--ghost" title="安装依赖" @click="installDeps(item)">依赖</button>
          <button class="btn btn--sm" :disabled="busy === (item.name || item.id || item.key)" @click="test(item)">测试</button>
          <button
            class="switch"
            :data-on="item.enabled"
            role="switch"
            @click="toggle(item)"
          />
          <button class="btn btn--sm btn--ghost" @click="remove(item)">
            <Icon name="trash" :size="13" />
          </button>
        </div>
      </article>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 16px; max-width: 900px; }
.bar { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.bar__actions { display: flex; align-items: center; gap: 8px; }
.bar__count { font-size: var(--fs-sm); color: var(--text-tertiary); }

.stack { display: flex; flex-direction: column; gap: 10px; }

.plugin {
  display: flex; align-items: center; gap: 14px;
  padding: 15px 18px;
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  transition: border-color var(--dur-fast), box-shadow var(--dur-fast);
}
.plugin:hover { box-shadow: var(--shadow-sm); border-color: var(--border-default); }

.plugin__icon {
  width: 38px; height: 38px; border-radius: var(--radius-md);
  display: grid; place-items: center; flex: 0 0 auto;
  background: var(--bg-sunken); color: var(--text-tertiary);
  transition: all var(--dur-base);
}
.plugin__icon--on {
  background: color-mix(in srgb, var(--brand-400) 14%, transparent);
  color: var(--brand-600);
}

.plugin__body { flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.plugin__head { display: flex; align-items: center; gap: 9px; }
.plugin__name { font-size: var(--fs-md); font-weight: 600; }
.plugin__desc { font-size: var(--fs-sm); color: var(--text-tertiary); line-height: 1.4; }

.plugin__actions { display: flex; align-items: center; gap: 9px; flex: 0 0 auto; }

.list-skeleton { display: flex; flex-direction: column; gap: 10px; }
</style>
