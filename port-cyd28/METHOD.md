# CYD 2.8" 移植方法论（复用 ESP32-S3 成功路径）

来源：OmniWatch 在 ESP32-S3（N16R8）上已跑通的那套做法。CYD 只是换硬件，**流程一步不减**。

## 0. 三条铁律（S3 那次踩出来的，直接套用）

1. **构建树必须在纯 ASCII 物理路径**（`E:\ow`）。中文路径会让 CMake/idf.py 解析成 `F:\esp32???`，
   链接期必炸；junction 和 subst 也没用，因为 Python `realpath` 会解回真实中文路径。
2. **子进程必须显式传环境变量**（USERPROFILE / HOME / TEMP / LOCALAPPDATA …）。
   本机 DSH 进程环境为空，ccache、git、Path.home() 全部会失败。
3. **构建产物必须与官方同源可比对**：同一份源码、同一套打包工具、逐个文件比对，而不是"看着差不多"。

## 1. 五个阶段（S3 实际执行的顺序）

| 阶段 | 做什么 | CYD 的差异点 |
|---|---|---|
| A 取证 | 芯片型号 / Flash / 分区表 / 现有固件行为 | 经典 ESP32-D0WD-V3、4MB、无 PSRAM、ROM 印 `boot:0x13` |
| B 源码树 | 复制上游 `esp32-s3/` 为独立树，**逐文件记录差异** | 新增 LCD 档案 + 触摸驱动 + 条带渲染 |
| C SDK 编译 | ESP-IDF 官方版本 + 上游 MicroPython + 用户 C 模块 | `BOARD=ESP32_GENERIC`，需关 BT、去 `fn_usb_cdc` |
| D 合并镜像 | `makeimg.py` 出 `firmware.bin` + `uf2` | 烧址 **0x1000**（不是 S3 的 0x0） |
| E 校验 | esptool 解析 + 符号探测 + qstr 断言 | 与 S3 相同的六项断言 |

## 2. 每阶段的验收口径（不达标不进入下一阶段）

- **C**：`qstrdefs.generated.h` 里 `MP_QSTR_fn_canvas` / `fn_protocol` / `fn_lcd` 必须存在；
  镜像里 `_usb_cdc_data` 必须**不存在**（本板无 USB 设备栈，这是预期差异）。
- **D**：`esptool image-info` 认得出 ESP32、Flash 4MB、checksum valid；分区表落在 0x8000。
- **E**：桌面单测 + 像素级排版自检（CYD 有触摸，额外测手势）。

## 3. 传送带（每个阶段留证据）

`logs/` 下每步一个文件：编译日志、esptool 输出、串口抓包、屏幕照片结论。
**没有日志的结论一律视为未验证。**

## 4. 与旧产物的关系

本目录是从 S3 方法论重新走一遍的**独立成果**；旧 `out-cyd28/` 仅作参考素材，不复制其二进制、
不引用其脚本。所有脚本、补丁、镜像在本目录内自洽，可直接重跑。
