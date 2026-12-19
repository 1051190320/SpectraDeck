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



"""启动状态灯、多传输 JSON 接收和 LCD 异步刷新服务。"""

from i18n import t, load_locale, get_locale, set_locale


import gc
import sys
import time

try:
    import ujson as json
except ImportError:
    import json

from config import (
    BOOT_FLUSH_POLL_INTERVAL_MS,
    BOOT_FLUSH_POLL_ROUNDS,
    PORTAL_DELAY_MS,
    CLOCK_REFRESH_INTERVAL_MS,
    GC_ALLOCATION_THRESHOLD,
    GC_CLOCK_GUARD_MS,
    GC_MIN_FREE_BYTES,
    GC_MIN_INTERVAL_MS,
    LCD_BOOT_PRELOAD_STYLES,
    LCD_STYLE,
    MONITOR_TIMEOUT_INTERVALS,
    RENDER_MAX_REGIONS,
    RENDER_TIME_BUDGET_US,
    STYLE_FRAME_WARNING_MS,
)
from local_clock import LocalClock as _LocalClock
from protocol import JsonProtocol
from fatal_policy import CANVAS_CAPACITY_ERROR, should_restart_after_fatal


def memory_usage():
    """返回 MicroPython 堆内存的已占用字节数和总字节数。"""
    allocated = gc.mem_alloc()
    free = gc.mem_free()
    return allocated, allocated + free


def collect_memory_error_ram_status():
    """记录内存异常现场，并返回垃圾回收前后的 RAM 使用情况。"""
    allocated_before_gc = gc.mem_alloc()
    free_before_gc = gc.mem_free()
    total = allocated_before_gc + free_before_gc
    gc.collect()
    return (
        allocated_before_gc,
        free_before_gc,
        gc.mem_free(),
        total,
    )


def configure_garbage_collection():
    """关闭累计分配量触发的全堆回收，由应用按空闲内存水位调度。"""
    gc.collect()
    threshold = getattr(gc, "threshold", None)
    if callable(threshold):
        threshold(GC_ALLOCATION_THRESHOLD)
        return GC_ALLOCATION_THRESHOLD
    return None


