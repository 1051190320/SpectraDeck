"""实现 USB 优先的多传输选择、抢占以及断线恢复。"""

from net.usb_cdc import UsbCdcTransport


class TransportManager:
    """统一管理 USB CDC 与 Wi-Fi WebSocket，并始终优先使用 USB。"""

    def __init__(
        self,
        usb_stream=None,
        wifi_enabled=True,
        websocket_port=8765,
        websocket_path="/pv1",
        discovery_enabled=True,
        discovery_port=37856,
        discovery_group="239.255.77.77",
        discovery_interval_ms=2000,
        device_id="",
        board_model="ESP32-S3",
    ):
        """根据开关创建 USB 和可选 Wi-Fi 候选传输策略。"""
        self.wifi_enabled = bool(wifi_enabled)
        self.wifi = None
        self._usb_transport = None
        self._wifi_transport = None
        self._discovery_announcer = None
        self._strategies = []
        if usb_stream is not None:
            self._usb_transport = UsbCdcTransport(usb_stream)
            self._strategies.append(self._usb_transport)
        if self.wifi_enabled:
            # 无 PSRAM 的板子（CYD28）上 WiFi 驱动可能拿不到连续内部 RAM，
            # 此时网卡初始化会抛 OSError/MemoryError。降级为"仅 USB"继续启动，
            # 不要把整台设备拖进重启循环。
            try:
                self._start_wifi(
                    websocket_port, websocket_path, discovery_enabled,
                    discovery_port, discovery_group, discovery_interval_ms,
                    device_id, board_model,
                )
            except Exception as error:
                self.wifi_enabled = False
                self.wifi = None
                self._wifi_transport = None
                print("WIFI:INIT_FAILED:{}".format(error))
        self._active = None
        self._response_target = None

    def _start_wifi(self, websocket_port, websocket_path, discovery_enabled,
                    discovery_port, discovery_group, discovery_interval_ms,
                    device_id, board_model):
        """初始化网卡、WebSocket 与 UDP 发现；失败由调用方降级处理。"""
        if True:
            from net.websocket import WebSocketTransport
            from net.wifi import WifiManager
            from net.discovery import UdpDiscoveryAnnouncer

            self.wifi = WifiManager()
            self._wifi_transport = WebSocketTransport(
                self.wifi,
                port=websocket_port,
                path=websocket_path,
            )
            self._strategies.append(self._wifi_transport)
            if discovery_enabled:
                self._discovery_announcer = UdpDiscoveryAnnouncer(
                    self.wifi,
                    websocket_port,
                    websocket_path,
                    device_id=device_id,
                    board_model=board_model,
                    discovery_port=discovery_port,
                    multicast_group=discovery_group,
                    interval_ms=discovery_interval_ms,
                )

    def _update_selection(self):
        """处理通道选择。

        注意：这个方法会被 write() 和 available() 每次调用，必须轻量。

        关键约束：USB 和 WiFi 可能同时有数据。原实现只要 USB 连着就
        独占 _active，导致 WebSocket 收到的帧永远没人读——表现就是
        "WiFi 连上了但设备不回 PONG、上位机判定未发现设备"。
        这里改为：USB 优先，但 USB 暂时没数据时让给 WiFi 读。
        """
        discovery_announcer = getattr(self, "_discovery_announcer", None)
        if discovery_announcer is not None:
            discovery_announcer.update()
        if self._usb_transport is not None:
            self._usb_transport.update()
            if self._usb_transport.is_connected():
                # USB 在线：优先用它，但如果它此刻没有待读数据，
                # 且 WiFi 侧有数据，则临时让 WiFi 读，避免饿死另一条通道。
                if self._usb_transport.available():
                    self._active = self._usb_transport
                    return
                wifi = self._wifi_transport
                if wifi is not None and wifi.is_connected() and wifi.available():
                    self._active = wifi
                    return
                # 两边都没数据：保持 USB 作为写通道。
                self._active = self._usb_transport
                return

        if self._active is not None and not self._active.is_connected():
            self._active = None

        if self._active is None:
            for strategy in self._strategies:
                if strategy.is_connected():
                    self._active = strategy
                    break
    def update_networks(self):
        """推进 Wi-Fi 状态机与 WebSocket 会话，由主循环每轮调用。

        与 _update_selection 分离：这里允许做耗时操作，
        但不会被 protocol.write() 触发。
        """
        if self._wifi_transport is not None:
            self._wifi_transport.update()

    def available(self):
        """返回可读取字节数。

        关键：不能只看 _active。USB 在线时 _active 常常是 USB，
        但数据可能在 WiFi 侧（上位机走 WebSocket 发来的 PV1 帧）。
        这里改为「谁有数据就用谁」，保证两条通道都不会被饿死。
        """
        self._update_selection()
        if self._active is not None:
            # 传输实现若缺少 available() 不能让它冒泡，
            # 否则 JsonProtocol.poll() 会整体失败，设备收不到任何数据。
            try:
                count = self._active.available()
            except (AttributeError, OSError) as error:
                print("TRANSPORT:AVAILABLE_FAIL:{}:{}".format(
                    type(error).__name__, error))
                count = 0
            if count:
                self._response_target = self._active
                return count
        for transport in (self._wifi_transport, self._usb_transport):
            if transport is None or transport is self._active:
                continue
            try:
                if transport.is_connected() and transport.available():
                    self._active = transport
                    self._response_target = transport
                    return transport.available()
            except Exception:
                continue
        return 0
    def readinto(self, buffer):
        """从有数据的传输读取。

        注意：不能先用 available() 探测再读——poll(0) 在部分 MicroPython
        实现里是边沿触发，第二次调用会返回空，导致明明有数据却读到 0
        字节（表现为设备收不到任何上位机帧）。这里直接读，读不到再换通道。
        """
        self._update_selection()
        candidates = []
        if self._active is not None:
            candidates.append(self._active)
        for transport in (self._wifi_transport, self._usb_transport):
            if transport is not None and transport is not self._active:
                candidates.append(transport)
        for transport in candidates:
            try:
                if transport is not self._active:
                    if not transport.is_connected():
                        continue
                count = transport.readinto(buffer)
            except (AttributeError, OSError) as error:
                print("TRANSPORT:READINTO_FAIL:{}:{}".format(
                    type(error).__name__, error))
                continue
            if count:
                if transport is not self._active:
                    self._active = transport
                self._response_target = transport
                return count
        return 0
    def uses_complete_frame_queue(self):
        """返回当前锁定传输是否使用 C 层完整帧队列。"""
        self._update_selection()
        checker = getattr(self._active, "uses_complete_frame_queue", None)
        return bool(checker()) if callable(checker) else False

    def read_frame(self):
        """从当前锁定传输取出一个 C 层已组装的完整帧。"""
        self._update_selection()
        reader = getattr(self._active, "read_frame", None)
        return reader() if callable(reader) else None

    def read_receive_error(self):
        """取出当前传输的 C 层异步接收错误。"""
        self._update_selection()
        reader = getattr(self._active, "read_receive_error", None)
        return reader() if callable(reader) else None

    def write(self, data):
        """把数据发回到「最近读取过的通道」。

        关键：响应必须回到请求来的那条通道。
        上位机可以同时用 USB 和 WiFi 连接；如果这里无脑
        _update_selection()，USB 在线时 _active 总被切成 USB，
        于是 WebSocket 请求的 PONG 被写进了串口，
        上位机在 WiFi 侧永远收不到回应（表现为"探测不到设备"）。
        这里改为：若当前有 WebSocket 客户端在线且它就是最近读到的
        通道，则优先回写 WiFi；否则沿用 _active。
        """
        target = self._response_target
        if target is None or not target.is_connected():
            self._update_selection()
            target = self._active
        if target is None:
            return 0
        written = target.write(data)
        if not target.is_connected():
            self._response_target = None
            self._active = None
        return written
    def flush(self):
        """刷新当前活动策略的发送缓冲。"""
        return self._active.flush() if self._active is not None else None

    def is_open(self):
        """返回是否存在已经锁定的活动传输。"""
        self._update_selection()
        return self._active is not None and self._active.is_connected()

    def active_mode(self):
        """返回当前锁定模式，尚未连接时返回 none。"""
        self._update_selection()
        return self._active.name if self._active is not None else "none"

    def preferred_write_size(self):
        """返回活动策略适合的单次写入大小。"""
        if self.active_mode() == "wifi":
            return 65535
        # 原生 CDC 由 C 后端推进发送，不应使用控制台逐 63 字节让步的节奏。
        preferred = getattr(self._active, "preferred_write_size", None)
        return preferred() if callable(preferred) else 63

    def supports_binary_frames(self):
        """返回当前活动传输是否能无损承载原始二进制帧。"""
        self._update_selection()
        checker = getattr(self._active, "supports_binary_frames", None)
        return bool(checker()) if callable(checker) else False

    def status(self):
        """返回当前模式；Wi-Fi 模式额外返回无线网络详情。"""
        self._update_selection()
        if self._active is not None:
            details = self._active.status()
            details["wifi_enabled"] = self.wifi_enabled
            return details
        return {
            "mode": "none",
            "connected": False,
            "wifi_enabled": self.wifi_enabled,
        }

    def wifi_status(self):
        """返回供系统启动页固定展示的 Wi-Fi 与 WebSocket 状态。"""
        if not self.wifi_enabled or self.wifi is None:
            return {"enabled": False}
        details = self.wifi.status()
        details["enabled"] = True
        if self._wifi_transport is not None:
            transport_status = self._wifi_transport.status()
            details.update({
                "websocket_connected": transport_status.get("connected", False),
                "websocket_port": transport_status.get("websocket_port"),
                "websocket_path": transport_status.get("websocket_path"),
                "peer": transport_status.get("peer"),
            })
        return details

    def websocket_transport(self):
        """返回 WebSocket 管理服务，供设备命令查询和修改客户端策略。"""
        return self._wifi_transport

    def close(self):
        """关闭全部候选传输策略。"""
        for strategy in self._strategies:
            strategy.close()
        discovery_announcer = getattr(self, "_discovery_announcer", None)
        if discovery_announcer is not None:
            discovery_announcer.close()
        self._active = None
