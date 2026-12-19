import { computed } from 'vue'
import { createI18n } from 'vue-i18n'
import chinese from './locales/zh-CN.json'
import english from './locales/en-US.json'

export const i18n = createI18n({
  legacy: false,
  locale: 'zh-CN',
  fallbackLocale: 'zh-CN',
  flatJson: true,
  messages: { 'zh-CN': chinese, 'en-US': english },
})

/** 当前语言是否英文。 */
export const isEnglish = computed(() => i18n.global.locale.value === 'en-US')

/**
 * 按持久化配置切换语言。
 *
 * 不用浏览器语言覆盖用户选择——用户在上位机里选的才算数。
 */
export function setLocale(locale) {
  i18n.global.locale.value = locale === 'en-US' ? 'en-US' : 'zh-CN'
  document.documentElement.lang = i18n.global.locale.value
}

/** 翻译快捷方式，组件里 t('ui.xxx') 直接用。 */
export function t(key, params) {
  return params ? i18n.global.t(key, params) : i18n.global.t(key)
}

export function useI18n() {
  return { t, i18n, setLocale, isEnglish }
}
