# SpectraDeck Agent 接口

## 本地 MCP 开发服务

使用 Python 3.9 或以上版本运行同目录的 `spectradeck_mcp.py`，以 stdio 接入 MCP 客户端。服务从当前用户的上位机设置读取本地连接配置。若使用独立设置文件，通过 `SPECTRADECK_SETTINGS` 指定路径即可。先启动上位机，再调用 MCP 工具。

客户端配置示例在同目录的 `mcp.spectradeck.example.json`。开发时先调用 `host_capabilities` 和 `device_status`。样式联调可用 `style_upload`、`style_list`、`style_select`，插件开发可用 `plugin_import`、`plugin_enable`、`plugin_sync_style`。固件开发先调用 `firmware_select` 校验合并镜像，需要实际刷写时再单独调用 `firmware_flash`，确认目标端口并传入 `confirmed: true`。

## HTTP 开发接口

在上位机设置中启用 HTTP 管理。Agent 从本机访问已配置端口（默认 9876），请求使用现有 HTTP 管理鉴权。密钥只由调用端保存。

- GET /api/agent/capabilities 查询接口版本和可用操作。
- POST /api/invoke 发送 JSON 对象，包含 action 与 payload。检查响应中的 ok 和 data。
- POST /api/uploads/{kind} 以 multipart 的 files 字段上传文件，读取响应中的 data.uploadId。

## 开发屏幕样式

先调用 device.status 核对目标板型和分辨率。使用 style 类型上传样式文件，再将 uploadId 传给 style.upload。插件包用 data 类型上传，再调用 data.import 和 data.activate。插件绑定的样式可用 data.syncStyle 同步。调用 style.list 确认设备目录包含该样式，然后用 settings.save 提交 settings.lcd_style。

## 开发板型固件

按具体板型离线构建合并镜像。使用 sdk 类型上传 .bin，再通过 device.sdk.select 校验镜像，查询 device.sdk.ports 并核对物理端口。在操作者确认覆盖目标后调用 device.sdk.flash，通过 device.sdk.status 查询结果。进入下载模式由目标板和现有刷写策略决定。