class Application:
    """以通信主循环编排接收，并把 LCD 刷新委托给渲染服务。"""

    def __init__(self, protocol, transport=None, sdk_bootloader=None):
        """按通信、LED、LCD 的顺序初始化各组件。"""
        load_locale()
        gc_threshold = configure_garbage_collection()
        from dashboard import DashboardRenderer
        from data_receiver import DataReceiver, SnapshotCache
        from lcd import create_lcd_device
        from render_service import RenderService
        from led import create_led_controller

        self._protocol = protocol
        self._transport = transport
        self._sdk_bootloader = sdk_bootloader
        self._protocol.write(b"BOOT:PROTOCOL_READY\n")
        if gc_threshold is not None:
            self._protocol.write(
                "BOOT:GC_THRESHOLD:{}\n".format(gc_threshold).encode()
            )
        self._render_max_regions = RENDER_MAX_REGIONS
        self._render_time_budget_us = RENDER_TIME_BUDGET_US
        self._led = create_led_controller()
        self._led.start()
        self._protocol.write(
            "BOOT:BOARD_MODEL:{}\n".format(
                "esp32-s3"
            ).encode()
        )
        self._protocol.write(b"BOOT:LED_READY\n")
        self._lcd = create_lcd_device()
        self._lcd.initialize()
        self._protocol.write(
            "BOOT:LCD_DEVICE_TYPE:{}\n".format(
                self._lcd.device_type()
            ).encode()
        )
        self._protocol.write(
            "BOOT:LCD_COLOR_PROFILE:{}\n".format(
                self._lcd.color_profile_name()
            ).encode()
        )
        self._protocol.write(
            "BOOT:LCD_TRANSFER_BACKEND:{}\n".format(
                self._lcd.transfer_backend_name().upper()
            ).encode()
        )
        self._protocol.write(b"BOOT:LCD_READY\n")
        self._failed_custom_style = None
        self._renderer = RenderService(
            self._lcd,
            DashboardRenderer,
            style_name="boot",
        )
        render_threaded = self._renderer.start()
        self._protocol.write(
            "BOOT:RENDER_SERVICE:{}\n".format(
                "THREAD" if render_threaded else "SYNC_FALLBACK"
            ).encode()
        )
        self._protocol.write(
            "BOOT:RENDER_FRAME_POLICY:{}\n".format(
                self._renderer.frame_policy().upper()
            ).encode()
        )
        # CYD 版为纯显示设备：不创建按键控制器与快捷命令分派器，
        # 所有设置只由控制中心下发，避免触摸误触改变样式/亮度/旋转。
        self._buttons = None
        self._button_commands = None
        # CYD 版不提供按键设置菜单：不再加载 menu 模块，省下 flash 与内存。
        self._system_menu = None
        self._protocol.set_command_services({"renderer": self._renderer})
        self._boot_frame = 0
        self._boot_logs = []
        self._next_boot_animation = time.ticks_ms()
        # 启动页使用原生 ASCII 字体，状态文案固定为英文，避免中文显示为问号。
        self._show_boot(72, "BOOT:LCD_READY", "loading...", flush=True)
        self._preload_boot_styles()
        self._cache = SnapshotCache()
        self._show_boot(84, "BOOT:CACHE_READY", "loading...", flush=True)
        self._receiver = DataReceiver(self._protocol, self._cache, self._led)
        # 渲染控制等待期间也要持续消费 CDC 输入，防止主机在样式切换时
        # 把下一笔 JSON 分片写满 USB OUT 端点后永久背压。
        self._renderer.set_progress_callback(self._pump_protocol)
        self._show_boot(94, "BOOT:RECEIVER_READY", "loading...", flush=True)
        self._rendering_version = -1
        now = time.ticks_ms()
        self._next_clock_render = time.ticks_add(
            now, CLOCK_REFRESH_INTERVAL_MS
        )
        self._next_gc = time.ticks_add(now, GC_MIN_INTERVAL_MS)
        self._monitor_interval_ms = 500
        self._monitor_connected = False
        # 是否曾经成功连上过 Wi-Fi。用于判断"配置过的 SSID 是否有效"：
        # 连过 => 跳过配网；从未连上 => 允许重新配网。
        self._wifi_ever_connected = False
        # 是否收到过上位机任何字节（含半帧）。用于门户让路判断：
        # 上位机一旦开口就必须关热点，否则门户拖慢主循环会形成死锁。
        self._serial_bytes_seen = False
        # 配网门户：无 WiFi 配置且启动后仍未连上时自动开启热点+表单页。
        self._portal = None
        self._portal_deadline_ms = time.ticks_add(time.ticks_ms(), PORTAL_DELAY_MS)
        self._portal_checked = False
        self._idle_enabled = True
        self._idle_style = "idle"
        self._idle_timeout_ms = 30000
        self._idle_active = False
        self._idle_wait_started_ms = now
        # 本地时钟：待机页在没有上位机时间戳时用它显示真实时间（NTP 同步）。
        # 之前这个模块只存在于设备文件系统、没有接入主程序，导致待机页显示 NO TIME DATA。
        self._local_clock = _LocalClock(utc_offset_hours=8)
        self._dev_mode = False
        self._button_style_override = None
        self._button_brightness_override = None
        self._button_brightness_dirty = False
        self._button_rotation_override = None
        self._button_network_unit_override = None
        self._last_display_style = LCD_STYLE
        self._last_display_brightness = None
        self._last_display_rotation = None
        self._last_display_network_unit = None
        self._button_hint_until_ms = None
        self._button_hint_snapshot = None
        self._button_hint_label = None

    def _apply_display_locale(self, snapshot):
        """在菜单外和帧边界应用语言，清理旧提示并强制生成新帧。"""
        display = snapshot.get("display", {}) if isinstance(snapshot, dict) else {}
        locale = display.get("locale") if isinstance(display, dict) else None
        if locale not in ("zh-CN", "en-US") or locale == get_locale():
            return False
        # 通过现有同步控制队列撤销旧帧，避免两核渲染混用不同语言。
        self._renderer.abort_render(release_snapshot=True)
        if set_locale(locale):
            self._button_hint_label = None
            self._button_hint_snapshot = None
            self._button_hint_until_ms = None
            self._rendering_version = -1
            return True
        return False

    def _pump_protocol(self):
        """在渲染控制等待期间轮询协议并缓存已收齐的最新快照。"""
        # 启动阶段的 _show_boot 可能早于 DataReceiver 创建；此时只推进渲染，
        # 不能因为通信泵浦尚未就绪而打断启动流程。
        receiver = getattr(self, "_receiver", None)
        if receiver is not None and receiver.update():
            self._idle_active = False

    def _preload_boot_styles(self):
        """在启动页阶段预加载大型样式，避免连接后首次编译造成内存峰值。"""
        preload_style = getattr(self._renderer, "preload_style", None)
        if not callable(preload_style):
            return
        style_count = len(LCD_BOOT_PRELOAD_STYLES)
        for style_index, style_name in enumerate(LCD_BOOT_PRELOAD_STYLES, 1):
            loading_log = "STYLE:LOADING:{}/{}:{}".format(
                style_index, style_count, style_name
            )
            try:
                self._protocol.write(
                    "BOOT:{}\n".format(loading_log).encode()
                )
                self._show_boot(
                    76,
                    loading_log,
                    "loading {}/{}...".format(style_index, style_count),
                    flush=True,
                )
                preload_style(style_name)
                self._protocol.write(
                    "BOOT:STYLE_PRELOADED:{}\n".format(style_name).encode()
                )
                self._show_boot(
                    80,
                    "STYLE:LOADED:{}".format(style_name),
                    "style ready {}/{}".format(style_index, style_count),
                    flush=True,
                )
            except (ImportError, MemoryError, TypeError, ValueError) as error:
                gc.collect()
                self._protocol.write(
                    "BOOT:STYLE_PRELOAD_ERROR:{}:{}\n".format(
                        style_name, error
                    ).encode("utf-8")
                )
                self._show_boot(
                    80,
                    "STYLE:FAILED:{}".format(style_name),
                    "style failed {}/{}".format(style_index, style_count),
                    flush=True,
                )

    def _write_custom_style_log(self, message):
        """向 Monitor 输出自定义样式启动加载结果。"""
        self._protocol.write(message.encode("utf-8"))

    def _show_boot(self, progress, log, status, flush=False):
        """提交启动画面。

        CYD 无 PSRAM，全帧按 8 行条带逐条推屏，一次完整刷新约 2 秒。
        上游实现用 while is_rendering() 阻塞等待整帧完成，在条带模式下
        这条等待链会和渲染线程的「只处理 N 个区域」策略互相牵制，
        导致启动进度永久停在 94%（实测）。
        这里改为：提交后就返回，需要 flush 时只做少量协议轮询让通信
        不被饿死，画面由渲染线程和主循环自己补完。启动流程因此不会被
        显示进度阻塞。
        """
        if log and (not self._boot_logs or self._boot_logs[-1] != log):
            self._boot_logs.append(log)
            self._boot_logs = self._boot_logs[-4:]
        boot_snapshot = {
            "boot": {
                "progress": progress,
                "logs": self._boot_logs,
                "status": status,
                "wifi": self._boot_wifi_status(),
            }
        }
        self._renderer.request_render(boot_snapshot, force=True)
        if not flush:
            return
        # 只让出少量时间给通信与渲染线程，绝不等待整帧完成。
        for _ in range(BOOT_FLUSH_POLL_ROUNDS):
            self._pump_protocol()
            time.sleep_ms(BOOT_FLUSH_POLL_INTERVAL_MS)
    def show_application_error(self, error):
        """切换到错误页面，并把未处理异常的类型和信息直接显示到 LCD。"""
        error_type = type(error).__name__
        error_message = str(error) or "Unknown error"
        self._renderer.abort_render(release_snapshot=True)
        self._renderer.set_style("boot")
        self._boot_logs = [
            "APPLICATION ERROR",
            "TYPE:{}".format(error_type),
            "MESSAGE:",
            error_message,
        ]
        self._show_boot(
            100,
            None,
            "ERROR - CHECK LOG",
            flush=True,
        )

    def _wifi_connected(self):
        """返回 Wi-Fi 是否已连上（本地时钟 NTP 同步需要）。"""
        try:
            wifi = getattr(self._transport, "wifi", None)
            return bool(wifi is not None and wifi.is_connected())
        except Exception:
            return False

    def _boot_wifi_status(self):
        """返回系统启动页固定展示的 Wi-Fi 状态。"""
        transport = getattr(self, "_transport", None)
        provider = getattr(transport, "wifi_status", None)
        if not callable(provider):
            return {"enabled": False}
        try:
            return provider()
        except (OSError, RuntimeError, ValueError) as error:
            return {
                "enabled": True,
                "available": False,
                "connected": False,
                "error": str(error),
            }

    def _set_style_after_system_boot(self, style_name):
        """切换到目标样式。

        CYD 无 PSRAM，堆只有约 106KB，运行时常常只剩几百字节可用，
        而渲染一条 12 行条带就要 7680 字节连续内存。
        原实现"先加载新样式、成功后再释放旧样式"，加载瞬间新旧样式
        的实例、字形缓存、渲染缓冲要同时驻留，实测直接分配失败：
            LCD_STYLE_ERROR:memory allocation failed, allocating 15360 bytes
            RAM:ALLOC_BEFORE_GC=83584:FREE_BEFORE_GC=746
        改为"先释放旧样式 → gc → 再加载新样式"，把峰值压到最低。
        代价是切换瞬间屏幕可能短暂空白，但能保证切换成功。
        """
        current_style = self._renderer.style_name()
        if style_name == current_style:
            return False
        from styles.style_plugins import release_style, style_exists
        if not style_exists(style_name):
            raise ValueError("STYLE_NOT_FOUND:" + str(style_name))
        self._protocol.write(
            "CONFIG:LCD_STYLE_PREPARE:{}\n".format(style_name).encode("utf-8")
        )
        # 第一步：释放当前样式，让出内存。
        # 释放后渲染器持有的是已失效的样式引用，必须紧接着切换，
        # 中间不要插入渲染请求。
        if current_style and current_style != style_name:
            try:
                release_style(current_style)
            except Exception:
                pass
        # 第二步：彻底回收，把碎片合并成连续块。
        gc.collect()
        # 第三步：加载目标样式。
        changed = self._renderer.set_style(style_name)
        gc.collect()
        return changed or current_style != self._renderer.style_name()

    def _style_switch_candidates(self):
        """返回按键可循环切换的样式名称列表。"""
        try:
            from styles.style_plugins import style_catalog

            names = [
                item.get("name")
                for item in style_catalog()
                if isinstance(item, dict) and item.get("name") and not item.get("idle", False)
            ]
        except Exception:
            names = []
        if LCD_STYLE not in names:
            names.insert(0, LCD_STYLE)
        current_style = self._renderer.style_name()
        if current_style != "boot" and current_style not in names:
            names.insert(0, current_style)
        return tuple(name for name in names if name != "boot")

    def _neighbor_style_name(self, direction):
        """按方向返回当前样式在样式清单中的上一个或下一个名称。"""
        names = self._style_switch_candidates()
        if not names:
            return LCD_STYLE
        current_style = self._renderer.style_name()
        try:
            index = names.index(current_style)
        except ValueError:
            try:
                index = names.index(self._button_style_override)
            except ValueError:
                index = 0
        return names[(index + direction) % len(names)]

    def _apply_button_style(self, style_name, snapshot):
        """应用按键选择的样式，并强制下一帧完整刷新。"""
        if snapshot is None:
            self._protocol.write(b"BUTTON:LCD_STYLE_IGNORED:NO_SNAPSHOT\n")
            return False
        try:
            changed = self._set_style_after_system_boot(style_name)
        except (ImportError, MemoryError, TypeError, ValueError) as error:
            if isinstance(error, MemoryError):
                self._failed_custom_style = style_name
                gc.collect()
            self._protocol.write(
                "BUTTON:LCD_STYLE_ERROR:{}:{}\n".format(
                    style_name, error
                ).encode("utf-8")
            )
            return False
        self._button_style_override = self._renderer.style_name()
        self._rendering_version = -1
        self._renderer.request_render(snapshot or {}, force=True)
        if changed:
            self._emit_config_change(
                "lcd_style", self._renderer.style_name()
            )
        return True

    def _receiver_received_any(self):
        """是否已经收到过上位机数据（有活动就不打扰配网）。"""
        try:
            return self._receiver.last_update_ms() is not None
        except Exception:
            return False

    def _update_provisioning_portal(self):
        """无 WiFi 时启动配网门户；配网成功后重启设备。

        只在"确实没有可用 WiFi 连接"时启用，避免影响到已经连上
        控制中心的正常使用。门户占用 192.168.4.1 的 AP 接口。
        """
        if self._portal is not None:
            # 上位机一旦通过 USB 说话，立刻让出主循环并关掉热点。
            if (
                self._receiver_received_any()
                or self._monitor_connected
                or getattr(self, "_serial_bytes_seen", False)
            ):
                try:
                    self._portal.stop()
                except Exception:
                    pass
                self._portal = None
                self._protocol.write(b"WIFI:PORTAL_STOPPED\r\n")
                return
            try:
                if self._portal.update():
                    self._protocol.write(b"WIFI:PROVISIONED\r\n")
                    time.sleep_ms(300)
                    import machine

                    machine.reset()
                    return
            except Exception as error:
                detail = "{}:{}".format(type(error).__name__, error)
                print("PORTAL:CALL_FAIL:" + detail)
                self._protocol.write(
                    "WIFI:PORTAL_ERROR:{}\r\n".format(detail).encode("utf-8")
                )
            return

        if self._portal_checked or PORTAL_DELAY_MS <= 0:
            # 默认不自动配网：CYD 上 WiFi 扫描会阻塞数秒，影响正常通信。
            return
        now = time.ticks_ms()
        if time.ticks_diff(now, self._portal_deadline_ms) < 0:
            return
        self._portal_checked = True

        transport = self._transport
        if transport is None or getattr(transport, "wifi", None) is None:
            return
        if transport.wifi.is_connected():
            return
        # 曾配置过 SSID 只有在「确实连得上」时才跳过配网；
        # 若只是留了一个连不上的旧记录，仍然允许用户重新配网，
        # 否则设备会卡在错误凭据上，永远无法通过热点修改。
        # 有 SSID 记录但一直连不上时，仍然允许用户开热点重新配网。
        configured_ssid = getattr(transport.wifi, "_ssid", None)
        if configured_ssid and self._wifi_ever_connected:
            return
        # 上位机正通过 USB 连着时不要开热点：USB 是主通道，
        # 开 AP 会白白占用主循环并可能干扰串口数据流。
        if self._monitor_connected:
            return
        if self._receiver_received_any():
            return
        try:
            from net.portal import ProvisioningPortal

            portal = ProvisioningPortal(transport.wifi)
            started_ok = portal.start()
            if started_ok:
                self._portal = portal
                self._protocol.write(b"WIFI:PORTAL_STARTED\r\n")
                self._show_boot(
                    100, "WIFI:SETUP", "join SpectraDeck-Setup", flush=True
                )
        except Exception as error:
            self._protocol.write(
                "WIFI:PORTAL_INIT_FAILED:{}\r\n".format(error).encode("utf-8")
            )

    def system_menu_active(self):
        """CYD 版没有系统菜单，恒为 False。"""
        return False

    def open_system_menu(self):
        """CYD 版无系统菜单，调用为空操作。"""
        return

    def handle_system_menu_event(self, action, event_type, snapshot):
        """CYD 版无系统菜单，事件直接忽略。"""
        return


    def _handle_button_actions(self, actions, snapshot):
        """CYD 版无按键快捷操作，调用为空操作。"""
        del actions, snapshot

    def notify_style_button_event(self, button, event_type, snapshot):
        """向当前主题透传按键事件，并在主题消费事件后请求完整刷新。"""
        try:
            handled = self._renderer.dispatch_button_event(
                button, event_type, snapshot
            )
        except Exception as error:
            # 自定义主题监听器异常不能阻断按键默认命令和设备通信主循环。
            self._protocol.write(
                "BUTTON:STYLE_EVENT_ERROR:{}:{}:{}\n".format(
                    button, event_type, error
                ).encode("utf-8")
            )
            return False
        if handled:
            self._rendering_version = -1
            self._renderer.request_render(snapshot or {}, force=True)
        return handled

    def _emit_config_change(self, key, value):
        """通过通用 configChange 事件向 Monitor 同步配置变化。"""
        payload = json.dumps({"key": key, "value": value})
        self._protocol.write(
            "configChange:{}\n".format(payload).encode("utf-8")
        )

    def show_button_mode(self, label, snapshot):
        """显示功能键刚切换到的按键命令模式。"""
        self._show_button_hint(t('hint.mode').format(label), snapshot)

    def execute_style_command(self, direction, snapshot):
        """执行样式方向命令并显示切换结果。"""
        self._apply_button_style(
            self._neighbor_style_name(direction), snapshot
        )
        self._show_button_hint(
            t('hint.previous') if direction < 0 else t('hint.next'), snapshot
        )

    def execute_brightness_command(self, direction, snapshot):
        """按一个百分点步长调节本机背光，并记录待同步状态。"""
        current = self._renderer.backlight_brightness()
        brightness = max(1, min(100, int(current) + direction))
        self._set_button_brightness(brightness)
        self._show_button_hint(t("hint.brightness").format(brightness), snapshot)

    def _set_button_brightness(self, brightness):
        """设置本机亮度并标记待同步值，不绘制快捷提示。"""
        changed = self._renderer.set_backlight_brightness(brightness)
        self._button_brightness_override = brightness
        if changed:
            self._button_brightness_dirty = True
    def _set_button_rotation(self, rotation):
        """应用旋转并在值变化时同步配置。"""
        changed = self._renderer.set_rotation(rotation)
        self._button_rotation_override = rotation
        if changed:
            self._emit_config_change("screen_rotation", rotation)

    def _set_button_network_unit(self, unit):
        """应用网络单位并避免重复配置通知。"""
        current = self._button_network_unit_override or self._last_display_network_unit or "MB"
        self._button_network_unit_override = unit
        if unit != current:
            self._emit_config_change("network_unit", unit)

    def commit_brightness_command(self):
        """在亮度按键释放后向 Monitor 同步一次最终亮度。"""
        if not self._button_brightness_dirty:
            return
        self._button_brightness_dirty = False
        self._emit_config_change(
            "lcd_brightness", self._renderer.backlight_brightness()
        )

    def execute_rotation_command(self, direction, snapshot):
        """上一键选择零度，下一键选择一百八十度。"""
        rotation = 0 if direction < 0 else 180
        self._set_button_rotation(rotation)
        self._show_button_hint(t("hint.rotation").format(rotation), snapshot)

    def execute_network_unit_command(self, direction, snapshot):
        """上一键选择 MB，下一键选择 Mbps 网络速率单位。"""
        unit = "MB" if direction < 0 else "Mbps"
        self._set_button_network_unit(unit)
        self._show_button_hint(t("hint.unit").format(unit), snapshot)

    def _show_button_hint(self, label, snapshot):
        """提交带按键名称的快照，并从本次按下起显示一秒。"""
        self._button_hint_snapshot = dict(snapshot or {})
        self._button_hint_label = label
        self._button_hint_until_ms = time.ticks_add(time.ticks_ms(), 1000)
        self._renderer.request_render(
            self._with_button_hint(snapshot), force=True
        )

    def _with_button_hint(self, snapshot):
        """为当前页面补充设备状态、按键配置覆盖和有效期内的提示。"""
        # 待机页的所有渲染入口都必须使用设备实时 Wi-Fi 状态。主循环除整秒
        # 待机刷新外还会提交普通快照；若直接使用上位机中的旧状态，两种快照
        # 会交替覆盖右上角连接标识，造成实际已连接却反复显示未连接。
        source_snapshot = (
            self._idle_snapshot(snapshot)
            if self._idle_active
            else snapshot
        )
        hint_snapshot = dict(source_snapshot or {})
        display = dict(hint_snapshot.get("display") or {})
        if self._button_network_unit_override is not None:
            display["network_unit"] = self._button_network_unit_override
        if display:
            hint_snapshot["display"] = display
        if self._button_hint_until_ms is not None and self._button_hint_label:
            hint_snapshot["button_hint"] = self._button_hint_label
        return hint_snapshot

    def _clear_button_hint_if_due(self, now, snapshot):
        """按键提示到期后重绘原始快照并清除提示状态。"""
        deadline = self._button_hint_until_ms
        if deadline is None or time.ticks_diff(now, deadline) < 0:
            return False
        restore_snapshot = snapshot
        if restore_snapshot is None:
            restore_snapshot = self._button_hint_snapshot
        self._button_hint_until_ms = None
        self._button_hint_snapshot = None
        self._button_hint_label = None
        self._renderer.request_render(
            self._with_button_hint(restore_snapshot), force=True
        )
        return True

    def _update_renderer_with_fallback(self, snapshot, receiver_busy=False):
        """按板型预算刷新区域，并在可恢复的渲染异常时降级。"""
        try:
            # 半包接收期间仍允许推进一个区域，避免残留半包长期饿死渲染；
            # 正常空闲时 ESP32-S3 使用软时间预算批量刷新以缩短整帧墙钟时间。
            max_regions = 1 if receiver_busy else getattr(
                self, "_render_max_regions", 1
            )
            time_budget_us = None if receiver_busy else getattr(
                self, "_render_time_budget_us", None
            )
            if time_budget_us is None:
                return self._renderer.update_pending(max_regions=max_regions)
            return self._renderer.update_pending(
                max_regions=max_regions,
                time_budget_us=time_budget_us,
            )
        except MemoryError as error:
            failed_style = self._renderer.style_name()
            self._protocol.write(
                "MEMORY:RENDER_RECOVERY:{}:{}\n".format(
                    failed_style, error,
                ).encode("utf-8")
            )
            # 放弃当前复杂帧，先释放其快照、脏区和字形缓存；显示启动页虽会
            # 变慢，但可继续处理 USB 数据，避免直接触发整机硬复位。
            self._renderer.abort_render(release_snapshot=True)
            gc.collect()
            self._renderer.set_style("boot")
            self._boot_logs = ["MEMORY:RECOVERED", "STYLE:{}".format(failed_style)]
            self._show_boot(100, None, "freeing memory...", flush=False)
            self._rendering_version = -1
            return False
        except ValueError as error:
            if (
                str(error) != CANVAS_CAPACITY_ERROR
                or self._renderer.style_type() != "custom"
            ):
                raise
            failed_style = self._renderer.style_name()
            self._failed_custom_style = failed_style
            self._protocol.write(
                "CUSTOM_STYLE:RENDER_FAILED:{}:{}\n".format(
                    failed_style, error,
                ).encode("utf-8")
            )
            self._renderer.set_style("default")
            self._renderer.request_render(snapshot, force=True)
            self._protocol.write(
                "CONFIG:LCD_STYLE_FALLBACK:{}:default\n".format(
                    failed_style,
                ).encode("utf-8")
            )
            return False

    def _write_render_profile_if_needed(self, render_completed):
        """在开发模式帧完成后发送一次渲染性能事件。"""
        if render_completed:
            canvas_us, lcd_us, region_count = self._renderer.last_profile()
            if canvas_us > STYLE_FRAME_WARNING_MS * 1000:
                self._protocol.write(
                    (
                        "WARNING:STYLE_FRAME_SLOW:STYLE={}:ELAPSED={}MS:"
                        "THRESHOLD={}MS\n"
                    ).format(
                        self._renderer.style_name(),
                        (canvas_us + 999) // 1000,
                        STYLE_FRAME_WARNING_MS,
                    ).encode("utf-8")
                )
        # system_boot 等待页使用尚未打开的应用 CDC；此时若发送帧完成
        # ACK，CDC 写缓冲会持续返回零并阻塞主循环。仅在 Monitor 已
        # 恢复连接后发送渲染性能信息，等待动画本身仍可正常推进。
        if (
            not render_completed
            or not self._monitor_connected
            or not self._dev_mode
        ):
            return
        canvas_us, lcd_us, region_count = self._renderer.last_profile()
        profile = self._renderer.last_detailed_profile()
        completed_version = self._renderer.last_completed_version()
        if completed_version is None:
            completed_version = self._rendering_version
        memory_used, memory_total = memory_usage()
        response = (
            "ACK:LCD_FRAME:{}:TOTAL={}MS:CANVAS={}US:LCD={}US:"
            "VIEW={}US:BUFFER={}US:GC={}US:SCHEDULE={}US:"
            "SLOWEST_REGION={}US:"
            "REGIONS={}:MEMORY_USED={}:MEMORY_TOTAL={}:"
            "CANVAS_BACKEND={}:PROTOCOL_BACKEND={}:LCD_BACKEND={}:"
            "RENDER_MODE={}:FRAME_POLICY={}:DROPPED_FRAMES={}\n"
        ).format(
            completed_version,
            self._renderer.last_render_ms(),
            canvas_us,
            lcd_us,
            profile["view_us"],
            profile["buffer_us"],
            profile["gc_us"],
            profile["schedule_us"],
            profile["slowest_region_us"],
            region_count,
            memory_used,
            memory_total,
            self._renderer.canvas_backend().upper(),
            self._protocol.protocol_backend(),
            self._lcd.transfer_backend_name().upper(),
            "THREAD" if self._renderer.threaded() else "SYNC",
            self._renderer.frame_policy().upper(),
            self._renderer.dropped_frames(),
        )
        self._protocol.write(response.encode())

    def _collect_garbage_if_safe(self, now):
        """仅在低内存或连接空闲时执行全堆垃圾回收。"""
        if time.ticks_diff(now, self._next_gc) < 0:
            return False
        if self._renderer.is_rendering():
            return False
        until_clock_ms = time.ticks_diff(self._next_clock_render, now)
        if until_clock_ms <= GC_CLOCK_GUARD_MS:
            return False
        # ESP32-S3 的 MicroPython 堆会扩展到 PSRAM。即使垃圾很少，全堆标记与
        # 清扫仍可能持续数秒；数据流活跃且内存充足时不得按固定周期扫描全堆。
        # 只推进下一次水位检查，不改变低内存时由 MicroPython 分配器兜底回收的
        # 语义。断开 Monitor 后则允许主动整理，避免长期待机积累碎片。
        if (
            getattr(self, "_monitor_connected", False)
            and gc.mem_free() >= GC_MIN_FREE_BYTES
        ):
            self._next_gc = time.ticks_add(now, GC_MIN_INTERVAL_MS)
            return False
        gc_started = time.ticks_us()
        gc.collect()
        gc_us = time.ticks_diff(time.ticks_us(), gc_started)
        record_gc_us = getattr(self._renderer, "record_gc_us", None)
        if callable(record_gc_us):
            record_gc_us(gc_us)
        self._next_gc = time.ticks_add(
            time.ticks_ms(), GC_MIN_INTERVAL_MS
        )
        return True

    def _monitor_timed_out(self, now):
        """按 Monitor 实际 JSON 发送间隔判断是否已连续多个周期没有有效消息。"""
        if not self._monitor_connected:
            return False
        last_message_ms = self._protocol.last_message_ms()
        if last_message_ms is None:
            return False
        return (
            time.ticks_diff(now, last_message_ms)
            >= self._monitor_interval_ms * MONITOR_TIMEOUT_INTERVALS
        )

    def _idle_due(self, now):
        """判断最近一次 JSON 或启动等待是否达到待机阈值。"""
        if not self._idle_enabled:
            return False
        last_update_ms = self._cache.last_update_ms()
        baseline_ms = last_update_ms if last_update_ms is not None else self._idle_wait_started_ms
        return time.ticks_diff(now, baseline_ms) >= self._idle_timeout_ms

    def _enter_idle(self, snapshot):
        """切换到配置的待机样式，并保留最后一次时间快照。"""
        self._renderer.set_style(self._idle_style)
        self._idle_active = True
        self._rendering_version = -1
        self._renderer.request_render(self._idle_snapshot(snapshot), force=True)
        self._protocol.write(
            "CONFIG:LCD_IDLE:{}:{}MS\n".format(
                self._idle_style, self._idle_timeout_ms
            ).encode("utf-8")
        )

    def _idle_snapshot(self, snapshot):
        """为待机样式补齐 Wi-Fi 与时间字段。

        待机页的时间优先用上位机快照里的 timestamp；设备没有收到数据时
        回落到本地时钟（NTP 同步过才有值）。两者都没有则显示等待提示。
        """
        idle_snapshot = dict(snapshot or {})
        idle_snapshot["wifi"] = self._boot_wifi_status()
        if not idle_snapshot.get("timestamp"):
            local_time = self._local_clock.timestamp()
            if local_time:
                # 待机样式按 ISO-8601 解析，这里补成同格式。
                idle_snapshot["timestamp"] = local_time.replace(" ", "T")
        return idle_snapshot

    def _return_to_waiting_page(self):
        """切换到系统启动等待页，并保留现有 USB CDC 等待主机重连。"""
        self._monitor_connected = False
        self._idle_active = False
        self._idle_wait_started_ms = time.ticks_ms()
        # 旧按键提示到期后会重新提交其快照，必须同时取消，避免覆盖等待页。
        self._button_hint_until_ms = None
        self._button_hint_snapshot = None
        self._button_hint_label = None
        self._cache.clear()
        self._renderer.set_style("boot")
        self._rendering_version = -1
        self._boot_frame = 0
        self._boot_logs = ["MONITOR:TIMEOUT", "USB:CDC:WAITING"]
        self._show_boot(
            100,
            "SYSTEM_BOOT:WAITING_MONITOR",
            "waiting connecting ....",
            flush=True,
        )
        # Monitor 进程退出只会结束主机侧会话，ESP32-S3 内置 USB 控制台仍然
        # 保持可用；继续轮询原协议即可在 Monitor 重启后自动恢复。
        self._next_boot_animation = time.ticks_ms()

    def run(self):
        """持续推进各组件，每轮均在有限时间内返回。"""
        # [TRACE] 用 print 输出（MARK 已验证 print 在自动执行时有效）。
        memory_used, memory_total = memory_usage()
        self._protocol.write(
            "BOOT:MEMORY:USED={}:TOTAL={}\n".format(
                memory_used, memory_total
            ).encode()
        )
        self._show_boot(
            97,
            "BOOT:MEMORY:USED={}:TOTAL={}".format(memory_used, memory_total),
            "loading...",
            flush=True,
        )
        self._protocol.write(b"BOOT:ESP32_S3_LCD_READY\n")
        self._show_boot(
            100,
            "BOOT:ESP32_S3_LCD_READY",
            "waiting connecting ....",
            flush=True,
        )
        while True:
            # 推进 Wi-Fi 状态机（与通道选择解耦，避免阻塞 protocol.write）。
            try:
                self._transport.update_networks()
            except Exception as error:
                print("NET:UPDATE_FAIL:{}:{}".format(type(error).__name__, error))
            if not self._wifi_ever_connected:
                try:
                    if self._wifi_connected():
                        self._wifi_ever_connected = True
                except Exception:
                    pass
            self._update_provisioning_portal()
            # 待机页没有上位机时间戳时，用本地时钟（NTP）兜底。
            try:
                self._local_clock.update(self._wifi_connected())
            except Exception:
                pass
            # 注意：门户激活时也不能 continue 跳过下面的接收逻辑，
            # 否则上位机通过 UART 下发的数据永远读不到（表现为"等待设备响应超时"）。
            # 这里只降低渲染优先级，通信始终优先。
            portal_holds_render = self._portal is not None
            received_json = self._receiver.update()
            # 门户让路：只要上位机发过任何字节就记下，避免门户拖慢主循环
            # 导致帧收不全、永远解析不出快照，进而门户永不关闭的死锁。
            if not self._serial_bytes_seen:
                try:
                    if getattr(self._protocol, "bytes_received", 0) > 0:
                        self._serial_bytes_seen = True
                except Exception:
                    pass
            if self._sdk_bootloader is not None:
                self._sdk_bootloader.process(
                    renderer=self._renderer,
                    transport=self._transport,
                    led=self._led,
                )
            if received_json:
                self._idle_active = False
            self._led.update()
            now = time.ticks_ms()
            # 禁止待机只关闭待机样式，不应让通信中断后仍显示失效的监控数据。
            # 在读取本轮快照及接收忙状态判断之前清理，避免旧快照再次覆盖等待页，
            # 也防止残留半帧或未完成的渲染长期阻止页面切换。
            if not self.system_menu_active() and not self._idle_enabled and self._monitor_timed_out(now):
                self._return_to_waiting_page()
            snapshot, version = self._cache.latest()
            idle_refresh_due = (
                time.ticks_diff(now, self._next_clock_render) >= 0
            )
            # 纯显示设备：不扫描物理按键，也不产生任何快捷操作。
            if portal_holds_render:
                # 配网期间跳过渲染（40 条带刷屏会饿死 HTTP），但接收照常。
                if received_json:
                    self._collect_garbage_if_safe(now)
                time.sleep_ms(2)
                continue
            if self.system_menu_active():
                # 菜单独占显示期间仍推进通信、LED、渲染和垃圾回收；最新配置
                # 保存在快照缓存中，退出后由原有配置仲裁逻辑统一应用。
                render_completed = self._update_renderer_with_fallback(snapshot or {})
                if render_completed:
                    self._collect_garbage_if_safe(time.ticks_ms())
                self._write_render_profile_if_needed(render_completed)
                time.sleep_ms(1)
                continue
            snapshot, version = self._cache.latest()
            self._apply_display_locale(snapshot)
            self._clear_button_hint_if_due(now, snapshot)
            # 遗留半包可能使接收器持续忙碌，因此待机判断必须先于忙状态短路。
            if (
                not self._idle_active
                # [FIX] 不再要求渲染器空闲：boot 动画会让它长期为 True
                and self._idle_due(now)
            ):
                try:
                    self._enter_idle(snapshot)
                except (ImportError, MemoryError, TypeError, ValueError) as error:
                    self._protocol.write(
                        "CONFIG:LCD_IDLE_ERROR:{}:{}\n".format(
                            self._idle_style, error
                        ).encode("utf-8")
                    )
            if (
                self._idle_active
                # 去掉 snapshot is not None 限制：无上位机数据时，
                # 待机页用本地时钟（NTP）继续走秒。
                and not self._renderer.is_rendering()
                and idle_refresh_due
            ):
                self._renderer.request_render(
                    self._with_button_hint(self._idle_snapshot(snapshot)),
                    force=False,
                )
                self._rendering_version = version
                self._next_clock_render = self._cache.next_refresh_ms(
                    CLOCK_REFRESH_INTERVAL_MS, now
                )
            if self._receiver.is_busy():
                # 独立 C 任务已持续收取并组帧，Python 繁忙时每轮仍可推进
                # 一个 LCD 区域；完整帧队列超过阈值后由 USB NAK 自动背压。
                if self._renderer.is_rendering():
                    render_completed = self._update_renderer_with_fallback(
                        snapshot or {}, receiver_busy=True
                    )
                    self._write_render_profile_if_needed(render_completed)
                time.sleep_ms(0)
                continue
            has_new_snapshot = version != self._rendering_version
            if (
                snapshot is None
                and not self._idle_active
                and not self._renderer.is_rendering()
                and time.ticks_diff(now, self._next_boot_animation) >= 0
            ):
                dots = "." * (self._boot_frame % 4 + 1)
                self._show_boot(
                    100,
                    "BOOT:ESP32_S3_LCD_READY",
                    "waiting connecting " + dots,
                )
                self._boot_frame += 1
                # boot 页整帧渲染约 1-2 秒，250ms 的动画间隔会让请求持续堆积。
                # 改为 1 秒，既保留"点号"呼吸感，又不占满渲染队列。
                self._next_boot_animation = time.ticks_add(now, 1000)
            renderer_busy = self._renderer.is_rendering()
            accepts_queued_frame = self._renderer.accepts_while_rendering()
            if (
                snapshot is not None
                and (not renderer_busy or accepts_queued_frame)
                and (has_new_snapshot or idle_refresh_due)
            ):
                display = snapshot.get("display", {}) if snapshot else {}
                self._dev_mode = bool(display.get("dev"))
                # 此协议字段沿用旧名称，Monitor 实际下发的是 JSON 发送间隔，
                # 包含 ACK 自适应调整；各数据采集任务的周期不参与通信超时计算。
                requested_send_interval_ms = display.get(
                    "collection_interval_ms", self._monitor_interval_ms
                )
                try:
                    requested_send_interval_ms = int(requested_send_interval_ms)
                except (TypeError, ValueError):
                    requested_send_interval_ms = self._monitor_interval_ms
                # 与 Monitor 的自适应发送下限保持一致，避免异常快照把断线判定
                # 周期压缩到 300ms 以下并造成不必要的会话抖动。
                self._monitor_interval_ms = max(300, requested_send_interval_ms)
                self._monitor_connected = True
                self._idle_enabled = bool(display.get("idle_enabled", True))
                self._idle_style = str(display.get("idle_style", self._idle_style) or "idle")
                try:
                    idle_timeout = int(display.get("idle_timeout", self._idle_timeout_ms // 1000))
                except (TypeError, ValueError):
                    idle_timeout = 30
                self._idle_timeout_ms = max(1, idle_timeout) * 1000
                requested_rotation = display.get("rotation", 0)
                try:
                    requested_rotation = int(requested_rotation)
                except (TypeError, ValueError):
                    requested_rotation = 0
                if self._button_rotation_override is not None:
                    if requested_rotation == self._button_rotation_override:
                        self._button_rotation_override = None
                    elif (
                        self._last_display_rotation is not None
                        and requested_rotation != self._last_display_rotation
                    ):
                        self._button_rotation_override = None
                self._last_display_rotation = requested_rotation
                requested_rotation = (
                    self._button_rotation_override
                    if self._button_rotation_override is not None
                    else requested_rotation
                )
                display_style = display.get("style", LCD_STYLE)
                if display_style != self._last_display_style:
                    self._button_style_override = None
                    self._last_display_style = display_style
                requested_style = (
                    self._idle_style
                    if self._idle_active
                    else self._button_style_override or display_style
                )
                # if requested_style == self._failed_custom_style:
                #     requested_style = "default"
                # elif self._failed_custom_style is not None:
                #     # 用户切换到其他样式后允许未来再次尝试已修复的同名样式。
                #     self._failed_custom_style = None
                requested_brightness = display.get("brightness", 100)
                try:
                    requested_brightness = int(requested_brightness)
                except (TypeError, ValueError):
                    requested_brightness = 100
                if self._button_brightness_override is not None:
                    if requested_brightness == self._button_brightness_override:
                        self._button_brightness_override = None
                    elif (
                        self._last_display_brightness is not None
                        and requested_brightness != self._last_display_brightness
                    ):
                        self._button_brightness_override = None
                self._last_display_brightness = requested_brightness
                requested_brightness = (
                    self._button_brightness_override
                    if self._button_brightness_override is not None
                    else requested_brightness
                )
                requested_network_unit = display.get("network_unit", "MB")
                if requested_network_unit not in ("MB", "Mbps"):
                    requested_network_unit = "MB"
                if self._button_network_unit_override is not None:
                    if requested_network_unit == self._button_network_unit_override:
                        self._button_network_unit_override = None
                    elif (
                        self._last_display_network_unit is not None
                        and requested_network_unit != self._last_display_network_unit
                    ):
                        self._button_network_unit_override = None
                self._last_display_network_unit = requested_network_unit
                if self._renderer.set_backlight_brightness(requested_brightness):
                    self._protocol.write(
                        "CONFIG:LCD_BRIGHTNESS:{}\n".format(
                            self._renderer.backlight_brightness()
                        ).encode()
                    )
                try:
                    if self._set_style_after_system_boot(requested_style):
                        self._protocol.write(
                            "CONFIG:LCD_STYLE:{}\n".format(
                                self._renderer.style_name()
                            ).encode()
                        )
                except (ImportError, MemoryError, TypeError, ValueError) as error:
                    if isinstance(error, MemoryError):
                        # DashboardRenderer 已尽力恢复启动页；本轮跳过复杂样式，
                        # 后续快照将回退默认样式，不让异常进入顶层硬复位策略。
                        self._failed_custom_style = requested_style
                        ram_status = collect_memory_error_ram_status()
                        self._protocol.write(
                            (
                                "CONFIG:LCD_STYLE_ERROR:{}:{}:"
                                "RAM:ALLOC_BEFORE_GC={}:FREE_BEFORE_GC={}:"
                                "FREE_AFTER_GC={}:TOTAL={}\n"
                            ).format(
                                requested_style,
                                error,
                                ram_status[0],
                                ram_status[1],
                                ram_status[2],
                                ram_status[3],
                            ).encode("utf-8")
                        )
                    else:
                        self._protocol.write(
                            "CONFIG:LCD_STYLE_ERROR:{}:{}\n".format(
                                requested_style, error
                            ).encode("utf-8")
                        )
                if self._renderer.set_rotation(requested_rotation):
                    self._protocol.write(
                        "CONFIG:SCREEN_ROTATION:{}\n".format(
                            self._renderer.rotation()
                        ).encode()
                    )
                # 样式加载可能持续较长时间，实际提交渲染前重新推进本地时间，
                # 避免把配置阶段开始时已经过期的秒数画到屏幕上。
                snapshot, version = self._cache.latest()
                self._renderer.request_render(
                    self._with_button_hint(snapshot),
                    force=False,
                    frame_version=version,
                )
                self._rendering_version = version
                refresh_now = time.ticks_ms()
                self._next_clock_render = self._cache.next_refresh_ms(
                    CLOCK_REFRESH_INTERVAL_MS, refresh_now
                )
            # 在软时间预算内批量刷新，兼顾通信轮询及时性和整帧完成时间。
            render_completed = self._update_renderer_with_fallback(snapshot or {})
            if render_completed:
                self._collect_garbage_if_safe(time.ticks_ms())
            self._write_render_profile_if_needed(render_completed)
            time.sleep_ms(1)


def _prewarm_wifi(enabled):
    """在 LCD 占用内部内存之前先激活 WiFi，避免驱动拿不到 DMA 缓冲。

    无 PSRAM 的板子（CYD28 / 4MB）上这是必需的：WiFi 初始化会申请固定的
    RX/TX 缓冲，晚于 LCD 申请就会失败并打印
    "Expected to init 10 rx buffer, actual is 0"。失败也不阻断启动。
    """
    if not enabled:
        return
    try:
        import gc
        import network

        gc.collect()
        station = network.WLAN(network.STA_IF)
        station.active(True)
        # 让驱动把缓冲区一次性拿满，之后 TransportManager 复用同一实例即可。
        time.sleep_ms(50)
        gc.collect()
    except Exception as error:
        print("WIFI:PREWARM_FAILED:{}".format(error))


def main():
    """创建可竞争的 USB/Wi-Fi 传输通道，再启动硬件应用。"""
    protocol = None
    application = None
    try:
        from upgrade_manager import UpgradeManager
        from command.sdk_bootloader import SdkBootloaderController

        from config import (
            BOARD_MODEL,
            WIFI_DISCOVERY_ANNOUNCEMENT_ENABLED,
            WIFI_DISCOVERY_INTERVAL_MS,
            WIFI_DISCOVERY_MULTICAST_GROUP,
            WIFI_DISCOVERY_PORT,
            WIFI_ENABLED,
            WEBSOCKET_PATH,
            WEBSOCKET_PORT,
        )
        from device_identity import device_uuid
        from net import TransportManager
        # CYD 版：无 USB 设备栈，数据通道固定走 UART0 内置控制台。
        # 上游 usb_transport 会连带导入 usb/ 整个包（约 116KB 源码 / 几十 KB 堆），
        # 在无 PSRAM 的板子上纯属浪费，这里直接构造控制台流。
        from usb.console import Esp32S3ConsoleStream as _ConsoleStream
        from config import USB_SESSION_TIMEOUT_MS as _USB_TIMEOUT_MS

        def create_usb_stream():
            """返回内置 UART 控制台数据流（CYD 版无独立 CDC）。"""
            return _ConsoleStream(session_timeout_ms=_USB_TIMEOUT_MS)

        # 无 PSRAM 的板子（CYD28）：WiFi 驱动启动要一块内部 DMA 连续内存，
        # 而 LCD 初始化会先吃掉这块。所以必须在 LCD 之前先把网卡激活。
        # 预热在 SDK 侧降低 WiFi 缓冲后才启用（见 sdkconfig.cyd28）。
        transport = TransportManager(
            usb_stream=create_usb_stream(),
            wifi_enabled=WIFI_ENABLED,
            websocket_port=WEBSOCKET_PORT,
            websocket_path=WEBSOCKET_PATH,
            discovery_enabled=WIFI_DISCOVERY_ANNOUNCEMENT_ENABLED,
            discovery_port=WIFI_DISCOVERY_PORT,
            discovery_group=WIFI_DISCOVERY_MULTICAST_GROUP,
            discovery_interval_ms=WIFI_DISCOVERY_INTERVAL_MS,
            device_id=device_uuid(),
            board_model=BOARD_MODEL,
        )
        protocol = JsonProtocol(stream=transport)
        sdk_bootloader = SdkBootloaderController()
        application = Application(
            protocol,
            transport=transport,
            sdk_bootloader=sdk_bootloader,
        )
        protocol.set_command_services({
            "transport": transport,
            "wifi": transport.wifi,
            "led": application._led,
            "sdk_bootloader": sdk_bootloader,
        })
        protocol._upgrade_manager = UpgradeManager(protocol.write_upgrade_response)
        application.run()
    except Exception as error:
        message = "FATAL:{}:{}\n".format(type(error).__name__, error)
        if protocol is not None:
            protocol.write(message.encode("utf-8"))
        else:
            print(message)
        try:
            sys.print_exception(error)
        except AttributeError:
            pass
        if application is not None:
            try:
                application.show_application_error(error)
            except Exception as display_error:
                display_message = "ERROR:LCD_ERROR_PAGE_FAILED:{}:{}\n".format(
                    type(display_error).__name__, display_error
                )
                if protocol is not None:
                    protocol.write(display_message.encode("utf-8"))
                else:
                    print(display_message)
        if should_restart_after_fatal(error):
            # 内存耗尽或脏矩形容量配置错误均无法由当前渲染循环自行恢复。
            # 先给独立 CDC 留出发送 FATAL 的时间，再硬复位重建堆。
            time.sleep_ms(300)
            import machine

            machine.reset()
        while True:
            time.sleep_ms(1000)
            if protocol is not None:
                protocol.write(message.encode("utf-8"))


if __name__ == "__main__":
    main()
