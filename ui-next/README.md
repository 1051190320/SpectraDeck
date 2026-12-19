# SpectraDeck 上位机 UI

针对原 `win/ui-web` 的界面重构。**纯前端改动，后端零修改**。

---

## 体积

| 项目 | 原版 | 重构版 | 变化 |
|---|---|---|---|
| JS | 1376.8 KB | **260.4 KB** | ↓ 81% |
| CSS | 379.6 KB | **29.9 KB** | ↓ 92% |
| 合计 | 1756.4 KB | **290.3 KB** | **↓ 83%** |

gzip 后：JS 88.7 KB + CSS 5.9 KB。

---

## 功能覆盖

### 44 个后端 action 全部接通

| 分组 | 数量 | 用途 |
|---|---|---|
| app | 1 | 首屏数据 |
| settings | 3 | 保存、qBittorrent 校验、开发者诊断 |
| device | 11 | 状态、探测、截图、重启、固件与 SDK 刷写 |
| wifi | 3 | 列表、连接、忘记 |
| websocket | 2 | 客户端列表、启用/禁用 |
| style | 4 | 列表、上传、删除、缩略图 |
| data | 9 | 插件列表、详情、测试、启停、依赖、同步 |
| log | 3 | 读取、清空、导出 |
| update | 3 | 检查、安装、状态 |
| market | 2 | 安装、安装状态 |
| system | 3 | 复制、开目录、开链接 |

### 29 个设置字段全部可编辑

- **连接**：串口、强制 CDC、重连间隔、探测间隔
- **采集**：采样间隔、网络单位、Ping 目标、分包大小、自适应传输、任务日志
- **待机**：开关、延时、待机样式
- **屏幕**：亮度、旋转、样式
- **WiFi**：发现策略、客户端标识
- **HTTP**：开关、端口、访问密钥
- **qBittorrent**：开关、地址、账号、密码、间隔
- **外观**：主题、语言、市场地址

---

## 8 个页面

| 页面 | 内容 |
|---|---|
| 设置 | 8 个配置卡，29 个字段，底部浮动保存栏 |
| 设备 | 状态卡、信息表、固件/SDK 上传与刷写、截图、重启 |
| 无线 | WiFi 列表（信号强度）、连接/忘记、客户端启停 |
| 样式 | 缩略图网格、一键应用、上传（.py/.zip）、删除 |
| 插件 | 开关、测试、详情、装依赖、同步样式、删除 |
| 市场 | iframe 嵌入 + postMessage 协议 |
| 更新 | 固件/SDK/上位机三类检查与安装，进度条 |
| 日志 | 实时滚动、级别筛选、搜索、复制、导出 |

---

## 设计系统

`src/styles/tokens.css` 集中定义视觉参数：

- 品牌色 8 级（青蓝，取自 LCD 点阵发光感）
- 语义色 3 组（成功/警告/错误）
- 中性色 6 级 × 亮暗双主题
- 阴影 4 层、圆角 6 级、间距 9 级
- 字体 2 族 8 号、动效 3 曲线 3 时长

组件只消费变量，换肤改 `[data-theme]` 即可。

---

## 技术选型

| 决策 | 原因 |
|---|---|
| 去掉 Element Plus | 省 800+ KB，且主题覆盖需要大量 `!important` |
| 内联 SVG 图标 | 29 个图标约 4 KB，零额外请求 |
| 自建通知队列 | 只需 toast 一种形态，约 60 行 |
| 自建设计令牌 | 双主题切换只改变量，组件无需感知 |
| 保留 vue-i18n | 翻译文件 46 KB 已有完整中英对照 |

依赖仅 3 个：`vue`、`vue-i18n`、`reconnecting-websocket`。

---

## 后端兼容

沿用原 `invoke(action, payload)` 契约，`bridge.js` / `httpBridge.js` 原样复用。

pywebview 桌面模式与独立 HTTP 浏览器模式都支持。

---

## 开发

    npm install
    npm run dev      # 端口 5288
    npm run build    # 产物到 dist/

---

## 部署

    cp -r ui-next/dist win/ui-web/dist

pywebview 读 `ui-web/dist/index.html`，不需要改 Python。

---

## 本次增补

| 功能 | 说明 |
|---|---|
| 插件包导入 | 插件页支持 .zip 导入，含同名冲突确认与覆盖 |
| 目录导入 | 从含 plugin.json 的本地目录导入 |
| 内置样式源码 | 样式页可查看/下载随包分发的 19 个样式 |
| 插件市场 | 入口通过 `FEATURES.market` 关闭，代码保留 |

打开市场只需把 `src/App.vue` 里的 `FEATURES = { market: false }` 改成 `true`。

---

## 已知限制

- **未在真机 pywebview 中联调**：构建通过、action 覆盖完整，但未跑过完整交互流程
- **样式详情页未迁移**：`assert/styleDetail/*.html` 保留但未引用
- **市场页依赖外部地址**：需在设置里配置 `market_url` 才有内容

---

## 文件结构

    ui-next/
    ├─ src/styles/tokens.css       设计令牌
    ├─ src/styles/main.css         基础样式 + 通用类
    ├─ src/components/
    │   ├─ Icon.vue                29 个内联 SVG
    │   ├─ SideBar.vue             导航、连接指示、折叠
    │   ├─ TopBar.vue              标题、状态、主题
    │   ├─ ToastHost.vue           通知队列
    │   └─ FilePicker.vue          文件选择与上传
    ├─ src/views/                  8 个页面
    ├─ src/composables/
    │   ├─ useAppStore.js          全局状态
    │   └─ useNotify.js            通知
    ├─ src/lib/                    桥接层（复用）
    └─ src/locales/                翻译（复用）
