"""管理 ESP32-S3 等 MicroPython 设备的 Wi-Fi 连接和持久化配置。"""

import time

try:
    import os
except ImportError:
    import uos as os

try:
    import ujson as json
except ImportError:
    import json


class WifiManager:
    """负责 Wi-Fi 扫描、配置保存、连接以及断线重连。"""

    def __init__(self, config_path="wifi_config.json", reconnect_interval_ms=5000):
        """初始化无线网卡，并加载上次成功保存的网络配置。"""
        # 统一成根目录绝对路径：主循环的工作目录不一定是根，
        # 相对路径会把凭据写到别处（表现为"连上了但重启后没了"）。
        path = str(config_path or "wifi_config.json")
        if not path.startswith("/"):
            path = "/" + path
        self._config_path = path
        self._reconnect_interval_ms = int(reconnect_interval_ms)
        self._wlan = None
        self._ssid = None
        self._password = None
        self._last_error = None
        self._next_reconnect_ms = 0
        self._scan_in_progress = False
        # 异步连接状态（begin_connect 发起，update 推进）
        self._pending_ssid = None
        self._pending_password = ""
        self._pending_started_ms = 0
        try:
            import network

            self._wlan = network.WLAN(network.STA_IF)
            self._wlan.active(True)
        except (ImportError, AttributeError, OSError) as error:
            self._last_error = "WIFI_UNAVAILABLE:{}".format(error)
        self._load()

    @staticmethod
    def _ticks_ms():
        """返回兼容 CPython 与 MicroPython 的毫秒时钟。"""
        ticks_ms = getattr(time, "ticks_ms", None)
        return ticks_ms() if ticks_ms else int(time.monotonic() * 1000)

    @staticmethod
    def _due(now, deadline):
        """判断兼容回绕时钟的截止时间是否已经到达。"""
        ticks_diff = getattr(time, "ticks_diff", None)
        return ticks_diff(now, deadline) >= 0 if ticks_diff else now >= deadline

    @staticmethod
    def _add_ticks(value, delta):
        """以兼容时钟回绕的方式计算未来毫秒时刻。"""
        ticks_add = getattr(time, "ticks_add", None)
        return ticks_add(value, int(delta)) if ticks_add else value + int(delta)

    def _load(self):
        """从持久化文件加载 Wi-Fi 名称和密码。"""
        try:
            with open(self._config_path, "r") as source:
                values = json.loads(source.read())
        except (OSError, ValueError, TypeError):
            return
        ssid = values.get("ssid") if isinstance(values, dict) else None
        password = values.get("password") if isinstance(values, dict) else None
        if isinstance(ssid, str) and ssid:
            self._ssid = ssid
            self._password = password if isinstance(password, str) else ""

    def _save(self):
        """把当前 Wi-Fi 凭据以无 BOM UTF-8 JSON 保存到设备。"""
        body = json.dumps({"ssid": self._ssid, "password": self._password})
        # 先删旧文件再写：部分 MicroPython 版本对已存在文件覆盖写入会失败。
        try:
            os.remove(self._config_path)
        except OSError:
            pass
        with open(self._config_path, "w") as target:
            target.write(body)
        # 写入后立即回读校验，确认落盘成功。
        try:
            with open(self._config_path) as check:
                saved = check.read()
            if saved != body:
                print("WIFISAVE:MISMATCH:saved=" + saved[:60])
            else:
                print("WIFISAVE:OK:" + self._config_path)
        except OSError as error:
            print("WIFISAVE:READBACK_FAIL:" + str(error))

    def save_credentials(self):
        """显式把当前凭据落盘（供门户配网等同步路径调用）。

        connect() 内部已经会保存；但门户/命令等路径可能先设置
        self._ssid 再走别的分支，用这个方法可以确保一定写盘。
        """
        if not self._ssid:
            return False
        try:
            self._save()
            return True
        except Exception as error:
            print("WIFISAVE:FAIL:" + str(error))
            return False

    def update(self):
        """推进异步连接状态，并在断开后按间隔重连已保存网络。"""
        if self._wlan is None:
            return
        # 先处理 begin_connect 发起的异步连接
        if self._pending_ssid is not None:
            if self._wlan.isconnected():
                self._ssid = self._pending_ssid
                self._password = self._pending_password
                self._pending_ssid = None
                self._pending_password = ""
                self._last_error = None
                try:
                    self._save()
                except Exception as error:
                    print("WIFISAVE:FAIL:" + str(error))
            elif self._due(self._ticks_ms(), self._add_ticks(self._pending_started_ms, 15000)):
                # 超时放弃，避免一直挂着
                self._last_error = "WIFI_CONNECT_TIMEOUT"
                self._pending_ssid = None
                self._pending_password = ""
            return
        if self.is_connected() or not self._ssid or self._scan_in_progress:
            return
        now = self._ticks_ms()
        if not self._due(now, self._next_reconnect_ms):
            return
        self._next_reconnect_ms = self._add_ticks(now, self._reconnect_interval_ms)
        try:
            self._wlan.active(True)
            self._wlan.connect(self._ssid, self._password or "")
            self._last_error = None
        except OSError as error:
            self._last_error = "WIFI_CONNECT_ERROR:{}".format(error)

    def scan(self):
        """中止未完成的自动连接并重新扫描附近全部 Wi-Fi。"""
        if self._wlan is None:
            raise RuntimeError(self._last_error or "WIFI_UNAVAILABLE")
        self._scan_in_progress = True
        try:
            scanned = self._scan_all()
        finally:
            self._scan_in_progress = False
            self._next_reconnect_ms = self._add_ticks(
                self._ticks_ms(), self._reconnect_interval_ms
            )
        networks = {}
        for item in scanned:
            ssid_bytes, bssid, channel, rssi, security, hidden = item[:6]
            ssid = ssid_bytes.decode("utf-8", "replace") if isinstance(ssid_bytes, bytes) else str(ssid_bytes)
            if not ssid:
                continue
            candidate = {
                "ssid": ssid,
                "bssid": ":".join("{:02x}".format(value) for value in bssid),
                "channel": channel,
                "rssi": rssi,
                "security": security,
                "hidden": bool(hidden),
            }
            previous = networks.get(ssid)
            if previous is None or candidate["rssi"] > previous["rssi"]:
                networks[ssid] = candidate
        return sorted(networks.values(), key=lambda item: item["rssi"], reverse=True)

    def _scan_all(self):
        """处理 ESP32 连接状态冲突，并执行一次全量无线网络扫描。"""
        connected = self.is_connected()
        if not connected:
            self._cancel_pending_connection()
        try:
            return self._wlan.scan()
        except OSError:
            if connected:
                raise
            # ESP32 在自动连接尚未退出时可能报告 Wifi Internal State Error；
            # 重启 STA 接口后重试，确保结果来自本次真实扫描。
            self._wlan.active(False)
            self._sleep_ms(100)
            self._wlan.active(True)
            self._sleep_ms(100)
            return self._wlan.scan()

    def _cancel_pending_connection(self):
        """取消已保存网络的后台连接，避免占用扫描状态机。"""
        try:
            self._wlan.disconnect()
        except OSError:
            pass
        self._sleep_ms(100)

    @staticmethod
    def _sleep_ms(duration_ms):
        """以兼容 CPython 与 MicroPython 的方式等待指定毫秒数。"""
        sleep_ms = getattr(time, "sleep_ms", None)
        sleep_ms(duration_ms) if sleep_ms else time.sleep(duration_ms / 1000.0)

    def forget(self, ssid=None):
        """忘记指定的已保存网络，并停止继续自动重连。"""
        target_ssid = str(ssid or self._ssid or "").strip()
        if not target_ssid:
            raise ValueError("WIFI_SAVED_NETWORK_REQUIRED")
        if target_ssid != self._ssid:
            raise ValueError("WIFI_NETWORK_NOT_SAVED:{}".format(target_ssid))
        if self._wlan is not None:
            try:
                self._wlan.disconnect()
            except OSError:
                pass
        self._ssid = None
        self._password = None
        self._last_error = None
        self._next_reconnect_ms = 0
        try:
            os.remove(self._config_path)
        except OSError:
            pass
        return self.status()

    def connect(self, ssid, password, timeout_ms=15000):
        """连接指定 Wi-Fi，等待成功或超时，并保存成功凭据。"""
        if self._wlan is None:
            raise RuntimeError(self._last_error or "WIFI_UNAVAILABLE")
        ssid = str(ssid or "").strip()
        if not ssid:
            raise ValueError("WIFI_SSID_REQUIRED")
        password = str(password or "")
        if ssid == self._ssid and not password and self._password is not None:
            # 已保存网络允许不重复输入密钥；新网络仍按界面输入值连接。
            password = self._password
        self._wlan.active(True)
        if self._wlan.isconnected():
            self._wlan.disconnect()
        self._wlan.connect(ssid, password)
        started = self._ticks_ms()
        sleep_ms = getattr(time, "sleep_ms", None)
        while not self._wlan.isconnected():
            status = self._wlan.status()
            if status < 0:
                self._last_error = "WIFI_CONNECT_FAILED:{}".format(status)
                raise RuntimeError(self._last_error)
            now = self._ticks_ms()
            if self._due(now, self._add_ticks(started, timeout_ms)):
                self._last_error = "WIFI_CONNECT_TIMEOUT"
                raise RuntimeError(self._last_error)
            sleep_ms(100) if sleep_ms else time.sleep(0.1)
        self._ssid = ssid
        self._password = password
        self._last_error = None
        self._save()
        return self.status()

    def begin_connect(self, ssid, password=""):
        """发起 Wi-Fi 连接但不等待结果，避免阻塞主循环。

        connect() 内部最长会等 15 秒；在命令处理里同步调用会把整个
        主循环占住，上位机心跳随之超时。这里只下发连接请求，
        由 update() 在后续轮次里推进并保存凭据。
        """
        if self._wlan is None:
            raise RuntimeError(self._last_error or "WIFI_UNAVAILABLE")
        target = str(ssid or "").strip()
        if not target:
            raise ValueError("WIFI_SSID_REQUIRED")
        if target == self._ssid and not password and self._password is not None:
            password = self._password
        self._pending_ssid = target
        self._pending_password = str(password or "")
        self._pending_started_ms = self._ticks_ms()
        self._wlan.active(True)
        if self._wlan.isconnected():
            self._wlan.disconnect()
        self._wlan.connect(self._pending_ssid, self._pending_password)

    def is_connected(self):
        """返回无线网卡是否已取得网络连接。"""
        return bool(self._wlan is not None and self._wlan.isconnected())

    def status(self):
        """返回不包含密码的 Wi-Fi 连接详情。

        包含异步连接进度：点"连接"后到真正连上之间，
        pending=True 且 ssid 报告目标网络，前端可显示"连接中"。
        """
        link_status = None
        if self._wlan is not None:
            try:
                link_status = self._wlan.status()
            except OSError:
                pass
        pending = self._pending_ssid is not None
        details = {
            "available": self._wlan is not None,
            "connected": self.is_connected(),
            # 连接过程中优先报告目标 SSID，连上后回落到已保存值。
            "ssid": self._pending_ssid if pending else self._ssid,
            "pending": pending,
            "error": self._last_error,
            "link_status": link_status,
        }
        if pending:
            # 给出一个便于排查的码：0=连接中 1=已就绪 -1=密码错 -2=找不到AP ...
            details["pending_status"] = link_status
        if not details["connected"] and link_status is not None and link_status < 0:
            details["error"] = details["error"] or "WIFI_STATUS:{}".format(link_status)
        if self.is_connected():
            ip, subnet, gateway, dns = self._wlan.ifconfig()
            details.update({"ip": ip, "subnet": subnet, "gateway": gateway, "dns": dns})
            try:
                details["rssi"] = self._wlan.status("rssi")
            except (OSError, ValueError):
                pass
        return details