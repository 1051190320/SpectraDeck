"""提供多智能体（多 provider）用量的横屏仪表盘样式。"""

import math

from config import BLACK, BLUE, DARK, GRAY, GREEN, RED, WHITE, YELLOW
from styles.style_plugins import register_style


AGENT_CYAN = 0x05FC
AGENT_ORANGE = 0xFC40
BORDER = 0x3471
TODAY_PALETTE = (GREEN, AGENT_CYAN, BLUE)
MONTH_PALETTE = (YELLOW, AGENT_ORANGE, RED)
ROW_HEIGHT = 40
ROW_GAP = 2
RING_CENTER_X = 93
RING_CENTER_Y = 116
RING_RADIUS = 68
RING_THICKNESS = 9
ASCII_REPLACEMENTS = {
    "¥": "Y",
    "￥": "Y",
    "％": "%",
    "，": ",",
    "。": ".",
    "·": ".",
    "—": "-",
    "－": "-",
}


class MultiAgentWatchStyle:
    """参考 Codex 额度表盘布局展示多个智能体的用量占比。"""

    name = "multi_agent_watch"
    zh_name = "多智能体监控"
    type = "custom"
    idle = False
    sync_visible_frame_to_second = True
    width = 320
    height = 240
    landscape = True
    font_name = "screen_2inch_compact"

    @staticmethod
    def create_dirty_regions():
        """按条带容量拆分标题、圆环、智能体行和页脚区域。"""
        return [
            ("header", 2, 2, 316, 27),
            ("rings_top", 2, 31, 182, 82),
            ("rings_bottom", 2, 113, 182, 88),
            ("agent1", 186, 31, 132, ROW_HEIGHT),
            ("agent2", 186, 31 + ROW_HEIGHT + ROW_GAP, 132, ROW_HEIGHT),
            ("agent3", 186, 31 + (ROW_HEIGHT + ROW_GAP) * 2, 132, ROW_HEIGHT),
            ("agent4", 186, 31 + (ROW_HEIGHT + ROW_GAP) * 3, 132, 46),
            ("footer", 2, 205, 316, 33),
        ]

    @classmethod
    def select_dirty_regions(cls, previous, current):
        """用量对象变化时刷新整个面板，时间变化只刷新标题。"""
        old_data = (previous or {}).get("ext", {}).get("multi_agent_watch", {})
        new_data = (current or {}).get("ext", {}).get("multi_agent_watch", {})
        if old_data != new_data:
            return cls.create_dirty_regions()
        if (previous or {}).get("timestamp") != (current or {}).get("timestamp"):
            return [cls.create_dirty_regions()[0]]
        return []

    @staticmethod
    def _visible(canvas, top, bottom):
        """判断指定纵向区域是否与当前条带画布相交。"""
        origin = getattr(canvas, "origin_y", 0)
        height = getattr(canvas, "height", 240)
        return origin < bottom and origin + height > top

    @staticmethod
    def _advance(canvas, text, scale=1):
        """返回校准后的排版宽度。

        设备原生画布在 scale1 下 text_width 比实际渲染窄约 33%（实测 90 vs 120），
        scale2 基本准确；这里统一按实测系数修正，避免文字相撞或被裁。
        """
        width = canvas.text_width(str(text), scale)
        factor = 1.33 if scale == 1 else 1.0
        return int(width * factor) + 1

    @staticmethod
    def _number(value, default=0):
        """把未知输入安全转换为浮点数。"""
        try:
            return float(value)
        except (TypeError, ValueError):
            return float(default)

    @staticmethod
    def _read_data(snapshot):
        """从 snapshot.ext.multi_agent_watch 读取聚合对象。"""
        return (snapshot or {}).get("ext", {}).get("multi_agent_watch", {}) or {}

    @staticmethod
    def _ascii(value):
        """把文本压缩成 5x7 字体可显示的 ASCII，避免出现乱码方块。"""
        text = str(value if value is not None else "")
        out = []
        for char in text:
            if char in ASCII_REPLACEMENTS:
                out.append(ASCII_REPLACEMENTS[char])
            elif ord(char) < 128:
                out.append(char)
        return "".join(out)

    @classmethod
    def _fit(cls, canvas, value, max_width, scale=1):
        """按像素宽度裁剪文本，必要时追加省略号，避免与相邻元素重叠。"""
        text = cls._ascii(value)
        if not text or max_width <= 0:
            return ""
        if cls._advance(canvas, text, scale) <= max_width:
            return text
        trimmed = text
        while trimmed and cls._advance(canvas, trimmed + ".", scale) > max_width:
            trimmed = trimmed[:-1]
        return (trimmed + ".") if trimmed else ""

    @staticmethod
    def _frame(canvas, x, y, width, height, color=BORDER):
        """使用单像素线条绘制信息卡边框。"""
        canvas.line(x, y, x + width - 1, y, color)
        canvas.line(x, y + height - 1, x + width - 1, y + height - 1, color)
        canvas.line(x, y, x, y + height - 1, color)
        canvas.line(x + width - 1, y, x + width - 1, y + height - 1, color)

    @classmethod
    def _right_text(cls, canvas, right, y, value, color, scale=1):
        """依据右边界对齐绘制文本（使用校准宽度，保证不越界）。"""
        text = str(value)
        canvas.text(right - cls._advance(canvas, text, scale), y, text, color, scale)

    @classmethod
    def _center_text(cls, canvas, center_x, y, value, color, scale=1):
        """依据指定圆心水平居中绘制文本（使用校准宽度）。"""
        text = str(value)
        canvas.text(
            center_x - cls._advance(canvas, text, scale) // 2, y, text, color, scale
        )

    @staticmethod
    def _rgb565_components(color):
        """把 RGB565 颜色拆分为红绿蓝分量。"""
        return (color >> 11) & 0x1F, (color >> 5) & 0x3F, color & 0x1F

    @classmethod
    def _mix_color(cls, start, end, ratio):
        """在 RGB565 空间中线性插值两种颜色。"""
        ratio = max(0.0, min(1.0, ratio))
        red_a, green_a, blue_a = cls._rgb565_components(start)
        red_b, green_b, blue_b = cls._rgb565_components(end)
        red = int(round(red_a + (red_b - red_a) * ratio))
        green = int(round(green_a + (green_b - green_a) * ratio))
        blue = int(round(blue_a + (blue_b - blue_a) * ratio))
        return (red << 11) | (green << 5) | blue

    @classmethod
    def _gradient_color(cls, progress, palette):
        """沿圆环角度生成由三色调色板定义的连续渐变。"""
        progress = max(0.0, min(1.0, progress))
        if progress < 0.5:
            return cls._mix_color(palette[0], palette[1], progress * 2)
        return cls._mix_color(palette[1], palette[2], (progress - 0.5) * 2)

    @classmethod
    def _ring(cls, canvas, center_x, center_y, radius, thickness, percent, palette):
        """逐像素绘制抗锯齿渐变圆环和圆角弧段端帽。"""
        ratio = max(0.0, min(100.0, cls._number(percent))) / 100
        inner_radius = radius - thickness
        middle_radius = (radius + inner_radius) / 2
        cap_radius = thickness / 2
        end_angle = -math.pi / 2 + math.pi * 2 * ratio
        start_x, start_y = center_x, center_y - middle_radius
        end_x = center_x + math.cos(end_angle) * middle_radius
        end_y = center_y + math.sin(end_angle) * middle_radius
        origin_y = getattr(canvas, "origin_y", 0)
        view_height = getattr(canvas, "height", 240)
        top = max(center_y - radius - 1, origin_y)
        bottom = min(center_y + radius + 1, origin_y + view_height - 1)

        for point_y in range(int(top), int(bottom) + 1):
            delta_y = point_y - center_y
            for point_x in range(center_x - radius - 1, center_x + radius + 2):
                delta_x = point_x - center_x
                distance = math.sqrt(delta_x * delta_x + delta_y * delta_y)
                outer = max(0.0, min(1.0, radius + 0.5 - distance))
                inner = max(0.0, min(1.0, distance - inner_radius + 0.5))
                coverage = outer * inner
                if coverage <= 0:
                    continue
                angle = math.atan2(delta_y, delta_x) + math.pi / 2
                if angle < 0:
                    angle += math.pi * 2
                progress = angle / (math.pi * 2)
                sector = ratio >= 1 or (ratio > 0 and progress <= ratio)
                active = 1.0 if sector else 0.0
                start_distance = end_distance = 9999
                if 0 < ratio < 1:
                    start_distance = math.sqrt((point_x - start_x) ** 2 + (point_y - start_y) ** 2)
                    end_distance = math.sqrt((point_x - end_x) ** 2 + (point_y - end_y) ** 2)
                    active = max(
                        active,
                        max(0.0, min(1.0, cap_radius + 0.5 - min(start_distance, end_distance))),
                    )
                base = cls._mix_color(BLACK, DARK, coverage)
                if active <= 0:
                    canvas.pixel(point_x, point_y, base)
                    continue
                gradient_at = (
                    min(progress, ratio)
                    if sector
                    else (0 if start_distance <= end_distance else ratio)
                )
                gradient = cls._gradient_color(gradient_at, palette)
                foreground = cls._mix_color(DARK, gradient, active)
                canvas.pixel(point_x, point_y, cls._mix_color(BLACK, foreground, coverage))

    @classmethod
    def _draw_header(cls, canvas, data, snapshot):
        """绘制标题、当前智能体名称和快照时间。"""
        canvas.line(2, 27, 317, 27, BORDER)
        # 左侧大字显示"当前使用的智能体"，右侧小字显示时间
        time_text = "--:--"
        timestamp = str((snapshot or {}).get("timestamp") or "")
        if len(timestamp) >= 16:
            time_text = timestamp[11:16]
        time_width = cls._advance(canvas, time_text, 1)
        name = cls._fit(canvas, data.get("current_name") or "--", 309 - time_width - 24, 2)
        canvas.text(8, 6, name, AGENT_CYAN, 2)
        cls._right_text(canvas, 309, 10, time_text, GRAY, 1)

    @classmethod
    def _draw_rings(cls, canvas, data):
        """绘制当前智能体在所选指标上的占比环、数值与说明。"""
        share = max(0.0, min(100.0, cls._number(data.get("current_share"))))
        month_share = max(0.0, min(100.0, cls._number(data.get("current_share_month"))))
        cls._ring(canvas, RING_CENTER_X, RING_CENTER_Y, RING_RADIUS, RING_THICKNESS, share, TODAY_PALETTE)
        cls._ring(
            canvas,
            RING_CENTER_X,
            RING_CENTER_Y,
            RING_RADIUS - 12,
            RING_THICKNESS - 1,
            month_share,
            MONTH_PALETTE,
        )
        # 图例：两个色块并排，宽度按文字实际宽度分配，避免压到圆环
        window_en = "MONTH" if data.get("window") == "month" else "TODAY"
        metric_en = cls._ascii(data.get("metric_label_en") or "COST") or "COST"
        # 圆心：占比、数值、窗口+指标（宽度都按内孔直径裁剪）
        inner_width = (RING_RADIUS - RING_THICKNESS - 12 - (RING_THICKNESS - 1)) * 2 - 8
        share_text = "{}%".format(int(round(share)))
        cls._center_text(canvas, RING_CENTER_X, 84, share_text, AGENT_CYAN, 2)
        full_value = cls._ascii(data.get("current_value_text") or "--")
        if cls._advance(canvas, full_value, 2) <= inner_width:
            cls._center_text(canvas, RING_CENTER_X, 106, full_value, WHITE, 2)
        elif cls._advance(canvas, full_value, 1) <= inner_width:
            cls._center_text(canvas, RING_CENTER_X, 110, full_value, WHITE, 1)
        else:
            cls._center_text(canvas, RING_CENTER_X, 110, cls._fit(canvas, full_value, inner_width, 1), WHITE, 1)
        cls._center_text(canvas, RING_CENTER_X, 132, cls._fit(canvas, metric_en, inner_width, 1), GRAY, 1)


    @classmethod
    def _draw_agent_row(cls, canvas, agent, index, data):
        """绘制单个智能体的名称、指标数值与占比条。"""
        y = 31 + (ROW_HEIGHT + ROW_GAP) * index
        current = bool(agent.get("current"))
        cls._frame(canvas, 186, y, 132, ROW_HEIGHT - 2, AGENT_CYAN if current else BORDER)
        if current:
            # 当前行：左侧强调条 + 青色名称，不再占用右上角（那里要留给数值）
            canvas.fill_rect(186, y, 3, ROW_HEIGHT - 2, AGENT_CYAN)
        value_text = cls._ascii(agent.get("value_text") or "--")
        name_text = cls._ascii(agent.get("name") or agent.get("key") or "--")
        # 名称在第一行、数值在第二行，各自独占整行宽度（不再互相挤占）
        line_width = 132 - 8 - 5
        name = cls._fit(canvas, name_text, line_width, 1)
        scale = 2 if cls._advance(canvas, value_text, 2) <= line_width else 1
        canvas.text(191, y + 4, name, AGENT_CYAN if current else WHITE, 1)
        cls._right_text(canvas, 309, y + 18 if scale == 1 else y + 15, value_text, WHITE, scale)
        share = max(0.0, min(100.0, cls._number(agent.get("share"))))
        bar_y = y + ROW_HEIGHT - 8
        canvas.fill_rect(191, bar_y, 118, 3, DARK)
        filled = int(118 * share / 100)
        if filled > 0:
            canvas.fill_rect(191, bar_y, filled, 3, AGENT_CYAN if current else GRAY)

    @classmethod
    def _draw_legend(cls, canvas, data, top):
        """在右列留白处绘制圆环图例，空间不足时自动跳过。"""
        if top + 20 > 202:
            return
        window_en = "MONTH" if data.get("window") == "month" else "TODAY"
        canvas.fill_rect(188, top + 2, 5, 5, AGENT_CYAN)
        canvas.text(197, top, cls._fit(canvas, window_en + " SHARE", 118, 1), GRAY, 1)
        canvas.fill_rect(188, top + 12, 5, 5, AGENT_ORANGE)
        canvas.text(197, top + 10, "MONTH SHARE", GRAY, 1)

    @classmethod
    def _draw_agents(cls, canvas, data):
        """绘制智能体行，并在其下方留白处绘制图例。"""
        agents = [item for item in (data.get("agents") or []) if isinstance(item, dict)]
        for index, agent in enumerate(agents[:4]):
            cls._draw_agent_row(canvas, agent, index, data)
        rows = min(len(agents), 4)
        cls._draw_legend(canvas, data, 31 + rows * (ROW_HEIGHT + ROW_GAP) + 2)
        if not agents:
            canvas.text(196, 110, "NO AGENT DATA", YELLOW, 1)

    @classmethod
    def _draw_footer(cls, canvas, data):
        """绘制更新时间、智能体数量与指标合计。"""
        canvas.line(2, 205, 317, 205, BORDER)
        collected = cls._ascii(str(data.get("collected_at", "--:--:--"))[:8])
        update_text = "UPDATE " + collected
        canvas.text(8, 216, update_text, WHITE, 1)
        count = int(cls._number(data.get("agent_count")))
        count_x = 8 + cls._advance(canvas, update_text, 1) + 10
        canvas.text(count_x, 216, "{} AG".format(count), GRAY, 1)
        metric_en = cls._ascii(data.get("metric_label_en") or "COST") or "COST"
        total_text = "{} {}".format(metric_en, cls._ascii(data.get("metric_total_text") or "--"))
        ok = str(data.get("status") or "ok") == "ok"
        # 右侧合计给 8px 与左侧留白，再按剩余宽度裁剪
        room = 309 - (count_x + cls._advance(canvas, "{} AG".format(count), 1) + 10)
        fit_total = cls._fit(canvas, total_text, max(24, room), 1)
        cls._right_text(canvas, 309, 216, fit_total, GREEN if ok else YELLOW, 1)

    @classmethod
    def _draw_region(cls, canvas, key, data, snapshot=None):
        """根据脏区域键绘制对应组件。"""
        if key == "header":
            cls._draw_header(canvas, data, snapshot)
        elif key in ("rings_top", "rings_bottom"):
            cls._draw_rings(canvas, data)
        elif key.startswith("agent"):
            cls._draw_agents(canvas, data)
        elif key == "footer":
            cls._draw_footer(canvas, data)

    @classmethod
    def draw_visible(cls, canvas, snapshot):
        """绘制当前条带内可见的多智能体仪表盘。"""
        canvas.clear(BLACK)
        data = cls._read_data(snapshot)
        if cls._visible(canvas, 2, 28):
            cls._draw_header(canvas, data, snapshot)
        if cls._visible(canvas, 31, 201):
            cls._draw_rings(canvas, data)
            cls._draw_agents(canvas, data)
        if cls._visible(canvas, 205, 238):
            cls._draw_footer(canvas, data)

    @classmethod
    def draw_dirty(cls, canvas, key, snapshot):
        """清空并重绘指定横屏动态区域。"""
        canvas.clear(BLACK)
        cls._draw_region(canvas, key, cls._read_data(snapshot), snapshot)


def create_multi_agent_watch_style():
    """创建多智能体监控样式实例。"""
    return MultiAgentWatchStyle()


register_style(MultiAgentWatchStyle.name, create_multi_agent_watch_style)
