"""Read recent Magpie routes from the local DSH billing log."""
import datetime as dt
import json
import os
import subprocess
import time
from pathlib import Path


def _json_file(path):
    try:
        with path.open(encoding="utf-8") as stream:
            value = json.load(stream)
            return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def _magpie_json(exe, command):
    try:
        result = subprocess.run([str(exe), command, "--json"], capture_output=True,
                                encoding="utf-8", timeout=5, check=True,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        items = json.loads(result.stdout)
        return items if isinstance(items, list) else []
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def _reset(value):
    try:
        end = dt.datetime.fromisoformat(value).astimezone()
        minutes = max(0, int((end - dt.datetime.now().astimezone()).total_seconds() / 60))
    except (TypeError, ValueError):
        return "--"
    if minutes >= 1440:
        return "{}d {}h".format(minutes // 1440, minutes // 60 % 24)
    if minutes >= 60:
        return "{}h {}m".format(minutes // 60, minutes % 60)
    return "{}m".format(minutes)


def _account_and_work(config):
    exe = config.get("magpie_cli") or Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "Programs/magpie/magpie.com"
    accounts = []
    items = _magpie_json(exe, "accounts")
    for item in items:
        if not isinstance(item, dict) or item.get("agent") != "codex":
            continue
        windows = {}
        for window in item.get("windows") or []:
            name, used = window.get("name"), window.get("used")
            if name in ("5 hours", "7 days") and type(used) in (float, int) and 0 <= used <= 100:
                windows[name] = {"used": round(used), "reset": _reset(window.get("resetsAt"))}
        accounts.append({"user": str(item.get("user") or "--")[:80],
                         "plan": str(item.get("plan") or "")[:16],
                         "active": bool(item.get("active")), "windows": windows})
    quota = {str(row.get("user", "")).casefold(): row.get("lastServedAt")
             for row in _magpie_json(exe, "quota")
             if isinstance(row, dict) and row.get("provider") == "codex"}
    now = dt.datetime.now().astimezone()
    for account in accounts:
        try:
            called = dt.datetime.fromisoformat(quota[account["user"].casefold()])
            account["pulse"] = 0 <= (now - called).total_seconds() < 15
        except (KeyError, TypeError, ValueError):
            account["pulse"] = False
    accounts.sort(key=lambda item: item["user"].casefold())
    index = int(time.time() // 15) % len(accounts) if accounts else 0
    sessions = _magpie_json(exe, "sessions")
    session = next((row for row in sessions if isinstance(row, dict) and row.get("agent") == "codex"), {})
    return {"account": accounts[index] if accounts else {}, "account_no": index + 1,
            "account_count": len(accounts), "planets": accounts, "title": str(session.get("title") or "")[:90],
            "last": str(session.get("last") or "")[:25]}


def collect(config_json="{}"):
    config = json.loads(config_json or "{}")
    home = Path(config.get("dsh_home") or os.environ.get("DSH_HOME") or Path.home() / ".dsh")
    dashboard = _account_and_work(config)
    path = home / "dsh-bill" / "records.jsonl"
    try:
        with path.open("rb") as stream:
            size = stream.seek(0, 2)
            start = max(0, size - 1024 * 1024)
            stream.seek(start)
            if start:
                stream.readline()
            lines = stream.read(1024 * 1024).splitlines()
    except OSError:
        return {**dashboard, "status": "missing", "routes": []}

    routes = []
    seen = set()
    for line in reversed(lines):
        try:
            record = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if not isinstance(record, dict):
            continue
        provider, model = record.get("provider"), record.get("model")
        if not isinstance(provider, str) or not provider.startswith("magpie-"):
            continue
        if not isinstance(model, str) or not model or (provider, model) in seen:
            continue
        seen.add((provider, model))
        timestamp = record.get("time")
        try:
            if isinstance(timestamp, (int, float)):
                timestamp = dt.datetime.fromtimestamp(timestamp / 1000 if timestamp > 1e11 else timestamp)
            else:
                timestamp = dt.datetime.fromisoformat(str(timestamp)).astimezone()
            clock = timestamp.strftime("%m-%d %H:%M")
        except (ValueError, OverflowError, OSError):
            clock = "--"
        routes.append({"provider": provider[:40], "model": model[:96], "time": clock})
        if len(routes) == 4:
            break
    return {**dashboard, "status": "ok" if routes else "empty", "routes": routes}
