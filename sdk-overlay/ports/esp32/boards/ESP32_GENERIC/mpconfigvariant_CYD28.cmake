# CYD 2.8"：经典 ESP32-D0WD-V3 + 4MiB flash，无 PSRAM。
list(APPEND SDKCONFIG_DEFAULTS
    boards/sdkconfig.cyd28
)

list(APPEND MICROPY_DEF_BOARD
    MICROPY_HW_BOARD_NAME="CYD 2.8 inch ESP32 2432S028"
    # mpconfigport.h 把 MICROPY_PY_BLUETOOTH 硬默认成 1 且不与 CONFIG_BT_ENABLED 联动，
    # 只关 sdkconfig 会让 extmod/modbluetooth.c 找不到
    # CONFIG_BT_NIMBLE_TASK_STACK_SIZE 而编译失败。
    MICROPY_PY_BLUETOOTH=0
    # 关键：关闭 split-heap 的自动扩容。
    # 自动扩容会反复向系统 malloc 小块并拼接，把内部 RAM 切得很碎；
    # WiFi 驱动要 10 块连续 1.6KB DMA 缓冲时就拿不到（报
    # "Expected to init 10 rx buffer, actual is 0"）。
    # 改成一次性申请固定大堆，剩余内部 RAM 保持连续，交给 WiFi。
    # 打开 main.c 里"先 init WiFi 再分配 Python 堆"的分支
    MICROPY_HW_CYD_FIXED_HEAP=1
    MICROPY_GC_SPLIT_HEAP_AUTO=1
    MICROPY_GC_SPLIT_HEAP=1
    MICROPY_GC_INITIAL_HEAP_SIZE=106496
)

# 冻结 OmniWatch 设备端源码（.mpy 形式编进固件）。
# 这一步把"加载时编译源码"的堆开销几乎消除：
# 实测 dashboard 单模块从 .py 加载占 38.7KB，冻结后只剩模块对象。
set(MICROPY_FROZEN_MANIFEST ${MICROPY_BOARD_DIR}/manifest_cyd28.py)
