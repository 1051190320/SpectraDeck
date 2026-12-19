"""Render the real Magpie style with illustrative data. Requires Pillow."""
from pathlib import Path
import runpy
import sys
import types
from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parents[1]
module = types.ModuleType("styles.style_plugins")
module.register_style = lambda *args: None
sys.modules[module.__name__] = module
style = runpy.run_path(str(root / "plugins/magpie_route/style_magpie_route.py"))["MagpieRouteStyle"]
font_path = "C:/Windows/Fonts/consola.ttf"
SCALE = 4


def rgb(value):
    return ((value >> 11) * 255 // 31, ((value >> 5) & 63) * 255 // 63, (value & 31) * 255 // 31)


class Canvas:
    origin_y = 0
    height = 240

    def __init__(self):
        self.image = Image.new("RGB", (320 * SCALE, 240 * SCALE))
        self.draw = ImageDraw.Draw(self.image)

    def clear(self, color):
        self.draw.rectangle((0, 0, 320 * SCALE, 240 * SCALE), fill=rgb(color))

    def fill_rect(self, x, y, width, height, color):
        self.draw.rectangle((x * SCALE, y * SCALE, (x + width) * SCALE - 1, (y + height) * SCALE - 1), fill=rgb(color))

    def line(self, x, y, xx, yy, color):
        self.draw.line((x * SCALE, y * SCALE, xx * SCALE, yy * SCALE), fill=rgb(color), width=SCALE)

    def text_width(self, text, scale=1):
        return len(text) * 4.5 * scale

    def text(self, x, y, text, color, scale=1):
        font = ImageFont.truetype(font_path, 9 * scale * SCALE)
        self.draw.text((x * SCALE, (y - 2) * SCALE), str(text), font=font, fill=rgb(color))


accounts = []
for index, (five, week) in enumerate(((28, 16), (65, 42), (96, 73), (8, 12))):
    accounts.append({"user": "account-{}@example.com".format(index + 1), "plan": "plus",
                     "active": index == 0, "pulse": index == 0,
                     "windows": {"5 hours": {"used": five, "reset": "1h 20m"},
                                 "7 days": {"used": week, "reset": "3d 8h"}}})
canvas = Canvas()
style.draw_visible(canvas, {"ext": {"magpie_route": {"planets": accounts,
                   "routes": [{"model": "group/v2"}], "title": "Build screen dashboard"}}})
output = root / "market/previews/magpie_route.png"
output.parent.mkdir(parents=True, exist_ok=True)
canvas.image.save(output)
print(output)
