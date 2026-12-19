"""A four-card Magpie quota dashboard for the 320 × 240 display."""
from styles.style_plugins import register_style

BG = 0x0823
PANEL = 0x1148
TRACK = 0x2A71
WHITE = 0xF7BF
MUTED = 0xA595
MINT = 0x5F55
GOLD = 0xFE48
CORAL = 0xFAAA
CARD_X = (8, 164)
CARD_Y = (40, 118)


def fit(canvas, value, width):
    value = "".join(ch if ord(ch) >= 32 else " " for ch in str(value))
    limit = width / 1.34
    if canvas.text_width(value) <= limit:
        return value
    while value and canvas.text_width(value + "...") > limit:
        value = value[:-1]
    return value + "..."


def gauge(canvas, x, y, label, window):
    window = window or {}
    used = window.get("used")
    ink = MUTED
    if used is not None:
        used = max(0, min(100, int(used)))
        ink = CORAL if used >= 95 else GOLD if used >= 80 else MINT
    canvas.text(x, y, label, MUTED, 1)
    canvas.text(x + 21, y, "{}%".format(used) if used is not None else "--", ink, 2)
    if used is not None:
        canvas.fill_rect(x, y + 20, 61, 2, TRACK)
        if used:
            canvas.fill_rect(x, y + 20, max(1, 61 * used // 100), 2, ink)
    canvas.text(x, y + 26, fit(canvas, window.get("reset", "--"), 62), MUTED, 1)


def card(canvas, x, y, account):
    recent = account.get("pulse")
    active = account.get("active")
    canvas.fill_rect(x, y, 148, 72, PANEL)
    canvas.fill_rect(x, y, 148, 1, MINT if recent else TRACK)
    name = (account.get("user") or "--").split("@", 1)[0]
    caption = "CALL" if recent else "ACTIVE" if active else str(account.get("plan") or "").upper()
    canvas.text(x + 7, y + 6, fit(canvas, name, 87), WHITE, 1)
    canvas.text(x + 96, y + 6, fit(canvas, caption, 46), MINT if recent or active else MUTED, 1)
    canvas.line(x + 74, y + 24, x + 74, y + 64, TRACK)
    windows = account.get("windows") or {}
    gauge(canvas, x + 7, y + 24, "5H", windows.get("5 hours"))
    gauge(canvas, x + 81, y + 24, "7D", windows.get("7 days"))


class MagpieRouteStyle:
    name = "magpie_route"
    zh_name = "Magpie 路由"
    type = "custom"
    idle = False
    width = 320
    height = 240
    landscape = True
    font_name = "screen_2inch_compact"
    sync_visible_frame_to_second = False

    @staticmethod
    def create_dirty_regions():
        return [("header", 0, 0, 320, 40), ("upper", 0, 40, 320, 78),
                ("lower", 0, 118, 320, 78), ("work", 0, 196, 320, 44)]

    def draw_dirty(self, canvas, key, snapshot):
        self.draw_visible(canvas, snapshot)

    @staticmethod
    def draw_visible(canvas, snapshot):
        canvas.clear(BG)
        top = getattr(canvas, "origin_y", 0)
        bottom = top + getattr(canvas, "height", 240)
        data = (snapshot or {}).get("ext", {}).get("magpie_route") or {}
        accounts = data.get("planets") or []
        routes = data.get("routes") or []
        page = max(0, data.get("account_no", 1) - 1) // 4
        if top < 40:
            canvas.text(8, 6, "MAGPIE", WHITE, 2)
            model = routes[0].get("model") if routes else None
            canvas.text(123, 9, fit(canvas, model or "NO ROUTE", 190), MINT, 1)
            canvas.text(123, 23, "QUOTA USED / RESET", MUTED, 1)
        for index, account in enumerate(accounts[page * 4:page * 4 + 4]):
            y = CARD_Y[index // 2]
            if top < y + 72 and bottom > y:
                card(canvas, CARD_X[index % 2], y, account)
        if not accounts and top < 65 and bottom > 47:
            canvas.text(9, 48, "ACCOUNT DATA UNAVAILABLE", GOLD, 1)
        if bottom > 196:
            canvas.line(8, 196, 311, 196, TRACK)
            canvas.text(9, 203, "RECENT WORK", MINT, 1)
            canvas.text(9, 220, fit(canvas, data.get("title") or "NO RECENT SESSION", 300), WHITE, 1)


register_style(MagpieRouteStyle.name, MagpieRouteStyle)
