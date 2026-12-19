"""Four configurable quote rows with explicit unavailable states."""
from styles.style_plugins import register_style


class MarketWatch:
    name = "market_watch"
    zh_name = "自选行情"
    type = "custom"
    idle = False
    width, height, landscape = 320, 240, True
    font_name = "screen_2inch_compact"
    sync_visible_frame_to_second = False

    @staticmethod
    def create_dirty_regions():
        return [("quotes", 0, 0, 320, 240)]

    def draw_dirty(self, canvas, key, snapshot):
        self.draw_visible(canvas, snapshot)

    @staticmethod
    def draw_visible(c, snapshot):
        c.clear(0x0842)
        d = (snapshot or {}).get("ext", {}).get("market_watch") or {}
        c.text(10, 8, str(d.get("title") or "MARKET WATCH")[:22], 0xFFFF, 1)
        for i, quote in enumerate((d.get("quotes") or [])[:4]):
            y = 38 + i * 42
            c.line(10, y - 4, 309, y - 4, 0x29AE)
            c.text(10, y, str(quote.get("symbol", "--"))[:12], 0xB5BA, 1)
            price = quote.get("price")
            c.text(128, y, str(price)[:12] if price is not None else "--", 0xFFFF, 2)
            change = quote.get("change")
            caption = str(quote.get("currency") or "UNAVAILABLE")
            if d.get("show_change") and change is not None:
                caption += "  {:+.2f}%".format(change)
            c.text(128, y + 23, caption[:23], 0x5F55 if change is not None and change >= 0 else 0xFAAA, 1)
        c.text(10, 222, "PUBLIC QUOTES " + str(d.get("updated") or "--"), 0xB5BA, 1)


register_style(MarketWatch.name, MarketWatch)
