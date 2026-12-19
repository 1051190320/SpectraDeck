<script setup>
import { ref } from 'vue'
import { isHttpBridge, uploadFile } from '../lib/bridge'
import Icon from './Icon.vue'

const props = defineProps({
  /** 上传类别：firmware / sdk / style */
  kind: { type: String, required: true },
  accept: { type: String, default: '.bin,.zip,.py' },
  label: { type: String, default: '选择文件' },
  hint: { type: String, default: '' },
  disabled: { type: Boolean, default: false },
})

const emit = defineEmits(['picked', 'error'])

const input = ref(null)
const fileName = ref('')
const busy = ref(false)

function open() {
  if (props.disabled || busy.value) return
  input.value?.click()
}

/**
 * 处理文件选择。
 *
 * 两种运行模式：
 *  - pywebview：后端能直接读本地路径，把 File 对象交给 uploadFile 也行，
 *    但桌面模式更稳的是让后端弹原生对话框（由调用方决定）。
 *  - HTTP 模式：必须先上传拿到 uploadId，再带 uploadId 调 action。
 * 这里统一走 uploadFile：桌面模式下它内部会退化为本地路径传递。
 */
async function onChange(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return

  fileName.value = file.name
  busy.value = true
  try {
    const result = await uploadFile(props.kind, [file])
    emit('picked', {
      fileName: file.name,
      uploadId: result?.uploadId || '',
      path: result?.path || '',
      raw: result,
      http: isHttpBridge(),
    })
  } catch (error) {
    emit('error', error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="picker">
    <input
      ref="input"
      type="file"
      class="picker__input"
      :accept="accept"
      :disabled="disabled"
      @change="onChange"
    />
    <button class="btn" :disabled="disabled || busy" @click="open">
      <Icon name="folder" :size="14" />
      {{ busy ? '读取中…' : label }}
    </button>
    <span v-if="fileName" class="picker__name u-mono u-truncate" :title="fileName">{{ fileName }}</span>
    <span v-else-if="hint" class="picker__hint">{{ hint }}</span>
  </div>
</template>

<style scoped>
.picker { display: flex; align-items: center; gap: 10px; min-width: 0; }
.picker__input { display: none; }
.picker__name {
  font-size: var(--fs-sm); color: var(--text-secondary);
  min-width: 0; flex: 1 1 auto;
}
.picker__hint { font-size: var(--fs-sm); color: var(--text-tertiary); }
</style>
