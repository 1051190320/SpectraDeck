<script setup>
import { onMounted, ref } from 'vue'
import { toast, notifyError } from '../composables/useNotify'
import { invoke } from '../lib/bridge'
import Icon from '../components/Icon.vue'

const loading = ref(true)
const networks = ref([])
const clients = ref([])
const busy = ref('')

async function load() {
  loading.value = true
  const [wifiRes, clientRes] = await Promise.allSettled([
    invoke('wifi.list'),
    invoke('websocket.list'),
  ])
  if (wifiRes.status === 'fulfilled') {
    const data = wifiRes.value
    networks.value = Array.isArray(data) ? data : (data?.networks || [])
  }
  if (clientRes.status === 'fulfilled') {
    const data = clientRes.value
    clients.value = Array.isArray(data) ? data : (data?.clients || [])
  }
  loading.value = false
}

onMounted(load)

/**
 * 待连接的 WiFi 弹窗状态。
 *
 * 设备端的 wifi.set 需要 ssid + password 两个字段，
 * 只传 ssid 会让设备用空密码连接，加密网络必然失败。
 */
const dialog = ref(null)

/** 打开连接弹窗。item 为空时表示手动输入隐藏网络。 */
function openDialog(item) {
  dialog.value = {
    ssid: item?.ssid || '',
    password: '',
    secure: !item || item.secure !== false,
    manual: !item,
    show: false,
    busy: false,
  }
}

function closeDialog() {
  dialog.value = null
}

/** 提交连接请求，带上密码。 */
async function submitDialog() {
  const form = dialog.value
  if (!form || form.busy) return
  const ssid = String(form.ssid || '').trim()
  if (!ssid) {
    toast.warning('请填写 WiFi 名称')
    return
  }
  form.busy = true
  try {
    await invoke('wifi.connect', { ssid, password: String(form.password || '') })
    toast.success('正在连接 ' + ssid)
    closeDialog()
    // 设备连接需要几秒，稍后再刷新状态。
    setTimeout(load, 6000)
  } catch (error) {
    notifyError(error, '连接失败')
  } finally {
    form.busy = false
  }
}

/** 直接连接已保存的开网络。 */
async function connect(item) {
  openDialog(item)
}

/** 启用 / 禁用某个 WiFi 客户端。 */
async function toggleClient(client) {
  const id = client.id
  if (!id || busy.value) return
  busy.value = id
  try {
    await invoke('websocket.update', { id, enabled: !client.enabled })
    toast.success(client.enabled ? '已禁用该客户端' : '已启用该客户端')
    await load()
  } catch (error) {
    notifyError(error, '操作失败')
  } finally {
    busy.value = ''
  }
}

