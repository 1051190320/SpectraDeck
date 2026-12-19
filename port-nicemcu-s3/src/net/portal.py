"""无网络时启动的配网门户（AP + HTTP 表单）。

上游项目只靠 wifi_config.json 配网，CYD 没有文件系统外壳时不好用。
这里补一个最小门户：设备开热点，手机连上后填 SSID/密码，保存即生效。

设计约束（4MB flash / 无 PSRAM）：
  * 只用 socket 的阻塞 API，单连接串行处理，不建线程池
  * HTML 内嵌在代码里，不分块、不读文件
  * 一次请求处理完立刻关闭，避免占住 socket 缓冲
"""

import socket
import time


# 门户热点固定名称/口令（开放式，手机连上即弹页面）
PORTAL_SSID = "SpectraDeck-Setup"
PORTAL_PASSWORD = ""  # 空字符串 = 开放热点（无需密码，方便配网）
PORTAL_IP = "192.168.4.1"
PORTAL_PORT = 80
# 单次 update() 内愿意花在等待请求上的时间（毫秒）。
# 太小会漏请求，太大会拖慢 LCD 渲染主循环。
PORTAL_ACCEPT_BUDGET_MS = 120


def _ticks_ms():
    """兼容 CPython 与 MicroPython 的毫秒时钟。"""
    provider = getattr(time, "ticks_ms", None)
    return provider() if provider else int(time.monotonic() * 1000)


def _ticks_add(value, delta):
    """以兼容时钟回绕的方式计算未来时刻。"""
    provider = getattr(time, "ticks_add", None)
    return provider(value, int(delta)) if provider else value + int(delta)


def _ticks_diff(a, b):
    """计算两个时刻的差值，兼容时钟回绕。"""
    provider = getattr(time, "ticks_diff", None)
    return provider(a, b) if provider else a - b

_HTML_FORM = """<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SpectraDeck 配网</title><style>
body{font-family:system-ui,sans-serif;margin:0;padding:24px;background:#111;color:#eee}
h1{font-size:20px;margin:0 0 16px}
.card{background:#1c1c1e;border-radius:12px;padding:18px}
label{display:block;margin:14px 0 6px;font-size:13px;color:#999}
input,select{width:100%%;padding:12px;border-radius:8px;border:1px solid #333;
background:#2c2c2e;color:#eee;font-size:16px;box-sizing:border-box}
button{width:100%%;margin-top:22px;padding:14px;border:0;border-radius:8px;
background:#0a84ff;color:#fff;font-size:16px;font-weight:600}
.msg{margin:12px 0;padding:12px;border-radius:8px;font-size:14px}
.ok{background:#1c3d2a;color:#7ee2a8}.err{background:#3d1c1c;color:#ff9b9b}
.hint{font-size:12px;color:#777;margin-top:18px;line-height:1.6}
</style></head><body>
<h1>SpectraDeck 配网</h1>
<div class="card">
%(message)s
<form method="GET" action="/save">
<label>WiFi 名称</label>
<select name="ssid">%(options)s</select>
<label>密码</label>
<input type="password" name="pwd" placeholder="开放网络留空">
<button type="submit">保存并连接</button>
</form>
</div>
<p class="hint">保存后设备会自动重启并连接。若连接失败，设备会重新开启此热点。</p>
</body></html>"""


