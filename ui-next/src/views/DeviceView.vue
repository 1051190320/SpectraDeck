<script setup>
import { computed, onMounted, ref } from 'vue'
import { useAppStore } from '../composables/useAppStore'
import { toast, notifyError } from '../composables/useNotify'
import { invoke } from '../lib/bridge'
import Icon from '../components/Icon.vue'
import FilePicker from '../components/FilePicker.vue'

const store = useAppStore()
const { device } = store

const loading = ref(true)
const busy = ref('')
const wifi = ref(null)
const wifiLoading = ref(false)
const port = computed(() => device.address || device.port || device.url || '')
const screen = computed(() => [device.lcd_device_type || device.lcd, device.screen_resolution].filter(Boolean).join(' · '))
const wifiState = computed(() => {
  if (!device.connected || device.wifi_supported === false) return '未连接'
  if (wifiLoading.value) return '正在读取…'
  if (!wifi.value) return '状态暂不可用'
  return wifi.value.connected ? '已连接' : '未连接'
})

async function loadWifi(status) {
  wifi.value = null
  if (!status?.connected || status.wifi_supported === false) return
  wifiLoading.value = true
  try {
    const result = await invoke('wifi.list')
    if (device.connected && (device.address || device.port) === (status.address || status.port)) {
      wifi.value = result?.wifi ?? null
    }
  } catch {
    wifi.value = null
  } finally {
    wifiLoading.value = false
  }
}

async function load() {
  if (wifiLoading.value) return
  loading.value = true
  loadFlashInfo()
  try {
    const status = await invoke('device.status')
    if (status) {
      Object.assign(device, status)
      void loadWifi(status)
    }
  } catch { /* 未连接时正常 */ } finally {
    loading.value = false
  }
}

onMounted(load)

async function act(action, label) {
  if (busy.value) return
  busy.value = action
  try {
    await invoke(action)
    toast.success(label + '已执行')
    await load()
  } catch (error) {
    notifyError(error, label + '失败')
  } finally {
    busy.value = ''
  }
}

async function screenshot() {
  if (busy.value) return
  busy.value = 'shot'
  try {
    const result = await invoke('device.screenshot')
    const url = result?.dataUrl || result?.image || result?.path
    if (url) {
      const w = window.open('', '_blank')
      if (w) w.document.write('<img src="' + url + '" style="max-width:100%;background:#000">')
    } else {
      toast.info('已截图，但返回格式未知')
    }
  } catch (error) {
    notifyError(error, '截图失败')
  } finally {
    busy.value = ''
  }
}

const connected = ref(false)
const infoRows = ref([])

/** 可刷写的串口列表与 SDK 刷写状态。 */
const flashPorts = ref([])
const sdkStatus = ref(null)
const selectedPort = ref('')

/** 拉取可用端口与 SDK 状态。 */
async function loadFlashInfo() {
  const [fp, sp, ss] = await Promise.allSettled([
    invoke('device.firmware.ports'),
    invoke('device.sdk.ports'),
    invoke('device.sdk.status'),
  ])
  if (fp.status === 'fulfilled') {
    const v = fp.value
    flashPorts.value = Array.isArray(v) ? v : (v?.ports || [])
  }
  if (sp.status === 'fulfilled' && flashPorts.value.length === 0) {
    const v = sp.value
    flashPorts.value = Array.isArray(v) ? v : (v?.ports || [])
  }
  if (ss.status === 'fulfilled') sdkStatus.value = ss.value
  if (!selectedPort.value && flashPorts.value.length) {
    selectedPort.value = flashPorts.value[0].device || flashPorts.value[0].port || flashPorts.value[0]
  }
}

/** 已选固件包 / SDK 镜像。 */
const firmwarePkg = ref(null)
const sdkImage = ref(null)
const releases = ref([])
const releaseId = ref('')
const releaseMessage = ref('')
async function repositoryFirmware(download = false) {
  if (busy.value) return
  busy.value = 'repository'
  try {
    if (download) {
      sdkImage.value = null
      sdkImage.value = await invoke('device.firmware.download', { id: Number(releaseId.value) })
      releaseMessage.value = '下载并校验完成，点击下方刷写安装'
    } else {
      const result = await invoke('device.firmware.releases')
      releases.value = result.versions || []
      releaseId.value = releases.value[0]?.id || ''
      releaseMessage.value = releases.value.length ? '已按当前板型筛选' : '仓库尚未发布匹配的 BIN 固件'
    }
  } catch (error) {
    releaseMessage.value = error?.message || String(error)
  } finally { busy.value = '' }
}

/** 接收固件 zip。 */
async function onFirmwarePicked(info) {
  try {
    const result = await invoke('device.firmware.select', info.uploadId ? { uploadId: info.uploadId } : {})
    firmwarePkg.value = { ...info, ...result }
    toast.success('已选择固件包：' + info.fileName)
  } catch (error) {
    notifyError(error, '读取固件包失败')
  }
}

