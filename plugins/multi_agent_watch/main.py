#!/usr/bin/env python3
"""汇总多个智能体（DSH provider）的用量与花费，供横屏监控面板展示。"""

import datetime as dt
import json
import os
from pathlib import Path


MAX_TAIL_BYTES = 4 * 1024 * 1024
METRICS = ("cost", "calls", "tokens")
METRIC_LABELS = {"cost": "花费", "calls": "调用", "tokens": "TOKENS"}
METRIC_LABELS_EN = {"cost": "COST", "calls": "CALLS", "tokens": "TOKENS"}
# provider 内部 id → 面板上显示的智能体产品名（可用 name_map 配置覆盖/追加）
DEFAULT_NAME_MAP = {
    "deepseek-official": "DeepSeek",
    "deepseek-account": "DeepSeek",
    "openai-codex": "Codex",
    "workbuddy": "WorkBuddy",
    "yysd": "CCSwitch",
    "vision-toolkit-yysd": "Vision",
    "kimi-coding": "Kimi",
    "minimax": "MiniMax",
    "minimax-cn": "MiniMax",
    "moonshotai": "Moonshot",
    "moonshotai-cn": "Moonshot",
    "opencode-go": "OpenCode",
    "openrouter": "OpenRouter",
    "zai": "Z.ai",
    "zai-coding-cn": "Z.ai",
}
WINDOWS = ("today", "month")
WINDOW_LABELS = {"today": "今日", "month": "本月"}
DEFAULT_UNIT = "CNY"
UNIT_ASCII_MAP = {"¥": "Y", "￥": "Y", "＄": "$", "€": "E", "£": "L"}
DATE_FORMAT = "%Y-%m-%d"


def _resolve_dsh_home(config):
    """按面板配置、环境变量和用户目录的顺序解析 DSH 数据目录。"""
    configured = str(config.get("dsh_home", "")).strip()
    raw_path = configured or os.environ.get("DSH_HOME", "")
    if not raw_path:
        raw_path = str(Path.home() / ".dsh")
    return Path(os.path.expandvars(raw_path)).expanduser()


def _read_json(path, default):
    """读取 JSON 文件，缺失或损坏时返回默认值。"""
    try:
        with path.open("r", encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, ValueError):
        return default


def _pretty_name(key):
    """把 provider 标识转换成面板上的短名称。"""
    text = str(key or "").replace("_", " ").replace("-", " ").strip()
    if not text:
        return "--"
    return " ".join(part[:1].upper() + part[1:] for part in text.split())


def _parse_name_map(raw):
    """解析 `provider=显示名` 形式的自定义映射。"""
    mapping = {}
    text = str(raw or "").replace("，", ",").replace(";", ",").replace("\n", ",")
    for chunk in text.split(","):
        if not chunk.strip():
            continue
        for separator in ("=", ":"):
            if separator in chunk:
                key, value = chunk.split(separator, 1)
                key = key.strip()
                value = value.strip()
                if key and value:
                    mapping[key] = value
                break
    return mapping


def _display_names(dsh_home):
    """从 provider 快照中读取 provider 的展示名称。"""
    snapshots = _read_json(dsh_home / "dsh-usage" / "provider-snapshots.json", {})
    names = {}
    for key, item in (snapshots.get("providers") or {}).items():
        display = str((item or {}).get("displayName") or "").strip() if isinstance(item, dict) else ""
        # 快照里的 displayName 常常就是 id 本身，这时优先用内置映射
        if display and display.lower() != str(key).lower():
            names[str(key)] = display
    for key, value in DEFAULT_NAME_MAP.items():
        names.setdefault(key, value)
    return names


def _tail_lines(path, budget):
    """以有限内存从文件尾部读取文本行，返回由新到旧的迭代器。"""
    try:
        size = path.stat().st_size
        with path.open("rb") as stream:
            if size > budget:
                stream.seek(size - budget)
                content = stream.read(budget)
                newline = content.find(b"\n")
                content = content[newline + 1:] if newline >= 0 else b""
            else:
                content = stream.read()
    except OSError:
        return []
    return list(reversed(content.decode("utf-8", errors="replace").splitlines()))


