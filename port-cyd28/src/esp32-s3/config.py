#  Copyright (c) 2026 xuehui_li
#
#  Licensed under the Custom Non-Commercial Copyleft License.
#  Commercial use is prohibited without prior written permission.
#
#  Any project, software, or derivative work that uses, modifies, links to,
#  or incorporates this software must make its complete source code publicly
#  available under the same license.
#
#  This software is provided "as is", without warranty of any kind.

"""集中定义 ESP32-S3 固件运行方案和通信协议参数。"""

# 固件仅面向 ESP32-S3，不允许通过运行配置切换为其他开发板。
BOARD_MODEL = "ESP32"
# 开发源码使用 development；正式升级包由打包工具写入发布版本。
FIRMWARE_VERSION = "development"
# LCD 屏幕方案：具体分辨率、色彩、显存偏移和 GPIO 均由 lcd 目录中的档案定义。
LCD_DEVICE_TYPE = "ili9341-2.8inch-cyd28"

# LCD 通用刷新参数。
WIDTH = 240
HEIGHT = 320
# LCD 像素传输后端：auto 优先使用原生 DMA，旧固件缺少模块时自动回退 legacy。
LCD_TRANSFER_BACKEND = "legacy"
# ESP32 machine.SPI 默认单笔事务上限为 4092 字节，原生后端使用等大的双缓冲。
LCD_DMA_CHUNK_SIZE = 4092
# C 固件使用两块内部 SRAM 条带缓冲交替整理完整画布中的脏矩形。
LCD_STRIP_HEIGHT = 40
# C 固件按瓦片检测完整画布变化，再把相邻瓦片合并为待发送脏矩形。
LCD_DIRTY_TILE_WIDTH = 16
LCD_DIRTY_TILE_HEIGHT = 8
# 本板无 PSRAM：整屏画布 240x320x2 = 150KB 拿不出连续内存，改按条带渲染。
# 条带高度：8 行一帧 30 条带，24 行只需 14 条带。
# CYD 单条带除 SPI 传输外还有 Python 绘制开销，减少条带数能显著缩短整帧时间。
# 24 行占 240*24*2 = 11520 字节，当前堆空闲约 60KB，可承受。
# 条带高度：每帧需要一块 320*N*2 字节的连续缓冲。
# 24 行要 15360 字节，CYD 运行中堆碎片化后经常分配失败
# （实测 LCD_STYLE_ERROR: allocating 15360 bytes，空闲只剩 746）。
# 12 行只要 7680 字节，成功率显著提高；帧时间比 8 行快，比 24 行略慢。
LCD_RENDER_STRIP_HEIGHT = 12
# 新帧背压策略：latest 覆盖未消费旧帧，block 等待待处理槽释放。
RENDER_FRAME_POLICY = "latest"
# 未收到新 JSON 时仍使用缓存快照主动刷新的最大间隔，保证至少一帧每秒。
RENDER_INTERVAL_MS = 1000
# 单帧样式计算超过该阈值时输出 WARNING 性能日志。
STYLE_FRAME_WARNING_MS = 200
# 本地时间显示的固定刷新周期，独立于监控数据采集周期。
CLOCK_REFRESH_INTERVAL_MS = 1000
# 垃圾回收检查的最小间隔；有充足空闲内存时只检查水位，不扫描全堆。
GC_MIN_INTERVAL_MS = 5000
# Monitor 活跃期间仅在空闲内存低于此水位时回收，避免 8 MiB PSRAM
# 全堆扫描周期性阻塞协议解析和 JSON ACK。
GC_MIN_FREE_BYTES = 512 * 1024
# 距离下一次时钟刷新小于该窗口时延后主动垃圾回收。
GC_CLOCK_GUARD_MS = 100
# 每轮最多刷新的区域数，防止单次主循环长期占用通信处理。
# CYD 条带渲染：一条带约 71ms（240x8 @ SPI）。
# 每轮只允许渲染 1 条带，保证主循环 ≤80ms 就能回去收串口数据，
# 否则上位机的 JSON ACK 会超时（表现为"等待设备响应超时"/频繁重连）。
RENDER_MAX_REGIONS = 1
# 每轮渲染的软时间预算；单个区域完成后才检查，因此允许少量超时。
# 单轮渲染软预算：80ms 足够一条带，超出就让出 CPU 给通信。
RENDER_TIME_BUDGET_US = 80 * 1000
# 是否启用第二阶段 Python 渲染工作线程；失败时自动回退同步服务。
RENDER_SERVICE_THREAD_ENABLED = True
# 渲染线程每轮只推进一个区域，及时检查控制队列和最新快照。
RENDER_WORKER_MAX_REGIONS = 1
# 渲染线程栈需覆盖样式插件、字体和 Canvas 的较深调用链。
RENDER_WORKER_STACK_SIZE = 32 * 1024
# 样式切换、旋转和截图等不可丢弃控制命令的固定队列容量。
RENDER_CONTROL_QUEUE_CAPACITY = 8
# 渲染线程启动和同步控制命令的最长等待时间。
RENDER_SERVICE_START_TIMEOUT_MS = 5000
# CYD 上首次加载新样式要导入并初始化模块，实测可达 20 秒以上。
# 原来 15 秒会让每次切换样式都抛 RENDER_CONTROL_EXECUTION_TIMEOUT，
# 屏幕停在系统启动页的错误画面。
RENDER_CONTROL_TIMEOUT_MS = 60000
LCD_STYLE = "disk"
# 禁止按累计分配量自动触发不可预测的全堆 GC；应用按内存水位选择安全时机，
# 分配失败时 MicroPython 仍会执行一次兜底回收。
GC_ALLOCATION_THRESHOLD = -1
# 在系统启动页阶段预编译大型内置样式，避免连接后在碎片化堆上首次导入。
# CYD 版不做启动预加载：horizontal_disk4x_qb 是 37.6KB 的最大样式，
# 预编译会把启动峰值推到 100KB+，与 WiFi 抢内部 RAM。
# 首次切换到该样式时现加载即可（多几百毫秒，可接受）。
LCD_BOOT_PRELOAD_STYLES = ()

