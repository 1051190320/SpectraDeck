<script setup>
import { ref } from 'vue'
import { invoke } from '../lib/bridge'
const props = defineProps({ name: { type: String, required: true } })
const opened = ref(false), fields = ref([]), values = ref({}), busy = ref(false), error = ref('')
async function open() {
  opened.value = true; busy.value = true; error.value = ''
  try { const d = await invoke('data.config', { name: props.name }); fields.value = d.fields; values.value = d.config }
  catch(e) { error.value = e.message || String(e) }
  finally { busy.value = false }
}
async function save() {
  busy.value = true; error.value = ''
  try {
    const config = Object.fromEntries(fields.value.filter(f => !f.readonly).map(f => [f.key, values.value[f.key]]))
    await invoke('data.config', { name: props.name, config }); opened.value = false
  } catch(e) { error.value = e.message || String(e) }
  finally { busy.value = false }
}
</script>
<template>
  <button class="btn btn--sm" @click.stop="open">样式参数</button>
  <Teleport to="body"><div v-if="opened" class="params-overlay" @click.self="!busy && (opened = false)">
    <section class="params" role="dialog" aria-modal="true" aria-label="样式参数" @keydown.esc="!busy && (opened = false)">
      <h3>样式参数 · {{ name }}</h3><p>修改后保存，采集器会在下一轮刷新使用新参数。</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <form @submit.prevent="save">
        <label v-for="field in fields" :key="field.key">{{ field.zh_name || field.name }}
          <select v-if="field.type === 'select'" v-model="values[field.key]" class="select" :disabled="busy || field.readonly"><option v-for="option in field.options" :key="option.value" :value="option.value">{{ option.label }}</option></select>
          <input v-else-if="field.type === 'boolean'" v-model="values[field.key]" type="checkbox" :disabled="busy || field.readonly" />
          <input v-else-if="field.type === 'number'" v-model.number="values[field.key]" type="number" class="input" :min="field.min" :max="field.max" step="any" :disabled="busy || field.readonly" :required="field.required" />
          <textarea v-else-if="field.type === 'textarea'" v-model="values[field.key]" class="input" :disabled="busy || field.readonly" :required="field.required" />
          <input v-else v-model="values[field.key]" :type="field.type === 'password' ? 'password' : 'text'" class="input" :disabled="busy || field.readonly" :required="field.required" />
        </label>
        <div class="params-actions"><button type="button" class="btn" :disabled="busy" @click="opened=false">取消</button><button class="btn btn--primary" :disabled="busy || !fields.length">{{ busy ? '处理中…' : '保存参数' }}</button></div>
      </form>
    </section>
  </div></Teleport>
</template>
<style scoped>
.params-overlay{position:fixed;inset:0;background:#0007;z-index:1000;display:grid;place-items:center;padding:20px}.params{background:var(--bg-surface,#fff);color:var(--text-primary);border-radius:16px;width:min(520px,100%);max-height:85vh;overflow:auto;padding:24px}.params p{color:var(--text-tertiary);margin:12px 0}.params label{display:flex;flex-direction:column;gap:7px;margin:16px 0}.params-actions{display:flex;gap:10px;justify-content:flex-end}
</style>
