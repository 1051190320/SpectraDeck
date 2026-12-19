# port-cyd28 —— OmniWatch 移植到 CYD 2.8"（全新方案）

按 `METHOD.md` 记录的 ESP32-S3 成功路径重做，**所有产物在本目录内独立生成**，
不复制、不引用任何既有 CYD 产物的二进制或脚本。

板子：ESP32-2432S028（CYD 2.8"），ESP32-D0WD-V3 / 4MiB flash / **无 PSRAM** /
ILI9341 240×320 / XPT2046 电阻触摸 / CH340 串口 / 无 USB 设备栈。

## 交付物

| 文件 | 大小 | 说明 |
|---|---|---|
| `out/bin/micropython-ESP32_GENERIC-4MB-cyd28-merged.bin` | 2 224 928 B | **整包**，烧址 **0x1000** |
| `out/bin/micropython-ESP32_GENERIC-4MB-cyd28-app.bin` | 2 163 488 B | 仅应用区，烧址 0x10000（进阶用例） |
| `out/firmware/OmniWatch-pico-full-v2.4.11-build4-cyd28-esp32-ili9341-2.8inch-cyd28.zip` | 246 KB | 固件包，105 个文件，交控制中心或 mpremote 部署 |

sha256 见 `out/SHA256SUMS.txt`。

## 五个阶段的状态

| 阶段 | 内容 | 结果 |
|---|---|---|
| A 取证 | 串口抓 ROM banner：`ESP32`、`boot:0x13`、`mode:DIO` | ✅ `logs/A-rom-banner.txt` |
| B 源码树 | 从上游 pristine 复制 102 文件 → 新增 4 / 修改 5 / 删除 0 | ✅ `logs/B-diff.txt` |
| C 编译 | IDF 5.5.2，`BOARD=ESP32_GENERIC` `VARIANT=CYD28`，四个用户模块全加载 | ✅ `logs/C-build.log` |
| D 镜像 | `makeimg.py` → 合并 bin 2 224 928 B | ✅ |
| E 校验 | 见下表 | ✅ `logs/E-verify.txt` |

## E 阶段校验明细

| 检查 | 结果 |
|---|---|
| `esptool image-info` | ESP32 / Chip ID 0 / 4MB / DIO 40m / **Checksum valid** / IDF v5.5.2 |
| 分区表 | `factory 0x10000 size 0x230000`（2.19 MiB 应用区） |
| 符号探测 | `fn_protocol` `fn_lcd` `fn_canvas` `fn_websocket` `network` 存在 |
| 预期缺失 | `_usb_cdc_data` 不存在（无 USB 设备栈）、`bluetooth` 不存在（显式关闭） |
| 镜像大小 | 应用 2 163 488 B，占 0x230000 区间的 **96%**，余 130 272 B |

## 相对上游的改动（共 9 个文件）

**新增 4 个**

| 文件 | 作用 |
|---|---|
| `lcd/ili9341_2_8inch_cyd28.py` | CYD 屏档案：SPI(1) SCK14/MOSI13/MISO12/CS15/DC2/RST33、背光 GPIO21 高电平、240×320 |
| `touch/xpt2046.py` | XPT2046 驱动：命令序列、12 位解压、best-two 滤波、IRQ/轮询双模式 |
| `touch/button_adapter.py` | 触摸→按键事件：左半/右半/底部热区三个逻辑键 + 横滑手势 + 长按连发 |
| `touch/__init__.py` | 包导出 |

**修改 5 个**

| 文件 | 改动 |
|---|---|
| `config.py` | 板型 ESP32、屏档案、`LCD_TRANSFER_BACKEND="legacy"`、`LCD_RENDER_STRIP_HEIGHT=24`、`USB_DEDICATED_CDC_ENABLED=False`、`LED_ENABLED=False`、按键脚 22/27/0、22 个 TOUCH_* 常量并放行运行配置 |
| `lcd/base.py` | `present()` 在 legacy 后端下按 `LCD_RENDER_STRIP_HEIGHT` 分条带提交 |
| `color_manager.py` | 新增 `ili9341_2_8inch`（反色 + BGR） |
| `button_controller.py` | `ButtonController(touch=None)`，触摸事件并入同一轮扫描 |
| `main.py` | `_create_touch_adapter()`，按配置装配触摸；失败时打印 `TOUCH:DISABLED` 并继续 |

## 为什么必须条带渲染

| 方案 | 内存 | 本板可行性 |
|---|---|---|
| 整屏画布 240×320×2 | 153 600 B | ✗ 无 PSRAM，拿不出连续 150 KB |
| 条带 240×24×2 | **11 520 B** | ✓ 14 段，峰值 11.5 KB，**省 13.3 倍** |

分支已用算式验证：14 段字节总和 = 153 600 B，精确等于整屏。

## 烧录（0x1000，不是 S3 的 0x0）

```powershell
E:\ow\tools\espressif\python_env\idf5.5_py3.13_env\Scripts\esptool.exe `
  --chip esp32 -p COM76 -b 115200 --before default_reset --after hard_reset `
  write_flash -z --flash_mode dio --flash_size 4MB --flash_freq 40m `
  0x1000 out\bin\micropython-ESP32_GENERIC-4MB-cyd28-merged.bin
