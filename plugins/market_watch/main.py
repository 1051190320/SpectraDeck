"""Configurable public quotes. Missing prices remain unknown."""
import datetime
import json
import re
import urllib.parse
import urllib.request


def collect(config_json="{}"):
    config = json.loads(config_json or "{}")
    symbols = list(dict.fromkeys(s.strip().upper() for s in str(config.get("symbols", "AAPL,MSFT,USDT-USD,BTC-USD")).split(",") if s.strip()))
    if not symbols or len(symbols) > 4 or any(not re.fullmatch(r"[A-Z0-9.^=:-]{1,24}", s) for s in symbols):
        raise ValueError("请输入 1 至 4 个有效代码，以逗号分隔")
    rows = []
    for symbol in symbols:
        row = {"symbol": symbol, "price": None, "change": None, "currency": "", "status": "unavailable"}
        url = "https://query1.finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(symbol, safe="") + "?interval=1d&range=1d"
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "SpectraDeck-MarketWatch/1.0"})
            with urllib.request.urlopen(request, timeout=2) as response:
                raw = response.read(256 * 1024 + 1)
            if len(raw) > 256 * 1024:
                raise ValueError("Response too large")
            meta = json.loads(raw)["chart"]["result"][0]["meta"]
            price = meta.get("regularMarketPrice")
            previous = meta.get("chartPreviousClose") or meta.get("previousClose")
            if type(price) in (int, float):
                row.update(price=round(price, 4), currency=str(meta.get("currency") or ""), status="ok")
                if type(previous) in (int, float) and previous > 0:
                    row["change"] = round((price / previous - 1) * 100, 2)
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            pass
        rows.append(row)
    return {"title": str(config.get("title") or "MARKET WATCH")[:32],
            "show_change": bool(config.get("show_change", True)), "quotes": rows,
            "updated": datetime.datetime.now().strftime("%H:%M:%S"), "source": "Yahoo Finance"}