# JSON 数据包限制与单次读取预算。
MAX_JSON_SIZE = 16 * 1024
SERIAL_READ_BUDGET = 8192

# 旧方案后盖三按键使用 GPIO1/2/3；V3 背板 J2 的 K1/K2/K3 使用 GPIO1/2/42。
# 按键默认一端接 GPIO、另一端共接 GND，并使用 ESP32-S3 内部上拉。
PIN_BUTTON_STYLE_PREVIOUS = 22
PIN_BUTTON_STYLE_NEXT = 27
PIN_BUTTON_FUNCTION = 0
# 在加载 runtime_config.json 前应用方案默认值，保留用户显式配置的覆盖优先级。
if str(LCD_DEVICE_TYPE).strip().lower() in (
    "st7789-2.4inch-10pin-backpcb",
    "st7789_2_4inch_10pin_backpcb",
):
    PIN_BUTTON_FUNCTION = 42
BUTTON_ACTIVE_LOW = True
BUTTON_DEBOUNCE_MS = 0
BUTTON_LONG_PRESS_MS = 500
BUTTON_REPEAT_INTERVAL_MS = 60

# 板载状态灯公共时序参数。
LED_PIN = 4
# CYD 是 GPIO4/16/17 直驱普通三色灯，上游 Neopixel 控制器点不亮，先关掉。
LED_ENABLED = False
LED_COUNT = 1
LED_BRIGHTNESS = 10
LED_ON_DURATION_MS = 200
LED_OFF_DURATION_MS = 1500
LED_DATA_PULSE_DURATION_MS = 100