class ProvisioningPortal:
    """在无网络时提供 AP + HTTP 配网页面。"""

    def __init__(self, wifi_manager, ssid=PORTAL_SSID, password=PORTAL_PASSWORD,
                 ip=PORTAL_IP, port=PORTAL_PORT):
        """保存依赖，不立即启动热点（由 start() 控制）。"""
        self._wifi = wifi_manager
        self._ssid = ssid
        self._password = password
        self._ip = ip
        self._port = port
        self._ap = None
        self._server = None
        self._running = False
        self._message = ""
        # Wi-Fi 扫描一次约 3 秒，绝不能放在请求处理路径里——
        # 否则浏览器等不到响应直接超时。这里缓存结果，后台慢慢刷新。
        self._scan_cache = ()
        self._scan_at_ms = 0

    # ---- 生命周期 -------------------------------------------------

    def start(self):
        """打开 AP 热点并开始监听 HTTP。失败返回 False。"""
        try:
            import network

            self._ap = network.WLAN(network.AP_IF)
            self._ap.active(True)
            # 密码为空时走开放热点：只设 ESSID，不传 password 参数。
            # 部分固件版本传空 password 会抛 ValueError，所以显式分支。
            if self._password:
                self._ap.config(essid=self._ssid, password=self._password)
            else:
                self._ap.config(essid=self._ssid)
            # 等热点真正起来再监听，否则 socket 绑不上
            for _ in range(50):
                if self._ap.active():
                    break
                time.sleep_ms(20)
            server = socket.socket()
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(("0.0.0.0", self._port))
            server.listen(1)
            server.settimeout(0.05)
            self._server = server
            self._running = True
            # 不在这里扫描：scan() 会阻塞约 3 秒，而 start() 发生在主循环里，
            # 期间设备完全无法响应上位机（表现为连接超时）。
            # 首个页面请求会拿到空列表，随后 _refresh_scan_cache 补齐。
            return True
        except Exception as error:
            self._message = "PORTAL_START_FAILED:{}".format(error)
            self._close_sockets()
            return False

    def stop(self):
        """关闭 HTTP 监听并停止热点。"""
        self._running = False
        self._close_sockets()
        if self._ap is not None:
            try:
                self._ap.active(False)
            except Exception:
                pass
            self._ap = None

    def _close_sockets(self):
        """安全关闭监听 socket。"""
        server = self._server
        self._server = None
        if server is not None:
            try:
                server.close()
            except Exception:
                pass

    def active(self):
        """返回门户当前是否在运行。"""
        return bool(self._running)

    def update(self):
        """处理一轮请求；返回 True 表示已完成配网（调用方应重启）。

        主循环每轮只调用一次，而浏览器一次页面加载会连发多个请求
        （favicon、重定向等）。这里在预算内连续 accept，
        避免每个请求都要等主循环绕一整圈（原先约 3 秒，浏览器会超时）。

        整个方法内部吞掉所有异常并打印类型：门户是辅助功能，
        不能因为 socket 细节让主循环崩掉。
        """
        if not self._running or self._server is None:
            return False
        result = False
        try:
            deadline = _ticks_add(_ticks_ms(), PORTAL_ACCEPT_BUDGET_MS)
            handled = False
            while True:
                try:
                    client, _addr = self._server.accept()
                except OSError as error:
                    # 超时是常态（settimeout(0.05)），不是错误。
                    if handled:
                        break
                    if _ticks_diff(_ticks_ms(), deadline) >= 0:
                        break
                    continue
                except Exception as error:
                    print("PORTAL:ACCEPT_FAIL:{}:{}".format(type(error).__name__, error))
                    break
                handled = True
                try:
                    if self._serve_client(client):
                        result = True
                        break
                except Exception as error:
                    print("PORTAL:SERVE_FAIL:{}:{}".format(type(error).__name__, error))
                if _ticks_diff(_ticks_ms(), deadline) >= 0:
                    break
            try:
                self._refresh_scan_cache()
            except Exception as error:
                print("PORTAL:SCAN_FAIL:{}:{}".format(type(error).__name__, error))
        except Exception as error:
            print("PORTAL:UPDATE_FAIL:{}:{}".format(type(error).__name__, error))
        return result
    def _refresh_scan_cache(self):
        """在预算内刷新扫描缓存；失败时保留旧值。

        注意：WifiManager.scan() 返回的是**字典列表**
        （[{"ssid": ..., "rssi": ...}]），不是 MicroPython 原生的
        元组列表。这里两种格式都兼容，否则会抛 KeyError: 0
        导致门户一直报 PORTAL:SCAN_FAIL、页面永远没有可选网络。
        """
        if self._scan_cache and _ticks_diff(_ticks_ms(), self._scan_at_ms) < 60000:
            return
        scanner = getattr(self._wifi, "scan", None)
        if not callable(scanner):
            return
        try:
            results = scanner()
        except Exception as error:
            print("PORTAL:SCAN_CALL_FAIL:{}:{}".format(type(error).__name__, error))
            return
        names = []
        for item in results or ():
            name = None
            try:
                if isinstance(item, dict):
                    name = item.get("ssid")
                elif isinstance(item, (tuple, list)) and item:
                    name = item[0]
                elif isinstance(item, (bytes, str)):
                    name = item
                if isinstance(name, bytes):
                    name = name.decode("utf-8", "replace")
                name = str(name or "").strip()
            except (KeyError, IndexError, TypeError) as error:
                print("PORTAL:SCAN_ITEM_FAIL:{}:{}".format(type(error).__name__, error))
                continue
            if name and name not in names:
                names.append(name)
        self._scan_cache = tuple(names)
        self._scan_at_ms = _ticks_ms()

    def _serve_client(self, client):
        """读取一次 HTTP 请求并返回响应；返回 True 表示配网完成。"""
        try:
            client.settimeout(1.0)
            request = b""
            while b"\r\n\r\n" not in request and len(request) < 2048:
                chunk = client.recv(512)
                if not chunk:
                    break
                request += chunk
            if not request:
                return False
            first_line = request.split(b"\r\n", 1)[0].decode("utf-8", "replace")
            parts = first_line.split(" ")
            path = parts[1] if len(parts) > 1 else "/"
            if path.startswith("/save"):
                done, body = self._handle_save(path)
                client.send(self._http_response(body))
                return done
            if path in ("/favicon.ico",):
                client.send(b"HTTP/1.1 204 No Content\r\n\r\n")
                return False
            # 各类联网检测请求统一跳到配网页，手机才会自动弹窗。
            if path in ("/generate_204", "/hotspot-detect.html", "/ncsi.txt",
                        "/connecttest.txt", "/redirect"):
                client.send(_redirect_response())
                return False
            client.send(self._http_response(self._render_form("")))
            return False
        except Exception:
            return False
        finally:
            try:
                client.close()
            except Exception:
                pass

    def _handle_save(self, path):
        """解析 /save 查询参数并尝试连接；成功返回 (True, 提示页)。

        注意：这里必须走 wifi.connect()（同步版），因为门户需要当场
        给出连接成功/失败的结果给浏览器。connect() 内部会保存凭据，
        但为稳妥起见成功后仍显式调用 save_credentials()，
        否则可能"门户配网成功但断电后又要重配"。
        """
        query = path.split("?", 1)[1] if "?" in path else ""
        params = _parse_query(query)
        ssid = params.get("ssid", "").strip()
        password = params.get("pwd", "")
        if not ssid:
            return False, self._render_form(
                '<div class="msg err">请填写 WiFi 名称</div>'
            )
        try:
            self._wifi.connect(ssid, password, timeout_ms=20000)
        except Exception as error:
            return False, self._render_form(
                '<div class="msg err">连接失败：%s</div>' % _escape(str(error))
            )
        # 显式落盘：connect() 成功不代表凭据一定已保存。
        try:
            saver = getattr(self._wifi, "save_credentials", None)
            if callable(saver):
                saver()
        except Exception as error:
            print("WIFISAVE:PORTAL_FAIL:" + str(error))
        return True, (
            '<div class="msg ok">已连接 %s，设备即将重启。</div>' % _escape(ssid)
        )

    def _render_form(self, message):
        """渲染配网页，附带扫描到的 WiFi 列表。"""
        options = "".join(
            '<option value="%s">%s</option>' % (_escape(name), _escape(name))
            for name in self._scan_cache
        )
        if not options:
            options = '<option value="">（正在扫描，请稍后刷新）</option>'
        return _HTML_FORM % {"message": message, "options": options}

    @staticmethod
    def _redirect_response():
        """返回 302 到配网页，触发手机弹窗。"""
        return (
            "HTTP/1.1 302 Found\r\n"
            "Location: http://%s/\r\n"
            "Content-Length: 0\r\n"
            "Connection: close\r\n\r\n" % PORTAL_IP
        ).encode("utf-8")

    @staticmethod
    def _http_response(body):
        """把 HTML 包装成完整 HTTP 响应。"""
        payload = body.encode("utf-8")
        return (
            "HTTP/1.1 200 OK\r\n"
            "Content-Type: text/html; charset=utf-8\r\n"
            "Content-Length: %d\r\n"
            "Connection: close\r\n\r\n" % len(payload)
        ).encode("utf-8") + payload


def _redirect_response():
    """模块级重定向响应（供 _serve_client 直接调用）。"""
    return ProvisioningPortal._redirect_response()


def _parse_query(query):
    """把 a=1&b=2 解析成字典，并做百分号与加号解码。"""
    result = {}
    for pair in query.split("&"):
        if not pair:
            continue
        key, _, value = pair.partition("=")
        result[_unescape(key)] = _unescape(value)
    return result


def _unescape(text):
    """解码 URL 百分号编码和加号空格。"""
    text = text.replace("+", " ")
    if "%" not in text:
        return text
    out = bytearray()
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char == "%" and index + 2 < length:
            try:
                out.append(int(text[index + 1:index + 3], 16))
                index += 3
                continue
            except ValueError:
                pass
        out.extend(char.encode("utf-8"))
        index += 1
    return out.decode("utf-8", "replace")


def _escape(text):
    """转义 HTML 特殊字符，避免注入破坏页面结构。"""
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
