"""共享 pywebview 窗口、HTTP 管理服务与页面导航。"""

from i18n import t

import json
import logging
import sys

from desktop.common.constants import APPLICATION_NAME
from .bridge import WebViewBridge
from desktop.common.http_server import HttpAdminServer


LOGGER = logging.getLogger("spectradeck.web-ui")

# 隐藏创建后延迟多久显示窗口。WebView 首帧绘制约需 0.3-0.8 秒，
# 留足余量避免用户看到未渲染的深色背景。
_WINDOW_SHOW_DELAY_S = 0.8


class WebUiMixin:
    """把原有多个 Tk 窗口替换为单一 pywebview Vue 应用。"""

    __slots__ = ()






    def _initialize_webview(self):
        """在主线程创建常驻隐藏窗口，保证原生 GUI 消息循环合法。"""
        import webview

        entry = self._resource_path("win", "ui-web", "dist", "index.html")
        if not entry.is_file():
            raise FileNotFoundError(t('message.web_ui_build_not_found').format(entry))
        bridge = getattr(self, "webview_bridge", None)
        if bridge is None:
            bridge = WebViewBridge(self)
            self.webview_bridge = bridge
        # pythonnet 无法将翻译标记字符串子类转换为 System.String，原生边界须传普通字符串。
        window = webview.create_window(
            str(t('message.control_center').format(APPLICATION_NAME)),
            entry.resolve().as_uri(),
            js_api=bridge,
            width=1120,
            height=760,
            min_size=(920, 640),
            background_color="#0b1020",
            confirm_close=False,
            # 先隐藏创建，等页面 loaded 后再显示。
            # 直接 hidden=False 会在 WebView 尚未渲染时露出背景色（用户看到黑屏）。
            hidden=True,
            minimized=False,
        )

        def hide_instead_of_closing():
            """把用户关闭操作转换为隐藏，保持托盘和主 GUI 循环运行。"""
            if self.stopping.is_set():
                return True
            window.hide()
            return False

        def configure_session_closing():
            """在 Windows 原生窗口首次显示前接入会话结束处理，覆盖隐藏启动场景。"""
            if sys.platform == "win32":
                self._configure_windows_session_closing(window)

        window.events.closing += hide_instead_of_closing
        window.events.before_show += configure_session_closing

        _shown = {"done": False}

        def _show_once():
            """把主窗口显示出来，且只执行一次。"""
            if _shown["done"]:
                return
            _shown["done"] = True
            try:
                # 先退出最小化再显示，否则 WinForms 激活的仍是最小化窗口。
                window.restore()
                window.show()
            except Exception:
                LOGGER.exception("显示主窗口失败")

        # edgechromium 后端不触发 loaded 事件（实测只触发 request_sent /
        # response_received），所以这里的显示时机用短延时实现：
        # 等 WebView 完成首帧绘制后再显示，避免露出未渲染的背景色（黑屏）。
        # 隐藏创建 + 延时显示，比 hidden=False 立即显示体验更好。
        try:
            import threading
            _show_timer = threading.Timer(_WINDOW_SHOW_DELAY_S, _show_once)
            _show_timer.daemon = True
            _show_timer.start()
        except Exception:
            LOGGER.exception("创建显示定时器失败，改为立即显示")
            _show_once()

        # 兜底：延时显示若因异常未执行，before_show 时再补一次。
        window.events.before_show += _show_once
        self.webview_window = window
        self.settings_window = window
        return window

    def _apply_http_admin_settings(self):
        """按照当前桌面设置启动、停止或重建 HTTP 管理服务。"""
        enabled = bool(self.settings.get("http_enabled", False))
        current = getattr(self, "http_admin_server", None)
        desired = (
            int(self.settings.get("http_port", 9876)),
            str(self.settings.get("http_auth") or "").strip(),
        )
        if current is not None:
            unchanged = (
                current.port == desired[0]
                and current.auth == desired[1]
            )
            if enabled and unchanged:
                return
            current.stop()
            self.http_admin_server = None
        if not enabled:
            return
        bridge = getattr(self, "webview_bridge", None)
        if bridge is None:
            bridge = WebViewBridge(self)
            self.webview_bridge = bridge
        try:
            server = HttpAdminServer(
                bridge=bridge,
                static_directory=self._resource_path("win", "ui-web", "dist"),
                host="0.0.0.0",
                port=desired[0],
                auth=desired[1],
            )
            server.start()
            self.http_admin_server = server
            if server.port != desired[0]:
                self.settings["http_port"] = server.port
                self.settings_store.save(self.settings)
                icon = getattr(self, "icon", None)
                if icon is not None:
                    icon.notify(
                        t('message.port_is_unavailable_http_management_switched_to_port').format(
                            desired[0],
                            server.port,
                        ),
                        APPLICATION_NAME,
                    )
            return True
        except Exception as error:
            LOGGER.exception("应用 HTTP 管理页面设置失败")
            self.http_admin_server = None
            icon = getattr(self, "icon", None)
            if icon is not None:
                icon.notify(
                    t('message.http_management_could_not_start_check_if_port_is').format(
                        desired[0],
                        error,
                    ),
                    APPLICATION_NAME,
                )
            return False

    def _schedule_http_admin_settings(self):
        """延迟应用 HTTP 设置，确保当前 WebSocket 保存响应可以先发送完成。"""
        import threading

        timer = threading.Timer(0.25, self._apply_http_admin_settings)
        timer.daemon = True
        timer.start()

    def _stop_http_admin(self):
        """停止桌面 HTTP 管理服务并释放监听端口。"""
        server = getattr(self, "http_admin_server", None)
        if server is not None:
            server.stop()
            self.http_admin_server = None



    def _show_web_page(self, page="settings"):
        """恢复常驻 Web 窗口并导航到指定页面。"""
        window = getattr(self, "webview_window", None)
        if window is None:
            if self.icon is not None:
                self.icon.notify(t('message.the_interface_is_not_ready_try_again_later'), APPLICATION_NAME)
            return
        try:
            # 必须先退出最小化状态再显示，否则 WinForms 激活的仍是最小化窗口，
            # 后续恢复只会留下任务栏图标而不会把窗口带到前台。
            window.restore()
            window.show()
            WebUiMixin._navigate_web_page(window, page)
        except Exception as error:
            LOGGER.exception("恢复 Web 界面失败：%s", error)
            if self.icon is not None:
                self.icon.notify(t('message.failed_to_restore_interface').format(error), APPLICATION_NAME)

    @staticmethod
    def _navigate_web_page(window, page):
        """复用 Vue 页面导航协议，调用方负责选择原生后端允许的执行线程。"""
        window.evaluate_js(
            "window.dispatchEvent(new CustomEvent('spectradeck:navigate',"
            " {detail: %s}))" % json.dumps(page)
        )

    def _show_settings(self, icon=None, item=None):
        """打开 Web 设置页。"""
        del icon, item
        self._show_web_page("settings")

    def _show_device_probe(self, icon=None, item=None):
        """打开 Web 设备管理页。"""
        del icon, item
        self._show_web_page("device")

    def _show_custom_style(self, icon=None, item=None):
        """打开 Web 屏幕样式页。"""
        del icon, item
        self._show_web_page("styles")

    def _show_custom_data(self, icon=None, item=None):
        """打开 Web 自定义数据页。"""
        del icon, item
        self._show_web_page("data")

    def _show_log(self, icon=None, item=None):
        """打开 Web 日志页。"""
        del icon, item
        self._show_web_page("logs")

    def _show_about(self, icon=None, item=None):
        """打开 Web 关于页。"""
        del icon, item
        self._show_web_page("about")