# USB 串口协议参数。
DEVICE_NAME = "ESP32_S3_LCD"
LCD_DRIVER = "ILI9341"
PIXEL_FORMAT = "RGB565"
MAX_UPGRADE_LINE_SIZE = 1024
# 内置 USB 控制台连续无活动达到该时长后释放当前会话。
# 控制台会话空闲多久判定主机离线（决定 USB→WiFi 切换时机）。
# 原值 5000ms 太激进：上位机采集一慢就会被判离线切到 WiFi，
# 上位机恢复后又切回 USB，来回抖动导致数据断续。
# 放宽到 15 秒，既能在上位机退出后及时切到 WiFi，又不会误判。
USB_SESSION_TIMEOUT_MS = 15000
# 是否在原生 USB OTG 上注册保留 REPL 的独立 PV1 数据 CDC。
USB_DEDICATED_CDC_ENABLED = False
# 独立数据 CDC 的发送与接收环形缓冲区容量。
USB_CDC_TX_BUFFER_SIZE = 1024
# ESP-IDF 的 CDC 示例会及时读空 TinyUSB FIFO并投递到应用队列。这里的纯 Python
# CDC 也必须为业务解析、样式切换和渲染期间的突发数据保留至少两个最大 PV1 帧。
USB_CDC_RX_BUFFER_SIZE = 2 * (MAX_JSON_SIZE + 64)
# 是否启用 Wi-Fi 与 WebSocket 传输；设为 False 时完全不初始化无线网卡。
WIFI_ENABLED = True
# Wi-Fi WebSocket 服务参数；Monitor 默认连接 ws://设备IP:8765/pv1。
WEBSOCKET_PORT = 8765
WEBSOCKET_PATH = "/pv1"
# ESP32 主动发现公告参数：同时发送 UDP 组播与受限广播。
WIFI_DISCOVERY_ANNOUNCEMENT_ENABLED = True
WIFI_DISCOVERY_PORT = 37856
WIFI_DISCOVERY_MULTICAST_GROUP = "239.255.77.77"
WIFI_DISCOVERY_INTERVAL_MS = 2000
# 连续多少个 Monitor 实际 JSON 发送间隔没有有效消息后，判定通信超时。
# 上位机心跳容忍度：CYD 全帧 2 秒，给足 20 个间隔（约 10 秒）再判离线，
# 避免渲染期间来不及应答被误判断开。
# 连续多少个采样间隔没有有效数据才认定主机掉线。
# 原来是 20（约 20 秒），但 CYD 切回 boot 页本身要 2 秒渲染，
# 上位机断一下就被判超时、切 boot 页、再重绘，形成恶性循环。
# 放宽到 60 秒，给上位机重启/重连留足时间。
MONITOR_TIMEOUT_INTERVALS = 60
# 每接收多少份 Monitor 快照，使用主机时间重新校准一次本地推进基准。
TIME_CALIBRATION_SNAPSHOTS = 20
# 设备推进时间与主机运行时间的允许误差；误差不超过该值时保持原基准。
TIME_CALIBRATION_TOLERANCE_SECONDS = 2

# RGB565 调色板。
BLACK = 0x0000
WHITE = 0xE71C
GRAY = 0x5ACB
DARK = 0x18E3
BLUE = 0x1CBF
GREEN = 0x46E9
YELLOW = 0xFE00
PURPLE = 0x9ADF
RED = 0xF9C7

