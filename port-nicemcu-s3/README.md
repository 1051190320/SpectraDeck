# SpectraDeck · NiceMCU-S3-2.8IPS V1.0

此目录是 ESP32-S3 N16R8 移植。屏幕为 240×320 ST7789，SPI 使用 GPIO12/11/10/9，背光 GPIO45，高电平有效。屏幕无独立复位脚，使用 ST7789 软件复位。默认启用 S3 数据 CDC，状态灯为 GPIO42。

构建脚本依赖当前机器 E:/ow 的 MicroPython SDK、ESP-IDF 工具链及已有 mpy-cross。应用入口为 src/main.py。干净文件系统需要把该入口放到设备根目录，随后复位。烧录目标为 esp32s3，合并镜像起始地址为 0x0。

第一阶段验证启动、屏幕和上位机通信。触摸与音频尚未接入 SpectraDeck。