def _today_totals(dsh_home, day_start_ms):
    """按调用记录统计今日各 provider 的花费、调用数与 token。"""
    totals = {}
    for line in _tail_lines(dsh_home / "dsh-bill" / "records.jsonl", MAX_TAIL_BYTES):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if int(record.get("time") or 0) < day_start_ms:
            break
        provider = str(record.get("provider") or "unknown")
        bucket = totals.setdefault(
            provider, {"cost": 0.0, "calls": 0, "tokens": 0, "models": {}}
        )
        bucket["cost"] += float(record.get("usd") or 0.0)
        bucket["calls"] += 1
        tokens = (
            int(record.get("inputTokens") or 0)
            + int(record.get("outputTokens") or 0)
            + int(record.get("cacheReadTokens") or 0)
        )
        bucket["tokens"] += tokens
        model = str(record.get("displayName") or record.get("model") or "")
        if model:
            bucket["models"][model] = bucket["models"].get(model, 0) + tokens
    return totals


def _ledger_window(dsh_home, today_key):
    """从用量账本汇总本月（不含今日）与今日数据，作为补充来源。"""
    ledger = _read_json(dsh_home / "dsh-usage" / "usage-ledger.json", {})
    month_prefix = today_key[:7]
    month = {}
    today = {}
    for day_key, providers in (ledger.get("days") or {}).items():
        if not str(day_key).startswith(month_prefix):
            continue
        for provider, models in (providers or {}).items():
            for values in (models or {}).values():
                if not isinstance(values, dict):
                    continue
                target = today if day_key == today_key else month
                bucket = target.setdefault(provider, {"cost": 0.0, "calls": 0, "tokens": 0})
                bucket["cost"] += float(values.get("cost") or 0.0)
                bucket["calls"] += int(values.get("calls") or 0)
                bucket["tokens"] += (
                    int(values.get("inputTokens") or 0)
                    + int(values.get("outputTokens") or 0)
                    + int(values.get("cacheReadTokens") or 0)
                )
    return month, today


def _ascii_unit(unit):
    """把金额单位转换成设备 5x7 字体可显示的 ASCII 形式。"""
    text = str(unit or "").strip()
    return "".join(UNIT_ASCII_MAP.get(char, char if ord(char) < 128 else "") for char in text)


def _format_value(metric, value, unit):
    """按指标类型格式化数值文本。"""
    value = float(value or 0)
    if metric == "cost":
        return "{}{:.2f}".format(_ascii_unit(unit), value)
    if metric == "calls":
        return "{:d}".format(int(value))
    if value >= 1000000:
        return "{:.1f}M".format(value / 1000000)
    if value >= 1000:
        return "{:.1f}K".format(value / 1000)
    return "{:d}".format(int(value))


def _metric_value(agent, metric, window):
    """读取指定指标在指定时间窗内的数值。"""
    if metric == "cost":
        return agent["month_cost"] if window == "month" else agent["today_cost"]
    if metric == "calls":
        return agent["month_calls"] if window == "month" else agent["today_calls"]
    return agent["month_tokens"] if window == "month" else agent["today_tokens"]


def _parse_filter(raw):
    """解析智能体白名单（逗号/空格分隔，留空表示全部）。"""
    text = str(raw or "").replace("，", ",")
    for separator in (",", ";", " "):
        text = text.replace(separator, ",")
    return {item.strip() for item in text.split(",") if item.strip()}


def _pick_current(configured, agents):
    """确定当前智能体：面板选择优先，其次取今日花费最高的一个。"""
    configured = str(configured or "").strip()
    keys = [item["key"] for item in agents]
    if configured and configured != "auto":
        return configured
    if agents:
        return max(agents, key=lambda item: (item["today_cost"], item["today_tokens"]))["key"]
    return keys[0] if keys else ""


