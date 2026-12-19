# CYD 版冻结清单（自动生成，勿手改；改结构请改 scripts/gen_manifest 逻辑）
freeze("$(PORT_DIR)/modules")
include("$(MPY_DIR)/extmod/asyncio")

# 子包
package("command", base_path="$(SPECTRADECK_CYD_SRC)")
package("customStyles", base_path="$(SPECTRADECK_CYD_SRC)")
package("lcd", base_path="$(SPECTRADECK_CYD_SRC)")
package("led", base_path="$(SPECTRADECK_CYD_SRC)")
package("locales", base_path="$(SPECTRADECK_CYD_SRC)")
package("net", base_path="$(SPECTRADECK_CYD_SRC)")
package("styles", base_path="$(SPECTRADECK_CYD_SRC)")
package("usb", base_path="$(SPECTRADECK_CYD_SRC)")

# 顶层模块
freeze("$(SPECTRADECK_CYD_SRC)", script=[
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
