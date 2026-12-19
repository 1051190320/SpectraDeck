"""ST7789 panel on NiceMCU-S3-2.8IPS V1.0."""

from .base import LcdDevice
from .profiles import LcdBacklightProfile, LcdPanelProfile, LcdPinProfile


class NiceMcuS3Display(LcdDevice):
    panel_profile = LcdPanelProfile(
        "nicemcu-s3-2.8ips", "st7789", "2.8inch", 0, "onboard",
        240, 320, 0, 0, "st7789_nicemcu_s3_2_8ips",
    )
    pin_profile = LcdPinProfile(
        2, 12, 11, 10, 9, None,
        LcdBacklightProfile.pwm(45, active_high=True),
        baudrate=40_000_000,
    )


LCD_DEVICE_CLASS = NiceMcuS3Display
LCD_DEVICE_ALIASES = ("nicemcu-s3-2.8ips-v1.0",)
