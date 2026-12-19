import { createApp } from 'vue'
import App from './App.vue'
import { i18n } from './i18n'
import './styles/main.css'

// 独立 HTTP 管理模式：注入与 pywebview 一致的桥接层。
import './lib/httpBridge'

const app = createApp(App)
app.use(i18n)
app.mount('#app')