/** 接收 SDK 镜像。 */
async function onSdkPicked(info) {
  try {
    const result = await invoke('device.sdk.select', info.uploadId ? { uploadId: info.uploadId } : {})
    sdkImage.value = { ...info, ...result }
    toast.success('已选择 SDK 镜像：' + info.fileName)
  } catch (error) {
    notifyError(error, '读取 SDK 失败')
  }
}

/** 升级固件。 */
async function flashFirmware() {
  if (!firmwarePkg.value || busy.value) return
  if (!window.confirm('将把固件写入设备，过程中请勿断电。继续？')) return
  busy.value = 'fw'
  try {
    await invoke('device.firmware.updateLocal', {
      port: selectedPort.value || device.port || '',
      packagePath: firmwarePkg.value.path || '',
      uploadId: firmwarePkg.value.uploadId || '',
    })
    toast.success('固件升级已启动')
    await load()
  } catch (error) {
    notifyError(error, '固件升级失败')
  } finally {
    busy.value = ''
  }
}

/** 刷写 SDK。 */
async function flashSdk() {
  if (!sdkImage.value || busy.value) return
  if (!window.confirm('将把 SDK 刷入设备，过程中请勿断电。继续？')) return
  busy.value = 'sdk'
  try {
    await invoke('device.sdk.flash', {
      port: selectedPort.value || device.port || '',
      imagePath: sdkImage.value.path || '',
      uploadId: sdkImage.value.uploadId || '',
    })
    toast.success('SDK 刷写已启动')
    await load()
  } catch (error) {
    notifyError(error, 'SDK 刷写失败')
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <div class="page">
    <section class="hero" :class="device.connected ? 'hero--on' : 'hero--off'">
      <div class="hero__icon">
        <Icon name="monitor" :size="26" />
      </div>
      <div class="hero__body">
        <h2 class="hero__title">{{ device.connected ? '设备已连接' : '设备未连接' }}</h2>
        <p class="hero__desc">
          {{ device.connected ? (port || '通信正常') : '请检查 USB 连接，或在设置中探测设备' }}
        </p>
      </div>
      <div class="hero__actions">
        <button class="btn" :disabled="Boolean(busy)" @click="load">
          <Icon name="refresh" :size="14" /> 刷新
        </button>
        <button class="btn" :disabled="!device.connected || Boolean(busy)" @click="screenshot">
          <Icon name="camera" :size="14" /> 截图
        </button>
        <button class="btn btn--danger" :disabled="!device.connected || Boolean(busy)" @click="act('device.reboot', '重启')">
          <Icon name="power" :size="14" /> 重启
        </button>
      </div>
    </section>

    <section v-if="device.connected" class="card">
      <div class="card__head"><h2 class="card__title">设备信息</h2></div>
      <div class="card__body">
        <dl class="facts">
          <div class="facts__row"><dt>端口</dt><dd class="u-mono">{{ port || '—' }}</dd></div>
          <div class="facts__row"><dt>板型</dt><dd>{{ device.board || device.board_model || '—' }}</dd></div>
          <div class="facts__row"><dt>固件</dt><dd class="u-mono">{{ device.firmware_version || device.firmware || '—' }}</dd></div>
          <div class="facts__row"><dt>SDK</dt><dd class="u-mono">{{ device.sdk_version || '—' }}</dd></div>
          <div class="facts__row"><dt>屏幕</dt><dd>{{ screen || '—' }}</dd></div>
          <div class="facts__row"><dt>Wi‑Fi</dt><dd>{{ wifiState }}</dd></div>
          <template v-if="device.connected && wifi?.connected">
            <div class="facts__row"><dt>Wi‑Fi 名称</dt><dd>{{ wifi.ssid || '—' }}</dd></div>
            <div class="facts__row"><dt>Wi‑Fi IP</dt><dd class="u-mono">{{ wifi.ip || '—' }}</dd></div>
          </template>
          <div class="facts__row"><dt>UUID</dt><dd class="u-mono u-truncate">{{ device.device_id || device.uuid || '—' }}</dd></div>
        </dl>
      </div>
    </section>

    <section v-if="device.connected" class="card">
      <div class="card__head">
        <div>
          <h2 class="card__title">固件与 SDK</h2>
          <p class="hint">向设备写入新固件包或 SDK 镜像</p>
        </div>
      </div>
      <div class="card__body">
        <div class="row">
          <div class="row__label">
            <span class="row__title">目标串口</span>
            <span class="row__desc">选择要写入的开发板端口</span>
          </div>
          <select v-model="selectedPort" class="select select--auto">
            <option v-if="!flashPorts.length" value="">未发现端口</option>
            <option v-for="p in flashPorts" :key="p.device || p.port || p" :value="p.device || p.port || p">
              {{ p.device || p.port || p }}{{ p.description ? ' — ' + p.description : '' }}
            </option>
          </select>
        </div>
        <div class="row">
          <div class="row__label">
            <span class="row__title">固件包</span>
            <span class="row__desc">.zip 格式，由构建产出</span>
          </div>
          <div class="row__ctrl">
            <FilePicker kind="firmware" accept=".zip" label="选择" :disabled="Boolean(busy)" @picked="onFirmwarePicked" @error="notifyError($event, '选择失败')" />
            <button class="btn btn--primary" :disabled="!firmwarePkg || Boolean(busy)" @click="flashFirmware">
               <Icon name="upload" :size="14" /> 升级
            </button>
          </div>
        </div>
        <div v-if="sdkStatus" class="row">
          <div class="row__label">
            <span class="row__title">SDK 刷写状态</span>
            <span class="row__desc">{{ sdkStatus.message || sdkStatus.status || '空闲' }}</span>
          </div>
          <span class="badge" :class="sdkStatus.busy ? 'badge--warn' : (sdkStatus.status === 'success' ? 'badge--ok' : '')">
            {{ sdkStatus.busy ? '进行中' : (sdkStatus.status === 'success' ? '成功' : '空闲') }}
          </span>
        </div>
        <div class="row">
          <div class="row__label">
            <span class="row__title">GitHub 仓库固件</span>
            <span class="row__desc">1051190320/SpectraDeck · {{ releaseMessage }}</span>
          </div>
          <div class="row__ctrl">
            <button class="btn" :disabled="Boolean(busy)" @click="repositoryFirmware()">拉取版本</button>
            <select v-if="releases.length" v-model="releaseId" class="select select--auto" :disabled="Boolean(busy)">
              <option v-for="item in releases" :key="item.id" :value="item.id">{{ item.version }} · {{ item.name }}{{ item.preview ? '（预览）' : '' }}</option>
            </select>
            <button class="btn" :disabled="!releaseId || Boolean(busy)" @click="repositoryFirmware(true)">下载并校验</button>
          </div>
        </div>
        <div class="row">
          <div class="row__label">
            <span class="row__title">SDK 镜像</span>
            <span class="row__desc">.bin 格式，用于底层固件</span>
          </div>
          <div class="row__ctrl">
            <FilePicker kind="sdk" accept=".bin" label="选择" :disabled="Boolean(busy)" @picked="onSdkPicked" @error="notifyError($event, '选择失败')" />
            <button class="btn btn--primary" :disabled="!sdkImage || Boolean(busy)" @click="flashSdk">
               <Icon name="upload" :size="14" /> 刷写
            </button>
          </div>
        </div>
      </div>
    </section>

    <section v-else class="empty">
      <Icon name="monitor" :size="40" />
      <p class="empty__title">未检测到设备</p>
      <p class="empty__desc">插上 USB 线后点击刷新，或在「设置」页手动探测。</p>
      <button class="btn btn--primary" @click="load">重新检测</button>
    </section>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 16px; max-width: 860px; }

.hero {
  display: flex; align-items: center; gap: 16px;
  padding: 20px;
  border-radius: var(--radius-lg);
  border: 1px solid var(--border-subtle);
  background: var(--bg-surface);
}
.hero--on { border-color: color-mix(in srgb, var(--ok-400) 40%, var(--border-subtle)); }

.hero__icon {
  width: 48px; height: 48px; border-radius: var(--radius-md);
  display: grid; place-items: center; flex: 0 0 auto;
}
.hero--on .hero__icon { background: color-mix(in srgb, var(--ok-400) 14%, transparent); color: var(--ok-500); }
.hero--off .hero__icon { background: var(--bg-sunken); color: var(--text-tertiary); }

.hero__body { flex: 1 1 auto; min-width: 0; }
.hero__title { font-size: var(--fs-lg); font-weight: 650; }
.hero__desc { font-size: var(--fs-sm); color: var(--text-tertiary); margin-top: 3px; }
.hero__actions { display: flex; gap: 8px; flex: 0 0 auto; }

.hint { font-size: var(--fs-sm); color: var(--text-tertiary); margin-top: 3px; }

.row {
  display: flex; align-items: center; justify-content: space-between;
  gap: 20px; padding: 13px 0;
  border-bottom: 1px solid var(--border-subtle);
}
.row:last-child { border-bottom: none; padding-bottom: 0; }
.row:first-child { padding-top: 0; }
.row__label { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.row__title { font-size: var(--fs-md); font-weight: 550; }
.row__desc { font-size: var(--fs-sm); color: var(--text-tertiary); }
.row__ctrl { display: flex; align-items: center; gap: 8px; flex: 0 0 auto; }
.select--auto { width: auto; min-width: 140px; }

.facts { display: flex; flex-direction: column; gap: 10px; margin: 0; }
.facts__row { display: flex; gap: 16px; font-size: var(--fs-base); }
.facts__row dt { width: 64px; flex: 0 0 auto; color: var(--text-tertiary); }
.facts__row dd { margin: 0; flex: 1 1 auto; min-width: 0; }
</style>
