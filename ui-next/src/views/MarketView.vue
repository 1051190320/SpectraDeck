<script setup>
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { invoke } from '../lib/bridge'
import { notifyError } from '../composables/useNotify'
const plugins = ref([])
const installed = ref([])
const loading = ref(false)
const error = ref('')
const active = ref('')
const status = ref({})
let timer
async function inventory() {
  const data = await invoke('data.list')
  installed.value = data.items || []
}
async function load(refresh = false) {
  loading.value = true
  error.value = ''
  try {
    const result = await invoke('market.catalog', { refresh })
    plugins.value = result.plugins
    await inventory()
  } catch (e) { error.value = e.message || String(e) }
  finally { loading.value = false }
}
function version(id) { return installed.value.find(p => p.name === id)?.version }
async function install(item) {
  if (active.value) return
  if (!window.confirm('安装插件会在电脑上运行该插件的采集代码，继续安装“' + item.name + '”？')) return
  active.value = item.id
  status.value = { status: 'running', message: '准备安装', progress: 0 }
  try { await invoke('market.install', { id: item.id }) }
  catch (e) { active.value = ''; notifyError(e, '安装失败') }
}
onMounted(() => {
  load()
  timer = setInterval(async () => {
    if (!active.value) return
    try {
      status.value = await invoke('market.installStatus')
      if (!status.value.busy) {
        active.value = ''
        await inventory()
      }
    } catch (e) { error.value = e.message || String(e) }
  }, 1500)
})
onBeforeUnmount(() => clearInterval(timer))
</script>
<template>
  <div class="market">
    <div class="market__bar"><div><h2>插件市场</h2><p>来源：1051190320/SpectraDeck · 安装后到插件页启用、同步样式</p></div><button class="btn" :disabled="loading || Boolean(active)" @click="load(true)">{{ loading ? '读取中…' : '刷新目录' }}</button></div>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="status.message" role="status">{{ status.message }} <span v-if="status.busy">{{ status.progress }}%</span></p>
    <div class="market__grid">
      <article v-for="item in plugins" :key="item.id" class="card">
        <div class="card__body"><h3>{{ item.name }}</h3><p>{{ item.description }}</p><p>版本 {{ item.version }} <span v-if="version(item.id)">· 已安装 {{ version(item.id) }}</span></p><button class="btn btn--primary" :disabled="Boolean(active)" @click="install(item)">{{ active === item.id ? '安装中…' : version(item.id) === item.version ? '重新安装' : '安装插件' }}</button></div>
      </article>
    </div>
    <p v-if="!loading && !error && !plugins.length">暂无上架插件</p>
  </div>
</template>
<style scoped>
.market{display:flex;flex-direction:column;gap:18px;max-width:1000px}.market__bar{display:flex;align-items:center;justify-content:space-between;gap:16px}.market__bar p,.card p{color:var(--text-tertiary);font-size:14px;line-height:1.6;margin:10px 0}.market__grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px}.card__body{padding:22px}
</style>
