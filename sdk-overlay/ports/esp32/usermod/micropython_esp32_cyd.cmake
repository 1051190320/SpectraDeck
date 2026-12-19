# 经典 ESP32（ESP32-2432S028 / CYD 2.8"，无 PSRAM、无 USB 设备栈）用的原生模块聚合。
#
# 与 micropython.cmake 的差别只有一处：不加载 fn_usb_cdc。
# mod_usb_cdc_data.c 依赖 shared/tinyusb 的设备栈，而 IDF_TARGET=esp32 没有
# USB-OTG 设备控制器，MicroPython 在该 target 上根本不编 MICROPY_HW_ENABLE_USBDEV。
# 设备端程序本来就会在拿不到独立 CDC 时退回 UART REPL + WebSocket，去掉它不影响功能。
#
# 上游 ports/esp32/usermod/micropython.cmake 保持原样，S3 出包流程不受影响。

# 关闭内置中文点阵字库（两套字库 678KB flash，本板用不到）。
include(${CMAKE_CURRENT_LIST_DIR}/fn_canvas_cyd.cmake)
include(${CMAKE_CURRENT_LIST_DIR}/fn_lcd/micropython.cmake)
include(${CMAKE_CURRENT_LIST_DIR}/fn_protocol/micropython.cmake)
include(${CMAKE_CURRENT_LIST_DIR}/fn_websocket/micropython.cmake)
