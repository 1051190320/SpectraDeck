<script setup>
import { computed, onMounted, ref } from 'vue'
import { useAppStore, saveSettings } from '../composables/useAppStore'
import { toast, notifyError } from '../composables/useNotify'
import { invoke } from '../lib/bridge'
import Icon from '../components/Icon.vue'

const store = useAppStore()
const { settings, metadata, device } = store

const saving = ref(false)
const dirty = ref(false)
const form = ref({})

/** 可用采样间隔（毫秒）。 */
const INTERVALS = [100, 200, 250, 500, 1000, 2000, 5000]

/** 从 settings 同步到本地表单。 */
function syncForm() {
  form.value = {
    // 连接
    port: settings.port || '',
    useCdc: settings.force_usb_cdc !== false,
    reconnectInterval: Number(settings.reconnect_interval) || 5,
    serialProbeInterval: Number(settings.serial_probe_interval) || 3,
    // 采集
    intervalMs: Number(settings.interval) || Number(settings.sample_interval_ms) || 500,
    networkUnit: settings.network_unit || 'MB',
    pingTarget: settings.ping_target || '',
    jsonChunkSize: Number(settings.json_chunk_size) || 1024,
    adaptiveTransmit: settings.adaptive_transmit !== false,
    taskLogs: settings.collection_task_logs === true,
    // 待机 / 屏幕
    idleEnabled: settings.idle_enabled !== false,
    idleTimeoutSec: Number(settings.idle_timeout) || 30,
    idleStyle: settings.idle_style || '',
    lcdStyle: settings.lcd_style || '',
    lcdBrightness: Number(settings.lcd_brightness) || 100,
    screenRotation: Number(settings.screen_rotation) || 0,
    // 外观
    theme: settings.theme || 'light',
    locale: settings.locale || 'zh-CN',
    // WiFi / WebSocket
    wifiDiscovery: settings.wifi_discovery_strategy || 'announcement',
    wsClientName: settings.websocket_client_name || '',
    // HTTP 服务
    httpEnabled: settings.http_enabled === true,
    httpPort: Number(settings.http_port) || 8766,
    httpAuth: settings.http_auth || '',
    // qBittorrent
    qbEnabled: settings.qbittorrent_enabled === true,
    qbAddress: settings.qbittorrent_address || '',
    qbUsername: settings.qbittorrent_username || '',
    qbPassword: settings.qbittorrent_password || '',
    qbInterval: Number(settings.qbittorrent_interval) || 5,
    // 市场
    marketUrl: settings.market_url || '',
  }
  dirty.value = false
}

onMounted(syncForm)

/** 任一项改动时标记为待保存。 */
function markDirty() {
  dirty.value = true
}

/** 保存全部设置。 */
async function save() {
  if (saving.value) return
  saving.value = true
  try {
    const f = form.value
    const patch = {
      port: f.port,
      force_usb_cdc: f.useCdc,
      reconnect_interval: f.reconnectInterval,
      serial_probe_interval: f.serialProbeInterval,
      interval: f.intervalMs,
      network_unit: f.networkUnit,
      ping_target: f.pingTarget,
      json_chunk_size: f.jsonChunkSize,
      adaptive_transmit: f.adaptiveTransmit,
      collection_task_logs: f.taskLogs,
      idle_enabled: f.idleEnabled,
      idle_timeout: f.idleTimeoutSec,
      idle_style: f.idleStyle,
      lcd_style: f.lcdStyle,
      lcd_brightness: f.lcdBrightness,
      screen_rotation: f.screenRotation,
      theme: f.theme,
      locale: f.locale,
      wifi_discovery_strategy: f.wifiDiscovery,
      websocket_client_name: f.wsClientName,
      http_enabled: f.httpEnabled,
      http_port: f.httpPort,
      http_auth: f.httpAuth,
      qbittorrent_enabled: f.qbEnabled,
      qbittorrent_address: f.qbAddress,
      qbittorrent_username: f.qbUsername,
      qbittorrent_password: f.qbPassword,
      qbittorrent_interval: f.qbInterval,
      market_url: f.marketUrl,
    }
    await saveSettings(patch)
    dirty.value = false
    toast.success('设置已保存')
  } catch (error) {
    notifyError(error, '保存失败')
  } finally {
    saving.value = false
  }
}

