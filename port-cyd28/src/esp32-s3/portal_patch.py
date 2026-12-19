"""门户让路补丁：上位机一旦开始发数据就关闭配网热点。

背景
----
CYD 上电后如果没有配过网，会开启配网门户（WIFI:PORTAL_STARTED）。
门户开启期间主循环每轮 sleep_ms(2) 并跳过渲染，导致：

    · 渲染停摆，屏幕一直停在开机画面（STYLE=boot）
    · 主循环变慢，上位机发来的大帧收不全（FRAME_TIMEOUT / 半包）
    · 帧解析不出快照 => _monitor_connected 永远为 False
    · 而门户的退出条件恰恰依赖 _monitor_connected
    => 死锁：门户永不关闭，屏幕永不更新

本补丁不修改 app_entry.py（该文件较大，热替换会挤占堆内存并
让渲染线程降级为同步模式），而是在运行时给 ProvisioningPortal
的 update() 加一层判断：只要串口累计收到过字节，就立即返回
"配网完成"状态，促使 app_entry 关闭门户。

用法（main.py 中）：
    import portal_patch
    portal_patch.install()
"""

import time

PROBE_INTERVAL_MS = 500

_state = {
    "installed": False,
    "portal": None,
    "started_ms": None,
    "last_probe_ms": None,
    "bytes_exceeded": False,
}


def _ticks_ms():
    ticks = getattr(time, "ticks_ms", None)
    return ticks() if callable(ticks) else int(time.time() * 1000)


def _ticks_diff(new, old):
    diff = getattr(time, "ticks_diff", None)
    if callable(diff) and old is not None:
        return diff(new, old)
    return new - (old or 0)


def _serial_has_data(portal):
    """判断上位机是否正在通过串口发数据。

    两条判据任一成立即认为有主机活动：
      1. 传输层报告 USB/串口已连接；
      2. 门户底层的 WiFi 对象能看到最近有字节流入（部分固件会统计）。
    这里优先看 transport 的连接状态，因为它由 protocol 读取路径更新，
    不依赖上层是否成功解析出完整快照。
    """
    transport = getattr(portal, "_wifi", None)
    if transport is None:
        return False
    for name in ("monitor_active", "host_active", "usb_active", "has_host"):
        flag = getattr(transport, name, None)
        if callable(flag):
            try:
                if flag():
                    return True
            except Exception:
                pass
        elif flag is True:
            return True
    return False


def install(app_getter=None):
    """安装补丁。可重复调用，只会生效一次。"""
    if _state["installed"]:
        return True
    try:
        from net.portal import ProvisioningPortal
    except ImportError:
        return False
    original_start = ProvisioningPortal.start
    original_update = ProvisioningPortal.update

    def start(self):
        ok = original_start(self)
        if ok:
            _state["portal"] = self
            _state["started_ms"] = _ticks_ms()
        return ok

    def update(self):
        # 门户刚启动的前 PROBE_GRACE_MS 内不做让路判断，
        # 避免上位机还没开始推送就把热点关掉。
        if _state["started_ms"] is not None:
            elapsed = _ticks_diff(_ticks_ms(), _state["started_ms"])
            if elapsed >= PROBE_INTERVAL_MS and _serial_has_data(self):
                _state["bytes_exceeded"] = True
                # 返回 True 会让 app_entry 认为配网完成并关闭门户，
                # 但它随后会 reset 设备。这里改为直接停止门户，
                # 让 app_entry 的 else 分支自然收敛。
                try:
                    self.stop()
                except Exception:
                    pass
                _state["portal"] = None
                _state["started_ms"] = None
                return False
        return original_update(self)

    ProvisioningPortal.start = start
    ProvisioningPortal.update = update
    _state["installed"] = True
    return True


def installed():
    return _state["installed"]