async function forget(item) {
  if (busy.value) return
  busy.value = item.ssid
  try {
    await invoke('wifi.forget', { ssid: item.ssid })
    toast.success('已忘记 ' + item.ssid)
    await load()
  } catch (error) {
    notifyError(error, '操作失败')
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <div class="page">
    <section class="card">
      <div class="card__head">
        <div>
          <h2 class="card__title">WiFi 网络</h2>
          <p class="hint">设备只能连接 2.4GHz 网络</p>
        </div>
        <div class="head-actions">
          <button class="btn btn--sm" @click="openDialog(null)">
            <Icon name="plus" :size="14" /> 手动添加
          </button>
          <button class="btn" :disabled="loading" @click="load">
            <Icon name="refresh" :size="14" /> 刷新
          </button>
        </div>
      </div>
      <div class="card__body card__body--flush">
        <div v-if="loading" class="list-skeleton">
          <div v-for="i in 3" :key="i" class="skeleton" style="height:44px" />
        </div>
        <div v-else-if="!networks.length" class="empty">
          <Icon name="wifi" :size="34" />
          <p class="empty__title">未发现网络</p>
          <p class="empty__desc">设备离线时无法扫描，请先连接设备。</p>
          <button class="btn btn--primary" style="margin-top:12px" @click="openDialog(null)">
            手动输入 WiFi 名称
          </button>
        </div>
        <ul v-else class="list">
          <li v-for="item in networks" :key="item.ssid" class="list__item">
            <Icon name="wifi" :size="16" class="list__icon" />
            <div class="list__body">
              <span class="list__title">{{ item.ssid }}</span>
              <span class="list__meta u-mono">{{ item.rssi ? item.rssi + ' dBm' : '' }}</span>
            </div>
            <span v-if="item.connected || item.isConnected" class="badge badge--ok">
              <span class="badge__dot" /> 已连接
            </span>
            <button v-else class="btn btn--sm" :disabled="busy === item.ssid" @click="connect(item)">
              连接
            </button>
            <button class="btn btn--sm btn--ghost" :disabled="busy === item.ssid" @click="forget(item)">
              忘记
            </button>
          </li>
        </ul>
      </div>
    </section>

    <section class="card">
      <div class="card__head">
        <div>
          <h2 class="card__title">已连接的客户端</h2>
          <p class="hint">通过 WiFi 访问设备的上位机</p>
        </div>
      </div>
      <div class="card__body card__body--flush">
        <div v-if="!clients.length" class="empty">
          <Icon name="wifi" :size="30" />
          <p class="empty__desc">暂无 WiFi 客户端连接</p>
        </div>
        <ul v-else class="list">
          <li v-for="c in clients" :key="c.id || c.name" class="list__item">
            <Icon name="monitor" :size="16" class="list__icon" />
            <div class="list__body">
              <span class="list__title">{{ c.name || c.id }}</span>
              <span class="list__meta u-mono">{{ c.last_peer || c.connections + ' 次连接' }}</span>
            </div>
            <span class="badge" :class="c.enabled === false ? '' : 'badge--ok'">
              {{ c.enabled === false ? '已禁用' : '已启用' }}
            </span>
            <button class="switch" :data-on="c.enabled !== false" role="switch" @click="toggleClient(c)" />
          </li>
        </ul>
      </div>
    </section>
    <!-- 连接 WiFi 弹窗：设备端 wifi.set 需要密码字段 -->
    <Teleport to="body">
      <div v-if="dialog" class="overlay" @click.self="closeDialog">
        <div class="modal">
          <div class="modal__head">
            <span class="modal__title">{{ dialog.manual ? '手动连接 WiFi' : '连接 ' + dialog.ssid }}</span>
            <button class="btn btn--sm btn--ghost" @click="closeDialog">
              <Icon name="close" :size="14" />
            </button>
          </div>
          <div class="modal__body">
            <label class="field">
              <span class="field__label">WiFi 名称（SSID）</span>
              <input
                v-model="dialog.ssid"
                class="input"
                :readonly="!dialog.manual"
                placeholder="选择上方网络或手动输入"
                autocomplete="off"
              />
            </label>
            <label class="field">
              <span class="field__label">密码</span>
              <div class="field__row">
                <input
                  v-model="dialog.password"
                  class="input"
                  :type="dialog.show ? 'text' : 'password'"
                  placeholder="开放网络留空"
                  autocomplete="new-password"
                  @keyup.enter="submitDialog"
                />
                <button class="btn btn--sm btn--ghost" type="button" @click="dialog.show = !dialog.show">
                  {{ dialog.show ? '隐藏' : '显示' }}
                </button>
              </div>
            </label>
            <p class="hint">设备仅支持 2.4GHz 网络。保存后设备会自动连接并重启网络服务。</p>
          </div>
          <div class="modal__foot">
            <button class="btn" @click="closeDialog">取消</button>
            <button class="btn btn--primary" :disabled="dialog.busy" @click="submitDialog">
              {{ dialog.busy ? '连接中…' : '保存并连接' }}
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 16px; max-width: 860px; }
.hint { font-size: var(--fs-sm); color: var(--text-tertiary); margin-top: 3px; }

.card__body--flush { padding: 0; }

.list { list-style: none; margin: 0; padding: 0; }
.list__item {
  display: flex; align-items: center; gap: 12px;
  padding: 12px 20px;
  border-bottom: 1px solid var(--border-subtle);
  transition: background var(--dur-fast);
}
.list__item:last-child { border-bottom: none; }
.list__item:hover { background: var(--bg-hover); }

.list__icon { color: var(--text-tertiary); }
.list__body { flex: 1 1 auto; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.list__title { font-size: var(--fs-md); font-weight: 550; }
.list__meta { font-size: var(--fs-sm); color: var(--text-tertiary); }

.list-skeleton { display: flex; flex-direction: column; gap: 8px; padding: 16px 20px; }

/* ---- 连接弹窗 ---- */
.head-actions { display: flex; gap: 8px; align-items: center; }

.overlay {
  position: fixed; inset: 0; z-index: 900;
  background: rgba(0, 0, 0, .45);
  display: grid; place-items: center;
  padding: 24px;
}
.modal {
  width: min(440px, 100%);
  background: var(--bg-elevated, var(--bg-surface));
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-lg, 0 20px 60px rgba(0,0,0,.4));
  overflow: hidden;
}
.modal__head {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 14px 18px;
  border-bottom: 1px solid var(--border-subtle);
}
.modal__title { font-size: var(--fs-md); font-weight: 600; }
.modal__body { padding: 18px; display: flex; flex-direction: column; gap: 14px; }
.modal__foot {
  display: flex; justify-content: flex-end; gap: 8px;
  padding: 14px 18px;
  border-top: 1px solid var(--border-subtle);
  background: var(--bg-hover);
}

.field { display: flex; flex-direction: column; gap: 6px; }
.field__label { font-size: var(--fs-sm); color: var(--text-secondary); }
.field__row { display: flex; gap: 8px; }
.field__row .input { flex: 1 1 auto; }

</style>