/** 恢复到上次保存的状态。 */
function reset() {
  syncForm()
  toast.info('已撤销修改')
}

/** 校验 qBittorrent 连接。 */
const verifying = ref(false)
const verifyResult = ref(null)
async function verifyQbittorrent() {
  if (verifying.value) return
  verifying.value = true
  verifyResult.value = null
  try {
    const result = await invoke('settings.verifyQbittorrent')
    verifyResult.value = { ok: true, message: result?.message || '连接正常' }
    toast.success('qBittorrent 连接正常')
  } catch (error) {
    verifyResult.value = { ok: false, message: error?.message || '连接失败' }
    notifyError(error, '连接失败')
  } finally {
    verifying.value = false
  }
}

/**
 * 开发者计划开关。
 *
 * 后端 settings.developerPlan 接收 { enabled: boolean } 并单独保存，
 * 不重启监控、不覆盖其他未保存设置。早期实现漏传 enabled，
 * 被后端判为"必须为布尔值"而报错。
 */
const devPlanEnabled = ref(false)
const devPlanBusy = ref(false)

async function toggleDeveloperPlan() {
  if (devPlanBusy.value) return
  devPlanBusy.value = true
  const next = !devPlanEnabled.value
  try {
    await invoke('settings.developerPlan', { enabled: next })
    devPlanEnabled.value = next
    toast.success(next ? '已开启开发者计划' : '已关闭开发者计划')
  } catch (error) {
    notifyError(error, '保存失败')
  } finally {
    devPlanBusy.value = false
  }
}

/** 打开数据目录。 */
async function openDataDir() {
  try {
    await invoke('system.openDataDirectory')
  } catch (error) {
    notifyError(error, '无法打开目录')
  }
}

/** 打开外部链接。 */
async function openUrl(url) {
  if (!url) return
  try {
    await invoke('system.openExternalUrl', { url })
  } catch (error) {
    notifyError(error, '无法打开链接')
  }
}

/** 手动扫描串口。 */
const probing = ref(false)
const ports = ref([])
async function probe() {
  probing.value = true
  try {
    const result = await invoke('device.probe')
    ports.value = Array.isArray(result) ? result : (result?.ports || [])
    toast.success(ports.value.length ? `发现 ${ports.value.length} 个设备` : '未发现设备')
  } catch (error) {
    notifyError(error, '探测失败')
  } finally {
    probing.value = false
  }
}
</script>

