"""实现指定 Wi-Fi 名称和密码的连接命令。"""

from command.base import CommandError, CommandStrategy


class WifiSetCommand(CommandStrategy):
    """发起 Wi-Fi 连接请求。

    CYD 无 PSRAM，connect() 内部会阻塞等待连接结果（最长 15 秒）。
    如果在这个命令里同步等待，整个主循环会被占住，上位机的心跳和
    其它请求全部超时——表现就是"切换一次 WiFi 后设备响应异常"。
    所以这里只发起连接、立刻返回，由主循环的 update() 推进状态。
    """

    name = "wifi.set"

    def execute(self, params, context):
        """校验参数并异步发起连接。"""
        ssid = params.get("ssid")
        password = params.get("password", "")
        if not isinstance(ssid, str) or not ssid.strip():
            raise CommandError("WIFI_SSID_REQUIRED")
        if not isinstance(password, str):
            raise CommandError("WIFI_PASSWORD_MUST_BE_STRING")
        wifi = context.service("wifi")
        try:
            # 只下发连接请求，不等待结果。
            wifi.begin_connect(ssid, password or "")
        except (OSError, RuntimeError, ValueError) as error:
            raise CommandError("WIFI_CONNECT_FAILED:{}".format(error))
        return {
            "connected": wifi.is_connected(),
            "pending": True,
            "wifi": wifi.status(),
        }


COMMAND_STRATEGY = WifiSetCommand()
