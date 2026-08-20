#!/usr/bin/env python3
"""Generate the illustrated Shanghai reading data report PDF."""

from __future__ import annotations

import colorsys
import io
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image
from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.pagesizes import A4, landscape, portrait
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parents[1]
REPORT_PATH = ROOT / "data" / "report.json"
COLLECTION_PATH = ROOT / "data" / "collection-sample" / "catalog.json"
HOT_ATLAS_PATH = ROOT / "data" / "cover-atlas.webp"
COLLECTION_ATLAS_PATH = ROOT / "data" / "collection-sample" / "atlas.png"
OUTPUT_PATH = ROOT / "output" / "pdf" / "上海阅读脉搏_2025_阅读数据分析报告.pdf"

PORTRAIT = portrait(A4)
LANDSCAPE = landscape(A4)

BG = HexColor("#06131d")
BG2 = HexColor("#0a222d")
PAPER = HexColor("#f3f0e7")
INK = HexColor("#143038")
MUTED = HexColor("#6b858a")
CYAN = HexColor("#64e6e4")
BLUE = HexColor("#189be3")
DEEP_BLUE = HexColor("#087f89")
CORAL = HexColor("#ff735f")
LIME = HexColor("#c7ef70")
GOLD = HexColor("#ffd166")
PALETTE = [
    HexColor("#64e6e4"), HexColor("#ff735f"), HexColor("#c7ef70"),
    HexColor("#5ea8ff"), HexColor("#c893ff"), HexColor("#ffd166"),
    HexColor("#47c9a2"), HexColor("#f38bb9"), HexColor("#81b3c8"),
    HexColor("#f0a45d"), HexColor("#75d7ff"), HexColor("#a7df83"),
]

CAT_SHORT = {
    "A": "马列主义", "B": "哲学宗教", "C": "社会科学", "D": "政治法律",
    "E": "军事", "F": "经济", "G": "文教体育", "H": "语言文字",
    "I": "文学", "J": "艺术", "K": "历史地理", "N": "自然科学",
    "O": "数理化学", "P": "天文地球", "Q": "生物科学", "R": "医药卫生",
    "S": "农业科学", "T": "工业技术", "U": "交通运输", "V": "航空航天",
    "X": "环境安全", "Z": "综合图书",
}


def register_fonts() -> None:
    pdfmetrics.registerFont(TTFont("Songti", "/System/Library/Fonts/Supplemental/Songti.ttc", subfontIndex=0))
    pdfmetrics.registerFont(TTFont("Heiti", "/System/Library/Fonts/STHeiti Medium.ttc", subfontIndex=0))
    pdfmetrics.registerFont(TTFont("HeitiLight", "/System/Library/Fonts/STHeiti Light.ttc", subfontIndex=0))


def load_data():
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    collection = json.loads(COLLECTION_PATH.read_text(encoding="utf-8"))
    return report, collection


def fmt(value) -> str:
    return f"{round(float(value)):,}"


def compact(value, digits=1) -> str:
    value = float(value)
    if abs(value) >= 10_000_000:
        return f"{value / 10_000_000:.2f}千万"
    if abs(value) >= 10_000:
        return f"{value / 10_000:.{digits}f}万"
    return fmt(value)


def pct(value, digits=1, sign=False) -> str:
    value = float(value) * 100
    prefix = "+" if sign and value > 0 else ""
    return f"{prefix}{value:.{digits}f}%"


def blend(a: Color, b: Color, t: float) -> Color:
    return Color(a.red + (b.red - a.red) * t, a.green + (b.green - a.green) * t, a.blue + (b.blue - a.blue) * t)


def wrap_lines(text: str, font: str, size: float, width: float):
    lines = []
    for paragraph in str(text).split("\n"):
        current = ""
        for char in paragraph:
            trial = current + char
            if current and pdfmetrics.stringWidth(trial, font, size) > width:
                lines.append(current)
                current = char
            else:
                current = trial
        lines.append(current)
    return lines


def draw_wrapped(c, text, x, y, width, font="HeitiLight", size=9, leading=14, color=INK, max_lines=None):
    c.setFont(font, size)
    c.setFillColor(color)
    lines = wrap_lines(text, font, size, width)
    if max_lines:
        lines = lines[:max_lines]
    for line in lines:
        c.drawString(x, y, line)
        y -= leading
    return y


def round_rect(c, x, y, w, h, fill, stroke=None, radius=10, line_width=0.6):
    c.setFillColor(fill)
    c.setStrokeColor(stroke or fill)
    c.setLineWidth(line_width)
    c.roundRect(x, y, w, h, radius, fill=1, stroke=1 if stroke else 0)