<template>
  <div class="page">
    <section class="card">
      <div class="card__head">
        <div>
          <h2 class="card__title">连接</h2>
          <p class="page__hint">选择上位机与开发板之间的通信方式</p>
        </div>
        <button class="btn" :disabled="probing" @click="probe">
          <Icon name="refresh" :size="14" :class="{ spinning: probing }" />
          {{ probing ? '探测中…' : '探测设备' }}
        </button>
      </div>
      <div class="card__body">
        <div class="row">
          <div class="row__label">
            <span class="row__title">强制 USB 串口</span>
            <span class="row__desc">优先使用 USB CDC，WiFi 作为备用通道</span>
          </div>
          <button
            class="switch"
            :data-on="form.useCdc"
            role="switch"
            :aria-checked="form.useCdc"
            @click="form.useCdc = !form.useCdc; markDirty()"
          />
        </div>

        <div class="row">
          <div class="row__label">
            <span class="row__title">自动连接</span>
            <span class="row__desc">启动时自动寻找并连接上次使用的设备</span>
          </div>
          <button
            class="switch"
            :data-on="form.autoConnect"
            role="switch"
            @click="form.autoConnect = !form.autoConnect; markDirty()"
          />
        </div>

        <div v-if="ports.length" class="ports">
          <div v-for="(p, i) in ports" :key="i" class="ports__item">
            <Icon name="monitor" :size="14" />
            <span class="u-mono">{{ p.port || p }}</span>
            <span class="badge badge--ok">可用</span>
          </div>
        </div>
      </div>
    </section>

    <section class="card">
      <div class="card__head">
        <div>
          <h2 class="card__title">采集</h2>
          <p class="page__hint">控制数据刷新频率</p>
        </div>
      </div>
      <div class="card__body">
        <div class="row">
          <div class="row__label">
            <span class="row__title">qBittorrent 连接</span>
            <span class="row__desc">校验采集所需的下载器接口</span>
          </div>
          <div class="row__ctrl">
            <span v-if="verifyResult" class="badge" :class="verifyResult.ok ? 'badge--ok' : 'badge--err'">
              {{ verifyResult.message }}
            </span>
            <button class="btn" :disabled="verifying" @click="verifyQbittorrent">
              {{ verifying ? '校验中…' : '校验' }}
            </button>
          </div>
        </div>

        <div class="row">
          <div class="row__label">
            <span class="row__title">采样间隔</span>
            <span class="row__desc">数值越小越流畅，但占用更多 CPU</span>
          </div>
          <div class="segmented">
            <button
              v-for="ms in INTERVALS"
              :key="ms"
              class="segmented__item"
              :class="{ 'segmented__item--active': form.intervalMs === ms }"
              @click="form.intervalMs = ms; markDirty()"
            >
              {{ ms >= 1000 ? (ms / 1000) + 's' : ms + 'ms' }}
            </button>
          </div>
        </div>

        <div class="row">
          <div class="row__label">
            <span class="row__title">网络单位</span>
            <span class="row__desc">上下行速率的显示单位</span>
          </div>
          <select v-model="form.networkUnit" class="select select--auto" @change="markDirty">
            <option value="MB">MB/s</option>
            <option value="Mbps">Mbps</option>
          </select>
        </div>

        <div class="row">
          <div class="row__label">
            <span class="row__title">Ping 目标</span>
            <span class="row__desc">网络延迟检测的地址，留空则不检测</span>
          </div>
          <input v-model="form.pingTarget" class="input input--auto" placeholder="如 223.5.5.5" @input="markDirty" />
        </div>

        <div class="row">
          <div class="row__label">
            <span class="row__title">自适应传输</span>
            <span class="row__desc">根据链路质量自动调整分包大小与频率</span>
          </div>
          <button class="switch" :data-on="form.adaptiveTransmit" role="switch" @click="form.adaptiveTransmit = !form.adaptiveTransmit; markDirty()" />
        </div>

        <div class="row">
          <div class="row__label">
            <span class="row__title">采集任务日志</span>
            <span class="row__desc">在日志里记录每个采集任务的耗时</span>
          </div>
          <button class="switch" :data-on="form.taskLogs" role="switch" @click="form.taskLogs = !form.taskLogs; markDirty()" />
        </div>
      </div>
    </section>

    <section class="card">
      <div class="card__head">
        <div>
          <h2 class="card__title">待机</h2>
          <p class="page__hint">无数据推送时自动切换到待机时钟</p>
        </div>
      </div>
      <div class="card__body">
        <div class="row">
          <div class="row__label">
            <span class="row__title">启用待机画面</span>
            <span class="row__desc">上位机无操作一段时间后，屏幕显示时钟</span>
          </div>
          <button
            class="switch"
            :data-on="form.idleEnabled"
            role="switch"
            @click="form.idleEnabled = !form.idleEnabled; markDirty()"
          />
        </div>

        <div v-if="form.idleEnabled" class="row">
          <div class="row__label">
            <span class="row__title">待机延时</span>
            <span class="row__desc">多久没有数据后进入待机</span>
          </div>
          <div class="stepper">
            <button class="stepper__btn" @click="form.idleTimeoutSec = Math.max(5, form.idleTimeoutSec - 5); markDirty()">−</button>
            <span class="stepper__value u-mono">{{ form.idleTimeoutSec }}s</span>
            <button class="stepper__btn" @click="form.idleTimeoutSec = Math.min(600, form.idleTimeoutSec + 5); markDirty()">+</button>
          </div>
        </div>

        <div v-if="form.idleEnabled" class="row">
          <div class="row__label">
            <span class="row__title">待机样式</span>
            <span class="row__desc">待机画面使用的样式名</span>
          </div>
          <input v-model="form.idleStyle" class="input input--auto" placeholder="默认 idle" @input="markDirty" />
        </div>

        <div class="row">
          <div class="row__label">
            <span class="row__title">屏幕亮度</span>
            <span class="row__desc">{{ form.lcdBrightness }}%</span>
          </div>
          <input
            v-model.number="form.lcdBrightness"
            type="range" min="10" max="100" step="5"
            class="range"
            @input="markDirty"
          />
        </div>

        <div class="row">
          <div class="row__label">
            <span class="row__title">屏幕旋转</span>
            <span class="row__desc">设备安装方向</span>
          </div>
          <div class="segmented">
            <button
              v-for="deg in [0, 90, 180, 270]"
              :key="deg"
              class="segmented__item"
              :class="{ 'segmented__item--active': form.screenRotation === deg }"
              @click="form.screenRotation = deg; markDirty()"
            >{{ deg }}°</button>
          </div>
        </div>
      </div>
    </section>

    <section class="card">
      <div class="card__head">
        <div>
          <h2 class="card__title">无线与客户端</h2>
          <p class="page__hint">设备如何被发现、上位机如何标识自己</p>
        </div>
      </div>
      <div class="card__body">
        <div class="row">
          <div class="row__label">
            <span class="row__title">WiFi 发现策略</span>
            <span class="row__desc">设备主动广播，或上位机扫描网段</span>
          </div>
          <select v-model="form.wifiDiscovery" class="select select--auto" @change="markDirty">
            <option value="announcement">主动广播</option>
            <option value="scan">网段扫描</option>
          </select>
        </div>

        <div class="row">
          <div class="row__label">
            <span class="row__title">客户端标识</span>
            <span class="row__desc">设备端看到的这台电脑的名字</span>
          </div>
          <input v-model="form.wsClientName" class="input input--auto" placeholder="留空则用计算机名" @input="markDirty" />
        </div>
      </div>
    </section>

    <section class="card">
      <div class="card__head">
        <div>
          <h2 class="card__title">HTTP 管理服务</h2>
          <p class="page__hint">用浏览器访问控制中心（无需桌面环境）</p>
        </div>
        <button class="switch" :data-on="form.httpEnabled" role="switch" @click="form.httpEnabled = !form.httpEnabled; markDirty()" />
      </div>
      <div v-if="form.httpEnabled" class="card__body">
        <div class="row">
          <div class="row__label">
            <span class="row__title">监听端口</span>
            <span class="row__desc">浏览器访问 http://本机IP:端口</span>
          </div>
          <input v-model.number="form.httpPort" type="number" class="input input--auto" min="1024" max="65535" @input="markDirty" />
        </div>
        <div class="row">
          <div class="row__label">
            <span class="row__title">访问密钥</span>
            <span class="row__desc">留空则不校验</span>
          </div>
          <input v-model="form.httpAuth" type="password" class="input input--auto" placeholder="可选" @input="markDirty" />
        </div>
      </div>
    </section>

    <section class="card">
      <div class="card__head">
        <div>
          <h2 class="card__title">qBittorrent 采集</h2>
          <p class="page__hint">读取下载器状态并推送到设备</p>
        </div>
        <button class="switch" :data-on="form.qbEnabled" role="switch" @click="form.qbEnabled = !form.qbEnabled; markDirty()" />
      </div>
      <div v-if="form.qbEnabled" class="card__body">
        <div class="row">
          <div class="row__label"><span class="row__title">WebUI 地址</span></div>
          <input v-model="form.qbAddress" class="input input--wide" placeholder="http://127.0.0.1:8080" @input="markDirty" />
        </div>
        <div class="row">
          <div class="row__label"><span class="row__title">用户名</span></div>
          <input v-model="form.qbUsername" class="input input--auto" @input="markDirty" />
        </div>
        <div class="row">
          <div class="row__label"><span class="row__title">密码</span></div>
          <input v-model="form.qbPassword" type="password" class="input input--auto" @input="markDirty" />
        </div>
        <div class="row">
          <div class="row__label">
            <span class="row__title">采集间隔</span>
            <span class="row__desc">{{ form.qbInterval }} 秒</span>
          </div>
          <div class="stepper">
            <button class="stepper__btn" @click="form.qbInterval = Math.max(1, form.qbInterval - 1); markDirty()">−</button>
            <span class="stepper__value u-mono">{{ form.qbInterval }}s</span>
            <button class="stepper__btn" @click="form.qbInterval = Math.min(120, form.qbInterval + 1); markDirty()">+</button>
          </div>
        </div>
      </div>
    </section>

    <section class="card">
      <div class="card__head">
        <div><h2 class="card__title">外观</h2></div>
      </div>
      <div class="card__body">
        <div class="row">
          <div class="row__label">
            <span class="row__title">主题</span>
            <span class="row__desc">右上角按钮可快速切换</span>
          </div>
          <div class="segmented">
            <button
              class="segmented__item"
              :class="{ 'segmented__item--active': form.theme === 'light' }"
              @click="form.theme = 'light'; markDirty()"
            >
              亮色
            </button>
            <button
              class="segmented__item"
              :class="{ 'segmented__item--active': form.theme === 'dark' }"
              @click="form.theme = 'dark'; markDirty()"
            >
              暗色
            </button>
          </div>
        </div>

        <div class="row">
          <div class="row__label">
            <span class="row__title">语言</span>
            <span class="row__desc">界面显示语言</span>
          </div>
          <select v-model="form.locale" class="select select--auto" @change="markDirty">
            <option value="zh-CN">简体中文</option>
            <option value="en-US">English</option>
          </select>
        </div>

        <div class="row">
          <div class="row__label">
            <span class="row__title">插件市场地址</span>
            <span class="row__desc">以 http:// 或 https:// 开头，留空则隐藏市场页</span>
          </div>
          <input v-model="form.marketUrl" class="input input--wide" placeholder="https://" @input="markDirty" />
        </div>
      </div>
    </section>

    <section class="card">
      <div class="card__head">
        <div><h2 class="card__title">关于</h2></div>
      </div>
      <div class="card__body">
        <dl class="facts">
          <div class="facts__row"><dt>版本</dt><dd class="u-mono">{{ metadata.version }}</dd></div>
          <div class="facts__row"><dt>平台</dt><dd class="u-mono">{{ metadata.platform || '—' }}</dd></div>
          <div class="facts__row"><dt>设备</dt><dd>{{ device.connected ? '已连接' : '未连接' }}</dd></div>
          <div v-if="metadata.about?.author" class="facts__row"><dt>作者</dt><dd>{{ metadata.about.author }}</dd></div>
          <div class="facts__row">
            <dt>开发者计划</dt>
            <dd class="facts__dd">
              <button
                class="switch"
                :data-on="devPlanEnabled"
                role="switch"
                :aria-checked="devPlanEnabled"
                :disabled="devPlanBusy"
                @click="toggleDeveloperPlan"
              />
              <span class="hint">{{ devPlanEnabled ? '已开启' : '已关闭' }}</span>
            </dd>
          </div>
          <div v-if="metadata.dataDirectory" class="facts__row">
            <dt>数据目录</dt>
            <dd class="facts__dd">
              <span class="u-mono u-truncate">{{ metadata.dataDirectory }}</span>
              <button class="btn btn--sm btn--ghost" title="打开" @click="openDataDir">
                <Icon name="folder" :size="13" />
              </button>
            </dd>
          </div>
          <div v-if="metadata.about?.repository" class="facts__row">
            <dt>项目主页</dt>
            <dd class="facts__dd">
              <span class="u-mono u-truncate">{{ metadata.about.repository }}</span>
              <button class="btn btn--sm btn--ghost" title="打开" @click="openUrl(metadata.about.repository)">
                <Icon name="external" :size="13" />
              </button>
            </dd>
          </div>
        </dl>
      </div>
    </section>

    <!-- 保存栏 -->
    <Transition name="slide-up">
      <div v-if="dirty" class="savebar">
        <span class="savebar__text">有未保存的修改</span>
        <div class="savebar__actions">
          <button class="btn" @click="reset">撤销</button>
          <button class="btn btn--primary" :disabled="saving" @click="save">
            {{ saving ? '保存中…' : '保存' }}
          </button>
        </div>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 16px; max-width: 860px; padding-bottom: 72px; }
