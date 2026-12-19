import { reactive } from 'vue'

/**
 * 轻量通知队列。
 *
 * 自建而非引入组件库：只需要 toast 一种形态，
 * 自己实现比挂一个 UI 框架省 ~800KB 体积。
 */
let seq = 0
export const notifications = reactive([])

const ICONS = {
  success: 'check',
  error: 'alert',
  warning: 'alert',
  info: 'info',
}

/**
 * 推一条通知。
 * @param {string} message 正文
 * @param {'success'|'error'|'warning'|'info'} type 类型
 * @param {number} ttl 存活毫秒，0 表示不自动消失
 */
export function notify(message, type = 'info', ttl = 3200) {
  const id = ++seq
  notifications.push({
    id,
    message: String(message || ''),
    type,
    icon: ICONS[type] || 'info',
  })
  if (ttl > 0) {
    setTimeout(() => dismiss(id), ttl)
  }
  return id
}

export function dismiss(id) {
  const index = notifications.findIndex((item) => item.id === id)
  if (index >= 0) notifications.splice(index, 1)
}

/** 从异常对象提取可读文案并提示。 */
export function notifyError(error, fallback = '操作失败') {
  const message = error?.message || String(error || fallback)
  return notify(message, 'error', 5200)
}

export const toast = {
  success: (m) => notify(m, 'success'),
  error: (m) => notify(m, 'error', 5200),
  warning: (m) => notify(m, 'warning'),
  info: (m) => notify(m, 'info'),
}
