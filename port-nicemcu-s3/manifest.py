freeze("$(PORT_DIR)/modules")
include("$(MPY_DIR)/extmod/asyncio")

# 子包
package("command", base_path="src")
package("customStyles", base_path="src")
package("lcd", base_path="src")
package("led", base_path="src")
package("locales", base_path="src")
package("net", base_path="src")
package("styles", base_path="src")
package("usb", base_path="src")

# 顶层模块
freeze("src", script=[
    "canvas.py",
    "canvasC.py",
    "canvas_backend.py",
    "color_manager.py",
    "config.py",
    "local_clock.py",
    "dashboard.py",
    "data_receiver.py",
    "device_identity.py",
    "fatal_policy.py",
    "font_5x7.py",
    "font_builtin.py",
    "font_screen_2inch.py",
    "historyIncrease.py",
    "i18n.py",
    "app_entry.py",
    "protocol.py",
    "protocolC.py",
    "render_service.py",
    "timeIncrease.py",
    "upgrade_manager.py",
    "usb_transport.py"
])

require("neopixel")