def collect(config_json):
    """采集各智能体用量，并按配置选择指标、时间窗与智能体范围。"""
    config = json.loads(config_json or "{}")
    dsh_home = _resolve_dsh_home(config)
    unit = str(config.get("unit") or DEFAULT_UNIT).strip() or DEFAULT_UNIT
    unit = _ascii_unit(unit) or "Y"
    try:
        limit = max(2, min(4, int(config.get("max_agents", 4))))
    except (TypeError, ValueError):
        limit = 4
    metric = str(config.get("metric") or "cost").strip().lower()
    if metric not in METRICS:
        metric = "cost"
    window = str(config.get("window") or "today").strip().lower()
    if window not in WINDOWS:
        window = "today"
    allowed = _parse_filter(config.get("agent_filter"))

    now = dt.datetime.now().astimezone()
    today_key = now.strftime(DATE_FORMAT)
    day_start_ms = int(
        now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000
    )

    today_records = _today_totals(dsh_home, day_start_ms)
    month_ledger, today_ledger = _ledger_window(dsh_home, today_key)
    names = _display_names(dsh_home)
    names.update(_parse_name_map(config.get("name_map")))

    keys = set(month_ledger) | set(today_records) | set(today_ledger)
    agents = []
    for key in keys:
        record = today_records.get(key) or {}
        ledger_today = today_ledger.get(key) or {}
        ledger_month = month_ledger.get(key) or {}
        today_cost = float(record.get("cost") or 0.0) or float(ledger_today.get("cost") or 0.0)
        today_calls = int(record.get("calls") or 0) or int(ledger_today.get("calls") or 0)
        today_tokens = int(record.get("tokens") or 0) or int(ledger_today.get("tokens") or 0)
        models = record.get("models") or {}
        agents.append(
            {
                "key": key,
                "name": names.get(key) or _pretty_name(key),
                "today_cost": round(today_cost, 2),
                "today_calls": today_calls,
                "today_tokens": today_tokens,
                "month_cost": round(float(ledger_month.get("cost") or 0.0) + today_cost, 2),
                "month_calls": int(ledger_month.get("calls") or 0) + today_calls,
                "month_tokens": int(ledger_month.get("tokens") or 0) + today_tokens,
                "top_model": max(models, key=models.get) if models else "",
            }
        )

    # 选择性调用数据：只保留白名单里的智能体
    if allowed:
        agents = [item for item in agents if item["key"] in allowed]

    for item in agents:
        item["value"] = _metric_value(item, metric, window)
        item["value_text"] = _format_value(metric, item["value"], unit)
        item["value_month"] = _metric_value(item, metric, "month")

    metric_total = sum(item["value"] for item in agents) or 0.0
    metric_month_total = sum(item["value_month"] for item in agents) or 0.0
    for item in agents:
        item["share"] = (item["value"] / metric_total * 100) if metric_total else 0.0
        item["share_month"] = (
            (item["value_month"] / metric_month_total * 100) if metric_month_total else 0.0
        )

    agents.sort(key=lambda item: (item["value"], item["value_month"]), reverse=True)
    current = _pick_current(config.get("current_agent"), agents)
    if current and current not in {item["key"] for item in agents}:
        agents.append(
            {
                "key": current,
                "name": names.get(current) or _pretty_name(current),
                "today_cost": 0.0,
                "today_calls": 0,
                "today_tokens": 0,
                "month_cost": 0.0,
                "month_calls": 0,
                "month_tokens": 0,
                "top_model": "",
                "value": 0.0,
                "value_month": 0.0,
                "value_text": _format_value(metric, 0, unit),
                "share": 0.0,
                "share_month": 0.0,
            }
        )
    for item in agents:
        item["current"] = item["key"] == current

    visible = [
        item for item in agents
        if item["value"] > 0 or item["today_cost"] > 0 or item["month_cost"] > 0
    ][:limit]
    if not visible:
        visible = agents[:limit]
    current_item = next((item for item in agents if item["key"] == current), None)
    if current_item is not None and current_item not in visible:
        visible = visible[: limit - 1] + [current_item]

    total_today = sum(item["today_cost"] for item in agents) or 0.0
    total_month = sum(item["month_cost"] for item in agents) or 0.0
    return {
        "status": "ok" if agents else "empty",
        "message": "" if agents else "未找到任何智能体用量数据",
        "unit": unit,
        "metric": metric,
        "metric_label": METRIC_LABELS[metric],
        "metric_label_en": METRIC_LABELS_EN[metric],
        "window": window,
        "window_label": WINDOW_LABELS[window],
        "current": current,
        "current_name": (current_item or {}).get("name", current or "--"),
        "current_share": (current_item or {}).get("share", 0.0),
        "current_share_month": (current_item or {}).get("share_month", 0.0),
        "current_value_text": (current_item or {}).get("value_text", "--"),
        "current_today_cost": (current_item or {}).get("today_cost", 0.0),
        "current_top_model": (current_item or {}).get("top_model", ""),
        "agents": visible,
        "agent_count": len(agents),
        "filtered": bool(allowed),
        "metric_total_text": _format_value(metric, metric_total, unit),
        "totals": {
            "today_cost": round(total_today, 2),
            "month_cost": round(total_month, 2),
            "today_calls": sum(item["today_calls"] for item in agents),
            "today_tokens": sum(item["today_tokens"] for item in agents),
        },
        "collected_at": now.strftime("%H:%M:%S"),
        "today": today_key,
    }


def list_agents(context):
    """回填已检测到的智能体数量，便于确认数据源可用。"""
    data = collect(json.dumps({"current_agent": "auto"}))
    return {
        "message": "检测到 {} 个智能体（当前：{}）".format(
            data["agent_count"], data["current_name"]
        ),
        "config_patch": {},
    }