.page__hint { font-size: var(--fs-sm); color: var(--text-tertiary); margin-top: 3px; }

.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 14px 0;
  border-bottom: 1px solid var(--border-subtle);
}
.row:last-child { border-bottom: none; padding-bottom: 0; }
.row:first-child { padding-top: 0; }
.row__label { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.row__title { font-size: var(--fs-md); font-weight: 550; }
.row__desc { font-size: var(--fs-sm); color: var(--text-tertiary); line-height: 1.4; }

.segmented {
  display: inline-flex;
  padding: 2px;
  gap: 2px;
  background: var(--bg-sunken);
  border-radius: var(--radius-sm);
  flex: 0 0 auto;
}
.segmented__item {
  height: 26px;
  padding: 0 11px;
  border-radius: var(--radius-xs);
  font-size: var(--fs-sm);
  font-weight: 500;
  color: var(--text-secondary);
  transition: all var(--dur-fast) var(--ease-out);
}
.segmented__item:hover { color: var(--text-primary); }
.segmented__item--active {
  background: var(--bg-surface);
  color: var(--brand-600);
  box-shadow: var(--shadow-sm);
}
[data-theme="dark"] .segmented__item--active { color: var(--brand-300); }

.stepper { display: inline-flex; align-items: center; gap: 2px; background: var(--bg-sunken); border-radius: var(--radius-sm); padding: 2px; }
.stepper__btn {
  width: 26px; height: 26px; border-radius: var(--radius-xs);
  display: grid; place-items: center; font-size: 15px; color: var(--text-secondary);
}
.stepper__btn:hover { background: var(--bg-surface); color: var(--text-primary); }
.stepper__value { min-width: 46px; text-align: center; font-size: var(--fs-sm); font-weight: 600; }

.select--auto { width: auto; min-width: 120px; }
.input--auto { width: auto; min-width: 140px; }
.input--wide { width: 280px; max-width: 100%; }
.range { width: 180px; accent-color: var(--brand-500); }

.ports { margin-top: 12px; display: flex; flex-direction: column; gap: 6px; }
.ports__item {
  display: flex; align-items: center; gap: 8px;
  padding: 7px 10px; border-radius: var(--radius-sm);
  background: var(--bg-sunken); font-size: var(--fs-sm);
}
.ports__item .badge { margin-left: auto; }

.facts { display: flex; flex-direction: column; gap: 10px; margin: 0; }
.facts__row { display: flex; gap: 16px; font-size: var(--fs-base); }
.facts__row dt { width: 72px; flex: 0 0 auto; color: var(--text-tertiary); }
.facts__row dd { margin: 0; flex: 1 1 auto; min-width: 0; }
.facts__dd { display: flex; align-items: center; gap: 6px; min-width: 0; }
.devplan {
  margin: 10px 0 0; padding: 10px 12px; max-height: 260px; overflow: auto;
  background: var(--bg-sunken); border-radius: var(--radius-sm);
  font-family: var(--font-mono); font-size: var(--fs-sm);
  white-space: pre-wrap; word-break: break-word; color: var(--text-secondary);
}
.facts__dd .u-truncate { flex: 1 1 auto; min-width: 0; }
.row__ctrl { display: flex; align-items: center; gap: 8px; flex: 0 0 auto; }

.savebar {
  position: sticky;
  bottom: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-top: 8px;
  padding: 12px 16px;
  background: var(--bg-raised);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-lg);
}
.savebar__text { font-size: var(--fs-base); color: var(--text-secondary); }
.savebar__actions { display: flex; gap: 8px; }

.slide-up-enter-active { transition: all var(--dur-slow) var(--ease-spring); }
.slide-up-enter-from { opacity: 0; transform: translateY(12px); }

.spinning { animation: spin .8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
</style>
