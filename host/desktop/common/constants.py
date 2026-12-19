"""桌面共享常量。"""

from pathlib import Path

APPLICATION_NAME = "SpectraDeck"
WINDOWS_APP_USER_MODEL_ID = "SpectraDeck.Monitor.Tray"
AUTOSTART_NAME = "SpectraDeckMonitor"
# 用户数据目录名。保留旧名仅用于首次启动时迁移已有设置。
DATA_DIRECTORY_NAME = "SpectraDeck"
LEGACY_DATA_DIRECTORY_NAMES = ("PicoMonitor",)
MONITOR_DIRECTORY = Path(__file__).resolve().parents[2]
LOG_EXPORT_SIZE = 1024 * 1024
