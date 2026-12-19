# CYD 版冻结清单（自动生成，勿手改；改结构请改 scripts/gen_manifest 逻辑）
freeze("$(PORT_DIR)/modules")
include("$(MPY_DIR)/extmod/asyncio")

# 子包
package("command", base_path="F:/esp32编程/projects/OmniWatch/port-cyd28/src/esp32-s3")
package("customStyles", base_path="F:/esp32编程/projects/OmniWatch/port-cyd28/src/esp32-s3")
package("lcd", base_path="F:/esp32编程/projects/OmniWatch/port-cyd28/src/esp32-s3")
package("led", base_path="F:/esp32编程/projects/OmniWatch/port-cyd28/src/esp32-s3")
package("locales", base_path="F:/esp32编程/projects/OmniWatch/port-cyd28/src/esp32-s3")
package("net", base_path="F:/esp32编程/projects/OmniWatch/port-cyd28/src/esp32-s3")
package("styles", base_path="F:/esp32编程/projects/OmniWatch/port-cyd28/src/esp32-s3")
package("usb", base_path="F:/esp32编程/projects/OmniWatch/port-cyd28/src/esp32-s3")

# 顶层模块
freeze("F:/esp32编程/projects/OmniWatch/port-cyd28/src/esp32-s3", script=[
    "canvas.py",
    "canvasC.py",
    "canvas_backend.py",
    "color_manager.py",
    "config.py",
    "dashboard.py",
    "data_receiver.py",
    "device_identity.py",
    "fatal_policy.py",
    "font_5x7.py",
    "font_builtin.py",
    "font_screen_2inch.py",
    "historyIncrease.py",
    "i18n.py",
    "main.py",
    "micropython_compat.py",
    "protocol.py",
    "protocolC.py",
    "render_service.py",
    "screen_text.py",
    "timeIncrease.py",
    "upgrade_manager.py",
    "usb_transport.py"
])
