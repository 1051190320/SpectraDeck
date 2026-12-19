"""发现、注册并分发 command 目录中的 JSON 命令策略。"""

import os

from command.base import CommandContext, CommandError


# 冻结固件里 command/*.py 编进 flash，文件系统没有该目录，
# os.listdir 拿不到任何文件名 → 所有命令都没注册 → 上位机收到
# UNKNOWN_COMMAND:style.list。这里显式列出要加载的策略模块，
# 与目录扫描结果保持一致（新增命令需同步此清单）。
_CYD_BUILTIN_COMMAND_MODULES = (
    "config_update",
    "reboot",
    "screenshot",
    "sdk_bootloader",
    "style_delete",
    "style_list",
    "upgrade",
    "upload_style",
    "websocket_client_update",
    "websocket_clients_list",
    "wifi_forget",
    "wifi_list",
    "wifi_set",
)


class CommandRegistry:
    """使用策略名称维护可扩展的命令处理器集合。"""

    def __init__(self, response_writer, services=None):
        """创建空注册表并初始化命令上下文。"""
        self._strategies = {}
        self._context = CommandContext(response_writer, services)

    def register(self, strategy):
        """注册一个具有唯一非空名称的命令策略。"""
        name = getattr(strategy, "name", None)
        if not isinstance(name, str) or not name:
            raise ValueError("INVALID_COMMAND_NAME")
        self._strategies[name] = strategy

    def discover(self, directory="command"):
        """加载所有公开了 COMMAND_STRATEGY 的策略模块。

        优先使用固件内置清单（冻结后文件系统没有 command 目录）；
        若清单为空则回退到目录扫描，兼容未冻结的开发环境。
        """
        module_names = list(_CYD_BUILTIN_COMMAND_MODULES)
        if not module_names:
            try:
                names = os.listdir(directory)
            except OSError:
                names = []
            module_names = [
                filename[:-3] for filename in names
                if filename.endswith(".py") and not filename.startswith("_")
                and filename[:-3] not in ("base", "registry")
            ]
        for module_name in module_names:
            try:
                module = __import__(
                    "command." + module_name,
                    None,
                    None,
                    ("COMMAND_STRATEGY",),
                )
            except ImportError:
                continue
            strategy = getattr(module, "COMMAND_STRATEGY", None)
            if strategy is not None:
                self.register(strategy)
        return self

    def dispatch(self, message):
        """校验命令信封并交给匹配的策略执行。"""
        command = message.get("command")
        request_id = message.get("request_id")
        params = message.get("params", {})
        if not isinstance(command, str) or not command:
            raise CommandError("COMMAND_REQUIRED")
        if not isinstance(params, dict):
            raise CommandError("PARAMS_MUST_BE_OBJECT")
        strategy = self._strategies.get(command)
        if strategy is None:
            raise CommandError("UNKNOWN_COMMAND:" + command)
        self._context.request_id = request_id
        try:
            result = strategy.execute(params, self._context)
            if result is not None:
                self._context.respond("ok", command, result, request_id)
            return result
        finally:
            self._context.request_id = None
