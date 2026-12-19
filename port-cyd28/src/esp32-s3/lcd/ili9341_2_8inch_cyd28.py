"""实现 CYD（ESP32-2432S028，ESP32-D0WD-V3）板载 ILI9341 2.8 英寸屏幕设备。

与 ESP32-S3 版档案的唯一区别是硬件参数：
  * 主控换成经典 ESP32，只有 SPI(1)（HSPI）能用 IOMUX 原生脚，所以屏走 SPI(1)
  * 背光 GPIO21 高电平点亮（LEDC PWM）
  * RST 与板载 EN 相连，无独立复位脚
"""


from .base import LcdDevice
from .profiles import LcdBacklightProfile, LcdPanelProfile, LcdPinProfile


class Ili9341TwoPointEightInchCydDevice(LcdDevice):
    """适配 CYD 板载 ILI9341 2.8 英寸 240x320 SPI 屏。"""

    panel_profile = LcdPanelProfile(
        "ili9341-2.8inch-cyd28",
        "ili9341",
        "2.8inch",
        8,
        "onboard",
        240,
        320,
        0,
        0,
        "ili9341_2_8inch",
    )
    # 真机实测：本模组需要 MX（水平镜像）+ BGR，否则画面左右反、红蓝互换。
    # CYD 的背光由 GPIO21 直接驱动，高电平点亮，可用 LEDC 调光。
    pin_profile = LcdPinProfile(
        1,
        14,          # SCK
        13,          # MOSI
        15,          # CS
        2,           # DC
        33,          # RST：板上没有独立复位脚，借用未使用的扩展脚空载输出
        LcdBacklightProfile.pwm(21, active_high=True),
        baudrate=40_000_000,
        connector_pins=(
            "VCC", "GND", "CS", "RESET", "DC", "MOSI", "SCK", "LED", "MISO",
        ),
        signal_labels={
            "dc": "DC",
            "cs": "CS",
            "sck": "SCK",
            "mosi": "MOSI",
            "rst": "RST",
        },
        miso=12,
    )


    def _write_orientation(self):
        """按画面方向写 MADCTL。

        真机四组合实测结论：本模组**不需要任何额外翻转位**，
        直接用基类的横竖屏取值即可（横屏 0 度 = 0x60 = MX|MV、180 度 = 0xA0 = MY|MV）。
        色彩档案为 RGB（不反色、不 BGR），所以这里只合并 color_profile 的颜色位。
        """
        if self._landscape:
            value = 0xA0 if self._rotation == 180 else 0x60
        else:
            value = 0xC0 if self._rotation == 180 else 0x00
        value |= self._color_profile.madctl_color_bits()
        self.command(0x36, bytes((value,)))


# 工厂扫描模块时读取以下公开声明，无需维护集中式型号表。
LCD_DEVICE_CLASS = Ili9341TwoPointEightInchCydDevice
LCD_DEVICE_ALIASES = (
    "ili9341_2_8inch_cyd28",
    "ili9341-2.8inch-cyd",
    "cyd28",
)
