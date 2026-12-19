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


"""无上位机时间戳时，用 NTP 维护本地真实时间供待机时钟页显示。

经典 ESP32 自带 RTC：``ntptime.settime()`` 把 UTC 写入 ``machine.RTC()`` 后，
``time.time()`` 会随系统计时自走（返回自 2000-01-01 起的秒数）。本模块只在
WiFi 已连接时按节流间隔同步一次，失败不致命，未同步时 ``timestamp()`` 返回
None，由待机页回退到"等待连接"提示。
"""

import time

try:
    import ntptime
except ImportError:
    ntptime = None


class LocalClock:
    """在没有上位机快照时推进本地真实时间，并格式化为待机页所需字符串。"""

    def __init__(
        self,
        utc_offset_hours=8,
        resync_interval_ms=3600000,
        retry_interval_ms=30000,
        ntp_host=None,
    ):
        """保存时区偏移与同步节流参数；偏移用于把 UTC 转成本地显示时间。"""
        self._offset_seconds = int(float(utc_offset_hours) * 3600)
        self._resync_interval_ms = max(1000, int(resync_interval_ms))
        self._retry_interval_ms = max(1000, int(retry_interval_ms))
        self._synced = False
        self._next_attempt_ms = 0
        self._last_error = None
        # 运行时长兜底基准：无 NTP 真实时间时，用自启动起的秒数让待机页仍有动态画面。
        self._boot_ticks = time.ticks_ms()
        if ntp_host and ntptime is not None:
            ntptime.host = str(ntp_host)

    def _wifi_available(self, wifi_connected):
        """NTP 需要 WiFi 已连接且固件冻结了 ntptime 模块。"""
        return bool(wifi_connected) and ntptime is not None

    def update(self, wifi_connected):
        """按节流间隔尝试 NTP 同步；返回当前是否已拥有真实时间。"""
        now = time.ticks_ms()
        # 未到下次尝试时刻：直接返回现有状态，避免每轮都发网络请求。
        if self._next_attempt_ms and time.ticks_diff(now, self._next_attempt_ms) < 0:
            return self._synced
        if not self._wifi_available(wifi_connected):
            self._next_attempt_ms = time.ticks_add(now, self._retry_interval_ms)
            return self._synced
        try:
            ntptime.settime()
        except (OSError, RuntimeError, ValueError, IndexError, AttributeError) as error:
            self._last_error = str(error) or type(error).__name__
            self._next_attempt_ms = time.ticks_add(now, self._retry_interval_ms)
            return self._synced
        self._synced = True
        self._last_error = None
        self._next_attempt_ms = time.ticks_add(now, self._resync_interval_ms)
        return True

    def has_real_time(self):
        """是否已成功 NTP 同步过（RTC 已置为真实 UTC）。"""
        return self._synced

    def uptime_seconds(self):
        """返回自本模块创建（约等于开机）起的整秒数，支持 ticks 回绕。"""
        elapsed = time.ticks_diff(time.ticks_ms(), self._boot_ticks)
        return elapsed // 1000 if elapsed > 0 else 0

    def timestamp(self):
        """返回 'YYYY-MM-DD HH:MM:SS' 本地时间字符串；未同步返回 None。"""
        if not self._synced:
            return None
        try:
            fields = time.localtime(time.time() + self._offset_seconds)
        except (ValueError, OSError, OverflowError, RuntimeError):
            return None
        return "{:04d}-{:02d}-{:02d} {:02d}:{:02d}:{:02d}".format(
            fields[0], fields[1], fields[2],
            fields[3], fields[4], fields[5],
        )

    def last_error(self):
        """返回最近一次 NTP 同步失败原因，供诊断输出。"""
        return self._last_error
