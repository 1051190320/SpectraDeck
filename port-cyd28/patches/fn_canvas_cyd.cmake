# CYD 版 fn_canvas：**不编入**内置中文点阵字库。
# 上游 fn_canvas/micropython.cmake 用 if(FN_CANVAS_BUILTIN_FONTS) 控制字库，
# 但 MicroPython 的 usermod 在 add_subdirectory 之后 include，作用域传不进去。
# 这里直接复刻"字库关闭"分支：只编 mod_fn_canvas.c，不编两套 GB2312 点阵
# （省 678KB flash）。
add_library(usermod_fn_canvas INTERFACE)

target_sources(usermod_fn_canvas INTERFACE
    E:/ow/src/pico-vision-micropython-sdk/ports/rp2/modules/fn_canvas/mod_fn_canvas.c
)

target_include_directories(usermod_fn_canvas INTERFACE
    E:/ow/src/pico-vision-micropython-sdk/ports/rp2/modules/fn_canvas
)

target_link_libraries(usermod INTERFACE usermod_fn_canvas)