def _load_runtime_configuration():
    """从持久化文件加载允许覆盖的运行配置。"""
    try:
        import ujson as runtime_json
    except ImportError:
        import json as runtime_json
    try:
        with open("runtime_config.json", "r") as source:
            values = runtime_json.loads(source.read())
    except (OSError, ValueError):
        return
    allowed = {
        "WIFI_ENABLED": bool,
        "WIFI_DISCOVERY_ANNOUNCEMENT_ENABLED": bool,
        "WIFI_DISCOVERY_PORT": int,
        "WIFI_DISCOVERY_MULTICAST_GROUP": str,
        "WIFI_DISCOVERY_INTERVAL_MS": int,
        "LCD_STYLE": str,
        "LCD_TRANSFER_BACKEND": str,
        "RENDER_FRAME_POLICY": str,
        "RENDER_INTERVAL_MS": int,
        "MONITOR_TIMEOUT_INTERVALS": int,
        "TIME_CALIBRATION_SNAPSHOTS": int,
        "TIME_CALIBRATION_TOLERANCE_SECONDS": int,
        "LED_BRIGHTNESS": int,
        "PIN_BUTTON_STYLE_PREVIOUS": int,
        "PIN_BUTTON_STYLE_NEXT": int,
        "PIN_BUTTON_FUNCTION": int,
        "BUTTON_ACTIVE_LOW": bool,
        "BUTTON_DEBOUNCE_MS": int,
        "BUTTON_LONG_PRESS_MS": int,
        "BUTTON_REPEAT_INTERVAL_MS": int,
        "LCD_RENDER_STRIP_HEIGHT": int,
    }
    for name, expected_type in allowed.items():
        if name in values:
            globals()[name] = expected_type(values[name])

_load_runtime_configuration()

# 空闲刷新允许配置得更快，但为保证秒钟连续显示，最长不得超过一秒。
CLOCK_REFRESH_INTERVAL_MS = min(
    CLOCK_REFRESH_INTERVAL_MS,
    max(1, int(RENDER_INTERVAL_MS)),
)

# ESP32-S3 原生支持无线传输，运行配置仅控制是否启用。
WIFI_ENABLED = bool(WIFI_ENABLED)

# 触摸走 SPI(2)（VSPI，非 IOMUX 脚，因此由 GPIO 矩阵路由）。
# 原始坐标阈值；改小更容易触发，改大更抗误触。
# 轴映射开关：横滑方向不对时改这个。
# 抬手需要连续几次读不到压力才算松开，抑制抖动。
# 长按判定与连发间隔（毫秒）。
# 横滑判定阈值（归一化坐标的百分比）。

# 无 WiFi 配置时，启动后等这么久（毫秒）再开配网热点；
# 留出时间让控制中心通过 USB 下发配置，避免一开机就抢着开 AP。
# 自动开启配网热点的延迟（毫秒）。0 = 不自动开（默认）。
# CYD 的 WiFi 扫描一次约 3 秒，自动开热点会拖慢启动并干扰上位机连接，
# 因此默认关闭，需要配网时把这里改成 8000 再重烧。
# 配网门户：启动后等这么久仍没有可用 WiFi 就开热点 SpectraDeck-Setup，
# 手机连上后打开任意网页会跳到配网页（192.168.4.1）。
# 0 = 禁用。设为 8000 表示上电 8 秒内没连上 WiFi 就开启门户。
# 注意：已经保存过凭据且连上了 WiFi 时不会开热点；
#      上位机通过 USB 说话时也会立即关闭门户让出通道。
PORTAL_DELAY_MS = 8000

# 启动页 flush 等待上限（毫秒）。CYD 全帧约 2 秒，给 6 秒余量；
# 超时就继续启动流程，避免进度条卡死在某个百分比。
BOOT_FLUSH_POLL_ROUNDS = 3
BOOT_FLUSH_POLL_INTERVAL_MS = 20

# 单次读取缓冲。原实现对非专用流（CYD 的 UART 控制台）只有 1 字节，
# 一个 2.4KB 的 JSON 帧要分 2400+ 轮主循环才能读完，
# 中途撞上半包超时被丢弃 → 表现为"数据推送不准/丢帧"。
# 1024 字节兼顾吞吐与内存（设备空闲约 75KB）。
FRAME_READ_BUFFER_BYTES = 2048

# 半包超时：帧头已声明长度、但数据还没到齐时允许等待的时间。
# 原来 1000ms 对 CYD 太紧（整帧渲染可达 900ms，期间几乎没有空闲轮次读串口）。
FRAME_PARTIAL_TIMEOUT_MS = 5000
