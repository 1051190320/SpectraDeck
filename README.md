# SpectraDeck

SpectraDeck 是基于 OmniWatch / Pico Vision 的设备监控上位机与 ESP32 屏幕固件移植，支持本地 MCP 开发联调。

- [host](host) 含上位机 Python 后端、桌面端和打包配置。
- [ui-next](ui-next) 含新版 Vue 控制界面。安装 Node 依赖后执行 npm run build，将生成的 dist 提供给 host/win/ui-web/dist，再使用上位机打包配置。
- [port-cyd28](port-cyd28) 含 ESP32-2432S028、4 MiB Flash、ILI9341 的固件源码。合并镜像烧录偏移为 0x1000。
- [port-nicemcu-s3](port-nicemcu-s3) 含 NiceMCU-S3-2.8IPS V1.0、ESP32-S3 N16R8、ST7789 的固件源码。合并镜像烧录偏移为 0x0。
- [sdk-overlay](sdk-overlay) 含两块板子构建所用的 SDK 改动。[plugins](plugins) 含样式和数据采集器。[mcp](mcp) 含本地开发服务和配置示例。[docs](docs) 含开发及交付资料。

## Windows 一键刷机

安装 Python 3 和 esptool 5.x（`py -3 -m pip install "esptool>=5,<6"`）。双击 [一键刷机.cmd](一键刷机.cmd)，选择串口后脚本会识别芯片和 Flash，自动匹配 [firmware](firmware) 目录中的对应板型固件；只有找到多份匹配镜像时才要求选择。输入端口名称确认后开始写入。仍可把 BIN 直接拖到脚本图标上指定固件。源码仓库不提交 BIN，使用时需从发行包或本地构建取得镜像。

脚本从镜像识别 ESP32 / ESP32-S3 和写入偏移，连接后核对芯片和 Flash 容量，再以 256 KiB 分段写入并校验。CYD 需要先用 BOOT 和 RST 进下载模式。NiceMCU 会先尝试软件进下载模式，手动进入后可加 `--manual`。刷完松开 BOOT 并按 RST。空文件系统首次进入 REPL 时，按脚本提示用 mpremote 部署对应板型的 main.py。

用 `一键刷机.cmd firmware.bin --inspect` 只检查镜像。命令行可加 `--port COM7` 指定端口。

## 当前开发状态

当前只维护 SpectraDeck 单一版本，直接进入控制中心，暂不提供聚合工作台。独立 Windows EXE 的窗口引用问题已有源码修正，但最近一次窗口实测仍出现 WebView 空白页，尚未完成修复。构建脚本保留了原开发机路径，异机需要调整；源码整理版未在全新环境重建。

## 编译版本

统一版本号保存在 VERSION。修改后运行 `python tools/set_version.py`，会同步上位机版本、Windows 文件版本以及 CYD / NiceMCU 的应用固件版本。随后重新执行对应构建；SDK 的 MicroPython 版本保持独立。已连接设备需安装新固件后才显示新的应用版本。

## 固件构建资料

SDK 基线是 [tokyohost/pico-vision-micropython-sdk](https://github.com/tokyohost/pico-vision-micropython-sdk) 的提交 8626e3170e049436c4b3406c876267e48a5615bf。需要 ESP-IDF 5.5.2 和 SDK 子模块。在干净 SDK 树应用 sdk-overlay/0001-sdk-local.patch，并把同目录的 ports 与 py 中的新增文件按相对路径复制到 SDK。CYD 冻结清单的 SPECTRADECK_CYD_SRC 指向 port-cyd28/src/esp32-s3，可通过 makemanifest.py 的 -v 参数设置。两块板的启动入口均在各自源码中。

移植目录保留了原实机验证所用的脚本及日志说明。其中的 Windows 工具链路径需按本机调整。本源码整理版尚未在全新环境执行固件和 EXE 构建。传感器采集服务及驱动等第三方二进制从上游获取。

上游主项目 [tokyohost/pico-vision](https://github.com/tokyohost/pico-vision) 的授权见 [LICENSE](LICENSE) 和 [LICENSE_ZH](LICENSE_ZH)。SDK 的授权随覆盖文件保留。
