# CYD 版 fn_canvas：**编入**内置点阵字库。
#
# 早期为省 flash（678KB）关掉了字库，但 CYD 的磁贴样式大量使用
# canvas.text() 的内置字体，缺字库会直接抛
#   RuntimeError: 当前 UF2 未编译固件内置字体
# 并让渲染整体失败、屏幕停在开机画面。
#
# 分区表 factory 区 0x230000（2.24MiB），应用约 1.67MiB，
# 余量 571KB 足够容纳字库，因此恢复启用。
#
# 上游用 if(FN_CANVAS_BUILTIN_FONTS) 控制，但 MicroPython 的 usermod
# 在 add_subdirectory 之后 include，作用域传不进去，这里直接展开启用分支。
add_library(usermod_fn_canvas INTERFACE)

add_library(fn_canvas_font_data STATIC
    ${CMAKE_CURRENT_LIST_DIR}/../../rp2/modules/fn_canvas/font_builtin_data.c
    ${CMAKE_CURRENT_LIST_DIR}/../../rp2/modules/fn_canvas/font_zlabs_pixel_data.c
)
# 关键：必须让 qstr 扫描阶段也看到这个宏，否则
# MP_QSTR_text_width / MP_QSTR_font_glyph 等名字不会被收集，
# 编译时报 "'MP_QSTR_xxx' undeclared"。
# MICROPY_CPP_DEF_EXTRA 只在 mkrules.cmake include 之前追加才有效，
# 而 usermod 是在其后加载的，所以这里用目录级全局定义兜底。
add_compile_definitions(FN_CANVAS_BUILTIN_FONTS=1)
target_compile_definitions(usermod_fn_canvas INTERFACE
    FN_CANVAS_BUILTIN_FONTS=1
)
target_link_libraries(usermod_fn_canvas INTERFACE fn_canvas_font_data)

target_sources(usermod_fn_canvas INTERFACE
    ${CMAKE_CURRENT_LIST_DIR}/../../rp2/modules/fn_canvas/mod_fn_canvas.c
)

target_include_directories(usermod_fn_canvas INTERFACE
    ${CMAKE_CURRENT_LIST_DIR}/../../rp2/modules/fn_canvas
)

target_link_libraries(usermod INTERFACE usermod_fn_canvas)