class ReportBuilder:
    def __init__(self, report, collection, output):
        self.report = report
        self.collection = collection
        self.output = output
        self.output.parent.mkdir(parents=True, exist_ok=True)
        self.c = canvas.Canvas(str(output), pagesize=PORTRAIT, pageCompression=1)
        self.c.setTitle("上海阅读脉搏 2025 - 阅读数据分析报告")
        self.c.setAuthor("上海阅读脉搏数据可视化项目")
        self.c.setSubject("上海图书馆借阅趋势、分类结构、热门书目、系列与封面样本分析")
        self.page_no = 0
        self.width, self.height = PORTRAIT
        self.hot_atlas = Image.open(HOT_ATLAS_PATH).convert("RGB")
        self.collection_atlas = Image.open(COLLECTION_ATLAS_PATH).convert("RGB")
        self.hot_books = {str(book["bib"]): book for book in report["books"]}
        self.top_2025 = sorted(report["top2025"], key=lambda d: d["rank"])
        self.annual_map = {str(row["bib_code"]): row for row in self.top_2025}
        self.cover_cache = {}

    def new_page(self, title, section, dark=False, size=LANDSCAPE):
        if self.page_no:
            self.c.showPage()
        self.page_no += 1
        self.c.setPageSize(size)
        self.width, self.height = size
        self.c.setFillColor(BG if dark else PAPER)
        self.c.rect(0, 0, self.width, self.height, fill=1, stroke=0)
        if dark:
            self.c.setStrokeColor(Color(CYAN.red, CYAN.green, CYAN.blue, alpha=.10))
            for x in range(0, int(self.width), 36):
                self.c.line(x, 0, x + 180, self.height)
        self.c.setFillColor(CYAN if dark else DEEP_BLUE)
        self.c.setFont("Heiti", 8)
        self.c.drawString(34, self.height - 28, section)
        self.c.setFillColor(white if dark else INK)
        self.c.setFont("Songti", 24)
        self.c.drawString(34, self.height - 56, title)
        self.c.setStrokeColor(Color(1, 1, 1, alpha=.16) if dark else HexColor("#c9d2ce"))
        self.c.line(34, self.height - 68, self.width - 34, self.height - 68)
        self.footer(dark)

    def footer(self, dark=False):
        self.c.setFont("HeitiLight", 6.8)
        self.c.setFillColor(Color(1, 1, 1, alpha=.52) if dark else MUTED)
        self.c.drawString(34, 18, "上海阅读脉搏 2025 · 数据窗口 2024-01 至 2026-08-17")
        self.c.drawRightString(self.width - 34, 18, f"{self.page_no:02d}")

    def cover_image(self, bib, large=False):
        key = ("hot", str(bib), large)
        if key in self.cover_cache:
            return self.cover_cache[key]
        book = self.hot_books.get(str(bib))
        if not book:
            return None
        cell_w = self.report["atlas"]["cellWidth"]
        cell_h = self.report["atlas"]["cellHeight"]
        crop = self.hot_atlas.crop((book["col"] * cell_w, book["row"] * cell_h, (book["col"] + 1) * cell_w, (book["row"] + 1) * cell_h))
        if large:
            crop = crop.resize((cell_w * 2, cell_h * 2), Image.Resampling.LANCZOS)
        stream = io.BytesIO()
        crop.save(stream, format="JPEG", quality=90)
        stream.seek(0)
        image = ImageReader(stream)
        self.cover_cache[key] = image
        return image

    def sample_cover_image(self, item_id):
        key = ("collection", item_id)
        if key in self.cover_cache:
            return self.cover_cache[key]
        mapping = self.collection["icon_mapping"].get(item_id)
        if not mapping:
            return None
        x, y, w, h = mapping["x"], mapping["y"], mapping["width"], mapping["height"]
        crop = self.collection_atlas.crop((x, y, x + w, y + h)).resize((90, 90), Image.Resampling.LANCZOS)
        stream = io.BytesIO()
        crop.save(stream, format="JPEG", quality=88)
        stream.seek(0)
        image = ImageReader(stream)
        self.cover_cache[key] = image
        return image

    def draw_cover_grid(self, items, x, y, w, h, cols=8, gap=4, collection=False, labels=False):
        rows = math.ceil(len(items) / cols)
        cell_w = (w - gap * (cols - 1)) / cols
        cell_h = (h - gap * (rows - 1)) / rows
        for i, item in enumerate(items):
            col, row = i % cols, i // cols
            px = x + col * (cell_w + gap)
            py = y + h - (row + 1) * cell_h - row * gap
            image = self.sample_cover_image(item["id"]) if collection else self.cover_image(item.get("bib_code") or item.get("bib"))
            if image:
                self.c.drawImage(image, px, py, cell_w, cell_h, preserveAspectRatio=False, mask="auto")
            else:
                self.c.setFillColor(BG2)
                self.c.rect(px, py, cell_w, cell_h, fill=1, stroke=0)
            if labels:
                self.c.setFillColor(Color(0, 0, 0, alpha=.74))
                self.c.rect(px, py, cell_w, min(14, cell_h * .25), fill=1, stroke=0)
                self.c.setFillColor(white)
                self.c.setFont("HeitiLight", 5.4)
                title = str(item.get("title", ""))[:9]
                self.c.drawString(px + 2, py + 4, title)

    def panel_title(self, text, x, y, color=INK, sub=None):
        self.c.setFont("Heiti", 13)
        self.c.setFillColor(color)
        self.c.drawString(x, y, text)
        if sub:
            self.c.setFont("HeitiLight", 7)
            self.c.setFillColor(MUTED if color == INK else Color(1, 1, 1, alpha=.6))
            self.c.drawRightString(self.width - 40, y + 1, sub)

    def stat_card(self, x, y, w, h, label, value, note, color=CYAN, dark=False):
        fill = Color(1, 1, 1, alpha=.035) if dark else white
        stroke = Color(color.red, color.green, color.blue, alpha=.32)
        round_rect(self.c, x, y, w, h, fill, stroke, 10)
        self.c.setFillColor(color if dark else DEEP_BLUE)
        self.c.setFont("Heiti", 7.5)
        self.c.drawString(x + 12, y + h - 17, label)
        self.c.setFillColor(white if dark else INK)
        self.c.setFont("Songti", 25)
        self.c.drawString(x + 12, y + h - 48, value)
        draw_wrapped(self.c, note, x + 12, y + 13, w - 24, "HeitiLight", 6.3, 9, Color(1, 1, 1, alpha=.58) if dark else MUTED, 2)

    def line_chart(self, rows, keys, x, y, w, h, colors, labels, y_min=None, y_max=None, marker_every=1):
        values = [float(row[key]) for row in rows for key in keys]
        y_min = min(values) * .95 if y_min is None else y_min
        y_max = max(values) * 1.05 if y_max is None else y_max
        plot_x, plot_y = x + 48, y + 30
        plot_w, plot_h = w - 62, h - 52
        self.c.setStrokeColor(HexColor("#ccd7d2"))
        self.c.setLineWidth(.5)
        for i in range(5):
            py = plot_y + plot_h * i / 4
            self.c.line(plot_x, py, plot_x + plot_w, py)
            value = y_min + (y_max - y_min) * i / 4
            self.c.setFillColor(MUTED)
            self.c.setFont("HeitiLight", 6)
            self.c.drawRightString(plot_x - 6, py - 2, compact(value))
        for key, color, label in zip(keys, colors, labels):
            points = []
            for i, row in enumerate(rows):
                px = plot_x + plot_w * i / max(1, len(rows) - 1)
                py = plot_y + (float(row[key]) - y_min) / max(1, y_max - y_min) * plot_h
                points.append((px, py))
            self.c.setStrokeColor(color)
            self.c.setLineWidth(1.8)
            path = self.c.beginPath()
            path.moveTo(*points[0])
            for point in points[1:]:
                path.lineTo(*point)
            self.c.drawPath(path, stroke=1, fill=0)
            if marker_every:
                self.c.setFillColor(color)
                for i, point in enumerate(points):
                    if i % marker_every == 0:
                        self.c.circle(point[0], point[1], 1.5, fill=1, stroke=0)
        tick_every = max(1, len(rows) // 8)
        for i, row in enumerate(rows):
            if i % tick_every == 0 or i == len(rows) - 1:
                px = plot_x + plot_w * i / max(1, len(rows) - 1)
                label = row.get("month", str(i + 1))
                self.c.setFillColor(MUTED)
                self.c.setFont("HeitiLight", 5.6)
                self.c.drawCentredString(px, plot_y - 12, label)
        lx = x + w - 130
        for i, (color, label) in enumerate(zip(colors, labels)):
            self.c.setFillColor(color)
            self.c.rect(lx + i * 64, y + h - 12, 10, 3, fill=1, stroke=0)
            self.c.setFillColor(MUTED)
            self.c.setFont("HeitiLight", 6)
            self.c.drawString(lx + 13 + i * 64, y + h - 14, label)

    def hbar(self, rows, x, y, w, h, value_key, label_fn, color=DEEP_BLUE, max_rows=12, value_fn=None, signed=False):
        rows = list(rows)[:max_rows]
        values = [float(row[value_key]) for row in rows]
        max_abs = max(abs(v) for v in values) if values else 1
        row_h = h / max(1, len(rows))
        label_w = min(120, w * .38)
        bar_x = x + label_w
        bar_w = w - label_w - 42
        zero_x = bar_x + (bar_w / 2 if signed else 0)
        for i, row in enumerate(rows):
            cy = y + h - (i + .5) * row_h
            self.c.setFont("HeitiLight", 6.6)
            self.c.setFillColor(INK)
            self.c.drawRightString(bar_x - 7, cy - 2, str(label_fn(row))[:20])
            value = float(row[value_key])
            current_color = color if value >= 0 else CORAL
            self.c.setFillColor(Color(current_color.red, current_color.green, current_color.blue, alpha=.82))
            if signed:
                bw = abs(value) / max_abs * bar_w / 2
                self.c.rect(zero_x if value >= 0 else zero_x - bw, cy - row_h * .26, bw, row_h * .52, fill=1, stroke=0)
                self.c.setStrokeColor(HexColor("#9eb2ae"))
                self.c.line(zero_x, cy - row_h * .36, zero_x, cy + row_h * .36)
            else:
                bw = max(1, value / max_abs * bar_w)
                self.c.rect(bar_x, cy - row_h * .26, bw, row_h * .52, fill=1, stroke=0)
            self.c.setFillColor(MUTED)
            self.c.setFont("HeitiLight", 6.1)
            display = value_fn(row) if value_fn else compact(value)
            self.c.drawString(bar_x + bar_w + 4, cy - 2, display)

    def table(self, headers, rows, x, y, widths, row_h=17, font_size=6.6, header_fill=DEEP_BLUE, max_rows=None):
        rows = list(rows)[:max_rows] if max_rows else list(rows)
        total_w = sum(widths)
        self.c.setFillColor(header_fill)
        self.c.rect(x, y - row_h, total_w, row_h, fill=1, stroke=0)
        px = x
        self.c.setFillColor(white)
        self.c.setFont("Heiti", font_size)
        for header, width in zip(headers, widths):
            self.c.drawString(px + 4, y - row_h + 5, str(header))
            px += width
        current_y = y - row_h
        for i, row in enumerate(rows):
            current_y -= row_h
            self.c.setFillColor(white if i % 2 == 0 else HexColor("#e9ebe5"))
            self.c.rect(x, current_y, total_w, row_h, fill=1, stroke=0)
            px = x
            for value, width in zip(row, widths):
                self.c.setFillColor(INK)
                self.c.setFont("HeitiLight", font_size)
                text = str(value)
                while len(text) > 1 and pdfmetrics.stringWidth(text, "HeitiLight", font_size) > width - 7:
                    text = text[:-1]
                if text != str(value):
                    text = text[:-1] + "…" if len(text) > 1 else "…"
                self.c.drawString(px + 4, current_y + 5, text)
                px += width
        return current_y

    def donut(self, rows, x, y, radius, value_key, label_key, max_slices=10):
        rows = list(rows)
        top = rows[:max_slices]
        rest = sum(float(d[value_key]) for d in rows[max_slices:])
        if rest:
            top.append({label_key: "其他", value_key: rest})
        total = sum(float(d[value_key]) for d in top) or 1
        start = 90
        for i, row in enumerate(top):
            extent = float(row[value_key]) / total * 360
            self.c.setFillColor(PALETTE[i % len(PALETTE)])
            self.c.wedge(x - radius, y - radius, x + radius, y + radius, start, extent, fill=1, stroke=0)
            start += extent
        self.c.setFillColor(PAPER)
        self.c.circle(x, y, radius * .55, fill=1, stroke=0)
        self.c.setFillColor(INK)
        self.c.setFont("Songti", 17)
        self.c.drawCentredString(x, y + 2, "2025")
        self.c.setFont("HeitiLight", 6)
        self.c.setFillColor(MUTED)
        self.c.drawCentredString(x, y - 11, "有效分类借阅")
        return top, total

    def build(self):
        self.page_cover()
        self.page_contents()
        self.page_annual_overview()
        self.page_monthly_pulse()
        self.page_monthly_anatomy()
        self.page_category_share()
        self.page_category_growth()
        self.page_category_heatmap()
        self.page_l3_changes()
        self.page_top_books()
        self.page_rank_migration()
        self.page_series()
        self.page_editions()
        self.page_authors_publishers()
        self.page_hot_cover_profile()
        self.page_collection_profile()
        self.page_cover_genome()
        self.page_methodology()
        self.page_appendix_books()
        self.page_appendix_categories()
        self.c.save()

    def page_cover(self):
        self.new_page("", "", dark=True, size=PORTRAIT)
        w, h = self.width, self.height
        for i in range(24):
            t = i / 23
            self.c.setFillColor(blend(HexColor("#06131d"), HexColor("#1397cf"), t * .85))
            self.c.rect(0, i * h / 24, w, h / 24 + 1, fill=1, stroke=0)
        self.c.setStrokeColor(Color(CYAN.red, CYAN.green, CYAN.blue, alpha=.42))
        for offset in [0, 110, 230]:
            for i in range(9):
                path = self.c.beginPath()
                path.moveTo(-30, 160 + offset + i * 7)
                for x in range(-30, int(w) + 40, 24):
                    y = 160 + offset + i * 7 + math.sin((x + offset) / 72) * 22
                    path.lineTo(x, y)
                self.c.drawPath(path, stroke=1, fill=0)
        self.c.setFillColor(Color(1, 1, 1, alpha=.11))
        self.c.setFont("Heiti", 120)
        self.c.drawString(36, h - 210, "阅")
        self.c.setFont("Songti", 34)
        self.c.setFillColor(white)
        self.c.drawString(52, h - 102, "上海阅读脉搏")
        self.c.setFont("Heiti", 84)
        self.c.drawString(46, h - 300, "2025")
        self.c.setFont("Songti", 48)
        self.c.drawString(50, h - 362, "阅读数据")
        self.c.drawString(50, h - 420, "分析报告")
        self.c.setFont("HeitiLight", 9)
        self.c.setFillColor(Color(1, 1, 1, alpha=.72))
        self.c.drawString(53, h - 452, "流通趋势 · 分类结构 · 热门迁移 · 系列阅读 · 封面宇宙")
        cover_items = self.top_2025[:12]
        self.draw_cover_grid(cover_items, 53, 82, w - 106, 176, cols=6, gap=7)
        self.c.setFillColor(Color(1, 1, 1, alpha=.66))
        self.c.setFont("HeitiLight", 7)
        self.c.drawString(53, 54, "基于上海图书馆借阅统计与热门图书封面数据制作")
        self.c.drawRightString(w - 53, 54, "2026-08")

    def page_contents(self):
        self.new_page("目录与数据版图", "00 · REPORT MAP", dark=False)
        sections = [
            ("01", "规模与流通", "年度规模、32个月脉搏、月度续借结构", "03-05"),
            ("02", "分类与结构", "一级分类份额、增长矩阵、月度热力、三级类变化", "06-09"),
            ("03", "热门与迁移", "Top 300、封面榜单、排名迁移、持续热门", "10-11"),
            ("04", "系列与版本", "系列阅读、作品层与版本层、多版本标题", "12-13"),
            ("05", "作者与出版", "年度榜前60作者、出版社和结构集中度", "14"),
            ("06", "封面宇宙", "1,440册借阅热门集、10,500册馆藏均衡样本", "15-17"),
            ("07", "方法与边界", "数据口径、抽样方法、不可推断事项", "18"),
            ("08", "数据附录", "年度榜前60、一级分类全表、系列与版本代表组", "19-20"),
        ]
        x, top = 40, self.height - 104
        for i, (no, title, desc, pages) in enumerate(sections):
            col, row = i % 2, i // 2
            px = x + col * 390
            py = top - row * 104
            round_rect(self.c, px, py - 76, 365, 82, white, HexColor("#d5ddd8"), 10)
            self.c.setFont("Songti", 25)
            self.c.setFillColor(CORAL if i % 2 else DEEP_BLUE)
            self.c.drawString(px + 14, py - 25, no)
            self.c.setFillColor(INK)
            self.c.setFont("Heiti", 13)
            self.c.drawString(px + 62, py - 18, title)
            draw_wrapped(self.c, desc, px + 62, py - 37, 240, "HeitiLight", 7, 11, MUTED, 2)
            self.c.setFont("Heiti", 8)
            self.c.setFillColor(DEEP_BLUE)
            self.c.drawRightString(px + 347, py - 22, pages)
        y = 39
        round_rect(self.c, 40, y, self.width - 80, 56, BG2, None, 12)
        self.c.setFillColor(CYAN)
        self.c.setFont("Heiti", 9)
        self.c.drawString(56, y + 39, "本报告的三个数据空间")
        scopes = [
            ("流通事实层", "52,051,630", "2024-01 至 2026-08-17 常规借阅册次"),
            ("热门借阅层", "1,440", "月度 Top 300 唯一 bib，封面全部匹配"),
            ("馆藏样本层", "10,500", "七类均衡样本，用于视觉与书目结构探索"),
        ]
        for i, (label, value, note) in enumerate(scopes):
            px = 56 + i * 250
            self.c.setFillColor(white)
            self.c.setFont("Songti", 20)
            self.c.drawString(px, y + 20, value)
            self.c.setFillColor(CYAN)
            self.c.setFont("Heiti", 7)
            self.c.drawString(px + 78, y + 24, label)
            self.c.setFillColor(Color(1, 1, 1, alpha=.55))
            self.c.setFont("HeitiLight", 5.8)
            self.c.drawString(px + 78, y + 12, note)

    def page_annual_overview(self):
        self.new_page("两年规模对照：阅读总量与续借延续性", "01 · SCALE", dark=True)
        totals = {row["year"]: row for row in self.report["totals"]}
        y24, y25 = totals[2024], totals[2025]
        yoy = y25["regular"] / y24["regular"] - 1
        cards = [
            ("2025 常规借阅", compact(y25["regular"]), f"同比 {pct(yoy, sign=True)}", CYAN),
            ("2025 含续借", compact(y25["inclusive"]), f"续借增量率 {pct(y25['renewal_rate'])}", LIME),
            ("热门封面", fmt(self.report["quality"]["availableCovers"]), "月榜唯一 bib 封面匹配 100%", CORAL),
            ("长尾强度", pct(1 - self.report["topShare"][1]["share"]), "2025 借阅发生在年度 Top300 之外", GOLD),
        ]
        for i, card in enumerate(cards):
            self.stat_card(38 + i * 196, self.height - 178, 180, 88, *card, dark=True)
        chart_y = 96
        round_rect(self.c, 38, chart_y, 480, 270, Color(1, 1, 1, alpha=.035), Color(1, 1, 1, alpha=.10), 12)
        self.c.setFont("Heiti", 12)
        self.c.setFillColor(white)
        self.c.drawString(54, chart_y + 244, "2024 与 2025 借阅结构")
        max_value = max(y24["inclusive"], y25["inclusive"])
        for i, year in enumerate([2024, 2025]):
            row = totals[year]
            by = chart_y + 172 - i * 88
            self.c.setFont("Songti", 20)
            self.c.setFillColor(white)
            self.c.drawString(58, by + 17, str(year))
            base_x, bar_w = 130, 350
            self.c.setFillColor(Color(1, 1, 1, alpha=.08))
            self.c.roundRect(base_x, by, bar_w, 24, 8, fill=1, stroke=0)
            regular_w = row["regular"] / max_value * bar_w
            inclusive_w = row["inclusive"] / max_value * bar_w
            self.c.setFillColor(Color(LIME.red, LIME.green, LIME.blue, alpha=.45))
            self.c.roundRect(base_x, by, inclusive_w, 24, 8, fill=1, stroke=0)
            self.c.setFillColor(CYAN)
            self.c.roundRect(base_x, by, regular_w, 24, 8, fill=1, stroke=0)
            self.c.setFont("HeitiLight", 6.5)
            self.c.setFillColor(white)
            self.c.drawString(base_x + 7, by + 8, f"常规 {compact(row['regular'])}")
            self.c.drawRightString(base_x + inclusive_w - 6, by + 8, f"含续借 {compact(row['inclusive'])}")
        round_rect(self.c, 536, chart_y, 268, 270, Color(1, 1, 1, alpha=.035), Color(1, 1, 1, alpha=.10), 12)
        self.c.setFillColor(CORAL)
        self.c.setFont("Songti", 46)
        self.c.drawString(554, chart_y + 193, pct(yoy, sign=True))
        self.c.setFillColor(white)
        self.c.setFont("Heiti", 12)
        self.c.drawString(556, chart_y + 171, "2025 常规借阅同比")
        insight = "下降并非单月异常：2025 年 12 个月中有 10 个月低于 2024 年同期。不过续借增量率仍然维持在较高水平，说明借阅后的阅读延续性没有同步消失。"
        draw_wrapped(self.c, insight, 556, chart_y + 139, 226, "HeitiLight", 8.2, 14, Color(1, 1, 1, alpha=.68), 7)

    def page_monthly_pulse(self):
        self.new_page("三十二个月，城市如何呼吸", "01 · MONTHLY PULSE", dark=False)
        rows = self.report["monthly"]
        round_rect(self.c, 38, 82, self.width - 76, self.height - 172, white, HexColor("#d4ddd8"), 12)
        self.line_chart(rows, ["regular", "inclusive"], 50, 118, self.width - 100, self.height - 244, [DEEP_BLUE, CORAL], ["常规借阅", "含续借"], marker_every=1)
        full_2025 = [r for r in rows if r["month"].startswith("2025-")]
        peak = max(full_2025, key=lambda d: d["regular"])
        low = min(full_2025, key=lambda d: d["regular"])
        stats = [
            ("2025 高点", peak["month"], compact(peak["regular"])),
            ("2025 低点", low["month"], compact(low["regular"])),
            ("月度窗口", "32 个月", "2024-01 至 2026-08"),
        ]
        for i, (label, value, note) in enumerate(stats):
            px = 48 + i * 250
            self.c.setFillColor(DEEP_BLUE if i != 1 else CORAL)
            self.c.setFont("Heiti", 7)
            self.c.drawString(px, 74, label)
            self.c.setFillColor(INK)
            self.c.setFont("Songti", 18)
            self.c.drawString(px, 50, value)
            self.c.setFont("HeitiLight", 7)
            self.c.setFillColor(MUTED)
            self.c.drawString(px + 88, 53, note)
        self.c.setFont("HeitiLight", 6.4)
        self.c.setFillColor(MUTED)
        self.c.drawRightString(self.width - 40, 74, "注：2026-08 仅统计至 8 月 17 日，不用于完整月或完整年比较。")

    def page_monthly_anatomy(self):
        self.new_page("2025 月度解剖：借阅、续借与同比", "01 · MONTHLY ANATOMY", dark=False)
        rows25 = [r for r in self.report["monthly"] if r["month"].startswith("2025-")]
        rows24 = {r["month"][5:]: r for r in self.report["monthly"] if r["month"].startswith("2024-")}
        enriched = []
        for row in rows25:
            prior = rows24[row["month"][5:]]
            enriched.append({**row, "yoy": row["regular"] / prior["regular"] - 1})
        self.panel_title("每月常规借阅与续借增量", 42, self.height - 92, sub="单位：册次")
        chart_x, chart_y, chart_w, chart_h = 42, 244, 510, 244
        max_value = max(r["inclusive"] for r in enriched)
        row_w = chart_w / 12
        for i, row in enumerate(enriched):
            x = chart_x + i * row_w
            regular_h = row["regular"] / max_value * (chart_h - 36)
            inclusive_h = row["inclusive"] / max_value * (chart_h - 36)
            self.c.setFillColor(HexColor("#d7e6e2"))
            self.c.rect(x + 4, chart_y, row_w - 9, inclusive_h, fill=1, stroke=0)
            self.c.setFillColor(DEEP_BLUE)
            self.c.rect(x + 4, chart_y, row_w - 9, regular_h, fill=1, stroke=0)
            self.c.setFont("HeitiLight", 5.5)
            self.c.setFillColor(MUTED)
            self.c.drawCentredString(x + row_w / 2, chart_y - 12, f"{i+1}月")
        self.panel_title("同比变化", 582, self.height - 92, sub="2025 vs 2024")
        self.hbar(enriched, 582, 244, 220, 244, "yoy", lambda r: r["month"], DEEP_BLUE, 12, lambda r: pct(r["yoy"], sign=True), signed=True)
        renewal_rates = [r["renewal_rate"] for r in enriched]
        average_renewal = sum(renewal_rates) / len(renewal_rates)
        round_rect(self.c, 42, 76, 760, 122, BG2, None, 12)
        self.c.setFillColor(CYAN)
        self.c.setFont("Songti", 37)
        self.c.drawString(60, 128, pct(average_renewal))
        self.c.setFont("Heiti", 9)
        self.c.drawString(60, 109, "2025 月均续借增量率")
        draw_wrapped(self.c, "续借为同一借阅行为的延续记录。本报告将其与常规借阅分开呈现：常规借阅描述流通规模，续借增量更适合解释阅读持续性。", 260, 151, 505, "HeitiLight", 8.5, 15, Color(1, 1, 1, alpha=.7), 5)

    def page_category_share(self):
        self.new_page("分类大陆：文学是底色，艺术在抬升", "02 · CATEGORY SHARE", dark=False)
        categories = sorted(self.report["categories"], key=lambda d: d["y2025"], reverse=True)
        top, total = self.donut(categories, 194, 302, 118, "y2025", "code", 9)
        legend_x, legend_y = 330, 418
        for i, row in enumerate(top):
            self.c.setFillColor(PALETTE[i % len(PALETTE)])
            self.c.circle(legend_x, legend_y - i * 20, 4, fill=1, stroke=0)
            label = CAT_SHORT.get(row["code"], row["code"])
            self.c.setFillColor(INK)
            self.c.setFont("HeitiLight", 7.2)
            self.c.drawString(legend_x + 9, legend_y - i * 20 - 2, f"{row['code']} · {label}")
            self.c.drawRightString(legend_x + 150, legend_y - i * 20 - 2, pct(row["y2025"] / total))
        round_rect(self.c, 514, 86, 288, 408, white, HexColor("#d4ddd8"), 12)
        self.panel_title("2025 一级分类 Top 14", 532, 469, sub="常规借阅")
        self.hbar(categories, 526, 112, 256, 330, "y2025", lambda r: f"{r['code']} {CAT_SHORT.get(r['code'], '')}", DEEP_BLUE, 14)
        lit = next(r for r in categories if r["code"] == "I")
        art = next(r for r in categories if r["code"] == "J")
        round_rect(self.c, 42, 84, 426, 112, BG2, None, 12)
        self.c.setFillColor(CYAN)
        self.c.setFont("Songti", 30)
        self.c.drawString(58, 145, pct(lit["share"]))
        self.c.setFont("Heiti", 8)
        self.c.drawString(58, 128, "文学占有效一级分类借阅")
        self.c.setFillColor(LIME)
        self.c.setFont("Songti", 30)
        self.c.drawString(224, 145, pct(art["growth"], sign=True))
        self.c.setFont("Heiti", 8)
        self.c.drawString(224, 128, "艺术类 2025 同比")
        draw_wrapped(self.c, "分类份额与变化应同时阅读：体量最大的类别决定阅读底色，增长最快的类别提示新兴趣方向。", 58, 108, 386, "HeitiLight", 7, 11, Color(1, 1, 1, alpha=.66), 2)

    def page_category_growth(self):
        self.new_page("体量与变化：哪些分类在逆势生长", "02 · CATEGORY MATRIX", dark=True)
        rows = self.report["categories"]
        x, y, w, h = 64, 88, 700, 386
        max_volume = max(r["y2025"] for r in rows)
        growths = [r["growth"] for r in rows]
        g_min, g_max = min(growths) - .02, max(growths) + .02
        self.c.setStrokeColor(Color(1, 1, 1, alpha=.17))
        self.c.line(x, y, x, y + h)
        zero_y = y + (0 - g_min) / (g_max - g_min) * h
        self.c.setDash(3, 3)
        self.c.line(x, zero_y, x + w, zero_y)
        self.c.setDash()
        for row in rows:
            px = x + math.sqrt(row["y2025"] / max_volume) * w
            py = y + (row["growth"] - g_min) / (g_max - g_min) * h
            radius = 4 + math.sqrt(row["share"]) * 20
            color = LIME if row["growth"] >= 0 else CORAL
            self.c.setFillColor(Color(color.red, color.green, color.blue, alpha=.72))
            self.c.circle(px, py, radius, fill=1, stroke=0)
            self.c.setFillColor(white)
            self.c.setFont("Heiti", 6.5)
            self.c.drawCentredString(px, py - 2, row["code"])
        self.c.setFillColor(Color(1, 1, 1, alpha=.62))
        self.c.setFont("HeitiLight", 7)
        self.c.drawString(x, y - 18, "借阅体量（平方根刻度） →")
        self.c.saveState()
        self.c.translate(35, y + 120)
        self.c.rotate(90)
        self.c.drawString(0, 0, "同比变化 →")
        self.c.restoreState()
        positive = sorted([r for r in rows if r["growth"] > 0], key=lambda d: d["growth"], reverse=True)[:5]
        negative = sorted([r for r in rows if r["growth"] < 0], key=lambda d: d["growth"])[:5]
        self.c.setFont("Heiti", 9)
        self.c.setFillColor(LIME)
        self.c.drawString(82, 55, "增长端")
        self.c.setFillColor(CORAL)
        self.c.drawString(430, 55, "降温端")
        self.c.setFont("HeitiLight", 6.7)
        for i, row in enumerate(positive):
            self.c.setFillColor(Color(1, 1, 1, alpha=.7))
            self.c.drawString(132 + i * 58, 55, f"{row['code']} {pct(row['growth'], sign=True)}")
        for i, row in enumerate(negative):
            self.c.setFillColor(Color(1, 1, 1, alpha=.7))
            self.c.drawString(480 + i * 58, 55, f"{row['code']} {pct(row['growth'], sign=True)}")

    def page_category_heatmap(self):
        self.new_page("分类温度带：32个月的季节与结构", "02 · CATEGORY HEATMAP", dark=False)
        heat = self.report["heatmap"]
        x, y = 146, 112
        cell_w = 19
        cell_h = 31
        for r_idx, row in enumerate(heat["rows"]):
            values = row["values"]
            lo, hi = min(values), max(values)
            py = y + (len(heat["rows"]) - 1 - r_idx) * cell_h
            self.c.setFillColor(INK)
            self.c.setFont("HeitiLight", 7)
            self.c.drawRightString(x - 8, py + 10, f"{row['code']} · {CAT_SHORT.get(row['code'], '')}")
            for i, value in enumerate(values):
                ratio = .5 if hi == lo else (value - lo) / (hi - lo)
                color = blend(HexColor("#e2efec"), DEEP_BLUE, ratio)
                self.c.setFillColor(color)
                self.c.roundRect(x + i * cell_w, py, cell_w - 2, cell_h - 4, 2, fill=1, stroke=0)
        for i, month in enumerate(heat["months"]):
            if i % 2 == 0:
                self.c.saveState()
                self.c.translate(x + i * cell_w + 5, y - 10)
                self.c.rotate(55)
                self.c.setFont("HeitiLight", 5.2)
                self.c.setFillColor(MUTED)
                self.c.drawString(0, 0, month)
                self.c.restoreState()
        round_rect(self.c, 40, self.height - 174, self.width - 80, 74, BG2, None, 12)
        draw_wrapped(self.c, "颜色在同一行内标准化：越深表示该分类在自身 32 个月序列中越热。此设计用于识别季节节律，不宜横向比较不同分类的绝对体量。", 58, self.height - 128, 510, "HeitiLight", 8, 14, Color(1, 1, 1, alpha=.7), 3)
        self.c.setFillColor(CYAN)
        self.c.setFont("Songti", 25)
        self.c.drawRightString(self.width - 58, self.height - 134, "10 类 × 32 月")

    def page_l3_changes(self):
        self.new_page("深入三级类：增长与降温的细颗粒信号", "02 · L3 CHANGE", dark=False)
        growth = self.report["l3Growth"][:14]
        decline = self.report["l3Decline"][:14]
        round_rect(self.c, 38, 82, 370, 408, white, HexColor("#d4ddd8"), 12)
        round_rect(self.c, 430, 82, 374, 408, white, HexColor("#d4ddd8"), 12)
        self.c.setFillColor(DEEP_BLUE)
        self.c.setFont("Heiti", 13)
        self.c.drawString(54, 462, "逆势生长")
        self.c.setFillColor(CORAL)
        self.c.drawString(446, 462, "降温最快")
        self.hbar(growth, 50, 112, 338, 320, "growth", lambda r: f"{r['code']} {str(r.get('representative','')).replace(' 专著','')}", DEEP_BLUE, 14, lambda r: pct(r["growth"], sign=True))
        self.hbar(decline, 442, 112, 342, 320, "growth", lambda r: f"{r['code']} {str(r.get('representative','')).replace(' 专著','')}", CORAL, 14, lambda r: pct(r["growth"], sign=True), signed=True)
        self.c.setFont("HeitiLight", 6.2)
        self.c.setFillColor(MUTED)
        self.c.drawString(54, 96, "同比口径：2025 vs 2024。代表书名仅用于帮助理解分类内容。")
        self.c.drawString(446, 96, "降温榜仅比较年借阅量不低于 5 万的三级类，避免小基数放大。")

    def page_top_books(self):
        self.new_page("热门图书：Top 20 与封面证据", "03 · TOP BOOKS", dark=True)
        top20 = self.top_2025[:20]
        self.draw_cover_grid(top20, 40, 92, 360, 390, cols=5, gap=7, labels=True)
        table_rows = []
        for row in top20:
            table_rows.append([row["rank"], row["title"].replace(" 专著", ""), row.get("series") or "-", compact(row["regular"]), pct(row["inclusive"] / row["regular"] - 1)])
        self.table(["名次", "书名", "系列", "常规借阅", "续借增量"], table_rows, 428, 478, [34, 162, 76, 58, 58], row_h=18, font_size=6.2, header_fill=DEEP_BLUE, max_rows=20)
        self.c.setFillColor(Color(1, 1, 1, alpha=.6))
        self.c.setFont("HeitiLight", 6.3)
        self.c.drawString(40, 70, "封面与榜单均来自 2025 年度 Top 300。榜单是热门区的截面，不代表全量馆藏排序。")

    def page_rank_migration(self):
        self.new_page("热门不是名单，是运动", "03 · RANK MIGRATION", dark=False)
        pairs = self.report["rankPairs"][:18]
        self.panel_title("年度排名跃迁", 42, 472, sub="2024 → 2025")
        rows = []
        for row in pairs:
            rows.append([row["书名"].replace(" 专著", ""), row["rank_2024"], row["rank_2025"], f"{row['rank_2024'] - row['rank_2025']:+d}", pct(row["loan_growth"], sign=True)])
        self.table(["书名", "2024名次", "2025名次", "名次变化", "借阅变化"], rows, 42, 452, [240, 64, 64, 64, 66], row_h=18, font_size=6.4, max_rows=18)
        flows = defaultdict(list)
        for row in self.report["rankFlows"]:
            flows[str(row["bib_code"])].append(row)
        persistent = []
        for bib, entries in flows.items():
            months = len({r["month"] for r in entries if r["month"].startswith("2025-")})
            if not months:
                continue
            persistent.append({"bib": bib, "title": entries[0]["title"], "months": months, "best": min(r["rank"] for r in entries), "regular": sum(r["regular"] for r in entries if r["month"].startswith("2025-"))})
        persistent.sort(key=lambda d: (-d["months"], d["best"], -d["regular"]))
        round_rect(self.c, 548, 88, 254, 382, BG2, None, 12)
        self.c.setFillColor(CYAN)
        self.c.setFont("Heiti", 12)
        self.c.drawString(564, 442, "持续热门 Top 12")
        for i, row in enumerate(persistent[:12]):
            py = 414 - i * 27
            self.c.setFillColor(Color(1, 1, 1, alpha=.08))
            self.c.roundRect(564, py - 10, 216, 18, 6, fill=1, stroke=0)
            self.c.setFillColor(LIME)
            self.c.rect(564, py - 10, 216 * row["months"] / 12, 18, fill=1, stroke=0)
            self.c.setFillColor(BG)
            self.c.setFont("HeitiLight", 6)
            self.c.drawString(570, py - 4, row["title"].replace(" 专著", "")[:18])
            self.c.drawRightString(774, py - 4, f"{row['months']}月 · 最佳{row['best']}")
        draw_wrapped(self.c, "持续上榜与瞬时爆发是两种不同热度。排名迁移页保留 bib 版本层；同名多版本图书还需在作品层重新归并。", 564, 108, 216, "HeitiLight", 7.2, 12, Color(1, 1, 1, alpha=.65), 5)

    def page_series(self):
        self.new_page("系列群岛：持续阅读的路径", "04 · SERIES", dark=True)
        series = self.report["series"][:12]
        max_value = max(row["regular"] for row in series)
        positions = [(125, 380), (280, 320), (450, 395), (625, 318), (730, 430), (155, 205), (340, 190), (520, 180), (690, 175), (270, 450), (505, 315), (765, 245)]
        for i, (row, (x, y)) in enumerate(zip(series, positions)):
            radius = 24 + math.sqrt(row["regular"] / max_value) * 48
            color = PALETTE[i % len(PALETTE)]
            self.c.setFillColor(Color(color.red, color.green, color.blue, alpha=.82))
            self.c.circle(x, y, radius, fill=1, stroke=0)
            self.c.setFillColor(BG)
            self.c.setFont("Heiti", max(6, min(10, radius / 5)))
            self.c.drawCentredString(x, y + 3, row["series"][:10])
            self.c.setFont("HeitiLight", 5.5)
            self.c.drawCentredString(x, y - 10, f"{row['titles']} bib · {compact(row['regular'])}")
        round_rect(self.c, 42, 70, 760, 78, Color(1, 1, 1, alpha=.035), Color(1, 1, 1, alpha=.12), 12)
        self.c.setFillColor(CYAN)
        self.c.setFont("Songti", 25)
        self.c.drawString(60, 112, "热门书是瞬时排名；系列阅读是一条可延续的路径。")
        draw_wrapped(self.c, "圆面积表示该系列在 2025 年年度 Top 300 中的常规借阅量。系列归并来自书名与已有系列字段，结果用于解释热门区内部结构。", 60, 90, 720, "HeitiLight", 7, 11, Color(1, 1, 1, alpha=.6), 3)

    def page_editions(self):
        self.new_page("作品层与版本层：36组同名多版本", "04 · EDITIONS", dark=False)
        editions = self.report["editions"][:18]
        rows = [[i + 1, r["书名"].replace(" 专著", ""), r["editions"], compact(r["regular"]), r["best_rank"]] for i, r in enumerate(editions)]
        self.table(["序号", "作品标题", "bib版本数", "跨年度榜单累计借阅", "最佳名次"], rows, 42, 470, [38, 290, 72, 112, 72], row_h=19, font_size=6.8, max_rows=18)
        round_rect(self.c, 646, 128, 156, 338, BG2, None, 12)
        self.c.setFillColor(CORAL)
        self.c.setFont("Songti", 48)
        self.c.drawString(668, 380, fmt(self.report["quality"]["multiEditionTitles"]))
        self.c.setFillColor(white)
        self.c.setFont("Heiti", 10)
        self.c.drawString(670, 359, "同名多版本标题")
        draw_wrapped(self.c, "bib_code 指向具体书目记录或版本，不等同于抽象作品。新版进入榜单、旧版退出榜单，可能表现为热度迁移，也可能只是版本替换。", 668, 323, 112, "HeitiLight", 7.5, 13, Color(1, 1, 1, alpha=.67), 8)
        self.c.setStrokeColor(CYAN)
        self.c.setLineWidth(1.2)
        self.c.line(692, 202, 754, 202)
        self.c.line(692, 202, 702, 208)
        self.c.line(692, 202, 702, 196)
        self.c.setFont("HeitiLight", 6.8)
        self.c.setFillColor(CYAN)
        self.c.drawCentredString(723, 216, "作品层")
        self.c.drawCentredString(723, 181, "版本层")

    def page_authors_publishers(self):
        self.new_page("热门作者与出版社：年度榜前60的供给结构", "05 · AUTHORS & PUBLISHERS", dark=False)
        author = defaultdict(lambda: {"regular": 0, "titles": set()})
        publisher = defaultdict(lambda: {"regular": 0, "titles": set()})
        for row in self.top_2025:
            a = str(row.get("author") or "未标注")
            p = str(row.get("publisher") or "未标注")
            author[a]["regular"] += row["regular"]
            author[a]["titles"].add(str(row["bib_code"]))
            publisher[p]["regular"] += row["regular"]
            publisher[p]["titles"].add(str(row["bib_code"]))
        authors = [{"name": k, "regular": v["regular"], "titles": len(v["titles"])} for k, v in author.items() if k != "未标注"]
        publishers = [{"name": k, "regular": v["regular"], "titles": len(v["titles"])} for k, v in publisher.items() if k != "未标注"]
        authors.sort(key=lambda d: d["regular"], reverse=True)
        publishers.sort(key=lambda d: d["regular"], reverse=True)
        round_rect(self.c, 38, 80, 370, 410, white, HexColor("#d4ddd8"), 12)
        round_rect(self.c, 430, 80, 374, 410, white, HexColor("#d4ddd8"), 12)
        self.panel_title("热门作者 Top 16", 54, 464, sub="网页内置年度榜前60")
        self.panel_title("热门出版社 Top 16", 446, 464, sub="网页内置年度榜前60")
        self.hbar(authors, 50, 108, 338, 326, "regular", lambda r: r["name"], DEEP_BLUE, 16, lambda r: f"{compact(r['regular'])} / {r['titles']}种")
        self.hbar(publishers, 442, 108, 342, 326, "regular", lambda r: r["name"], CORAL, 16, lambda r: f"{compact(r['regular'])} / {r['titles']}种")
        self.c.setFont("HeitiLight", 6)
        self.c.setFillColor(MUTED)
        self.c.drawString(54, 94, "按网页内置的 2025 年年度榜前 60 条常规借阅汇总，不代表全量作者总榜。")
        self.c.drawString(446, 94, "出版社名称未做机构更名或集团层级归并，按原字段统计。")

    def page_hot_cover_profile(self):
        self.new_page("1,440张热门封面：可浏览的借阅证据", "06 · HOT COVER UNIVERSE", dark=True)
        counts = Counter(book["category"] for book in self.report["books"])
        rows = [{"code": code, "count": count} for code, count in counts.most_common()]
        self.draw_cover_grid(self.top_2025[:48], 42, 214, 496, 286, cols=12, gap=4)
        round_rect(self.c, 560, 214, 242, 286, Color(1, 1, 1, alpha=.035), Color(1, 1, 1, alpha=.12), 12)
        self.c.setFillColor(CYAN)
        self.c.setFont("Heiti", 11)
        self.c.drawString(578, 472, "月榜唯一热门 bib 分类分布")
        max_count = max(r["count"] for r in rows)
        for i, row in enumerate(rows[:14]):
            py = 445 - i * 16
            self.c.setFont("HeitiLight", 6)
            self.c.setFillColor(Color(1, 1, 1, alpha=.66))
            self.c.drawRightString(622, py - 2, f"{row['code']} {CAT_SHORT.get(row['code'], '')}")
            self.c.setFillColor(PALETTE[i % len(PALETTE)])
            self.c.rect(630, py - 5, 126 * row["count"] / max_count, 7, fill=1, stroke=0)
            self.c.setFillColor(white)
            self.c.drawString(762, py - 2, fmt(row["count"]))
        cards = [
            ("封面覆盖", "100%", "1,440 个唯一 bib 均有封面"),
            ("月榜记录", fmt(self.report["quality"]["monthlyTopRows"]), "32个月 × 每月 Top 300"),
            ("年度热门", fmt(self.report["quality"]["uniqueAnnualTopBooks"]), "跨年度年度榜唯一 bib"),
        ]
        for i, card in enumerate(cards):
            self.stat_card(42 + i * 254, 78, 236, 92, card[0], card[1], card[2], [CYAN, LIME, CORAL][i], dark=True)

    def page_collection_profile(self):
        self.new_page("10,500册馆藏样本：分类、年代与语种", "06 · COLLECTION SAMPLE", dark=False)
        items = self.collection["items"]
        theme_counts = Counter(d["theme"] for d in items)
        era_counts = Counter(d["era"] for d in items)
        region_counts = Counter(d["region"] for d in items)
        themes = [{"name": k, "count": v} for k, v in theme_counts.most_common()]
        eras = [{"name": k, "count": v} for k, v in sorted(era_counts.items(), key=lambda pair: pair[0])]
        regions = [{"name": k, "count": v} for k, v in region_counts.most_common()]
        self.panel_title("七类均衡样本", 42, 470, sub="每类 1,500 册")
        self.hbar(themes, 42, 314, 250, 128, "count", lambda r: r["name"], DEEP_BLUE, 7, lambda r: fmt(r["count"]))
        self.panel_title("语种分布", 314, 470)
        self.hbar(regions, 314, 314, 220, 128, "count", lambda r: r["name"], CORAL, 8, lambda r: fmt(r["count"]))
        self.panel_title("出版年代", 558, 470)
        self.hbar(list(reversed(eras[-12:])), 558, 314, 244, 128, "count", lambda r: r["name"], DEEP_BLUE, 12, lambda r: fmt(r["count"]))
        selected = []
        by_theme = defaultdict(list)
        for item in items:
            by_theme[item["theme"]].append(item)
        for theme in sorted(by_theme):
            group = by_theme[theme]
            step = max(1, len(group) // 8)
            selected.extend(group[::step][:8])
        self.draw_cover_grid(selected[:56], 42, 95, 760, 180, cols=14, gap=4, collection=True)
        self.c.setFont("HeitiLight", 6.2)
        self.c.setFillColor(MUTED)
        self.c.drawString(42, 76, "样本按文学、艺术、历史地理、哲学宗教、经济、工业技术、文教体育各 1,500 册构成。均衡比例是抽样设计，不代表真实馆藏比例。")

    def page_cover_genome(self):
        self.new_page("封面视觉基因：色相、明度与视觉相似空间", "06 · COVER GENOME", dark=True)
        items = self.collection["items"]
        hue_bins = [0] * 18
        light_bins = [0] * 10
        for item in items:
            hue_bins[min(17, int(float(item.get("hue", 0)) / 20))] += 1
            light_bins[min(9, int(float(item.get("light", .5)) * 10))] += 1
        cx, cy, radius = 190, 315, 116
        max_hue = max(hue_bins)
        for i, count in enumerate(hue_bins):
            angle = math.radians(i * 20 + 10)
            inner = 54
            outer = inner + count / max_hue * 72
            r, g, b = colorsys.hsv_to_rgb((i * 20 + 10) / 360, .72, .95)
            self.c.setStrokeColor(Color(r, g, b, alpha=.9))
            self.c.setLineWidth(13)
            self.c.line(cx + math.cos(angle) * inner, cy + math.sin(angle) * inner, cx + math.cos(angle) * outer, cy + math.sin(angle) * outer)
        self.c.setFillColor(white)
        self.c.setFont("Songti", 17)
        self.c.drawCentredString(cx, cy + 3, "色相")
        self.c.setFillColor(Color(1, 1, 1, alpha=.56))
        self.c.setFont("HeitiLight", 6)
        self.c.drawCentredString(cx, cy - 11, "18 个 20° 区间")
        self.c.setFillColor(white)
        self.c.setFont("Heiti", 11)
        self.c.drawString(354, 438, "封面明度分布")
        max_light = max(light_bins)
        for i, count in enumerate(light_bins):
            x = 354 + i * 40
            bar_h = count / max_light * 136
            shade = i / 9
            self.c.setFillColor(Color(shade, shade, shade))
            self.c.rect(x, 275, 30, bar_h, fill=1, stroke=0)
            self.c.setFillColor(Color(1, 1, 1, alpha=.55))
            self.c.setFont("HeitiLight", 5.5)
            self.c.drawCentredString(x + 15, 263, f"{i/10:.1f}")
        selected = sorted(items, key=lambda d: (float(d.get("hue", 0)), float(d.get("light", .5))))[::160][:64]
        self.draw_cover_grid(selected, 354, 78, 448, 150, cols=16, gap=3, collection=True)
        round_rect(self.c, 46, 78, 272, 112, Color(1, 1, 1, alpha=.035), Color(1, 1, 1, alpha=.12), 12)
        self.c.setFillColor(CYAN)
        self.c.setFont("Heiti", 9)
        self.c.drawString(62, 161, "如何正确解读")
        draw_wrapped(self.c, "当前 ex/ey 坐标来自封面视觉特征降维，应称为视觉相似空间。只有加入书名、摘要文本向量与 CLIP 封面向量后，才能升级为主题语义星系。", 62, 139, 236, "HeitiLight", 7.2, 12, Color(1, 1, 1, alpha=.67), 6)

    def page_methodology(self):
        self.new_page("方法、边界与继续探索", "07 · METHOD & BOUNDARY", dark=False)
        methods = [
            ("主指标", "趋势、同比和分类份额默认使用常规借阅；含续借用于观察借阅后的阅读延续性。"),
            ("榜单截断", "月度与年度 Top 300 只描述热门区内部迁移，无法代表约 148 万个全量活跃书目的长尾排序。"),
            ("双数据空间", "1,440 册热门借阅集与 10,500 册馆藏样本书目编号无交集，不把借阅量交叉赋给馆藏样本。"),
            ("均衡抽样", "馆藏样本七类各 1,500 册，适合视觉比较，但分类份额不能解释为真实馆藏结构。"),
            ("版本消歧", "同名归并仅形成作品层分析线索；完整消歧仍需 ISBN、版次、责任者和出版信息。"),
            ("不可推断", "缺少读者级匿名交易、馆藏册数、可借状态、预约、年龄与馆点，不能生成真实共借网络、周转率、读者画像或区域地图。"),
        ]
        for i, (title, text) in enumerate(methods):
            col, row = i % 2, i // 2
            x = 42 + col * 384
            y = 376 - row * 122
            round_rect(self.c, x, y, 360, 102, white, HexColor("#d4ddd8"), 10)
            self.c.setFillColor(CORAL if i % 2 else DEEP_BLUE)
            self.c.setFont("Songti", 20)
            self.c.drawString(x + 14, y + 67, f"{i+1:02d}")
            self.c.setFillColor(INK)
            self.c.setFont("Heiti", 10)
            self.c.drawString(x + 58, y + 70, title)
            draw_wrapped(self.c, text, x + 58, y + 51, 280, "HeitiLight", 7.1, 12, MUTED, 4)
        round_rect(self.c, 42, 52, 744, 78, BG2, None, 12)
        self.c.setFillColor(CYAN)
        self.c.setFont("Songti", 18)
        self.c.drawString(58, 96, "在线交互版")
        url = "https://kevenshlib-dot.github.io/shlib_annual_statistics_vis/"
        self.c.setFillColor(white)
        self.c.setFont("HeitiLight", 8)
        self.c.drawString(58, 76, url)
        self.c.linkURL(url, (54, 68, 490, 104), relative=0)
        self.c.setFillColor(LIME)
        self.c.setFont("Heiti", 8)
        self.c.drawRightString(766, 91, "进入 GPU 阅读宇宙与关系图谱 →")

    def page_appendix_books(self):
        self.new_page("附录 A：2025 年度热门书目第 21-60 名", "08 · DATA APPENDIX", dark=False)
        entries = self.top_2025[20:60]
        blocks = [entries[:20], entries[20:40]]
        for block_index, block in enumerate(blocks):
            x = 38 + block_index * 388
            rows = []
            for row in block:
                rows.append([
                    row["rank"], row["title"].replace(" 专著", ""),
                    row.get("clc") or "-", compact(row["regular"]),
                    compact(row["inclusive"]), row.get("series") or "-",
                ])
            self.table(
                ["名次", "书名", "分类", "常规", "含续借", "系列"], rows,
                x, self.height - 92, [30, 170, 48, 44, 48, 42],
                row_h=19, font_size=5.8, max_rows=20,
            )
        self.c.setFont("HeitiLight", 6.4)
        self.c.setFillColor(MUTED)
        self.c.drawString(40, 74, "年度热门明细在网页数据包中保留前 60 条。本页补足正文 Top 20 之后的第 21-60 名。")

    def page_appendix_categories(self):
        self.new_page("附录 B：一级分类、系列与版本精确表", "08 · DATA APPENDIX", dark=False)
        categories = sorted(self.report["categories"], key=lambda d: d["y2025"], reverse=True)
        category_rows = [[
            row["code"], CAT_SHORT.get(row["code"], row["name"]), compact(row["y2024"]),
            compact(row["y2025"]), pct(row["growth"], sign=True), pct(row["share"]),
            pct(row["renewal_rate"]), f"{row['intensity']:.2f}",
        ] for row in categories]
        self.panel_title("2025 一级分类全表", 38, self.height - 89, sub="按常规借阅降序")
        self.table(
            ["类", "简称", "2024", "2025", "同比", "份额", "续借率", "强度"],
            category_rows, 38, self.height - 101, [26, 70, 58, 58, 45, 42, 45, 42],
            row_h=16, font_size=5.8, max_rows=22,
        )
        self.panel_title("热门系列", 456, self.height - 89)
        series_rows = [[r["series"], r["titles"], compact(r["regular"]), compact(r["inclusive"]), r["best_rank"]] for r in self.report["series"]]
        series_bottom = self.table(["系列", "bib", "常规", "含续借", "最佳"], series_rows, 456, self.height - 101, [100, 34, 52, 52, 40], row_h=18, font_size=6.1)
        self.panel_title("同名多版本代表组", 456, series_bottom - 24, sub=f"共识别 {self.report['quality']['multiEditionTitles']} 组")
        edition_rows = [[r["书名"].replace(" 专著", ""), r["editions"], compact(r["regular"]), r["best_rank"]] for r in self.report["editions"]]
        self.table(["作品标题", "版本", "累计借阅", "最佳"], edition_rows, 456, series_bottom - 36, [132, 42, 62, 42], row_h=16, font_size=5.8, max_rows=12)
        self.c.setFont("HeitiLight", 5.8)
        self.c.setFillColor(MUTED)
        self.c.drawString(38, 73, "强度 = 每活跃 bib-月借阅，不等于馆藏周转率。份额以有效一级分类借阅为分母。")


def main():
    register_fonts()
    report, collection = load_data()
    builder = ReportBuilder(report, collection, OUTPUT_PATH)
    builder.build()
    print(OUTPUT_PATH)


if __name__ == "__main__":
    main()