```

**这块板烧写必须物理按住 BOOT**：CH340 只把 RTS 接到 EN，DTR 不控 IO0，
`--before default_reset` 必然停在 `boot:0x13`。`flash_cyd28.py` 已改成无限期等待，
按住 BOOT 即自动接手烧写。

## 实板待确认（出现现象再翻开关，都不用重编 SDK）

| 现象 | 改哪里 |
|---|---|
| 颜色整块反 | `color_manager.py` 的 `ili9341_2_8inch` 去掉 INVON |
| 红显示成蓝 | 同上，去掉 BGR 位 |
| 画面上下颠倒 | 控制中心「屏幕旋转」180° |
| 触摸轴错乱 | `TOUCH_SWAP_XY=True` |
| 某方向反向 | `TOUCH_INVERT_X/Y` |
| 轻触无反应 | 调小 `TOUCH_PRESSURE_MIN`（现 250） |
| 没人碰也跳 | 调大 `TOUCH_PRESSURE_MIN` 或收紧 `TOUCH_X/Y_MIN/MAX` |
| 触摸完全读不到 | `TOUCH_USE_IRQ=False` 走纯轮询 |
| 刷新慢 / 内存紧 | `LCD_RENDER_STRIP_HEIGHT`（现 24） |

## 移除按键系统菜单（2026-12-04）

上游固件里「长按功能键 → 系统菜单（样式/亮度/旋转/网络单位/系统信息/关于）」在 CYD 版**整体删除**。

| 文件 | 改动 |
|---|---|
| `buttonCommand/dispatcher.py` | 长按功能键不再调用 `host.open_system_menu()`，只标记 `_function_long` 抑制短按 |
| `main.py` | 移除 `from menu import SystemMenu` 与实例化；`system_menu_active()` 恒返回 `False`；`open_system_menu()` / `handle_system_menu_event()` 变空操作；删除 `_close_system_menu`、`system_menu_information`、`system_menu_detail_lines`、`system_menu_options`、`apply_system_menu_setting` 五个方法；删除主循环里的菜单刷新分支 |
| `dashboard.py` | 条带与整屏两条渲染路径都去掉 `draw_menu` 分支；`set_system_menu()` 变空操作；`wrap_system_menu_text` 改为本地按字符换行，不再依赖 `menu.view` |
| `menu/` 目录 | **整目录删除**（controller / view / information / `__init__`） |

保留：`locales/*.py` 里的 `menu.*` **文案键**（按键快捷模式的提示文字仍在用），这不引用模块。

验证：101 个 `.py` 全部 `py_compile` 通过；固件包从 105 → **101 个文件**，包内已无 `menu/`；设备上 `import menu` 报 `ImportError`；`system_menu_active()`、`open_system_menu()` 等接口仍存在（空实现）以免其它代码引用报错。

### 当前交付物

| 文件 | sha256 |
|---|---|
| `bin/micropython-ESP32_GENERIC-4MB-cyd28-merged.bin` | `59df4dd32cdc706e6dbdf93c85680eab6101eada3ee56e660b450d85b53860a6` |
| `firmware/OmniWatch-pico-full-v2.4.11-build4-cyd28-esp32-ili9341-2.8inch-cyd28.zip`（101 文件，242KB） | `9f0a74fdb63001418ace414a680f2fb46f6310a8cf2facd5b02f497ee14ffff4` |

## 按键与触摸全部移除（2026-12-04，纯显示设备）

上游的三枚按键承担 6 项功能（样式/亮度/旋转/网络单位 四种快捷模式 + 系统菜单 + 样式自定义监听）。
按要求全部砍掉后，CYD 变成**纯显示设备**：所有设置只由控制中心下发。

| 文件/目录 | 改动 |
|---|---|
| `button_controller.py` | **删除** |
| `buttonCommand/`（commands + dispatcher + __init__） | **删除** |
| `touch/`（xpt2046 + button_adapter + __init__） | **删除**（触摸仅为按键服务，一并移除） |
| `main.py` | 移除 `ButtonController` / `ButtonCommandDispatcher` 导入与实例化（`self._buttons = None`）；主循环不再 `self._buttons.update(now)`；`_handle_button_actions()` 变空操作 |
| `config.py` | `TOUCH_ENABLED = True → False` |

保留但已成死代码：`button_hint` 相关的快照字段与 `dashboard._draw_button_hint`（没有触发源，不会再出现中屏提示框）。留着是为了把改动面压到最小。

### 验证

- 94 个 `.py` 全部 `py_compile` 通过
- 设备上 `import button_controller / buttonCommand / touch / menu` **全部 ImportError**
- `TOUCH_ENABLED: False`
- 启动正常，渲染 30 条带成功，`free 155872`
- 固件包 **94 个文件 / 234KB**（原 105）

| 文件 | sha256 |
|---|---|
| `bin/micropython-ESP32_GENERIC-4MB-cyd28-merged.bin` | `59df4dd32cdc706e6dbdf93c85680eab6101eada3ee56e660b450d85b53860a6` |
| `firmware/…-cyd28-esp32-ili9341-2.8inch-cyd28.zip` | `9cfde00e0294efa3d410476cd8a30415c5206e7a7e6a340bcdae57b944b118e1` |
