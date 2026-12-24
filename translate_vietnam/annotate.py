"""Chụp màn hình rồi vẽ lên ảnh như Paint của Windows.

Ảnh vừa cắt hiện trong một cửa sổ gọn; thanh công cụ (kiểu Paint, hai hàng) là thanh tiêu đề:
- Chọn vùng (chữ nhật / tự do): kéo vùng chọn để dời, Delete để xóa, Cắt để chỉ giữ vùng chọn, xoay / lật vùng chọn.
- Ảnh: cắt, đổi cỡ, xoay, lật, tách nền (tự động / xóa toàn bộ màu nền / chấm xóa từng vùng / cắt sát viền trong suốt).
- Công cụ: bút chì, đổ màu, viết chữ, tẩy (bấm nét nào xóa nét đó), hút màu, kính lúp, di chuyển cửa sổ.
- Cọ: cọ tròn, bút dạ quang, bút thư pháp, bình phun sơn.
- Hình: đường thẳng, mũi tên, đường cong, chữ nhật, elip, đa giác, sao, mũi tên khối, khung chú thích... với viền
  (liền / đứt / không) và tô (đặc / mờ) bằng Màu 2.
- Màu 1 (nét, chữ), Màu 2 (tô), bảng màu, chọn màu bất kỳ, cỡ nét; hoàn tác / làm lại.
Vẽ xong nhấn Ctrl+C: ảnh đã vẽ vào clipboard, cửa sổ đóng, chỉ việc Ctrl+V vào Zalo, email, Word...
Mỗi hình vẽ là một lớp riêng (như layer của Photoshop, bản gọn): bấm (không kéo) vào hình đã vẽ lúc nào cũng
chọn lại được để kéo tay nắm đổi cỡ, kéo để dời, đổi màu / nét / tô, Delete để xóa, Ctrl+] / Ctrl+[ đưa lên trên /
xuống dưới; kéo chuột thì vẫn vẽ hình mới, kể cả bắt đầu trên hình cũ. Công cụ Di chuyển (V) thì bấm là chọn và
kéo luôn. Tẩy, hoàn tác cũng theo từng hình. Việc đụng tới điểm ảnh (xoay, lật,
đổi cỡ, dời vùng chọn) thì gộp hình vào ảnh trước. Mọi hàm giao diện chạy trên luồng giao diện (tkinter).
"""
import copy
import ctypes
import functools
import io
import math
import os
import random
import time
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes
from dataclasses import dataclass, field
from tkinter import filedialog, messagebox

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageFont, ImageGrab, ImageTk

from . import bgremove, cursors, selection
from . import shapes as geo

# ---------------------------------------------------------------- công cụ, màu, cỡ nét

TOOL_TIPS = {
    "select": "Chọn vùng (S): kéo khung chọn; kéo vùng chọn để dời, Delete để xóa, Ctrl+A chọn cả ảnh",
    "crop": "Cắt ảnh (C): kéo khung vùng muốn giữ; đang có vùng chọn thì cắt theo vùng chọn",
    "resize": "Đổi cỡ ảnh",
    "removebg": "Tách nền (B): tự động xóa nền và mở thanh chọn thêm nền cần xóa",
    "bg_color": "Chọn nền xóa: bấm vào màu nền trên ảnh để xóa toàn bộ màu đó (xóa được nhiều nền)",
    "bg_wand": "Xóa 1 vùng: bấm vào vùng nền cần xóa để chỉ xóa mảng liền màu tại đó",
    "bg_eraser": "Tẩy nền bằng cọ: kéo chuột trực tiếp lên mảng nền sót để xóa thành trong suốt (chỉnh cỡ ở Cỡ nét)",
    "pencil": "Bút chì (N)",
    "fill": "Đổ màu (F): bấm vào vùng cần tô bằng Màu 1",
    "text": "Viết chữ (T): bấm vào ảnh rồi gõ; bấm vào chữ đã viết để sửa, kéo để dời",
    "move": "Di chuyển (V): bấm vào hình đã vẽ để chọn, dời, đổi cỡ; kéo chỗ trống (hoặc chuột phải) để dời ảnh",
    "eraser": "Tẩy (E): bấm vào nét vẽ để xóa nét đó",
    "picker": "Hút màu (I): bấm vào ảnh để lấy màu đó",
    "zoom": "Kính lúp (Z): bấm để phóng to, chuột phải để thu nhỏ; Ctrl + lăn chuột, Ctrl+0: vừa khung",
}
BG_MODES = (("smart", "Tách nền tự động (xóa cả lỗ trống bên trong)"),
            ("edge", "Chỉ tách nền ngoài (giữ phần bên trong)"))
BRUSHES = (("pen", "Cọ tròn"), ("marker", "Bút dạ quang"), ("calligraphy", "Bút thư pháp"),
           ("airbrush", "Bình phun sơn"))
BRUSH_NAMES = dict(BRUSHES)
BRUSH_KINDS = frozenset(BRUSH_NAMES) | {"pencil"}
RESIZABLE = geo.BOX_KINDS | {"line", "arrow"}  # vẽ xong còn tay nắm để đổi cỡ, dời (như Paint)
DRAW_TOOLS = frozenset(geo.NAMES) | BRUSH_KINDS  # công cụ vẽ ra một hình (chọn màu / nét khi đang tẩy: quay về)
LAYER_KINDS = DRAW_TOOLS  # hình bấm vào là chọn lại được (mỗi hình một lớp); chữ sửa bằng công cụ chữ
LAYER_HINT = "bấm vào hình đã vẽ để chọn lại, đổi cỡ, dời"
SHORTCUTS = {"r": "rect", "o": "ellipse", "l": "line", "a": "arrow", "k": "curve", "g": "polygon", "p": "pen",
             "h": "marker", "n": "pencil", "t": "text", "e": "eraser", "v": "move", "s": "select", "c": "crop",
             "f": "fill", "i": "picker", "z": "zoom"}
KEY_OF = {tool: key.upper() for key, tool in SHORTCUTS.items()}
VISIBLE_SHAPES = 13  # số hình hiện sẵn trên thanh công cụ; ô thứ 14 là hình vừa chọn trong danh sách đầy đủ
COLORS = ("#e53935", "#fbc02d", "#43a047", "#1e88e5", "#000000", "#ffffff",
          "#fb8c00", "#8e24aa", "#ec407a", "#00acc1", "#9e9e9e", "#6d4c41")
COLOR_NAMES = ("Đỏ", "Vàng", "Xanh lá", "Xanh dương", "Đen", "Trắng",
               "Cam", "Tím", "Hồng", "Xanh ngọc", "Xám", "Nâu")
SIZES = (1, 2, 4, 7, 11, 16)  # cỡ nét, điểm ảnh ở 100% (96 DPI)
OUTLINES = (("solid", "Nét liền"), ("dash", "Nét đứt"), ("none", "Không viền"))
FILLS = (("none", "Không tô"), ("solid", "Tô đặc bằng Màu 2"), ("soft", "Tô mờ bằng Màu 2 (vẫn thấy ảnh phía sau)"))
DEFAULT_TOOL, DEFAULT_COLOR, DEFAULT_COLOR2, DEFAULT_WIDTH = "rect", COLORS[0], "#ffffff", 4
SOFT_ALPHA = 90  # tô mờ
MARKER_ALPHA = 0.42  # bút dạ quang trong suốt chừng này
FILL_TOLERANCE = 40  # đổ màu: điểm ảnh lệch màu chỗ bấm tới chừng này vẫn được tô (ảnh chụp có khử răng cưa)
ZOOMS = (0.125, 0.25, 1 / 3, 0.5, 2 / 3, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0)
MAX_VIEW_PIXELS = 16_000_000  # kính lúp: ảnh hiển thị lớn tới chừng này điểm ảnh
MAX_SIDE = 10_000  # đổi cỡ ảnh: cạnh lớn nhất
HISTORY_LIMIT = 40
OUTSIDE_POLL_MS = 40  # kiểm tra bấm chuột ra ngoài khung để đóng (như Esc)
MIN_DRAG = 3  # điểm ảnh: kéo ngắn hơn coi như bấm nhầm, không vẽ
SHIFT_MASK, CONTROL_MASK = 0x0001, 0x0004
ERASE_RADIUS = 6  # điểm ảnh: tẩy bấm gần nét vẽ chừng này là trúng
GRIP_SIZE = 7  # điểm ảnh: ô vuông tay nắm quanh hình vừa vẽ (kéo để đổi cỡ, như Paint)
GRIP_REACH = 8  # điểm ảnh: bấm gần tay nắm / nét đường thẳng chừng này là trúng
GRIP_CURSORS = {"nw": "size_nw_se", "se": "size_nw_se", "ne": "size_ne_sw", "sw": "size_ne_sw",
                "n": "size_ns", "s": "size_ns", "w": "size_we", "e": "size_we",
                "p0": "crosshair", "p1": "crosshair", "body": "fleur"}
ERASER_CURSOR, MOVE_CURSOR, TEXT_CURSOR = "dotbox", "fleur", "xterm"
BORDER = "#ffffff"  # viền mảnh quanh ảnh đã cắt
BACKDROP_TINT, BACKDROP_DIM = "#0b0f14", 0.4  # nền kính mờ: làm tối chừng này
# Thanh công cụ (là thanh tiêu đề của cửa sổ vẽ), nền tối; đơn vị: điểm ảnh ở 100%
STAGE_PAD = 16  # ảnh nhỏ: cách trên dưới chừng này, phần thừa là kính mờ
RIB = 78  # dải công cụ: hai hàng nút
ROWS = ((6, 38), (40, 72))  # hàng trên, hàng dưới (đầu, cuối)
SPLIT = 50  # nút lớn có mũi tên: phần trên là nút, phần dưới mở danh sách
BAR_H = 44  # hàng định dạng chữ (hiện thêm khi dùng công cụ chữ)
BAR_BG, BAR_EDGE, BAR_FG, FIELD_BG = "#202124", "#3c4043", "#e8eaed", "#2d2e31"
HOVER_BG, SELECTED_BG, ACCENT_FG, DIM_FG = "#3c4043", "#394a66", "#8ab4f8", "#6f7378"
COPY_BG, COPY_HOVER, CLOSE_HOVER, TIP_BG = "#1a73e8", "#1b66c9", "#c42b1c", "#3c4043"
UI_FONT = "Segoe UI"
COPY_TEXT = "Sao chép"

# Chữ viết lên ảnh: font có đủ 4 kiểu (thường, đậm, nghiêng, đậm nghiêng) và đủ dấu tiếng Việt
FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
TEXT_FONTS = {
    "Segoe UI": ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"),
    "Arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "Times New Roman": ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"),
    "Calibri": ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"),
    "Cambria": ("cambria.ttc", "cambriab.ttf", "cambriai.ttf", "cambriaz.ttf"),
    "Verdana": ("verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf"),
    "Consolas": ("consola.ttf", "consolab.ttf", "consolai.ttf", "consolaz.ttf"),
    "Courier New": ("cour.ttf", "courbd.ttf", "couri.ttf", "courbi.ttf"),
}
TEXT_SIZES = (10, 12, 14, 16, 18, 20, 24, 28, 32, 40, 48, 60, 72)  # pt, như Word
TEXT_STYLE_KEYS = ("bold", "italic", "underline", "strike", "bg")
DEFAULT_TEXT_STYLE = {"font": "Segoe UI", "auto": True, "pt": 18, "bold": True, "italic": False,
                      "underline": False, "strike": False, "bg": False}
TEXT_HINT = "Enter: xuống dòng  ·  Esc: xong"
BG_HINT = "Bấm chọn nền / kéo tẩy · Ctrl+Z: hoàn tác · Esc: xong"

# Biểu tượng của Windows (Segoe Fluent Icons trên Windows 11, Segoe MDL2 Assets trên Windows 10)
_ICON_FILES = ("SegoeIcons.ttf", "segmdl2.ttf")
GLYPH_FILE = next((os.path.join(FONT_DIR, f) for f in _ICON_FILES if os.path.exists(os.path.join(FONT_DIR, f))), None)
GLYPHS = {"crop": "\ue7a8", "rotate": "\ue7ad", "resize": "\ue740", "pencil": "\ue70f", "eraser": "\ue75c",
          "picker": "\uef3c", "zoom": "\ue71e", "undo": "\ue7a7", "redo": "\ue7a6", "save": "\ue74e",
          "close": "\ue8bb", "copy": "\ue8c8", "chevron": "\ue70d", "palette": "\ue790", "swap": "\ue8ab"}
PLAIN = {"crop": "⌗", "rotate": "↻", "resize": "⤢", "pencil": "✎", "eraser": "⌫", "picker": "⊙", "zoom": "⊕",
         "undo": "↶", "redo": "↷", "save": "⤓", "close": "✕", "copy": "⧉", "chevron": "▾", "palette": "◐",
         "swap": "⇄"}


@dataclass
class Shape:
    kind: str  # hình trong shapes.GALLERY, cọ (pen, marker...), "pencil", "text" hoặc "fill"
    color: str  # màu nét / chữ (Màu 1)
    width: float  # bề dày nét, điểm ảnh của ảnh chụp
    points: list = field(default_factory=list)  # tọa độ trên ảnh chụp; hình kéo khung có 2 điểm, cọ có nhiều
    text: str = ""  # chữ: nội dung (\n là xuống dòng); points[0] là góc trên trái
    style: dict = field(default_factory=dict)  # chữ: font, auto, pt, bold...; đa giác: closed; phun sơn: seed
    fill: str = ""  # màu tô ("": không tô)
    fill_alpha: int = 255  # nhỏ hơn 255: tô mờ
    dash: bool = False  # viền nét đứt
    outline: bool = True  # có viền
    patch: object = field(default=None, compare=False, repr=False)  # đổ màu: ảnh RGBA đặt tại points[0]


# ---------------------------------------------------------------- chữ (không cần giao diện)

def available_fonts():
    """Các font chữ có trên máy (đủ file kiểu thường)."""
    return [name for name, files in TEXT_FONTS.items() if os.path.exists(os.path.join(FONT_DIR, files[0]))]


@functools.lru_cache(maxsize=256)
def text_font(family, px, bold=False, italic=False):
    """Font PIL theo tên, cỡ (điểm ảnh) và kiểu; thiếu file kiểu đó thì lùi về kiểu thường / Segoe UI / Arial."""
    files = TEXT_FONTS.get(family) or TEXT_FONTS[DEFAULT_TEXT_STYLE["font"]]
    for name in (files[int(bool(bold)) + 2 * int(bool(italic))], files[0], "segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(os.path.join(FONT_DIR, name), px)
        except OSError:
            continue
    return ImageFont.load_default(px)


def pt_to_px(pt, u=1.0):
    """Cỡ chữ pt (như Word) -> điểm ảnh trên ảnh chụp (u: tỉ lệ DPI màn hình)."""
    return pt * 96 / 72 * u


def auto_text_px(size, u=1.0):
    """Cỡ chữ tự động: theo kích thước khung hình, vừa đủ to để đọc rõ mà không lấn ảnh."""
    width, height = size
    px = min(max(math.sqrt(width * height) / 28, 16 * u), 48 * u)
    return max(8.0, min(px, height * 0.45))


@dataclass
class TextLayout:
    px: int  # cỡ chữ thật sự (điểm ảnh)
    x: float  # góc trên trái khối chữ trên ảnh (đã giữ trong ảnh)
    y: float
    width: float
    height: float
    pad: float  # lề trong (khi có nền)
    line_h: float
    ascent: int
    lines: list
    font: object


def _line_width(font, line):
    if not line:
        return 0
    return max(font.getlength(line), font.getbbox(line)[2])  # chữ nghiêng nhô ra bên phải


def text_layout(shape, size):
    """Bố cục khối chữ trên ảnh: cỡ chữ, vị trí, kích thước.

    Cỡ Tự động: bắt đầu từ cỡ vừa đọc theo khung hình (auto_text_px); chữ dài quá thì thu nhỏ dần cho
    lọt vào phần ảnh bên phải chỗ bấm (tới 70%), vẫn chưa lọt thì thu tiếp (tới cỡ nhỏ nhất dễ đọc) cho vừa
    cả bề ngang ảnh. Mọi cỡ: khối chữ luôn được đẩy vào trong ảnh, không bị cắt ở mép."""
    style, (width, height) = shape.style, size
    u = style.get("u", 1.0)
    lines = shape.text.split("\n")
    margin = min(4 * u, width / 4, height / 4)
    x0, y0 = shape.points[0]
    bold, italic = bool(style.get("bold")), bool(style.get("italic"))
    family = style.get("font", DEFAULT_TEXT_STYLE["font"])

    def measure(px):
        font = text_font(family, px, bold, italic)
        ascent, descent = font.getmetrics()
        pad = round(px * 0.28) if style.get("bg") else 0
        w = max([_line_width(font, line) for line in lines] + [px * 0.5]) + 2 * pad
        h = (ascent + descent) * len(lines) + 2 * pad
        return font, ascent, ascent + descent, pad, w, h

    def fits(px, avail_w):
        w, h = measure(px)[4:]
        return w <= avail_w and h <= height - 2 * margin

    if style.get("auto", True):
        top = auto_text_px(size, u)
        low = max(8, round(min(12 * u, top)))
        px = round(top)
        for floor, avail in ((max(low, round(top * 0.7)), width - x0 - margin), (low, width - 2 * margin)):
            while px > floor and not fits(px, avail):
                px = max(floor, px - max(1, round(px * 0.05)))
    else:
        px = max(4, round(pt_to_px(style.get("pt", DEFAULT_TEXT_STYLE["pt"]), u)))
    font, ascent, line_h, pad, w, h = measure(px)
    x = min(max(x0, margin), max(margin, width - margin - w))
    y = min(max(y0, margin), max(margin, height - margin - h))
    return TextLayout(px, x, y, w, h, pad, line_h, ascent, lines, font)


def _backing(color):
    """Nền sau chữ: tương phản với màu chữ (chữ sáng thì nền tối, chữ tối thì nền trắng)."""
    r, g, b = ImageColor.getrgb(color)[:3]
    light = (0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.6
    return (24, 24, 24, 200) if light else (255, 255, 255, 225)


def text_sprite(shape, layout):
    """Khối chữ -> ảnh RGBA trong suốt đúng cỡ khối (đặt tại layout.x, layout.y trên ảnh chụp)."""
    lay, style, color = layout, shape.style, shape.color
    sprite = Image.new("RGBA", (max(1, math.ceil(lay.width)), max(1, math.ceil(lay.height))), (0, 0, 0, 0))
    draw = ImageDraw.Draw(sprite)
    if style.get("bg"):
        draw.rounded_rectangle((0, 0, sprite.width - 1, sprite.height - 1), radius=round(lay.px * 0.22),
                               fill=_backing(color))
    thick = max(1, round(lay.px / 14))
    for row, line in enumerate(lay.lines):
        if not line:
            continue
        tx, ty = lay.pad, lay.pad + row * lay.line_h
        draw.text((tx, ty), line, font=lay.font, fill=color)
        right = tx + lay.font.getlength(line)
        if style.get("underline"):
            uy = ty + lay.ascent + max(1, round(lay.px * 0.09))
            draw.rectangle((tx, uy, right, uy + thick - 1), fill=color)
        if style.get("strike"):
            sy = ty + lay.ascent - round(lay.px * 0.3)
            draw.rectangle((tx, sy, right, sy + thick - 1), fill=color)
    return sprite


def caret_row_col(text, index):
    """Vị trí con trỏ trong chuỗi -> (dòng, cột)."""
    before = text[:index]
    return before.count("\n"), index - (before.rfind("\n") + 1)


def caret_index(text, row, col):
    """(dòng, cột) -> vị trí trong chuỗi; dòng / cột quá giới hạn thì lấy giới hạn."""
    lines = text.split("\n")
    row = min(max(row, 0), len(lines) - 1)
    return sum(len(line) + 1 for line in lines[:row]) + min(max(col, 0), len(lines[row]))


# ---------------------------------------------------------------- hình học (không cần giao diện)

def constrain(kind, start, end):
    """Giữ Shift: hình kéo khung thành hình vuông / tròn đều, đường thẳng / mũi tên / cạnh đa giác bám góc 45°."""
    (x0, y0), (x1, y1) = start, end
    dx, dy = x1 - x0, y1 - y0
    if kind in geo.BOX_KINDS:
        side = max(abs(dx), abs(dy))
        return x0 + math.copysign(side, dx or 1), y0 + math.copysign(side, dy or 1)
    if kind in ("line", "arrow", "curve", "polygon"):
        length = math.hypot(dx, dy)
        angle = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
        return x0 + length * math.cos(angle), y0 + length * math.sin(angle)
    return end


def arrow_geometry(start, end, width):
    """Mũi tên từ start tới end: (điểm cuối thân, tam giác đầu mũi tên [mũi, cạnh trái, cạnh phải]).

    Đầu mũi tên to theo nét vẽ; mũi tên ngắn hơn đầu thì đầu thu nhỏ lại vừa chiều dài."""
    (x0, y0), (x1, y1) = start, end
    length = math.hypot(x1 - x0, y1 - y0)
    if length == 0:
        return end, [end, end, end]
    head = min(width * 3.5 + 8, length)
    half = head * 0.55
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    bx, by = x1 - ux * head, y1 - uy * head  # chân đầu mũi tên
    px, py = -uy * half, ux * half
    shaft_end = (x1 - ux * head * 0.6, y1 - uy * head * 0.6)  # thân lọt vào trong đầu, không lòi ra mũi
    return shaft_end, [(x1, y1), (bx + px, by + py), (bx - px, by - py)]


def is_tiny(shape):
    """Hình gần như không có kích thước (bấm chuột không kéo): bỏ, không vẽ."""
    if shape.kind == "fill":
        return False
    xs = [p[0] for p in shape.points]
    ys = [p[1] for p in shape.points]
    return max(xs) - min(xs) < MIN_DRAG and max(ys) - min(ys) < MIN_DRAG


def _box(points):
    return geo.norm_box(points[0], points[-1])


def spray_radius(width):
    return width * 2.5 + 3


def spray_dots(shape, index):
    """Các hạt sơn quanh điểm thứ index của nét phun sơn: (danh sách tâm, bán kính hạt). Luôn ra cùng kết quả
    cho cùng một nét (xem trước trên màn hình và ảnh chép ra giống nhau)."""
    x, y = shape.points[index]
    r = spray_radius(shape.width)
    rng = random.Random(shape.style.get("seed", 0) * 1_000_003 + index)
    count = max(5, min(36, int(r * 1.1)))
    dots = []
    for _ in range(count):
        angle, dist = rng.random() * 2 * math.pi, r * math.sqrt(rng.random())
        dots.append((x + dist * math.cos(angle), y + dist * math.sin(angle)))
    return dots, max(0.6, shape.width * 0.16)


def shape_paths(shape):
    """Các đường của hình (trên ảnh chụp): [(điểm, khép kín)]."""
    kind, pts = shape.kind, shape.points
    if not pts:
        return []
    if kind in geo.BOX_KINDS:
        return geo.box_paths(kind, _box(pts))
    if kind == "curve":
        return [(geo.curve_points(pts), False)]
    if kind in ("line", "arrow"):
        return [([pts[0], pts[-1]], False)]
    if kind == "polygon":
        return [(list(pts), bool(shape.style.get("closed")))]
    return [(list(pts), False)]


def fit_points(points, old, new):
    """Co giãn các điểm từ khung old sang khung new (left, top, right, bottom). Khung bẹt (nét thẳng đứng /
    nằm ngang) thì chỉ dời theo chiều đó."""
    def axis(v, o0, o1, n0, n1):
        return n0 + (v - o0) * (n1 - n0) / (o1 - o0) if o1 != o0 else v + (n0 + n1 - o0 - o1) / 2
    return [(axis(x, old[0], old[2], new[0], new[2]), axis(y, old[1], old[3], new[1], new[3])) for x, y in points]


def shifted(shape, dx, dy):
    """Bản sao của hình dời đi (dx, dy) (cắt ảnh: hình vẽ vẫn sửa được)."""
    moved = copy.copy(shape)
    moved.points = [(x + dx, y + dy) for x, y in shape.points]
    moved.style = dict(shape.style)
    return moved


# ---------------------------------------------------------------- vẽ ra ảnh (không cần giao diện)

def supersample(size):
    """Hệ số vẽ phóng to: ảnh càng lớn càng phóng ít để không tốn bộ nhớ."""
    pixels = size[0] * size[1]
    return next((k for k in (4, 3, 2) if pixels * k * k <= 24_000_000), 1)


def _dash_pattern(w):
    return max(4.0, 3.0 * w), max(3.0, 2.0 * w)


def _pad(shape):
    """Khoảng chừa quanh các điểm của hình để nét dày, đầu mũi tên, hạt sơn không bị cắt."""
    w = shape.width
    if shape.kind == "airbrush":
        return spray_radius(w) + w + 2
    if shape.kind == "arrow":
        return w * 2.2 + 8
    return w * 0.75 + 2


def _with_alpha(layer, factor):
    layer.putalpha(layer.getchannel("A").point(lambda v: round(v * factor)))
    return layer


def _paint(size, shape, paths, tf, f):
    """Vẽ một hình lên lớp trong suốt cỡ size. tf: tọa độ ảnh -> lớp; f: hệ số phóng của nét."""
    color, kind = shape.color, shape.kind
    w = max(1, round(shape.width * f))
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    def dot(p, r=None):
        r = w / 2 if r is None else r
        draw.ellipse((p[0] - r, p[1] - r, p[0] + r, p[1] + r), fill=color)

    if kind == "airbrush":
        for i in range(len(shape.points)):
            dots, r = spray_dots(shape, i)
            for p in dots:
                dot(tf(p), max(0.5, r * f))
        return layer
    if kind == "calligraphy":  # ngòi dẹt nghiêng 45°: nét dày mỏng theo hướng kéo
        pts = [tf(p) for p in shape.points]
        pts = pts * 2 if len(pts) == 1 else pts
        nx, ny = w * 0.5 * 0.7071, -w * 0.5 * 0.7071
        thin = max(1, round(w / 5))
        for a, b in zip(pts, pts[1:]):
            draw.polygon([(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny),
                          (a[0] - nx, a[1] - ny)], fill=color)
            draw.line([(a[0] + nx, a[1] + ny), (a[0] - nx, a[1] - ny)], fill=color, width=thin)
        return layer
    closed_kind = kind in geo.FILLABLE
    if shape.fill and closed_kind:
        target = layer if shape.fill_alpha >= 255 else Image.new("RGBA", size, (0, 0, 0, 0))
        fill_draw = ImageDraw.Draw(target)
        if kind in ("rect", "ellipse"):
            left, top = tf(_box(shape.points)[:2])
            right, bottom = tf(_box(shape.points)[2:])
            (fill_draw.rectangle if kind == "rect" else fill_draw.ellipse)((left, top, right, bottom), fill=shape.fill)
        else:
            for pts, closed in paths:
                if closed and len(pts) > 2:
                    fill_draw.polygon([tf(p) for p in pts], fill=shape.fill)
        if target is not layer:
            layer = _with_alpha(target, shape.fill_alpha / 255)
            draw = ImageDraw.Draw(layer)
        if not shape.outline:
            return layer
    if kind in ("rect", "ellipse") and not shape.dash:
        left, top = tf(_box(shape.points)[:2])
        right, bottom = tf(_box(shape.points)[2:])
        half = w / 2  # nét nằm giữa đường biên, giống lúc xem trên màn hình
        box = (left - half, top - half, right + half, bottom + half)
        (draw.rectangle if kind == "rect" else draw.ellipse)(box, outline=color, width=w)
        return layer
    if kind == "arrow":
        a, b = tf(shape.points[0]), tf(shape.points[-1])
        shaft_end, head = arrow_geometry(a, b, w)
        for seg in (geo.dashes([a, shaft_end], False, *_dash_pattern(w)) if shape.dash else [[a, shaft_end]]):
            if len(seg) > 1:
                draw.line(seg, fill=color, width=w)
        dot(a)
        draw.polygon(head, fill=color)
        return layer
    for pts, closed in paths:
        P = [tf(p) for p in pts]
        if shape.dash:
            for seg in geo.dashes(P, closed, *_dash_pattern(w)):
                if len(seg) > 1:
                    draw.line(seg, fill=color, width=w, joint="curve")
            continue
        if len(P) == 1 or (len(P) == 2 and P[0] == P[1]):
            dot(P[0])
            continue
        draw.line(P + (P[:2] if closed else []), fill=color, width=w, joint="curve")
        if not closed:
            dot(P[0])
            dot(P[-1])
    if kind == "marker":
        layer = _with_alpha(layer, MARKER_ALPHA)
    return layer


def shape_sprite(shape, size, scale=1.0):
    """Một hình -> (ảnh RGBA vừa khít hình, x, y) trên ảnh hiển thị (ảnh chụp cỡ size phóng scale lần).
    None: hình nằm ngoài ảnh. Nét vẽ phóng to rồi thu nhỏ cho mịn, không răng cưa (trừ bút chì)."""
    width, height = max(1, round(size[0] * scale)), max(1, round(size[1] * scale))
    if shape.kind == "text":
        lay = text_layout(shape, size)
        sprite = text_sprite(shape, lay)
        if scale != 1:
            sprite = sprite.resize((max(1, round(sprite.width * scale)), max(1, round(sprite.height * scale))),
                                   Image.Resampling.LANCZOS if scale < 1 else Image.Resampling.BICUBIC)
        return sprite, max(0, round(lay.x * scale)), max(0, round(lay.y * scale))
    if shape.kind == "fill":
        patch = shape.patch
        if patch is None:
            return None
        if scale != 1:
            patch = patch.resize((max(1, round(patch.width * scale)), max(1, round(patch.height * scale))),
                                 Image.Resampling.NEAREST if scale > 1 else Image.Resampling.BILINEAR)
        x, y = round(shape.points[0][0] * scale), round(shape.points[0][1] * scale)
        crop = (max(0, -x), max(0, -y), min(patch.width, width - x), min(patch.height, height - y))
        if crop[2] <= crop[0] or crop[3] <= crop[1]:
            return None
        if crop != (0, 0, patch.width, patch.height):
            patch = patch.crop(crop)
        return patch, x + crop[0], y + crop[1]
    paths = shape_paths(shape)
    points = [p for path, _ in paths for p in path]
    if not points:
        return None
    pad = _pad(shape)
    left, top, right, bottom = geo.bounds(points)
    ox, oy = max(0, math.floor((left - pad) * scale)), max(0, math.floor((top - pad) * scale))
    ex, ey = min(width, math.ceil((right + pad) * scale)), min(height, math.ceil((bottom + pad) * scale))
    if ex <= ox or ey <= oy:
        return None
    bw, bh = ex - ox, ey - oy
    k = 1 if shape.kind == "pencil" else supersample((bw, bh))
    layer = _paint((bw * k, bh * k), shape, paths, lambda p: ((p[0] * scale - ox) * k, (p[1] * scale - oy) * k),
                   scale * k)
    if k > 1:
        layer = layer.resize((bw, bh), Image.Resampling.LANCZOS)
    return layer, ox, oy


def render(image, shapes):
    """Ảnh chụp + các hình đã vẽ (theo thứ tự) -> ảnh mới (RGBA nếu nền trong suốt, ngược lại RGB), nét vẽ mịn."""
    keep_alpha = image.mode == "RGBA"
    base = image.convert("RGBA")
    for shape in shapes:
        if shape.kind == "text" and not shape.text:
            continue
        got = shape_sprite(shape, base.size)
        if got:
            sprite, x, y = got
            base.alpha_composite(sprite, (x, y))
    return base if keep_alpha else base.convert("RGB")


# ---------------------------------------------------------------- đổ màu (tô vùng liền màu)

gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)


class _BitmapInfoHeader(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p),
                                   wintypes.HANDLE, wintypes.DWORD]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.CreateSolidBrush.argtypes = [wintypes.COLORREF]
gdi32.CreateSolidBrush.restype = wintypes.HBRUSH
gdi32.ExtFloodFill.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.COLORREF, wintypes.UINT]
gdi32.ExtFloodFill.restype = wintypes.BOOL
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]


def _gdi_flood(allowed, xy):
    """Vùng liền với xy trong mặt nạ allowed (255: được tô), tô bằng ExtFloodFill của Windows (nhanh với ảnh lớn).
    Trả về mặt nạ L, hoặc None nếu không làm được."""
    width, height = allowed.size
    header = _BitmapInfoHeader(ctypes.sizeof(_BitmapInfoHeader), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
    bits = ctypes.c_void_p()
    dc = gdi32.CreateCompatibleDC(None)
    if not dc:
        return None
    bitmap = brush = old_bitmap = old_brush = None
    try:
        bitmap = gdi32.CreateDIBSection(dc, ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
        if not bitmap or not bits.value:
            return None
        data = Image.merge("RGBA", (allowed,) * 4).tobytes()  # trắng / đen: thứ tự BGRA cũng vậy
        ctypes.memmove(bits.value, data, len(data))
        old_bitmap = gdi32.SelectObject(dc, bitmap)
        brush = gdi32.CreateSolidBrush(0x0000FF)  # đỏ
        old_brush = gdi32.SelectObject(dc, brush)
        if not gdi32.ExtFloodFill(dc, xy[0], xy[1], 0xFFFFFF, 1):  # FLOODFILLSURFACE: tô vùng trắng liền nhau
            return None
        gdi32.GdiFlush()
        filled = Image.frombytes("RGBA", (width, height), ctypes.string_at(bits.value, width * height * 4))
        blue, _, red, _ = filled.split()  # bộ nhớ là BGRA: kênh 0 là xanh dương, kênh 2 là đỏ
        return ImageChops.subtract(red, blue)  # đỏ thuần: đã tô; trắng / đen: không
    finally:
        if old_brush:
            gdi32.SelectObject(dc, old_brush)
        if old_bitmap:
            gdi32.SelectObject(dc, old_bitmap)
        if brush:
            gdi32.DeleteObject(brush)
        if bitmap:
            gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(dc)


def flood_region(image, xy, tolerance=FILL_TOLERANCE):
    """Mặt nạ (L, 255: tô) của vùng liền màu quanh xy, nở thêm một điểm ảnh để phủ cả viền răng cưa."""
    if image.mode == "RGBA" and image.getpixel(xy)[3] == 0:
        allowed = image.getchannel("A").point(lambda v: 255 if v == 0 else 0)
    else:
        rgb = bgremove.opaque_rgb(image)
        target = rgb.getpixel(xy)
        r, g, b = ImageChops.difference(rgb, Image.new("RGB", rgb.size, target)).split()
        allowed = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v <= tolerance else 0)
    region = None
    try:
        region = _gdi_flood(allowed, xy)
    except (OSError, ValueError):
        region = None
    if region is None:  # dự phòng (chậm hơn)
        region = allowed.copy()
        ImageDraw.floodfill(region, xy, 128)
        region = region.point(lambda v: 255 if v == 128 else 0)
    return region.filter(ImageFilter.MaxFilter(3))


# ---------------------------------------------------------------- clipboard

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.restype = wintypes.BOOL
user32.CloseClipboard.restype = wintypes.BOOL
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
user32.RegisterClipboardFormatW.restype = wintypes.UINT
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalFree.restype = wintypes.HGLOBAL
CF_DIB = 8
GMEM_MOVEABLE = 0x0002


def dib_bytes(image):
    """Ảnh -> dữ liệu CF_DIB (file BMP bỏ 14 byte đầu): Zalo, Word, Outlook, Paint... đều dán được."""
    buffer = io.BytesIO()
    bgremove.opaque_rgb(image).save(buffer, "BMP")
    return buffer.getvalue()[14:]


def png_bytes(image):
    buffer = io.BytesIO()
    (image if image.mode == "RGBA" else image.convert("RGB")).save(buffer, "PNG")
    return buffer.getvalue()


def copy_image(image, hwnd=None, attempts=10):
    """Đặt ảnh vào clipboard (dạng DIB và PNG; ảnh trong suốt ưu tiên PNG). Trả về False nếu clipboard đang bận."""
    png_fmt = user32.RegisterClipboardFormatW("PNG")
    if image.mode == "RGBA":
        formats = [(png_fmt, png_bytes(image)), (CF_DIB, dib_bytes(image))]
    else:
        formats = [(CF_DIB, dib_bytes(image)), (png_fmt, png_bytes(image))]
    for attempt in range(attempts):
        if user32.OpenClipboard(hwnd):
            break
        time.sleep(0.03)
    else:
        return False
    try:
        user32.EmptyClipboard()
        ok = False
        for fmt, data in formats:
            if not fmt:
                continue
            handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
            pointer = kernel32.GlobalLock(handle) if handle else None
            if not pointer:
                if handle:
                    kernel32.GlobalFree(handle)
                continue
            ctypes.memmove(pointer, data, len(data))
            kernel32.GlobalUnlock(handle)
            if user32.SetClipboardData(fmt, handle):
                ok = True  # clipboard giữ bộ nhớ này từ đây
            else:
                kernel32.GlobalFree(handle)
        return ok
    finally:
        user32.CloseClipboard()


# ---------------------------------------------------------------- biểu tượng (vẽ bằng PIL cho mịn)

def _icon_shape(kind, color, w, h):
    """Hình mẫu nhỏ để làm biểu tượng (thư viện hình, các loại cọ)."""
    m = max(1.5, min(w, h) * 0.12)
    lw = max(1.0, min(w, h) / 12)
    square = kind in ("star4", "star5", "star6", "heart", "pentagon", "hexagon", "diamond", "lightning",
                      "callout_cloud", "callout_oval", "callout_rect", "ellipse", "triangle", "rtriangle")
    if kind in BRUSH_KINDS:
        n = 28
        points = [(m + (w - 2 * m) * i / n, h / 2 - (h / 2 - m - lw) * 0.75 * math.sin(2 * math.pi * i / n))
                  for i in range(n + 1)]
        width = {"marker": lw * 3.2, "calligraphy": lw * 2.6, "airbrush": lw * 0.7, "pencil": lw}.get(kind, lw * 1.4)
        if kind == "airbrush":
            points = points[2::6]
        return Shape(kind, color, width, points, style={"seed": 7})
    if kind == "line":
        return Shape(kind, color, lw, [(m, h - m), (w - m, m)])
    if kind == "curve":
        return Shape(kind, color, lw, [(m, h - m), (w - m, m), (w * 0.98, h * 1.05), (w * 0.02, -h * 0.05)])
    if kind == "polygon":
        return Shape(kind, color, lw, [(m, h * .42), (w * .45, m), (w - m, h * .32), (w * .78, h - m), (w * .28, h - m)],
                     style={"closed": True})
    inset = 0 if square else (h - 2 * m) * 0.14
    return Shape(kind, color, lw, [(m, m + inset), (w - m, h - m - inset)])


@functools.lru_cache(maxsize=512)
def icon_image(name, color, w, h=None):
    """Biểu tượng w x h (RGBA, nền trong suốt): công cụ, hình, cọ, kiểu viền / tô, cỡ nét."""
    h = h or w
    if name in geo.NAMES and name != "arrow" or name in BRUSH_KINDS and name != "pencil":
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        shape = _icon_shape(name, color, w, h)
        got = shape_sprite(shape, (w, h))
        if got:
            canvas.alpha_composite(got[0], (got[1], got[2]))
        return canvas
    k = 4
    S, T = w * k, h * k
    img = Image.new("RGBA", (S, T), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    lw = max(1, round(min(S, T) / 12))

    def P(*pts):
        return [(x * S, y * T) for x, y in pts]

    rgb = ImageColor.getrgb(color)[:3]
    if name.startswith("size:"):
        thick = max(1.0, float(name[5:]) * k)
        d.rounded_rectangle((S * 0.08, T / 2 - thick / 2, S * 0.92, T / 2 + thick / 2), radius=thick / 2, fill=color)
    elif name == "size":
        for y, t in ((0.24, 0.5), (0.5, 1.1), (0.78, 2.0)):
            d.rounded_rectangle((S * .14, T * y - lw * t / 2, S * .86, T * y + lw * t / 2), radius=lw * t / 2,
                                fill=color)
    elif name in GLYPHS and GLYPH_FILE:
        font = ImageFont.truetype(GLYPH_FILE, round(min(S, T) * 0.8))
        d.text((S / 2, T / 2), GLYPHS[name], font=font, fill=color, anchor="mm")
    elif name == "arrow":
        a, b = (S * .16, T * .84), (S * .84, T * .16)
        d.line([a, (S * .74, T * .26)], fill=color, width=lw)
        d.polygon(P((.88, .12), (.48, .26), (.74, .52)), fill=color)
    elif name == "select":
        for seg in geo.dashes(P((.1, .18), (.9, .18), (.9, .82), (.1, .82)), True, S * .13, S * .08):
            d.line(seg, fill=color, width=lw)
    elif name == "text":
        font = ImageFont.truetype(os.path.join(FONT_DIR, "seguisb.ttf") if os.path.exists(
            os.path.join(FONT_DIR, "seguisb.ttf")) else os.path.join(FONT_DIR, "arial.ttf"), round(T * 0.82))
        d.text((S / 2, T * 0.52), "A", font=font, fill=color, anchor="mm")
    elif name == "fill":  # xô sơn nghiêng và giọt sơn
        d.polygon(P((.12, .5), (.46, .16), (.8, .5), (.46, .84)), outline=color, width=lw)
        d.polygon(P((.12, .5), (.8, .5), (.46, .84)), fill=color)
        d.line(P((.46, .16), (.3, .04)), fill=color, width=lw)
        d.ellipse((S * .8, T * .56, S * .96, T * .84), fill=color)
    elif name == "removebg":  # khung caro trong suốt với hình chủ thể nổi bật ở giữa (biểu tượng tách nền)
        d.rounded_rectangle((S * .08, T * .08, S * .92, T * .92), radius=S * .12, outline=rgb + (180,), width=max(1, lw // 2))
        cell = S * .19
        for row in range(4):
            for col in range(4):
                if (row + col) % 2 == 0:
                    cx0, cy0 = S * .12 + col * cell, T * .12 + row * cell
                    d.rectangle((cx0, cy0, cx0 + cell, cy0 + cell), fill=rgb + (75,))
        # chủ thể nổi bật ở giữa (đầu + vai kiểu tách nền Paint / Photoshop)
        d.ellipse((S * .35, T * .22, S * .65, T * .52), fill=color)
        d.pieslice((S * .2, T * .52, S * .8, T * 1.06), 180, 360, fill=color)
        d.rectangle((S * .2, T * .78, S * .8, T * .88), fill=color)
    elif name == "bg_wand":  # cây đũa phép xóa nền
        d.line(P((.16, .84), (.66, .34)), fill=color, width=max(2, round(lw * 1.25)))
        d.line(P((.54, .46), (.66, .34)), fill=rgb + (130,), width=max(2, round(lw * 1.25)))
        for sx, sy, sr in ((.76, .24, .11), (.50, .18, .06), (.84, .50, .06)):
            d.line(P((sx - sr, sy), (sx + sr, sy)), fill=color, width=max(1, round(lw * .75)))
            d.line(P((sx, sy - sr), (sx, sy + sr)), fill=color, width=max(1, round(lw * .75)))
    elif name == "trim":  # 4 góc thu vào trong (cắt sát viền trong suốt)
        d.rectangle((S * .26, T * .26, S * .74, T * .74), outline=color, width=lw)
        for ax, ay, bx, by in ((.08, .5, .24, .5), (.92, .5, .76, .5), (.5, .08, .5, .24), (.5, .92, .5, .76)):
            d.line(P((ax, ay), (bx, by)), fill=color, width=max(1, round(lw * .85)))
    elif name == "flip":
        d.polygon(P((.06, .84), (.42, .84), (.42, .2)), fill=color)
        d.polygon(P((.58, .2), (.58, .84), (.94, .84)), outline=color, width=lw)
        for seg in geo.dashes(P((.5, .06), (.5, .96)), False, T * .1, T * .07):
            d.line(seg, fill=color, width=max(1, lw // 2))
    elif name == "move":
        arm, head = 0.42, 0.16
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            tip = (0.5 + dx * arm, 0.5 + dy * arm)
            d.line(P((0.5, 0.5), tip), fill=color, width=lw)
            left = (tip[0] - dx * head - dy * head * 0.7, tip[1] - dy * head - dx * head * 0.7)
            right = (tip[0] - dx * head + dy * head * 0.7, tip[1] - dy * head + dx * head * 0.7)
            d.polygon(P(tip, left, right), fill=color)
    elif name.startswith("outline:") or name.startswith("fill:"):
        box = (S * .16, T * .16, S * .84, T * .84)
        style = name.split(":")[1]
        if name.startswith("fill:") and style != "none":
            d.rectangle(box, fill=rgb + ((255,) if style == "solid" else (110,)))
        if style == "dash":
            for seg in geo.dashes(P((.16, .16), (.84, .16), (.84, .84), (.16, .84)), True, S * .14, S * .09):
                d.line(seg, fill=color, width=lw)
        elif style == "none":
            d.rectangle(box, outline=rgb + (110,), width=max(1, lw // 2))
            d.line(P((.1, .9), (.9, .1)), fill=color, width=lw)
        else:
            d.rectangle(box, outline=color, width=lw)
    else:  # máy không có font biểu tượng
        font = ImageFont.truetype(os.path.join(FONT_DIR, "seguisym.ttf"), round(T * 0.7)) if os.path.exists(
            os.path.join(FONT_DIR, "seguisym.ttf")) else ImageFont.load_default(round(T * 0.7))
        d.text((S / 2, T / 2), PLAIN.get(name, "?"), font=font, fill=color, anchor="mm")
    return img.resize((w, h), Image.Resampling.LANCZOS)


# ---------------------------------------------------------------- cửa sổ vẽ

def frosted(screen):
    """Ảnh toàn màn hình -> nền kính mờ: nhòe và tối đi, vẫn thấy lờ mờ phía sau."""
    width, height = screen.size
    small = screen.convert("RGB").resize((max(1, width // 4), max(1, height // 4)), Image.Resampling.BILINEAR)
    small = small.filter(ImageFilter.GaussianBlur(4))
    small = Image.blend(small, Image.new("RGB", small.size, BACKDROP_TINT), BACKDROP_DIM)
    return small.resize((width, height), Image.Resampling.BILINEAR)


def stage_layout(image_size, bar_width, pad):
    """Vùng dưới thanh công cụ: (rộng, cao, x ảnh, y ảnh, có kính mờ).

    Ảnh rộng bằng / hơn thanh công cụ: lấp kín, không có kính mờ. Ảnh nhỏ hơn: vùng rộng bằng thanh công cụ,
    ảnh nằm giữa, cách trên dưới pad, phần thừa xung quanh là kính mờ."""
    width, height = image_size
    if width >= bar_width:
        return width, height, 0, 0, False
    stage_w, stage_h = bar_width, height + 2 * pad
    return stage_w, stage_h, (stage_w - width) // 2, (stage_h - height) // 2, True


def fit_inside(x, y, size, area):
    """Đặt cửa sổ size tại (x, y) cho lọt hẳn trong vùng area (trái, trên, phải, dưới)."""
    (width, height), (left, top, right, bottom) = size, area
    return max(left, min(x, right - width)), max(top, min(y, bottom - height))


def clamp_point(point, size, margin=0):
    """Nét vẽ kéo lố ra ngoài ảnh: dừng ở mép ảnh (lùi vào margin, tức nửa bề dày nét), không bị cắt cụt."""
    (x, y), (width, height) = point, size
    margin = min(margin, width / 2, height / 2)
    return min(max(x, margin), width - margin), min(max(y, margin), height - margin)


def keep_visible(x, y, size, screen, visible=60):
    """Ảnh bị kéo đi: luôn chừa lại ít nhất visible điểm ảnh trên màn hình để còn kéo lại được."""
    (width, height), (sx, sy, sw, sh) = size, screen
    x = min(max(x, sx - width + visible), sx + sw - visible)
    y = min(max(y, sy - height + visible), sy + sh - visible)
    return x, y


def fit_scale(size, area):
    """Ảnh lớn hơn màn hình thì thu nhỏ khi hiển thị (ảnh chép ra vẫn đủ cỡ gốc)."""
    (width, height), (avail_w, avail_h) = size, area
    return min(1.0, avail_w / max(1, width), avail_h / max(1, height))


def _round_rect(canvas, x0, y0, x1, y1, r, **kw):
    points = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
              x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return canvas.create_polygon(points, smooth=True, **kw)


def _round_corners(win):
    """Bo góc cửa sổ (Windows 11). Windows cũ hơn: giữ góc vuông."""
    try:
        hwnd = wintypes.HWND(int(win.wm_frame(), 16))
        preference = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(preference), ctypes.sizeof(preference))
    except (OSError, ValueError, AttributeError, tk.TclError):
        pass


def _blend(color, other, t):
    a, b = ImageColor.getrgb(color)[:3], ImageColor.getrgb(other)[:3]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


_open_editors = set()  # cửa sổ vẽ đang hiện
_open_toasts = {}  # dòng báo đang hiện -> lệnh hẹn giờ (chờ / mờ dần) của nó


def close_all():
    """Trước lần chụp mới: đóng cửa sổ vẽ và dòng báo của lần chụp trước (không hỏi, như bấm ra ngoài / Esc).
    Để lại chúng thì chúng nằm dưới lớp phủ mờ, rồi biến mất khi bấm chuột kéo vùng mới (màn hình chớp một
    cái) hoặc lọt vào ảnh mới. Trả về True nếu vừa đóng cửa sổ nào (nên chờ chút cho chúng biến khỏi màn hình)."""
    closed = False
    for editor in list(_open_editors):
        if editor._dialog_open:  # đang mở hộp thoại (Lưu ảnh, hỏi đóng): để người dùng trả lời xong
            continue
        editor.close(ask=False)
        closed = True
    for win, jobs in list(_open_toasts.items()):
        _drop_toast(win, jobs)
        closed = True
    return closed


def _drop_toast(win, jobs):
    _open_toasts.pop(win, None)
    for job in jobs:
        try:
            win.after_cancel(job)
        except (tk.TclError, ValueError):
            pass
    try:
        win.destroy()
    except tk.TclError:
        pass


class Editor:
    """Một ảnh chụp đang vẽ, trong một cửa sổ gọn như cửa sổ thường: thanh công cụ kiểu Paint ở trên cùng là
    thanh tiêu đề (giữ chuột ở chỗ trống trên thanh rồi kéo để dời cửa sổ), ảnh nằm bên dưới. Ảnh nhỏ hơn thanh
    công cụ: phần thừa xung quanh là kính mờ, ảnh có viền mảnh; ảnh lớn thì lấp kín. Phóng to bằng kính lúp quá
    màn hình thì lăn chuột / kéo chuột giữa để xem phần khác. Ảnh nằm đúng chỗ vừa chụp nếu đủ chỗ.

    screen: (ảnh toàn màn hình, (x, y) góc trên trái) làm kính mờ; None: tự chụp màn hình."""

    def __init__(self, root, image, box, window_icon=None, on_copied=None, screen=None):
        self.root, self.box = root, box
        self.image = self.original = image.convert("RGB")
        self.on_copied = on_copied  # hàm(x, y): vừa chép ảnh, (x, y) là giữa ảnh (để hiện thông báo)
        self.u = max(1.0, root.winfo_fpixels("1i") / 96)  # điểm ảnh cho mỗi đơn vị giao diện ở 100%
        self.tool, self.color, self.color2, self.width_base = DEFAULT_TOOL, DEFAULT_COLOR, DEFAULT_COLOR2, DEFAULT_WIDTH
        self.slot = 1  # bảng màu đang đặt Màu 1 hay Màu 2
        self.outline, self.fill = "solid", "none"
        self.brush, self.select_mode, self.extra_shape = "pen", "rect", "star5"
        self.bg_mode, self.bg_tolerance = bgremove.DEFAULT_MODE, bgremove.DEFAULT_TOLERANCE
        self._last_bg_color = None
        self.last_draw_tool = DEFAULT_TOOL  # chọn màu / nét khi đang tẩy, di chuyển: quay về công cụ vẽ này
        self.entries = []  # [hình, các id trên canvas] theo thứ tự vẽ
        self.history, self.redo_stack = [], []  # các trạng thái (ảnh, các hình) để hoàn tác / làm lại
        self.current, self.current_items, self.bend = None, [], 0  # hình đang vẽ; đường cong: lần uốn
        self._bend_from = None
        self._down = False  # đang giữ chuột trái trên ảnh
        self.erasing, self._erase_marked = False, False
        self.copied = True  # chưa vẽ gì: đóng không cần hỏi
        self.closed = False
        self.hover = None
        self._jobs = {}
        self._tip = None
        self._move_from = None
        self._bar_pressed = None
        self.sel = None  # vùng chọn: box, mask, path (chọn tự do), float (điểm ảnh đã nhấc lên)
        self.active = None  # hình vừa vẽ còn tay nắm (như Paint): kéo để đổi cỡ / dời, đổi màu, nét
        self._click_pick = None  # hình đã vẽ dưới chỗ vừa bấm (thả chuột không kéo: chọn lại hình đó)
        self._grip = None  # đang kéo tay nắm: [tay nắm, điểm ban đầu, chỗ bấm, trạng thái trước, đã kéo chưa]
        self._sel_drag = self._sel_new = None
        self._crop_from = self._crop_to = None
        self._bg_erase_pts = None
        self.border = max(1, round(self.u))
        # chữ
        self.fonts = available_fonts() or list(TEXT_FONTS)
        self.text_style = dict(DEFAULT_TEXT_STYLE)
        if self.text_style["font"] not in self.fonts:
            self.text_style["font"] = self.fonts[0]
        self.editing = None  # entry chữ đang gõ
        self.edit_before = None  # hình chữ trước khi sửa (None: chữ mới)
        self.caret = 0
        self._caret_on = True
        self._edit_items = []
        self._text_drag = None  # [x, y bắt đầu, góc chữ lúc bắt đầu, đã kéo chưa]
        self._text_lay = None  # bố cục chữ đang gõ (để hiện cỡ Tự động trên thanh công cụ)
        self._photos = {}  # id ảnh trên canvas -> PhotoImage (giữ để không bị dọn)
        self._sprites = {}  # id ảnh trên canvas -> (ảnh PIL, x, y): bấm tẩy trúng nét hay không
        self._icons = {}
        self._menu = None
        self._menu_images = []
        self._menu_open = False
        self._dialog_open = False
        self._outside_pressed = False
        self._outside_ignore_until = 0.0

        self.bar_font = tkfont.Font(root=root, family=UI_FONT, size=9, weight="bold")
        self.field_font = tkfont.Font(root=root, family=UI_FONT, size=9)
        self.stage_size, self.view_size = (0, 0), (1, 1)
        self.layout = self._layout()
        self.bar_size = self._bar_dims(self.layout)
        left, top, right, bottom = box
        self.work = selection.work_area((left + right) // 2, (top + bottom) // 2)
        wl, wt, wr, wb = self.work
        b = self.border
        # ảnh lớn hơn màn hình thì thu nhỏ khi hiển thị, chừa chỗ cho thanh công cụ và hàng định dạng chữ
        self.room = (max(200, wr - wl - 2 * b - 16), max(150, wb - wt - round((RIB + BAR_H) * self.u) - 2 * b - 16))
        self.fit = self.scale = fit_scale(self.image.size, self.room)
        self._grab_screen(screen)
        self._build_window()
        if self.scale < 1:
            vw, vh = self.view_size
            self.move_to(wl + (wr - wl - vw) // 2, wt + (wb - wt - vh) // 2, fit=True)
        else:
            self.move_to(left, top, fit=True)  # ảnh nằm đúng chỗ vừa chụp (nếu đủ chỗ)

    # ---------- dựng giao diện ----------
    def _grab_screen(self, screen):
        """Chụp màn hình một lần, làm mờ sẵn: phần thừa quanh ảnh nhỏ cắt từ đây (kính mờ)."""
        if screen is None:
            x, y, width, height = selection.virtual_screen()
            try:
                shot = ImageGrab.grab(bbox=(x, y, x + width, y + height), all_screens=True)
            except Exception:
                shot = Image.new("RGB", (max(1, width), max(1, height)), BACKDROP_TINT)
        else:
            shot, (x, y) = screen
        self.screen = (x, y, shot.width, shot.height)
        self.frosted_screen = frosted(shot)
        self.glass_photo = None

    def _build_window(self):
        b = self.border
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=BAR_EDGE)  # viền mảnh quanh cửa sổ
        self.win = win
        # thanh tiêu đề = thanh công cụ
        self.bar = tk.Canvas(win, width=10, height=10, bg=BAR_BG, highlightthickness=0, bd=0)
        self.bar.pack(padx=b, pady=(b, 0))
        self.bar.bind("<Motion>", self._bar_motion)
        self.bar.bind("<Leave>", lambda e: self._set_hover(None))
        self.bar.bind("<ButtonPress-1>", self._bar_press)
        self.bar.bind("<B1-Motion>", self._bar_drag)
        self.bar.bind("<ButtonRelease-1>", self._bar_release)
        self.bar.bind("<ButtonRelease-3>", self._bar_right)
        # vùng ảnh: nền kính mờ (ảnh nhỏ) + ảnh ở giữa
        self.stage = tk.Canvas(win, width=10, height=10, bg=BAR_BG, highlightthickness=0, bd=0)
        self.stage.pack(padx=b, pady=(0, b))
        self.glass_item = self.stage.create_image(0, 0, anchor="nw")
        for button in ("1", "3"):  # kéo phần kính mờ: dời cửa sổ
            self.stage.bind(f"<ButtonPress-{button}>", self._move_start)
            self.stage.bind(f"<B{button}-Motion>", self._move_drag)
            self.stage.bind(f"<ButtonRelease-{button}>", self._move_end)
        self.frame = tk.Frame(self.stage, bg=BORDER, bd=0, highlightthickness=0)
        self.canvas = tk.Canvas(self.frame, width=10, height=10, highlightthickness=0, bd=0, bg=BAR_BG,
                                xscrollincrement=1, yscrollincrement=1)
        self.draw_cursor = cursors.crosshair(self.u)  # chữ thập trắng viền đen: thấy rõ trên mọi ảnh
        try:
            self.canvas.configure(cursor=self.draw_cursor)
        except tk.TclError:
            self.draw_cursor = cursors.FALLBACK
            self.canvas.configure(cursor=self.draw_cursor)
        self.canvas.pack()
        self.frame_item = self.stage.create_window(0, 0, window=self.frame, anchor="nw")
        self.base_item = self.canvas.create_image(0, 0, anchor="nw")
        c = self.canvas
        c.bind("<ButtonPress-1>", self._press)
        c.bind("<Double-Button-1>", self._double)
        c.bind("<B1-Motion>", self._drag)
        c.bind("<ButtonRelease-1>", self._release)
        c.bind("<Motion>", self._motion)
        c.bind("<ButtonPress-3>", self._right_press)  # chuột phải: kéo ảnh đi chỗ khác (kính lúp: thu nhỏ)
        c.bind("<B3-Motion>", self._move_drag)
        c.bind("<ButtonRelease-3>", self._move_end)
        c.bind("<ButtonPress-2>", lambda e: c.scan_mark(e.x, e.y))  # chuột giữa: kéo xem phần ảnh khác
        c.bind("<B2-Motion>", lambda e: c.scan_dragto(e.x, e.y, gain=1))
        win.bind("<MouseWheel>", self._wheel)
        self._bind_keys(win)
        self._update_base()
        self._relayout()

    @property
    def display_size(self):
        width, height = self.image.size
        return max(1, round(width * self.scale)), max(1, round(height * self.scale))

    def _relayout(self):
        """Đặt cỡ vùng ảnh (khung nhìn), thanh công cụ và kính mờ theo ảnh và mức phóng hiện tại."""
        dw, dh = self.display_size
        vw, vh = min(dw, self.room[0]), min(dh, self.room[1])
        self.view_size = (vw, vh)
        self.canvas.configure(width=vw, height=vh, scrollregion=(0, 0, dw, dh))
        self.layout = self._layout()
        items_w = round(max(item["x1"] for item in self.layout) + 6 * self.u)
        stage_w, stage_h, ix, iy, glass = stage_layout((vw, vh), items_w, round(STAGE_PAD * self.u))
        self.stage_size, self.image_at, self.glass = (stage_w, stage_h), (ix, iy), glass
        self.bar_size = self._bar_dims(self.layout)
        self.bar.configure(width=self.bar_size[0], height=self.bar_size[1])
        self.stage.configure(width=stage_w, height=stage_h)
        frame_b = self.border if glass else 0  # viền mảnh quanh ảnh khi có kính mờ: biết rõ ảnh đã cắt
        self.canvas.pack_configure(padx=frame_b, pady=frame_b)
        self.stage.coords(self.frame_item, ix - frame_b, iy - frame_b)
        if not glass:
            self.stage.itemconfigure(self.glass_item, image="")
        self._draw_bar()

    @property
    def window_size(self):
        b = self.border
        return self.stage_size[0] + 2 * b, self.bar_size[1] + self.stage_size[1] + 2 * b

    def _place_window(self, x, y, fit=False):
        """Đặt cửa sổ vẽ tại (x, y). fit: lọt hẳn trong vùng làm việc của màn hình; kéo tay: chỉ cần thanh
        tiêu đề không lọt lên trên màn hình và còn ít nhất một phần trên màn hình để kéo lại."""
        size = self.window_size
        self.work = selection.work_area(x + size[0] // 2, y + size[1] // 2)
        if fit:
            x, y = fit_inside(x, y, size, self.work)
        else:
            x, y = keep_visible(x, y, size, self.screen)
            y = max(y, self.screen[1])
        b, (ix, iy) = self.border, self.image_at
        self.win_pos = (x, y)
        self.bar_pos = (x + b, y + b)
        sx, sy = x + b, y + b + self.bar_size[1]  # góc trên trái vùng ảnh
        width, height = self.view_size
        self.rect = (sx + ix, sy + iy, sx + ix + width, sy + iy + height)
        self.win.geometry(f"{size[0]}x{size[1]}+{x}+{y}")
        self._update_glass(sx, sy)

    def _update_glass(self, sx, sy):
        """Kính mờ quanh ảnh nhỏ: phần màn hình (đã làm mờ) nằm ngay sau vùng ảnh."""
        if not self.glass:
            return
        ox, oy = self.screen[:2]
        width, height = self.stage_size
        piece = self.frosted_screen.crop((sx - ox, sy - oy, sx - ox + width, sy - oy + height))
        self.glass_photo = ImageTk.PhotoImage(piece, master=self.win)
        self.stage.itemconfigure(self.glass_item, image=self.glass_photo)

    def _update_base(self):
        """Ảnh nền trên canvas theo mức phóng (phóng to từ 2 lần: thấy rõ từng điểm ảnh như Paint).
        Ảnh đã tách nền (RGBA) hiện trên nền caro để thấy rõ vùng trong suốt."""
        shown = self.image
        if abs(self.scale - 1) > 1e-6:
            shown = shown.resize(self.display_size, Image.Resampling.NEAREST if self.scale >= 2
                                 else Image.Resampling.LANCZOS)
        if shown.mode == "RGBA":
            bg = bgremove.checkerboard(shown.size, cell=max(6, round(8 * self.u)))
            bg.paste(shown, (0, 0), shown)
            shown = bg
        self.photo = ImageTk.PhotoImage(shown, master=self.win)
        self.canvas.itemconfigure(self.base_item, image=self.photo)

    def _bind_keys(self, win):
        pairs = (("c", self.copy), ("z", self.undo), ("y", self.redo), ("s", self.save), ("v", self._paste_text),
                 ("a", self.select_all), ("b", lambda: self._toggle_style("bold")),
                 ("i", lambda: self._toggle_style("italic")), ("u", lambda: self._toggle_style("underline")))
        for letter, handler in pairs:
            for key in (letter, letter.upper()):
                win.bind(f"<Control-{key}>", lambda e, h=handler: h())
        for sequence, handler in (("<Control-Return>", self._finish_text), ("<Escape>", self._escape),
                                  ("<Control-plus>", self.zoom_in), ("<Control-equal>", self.zoom_in),
                                  ("<Control-minus>", self.zoom_out), ("<Control-0>", self.zoom_fit),
                                  ("<Control-bracketright>", lambda: self.reorder_active(True)),
                                  ("<Control-bracketleft>", lambda: self.reorder_active(False))):
            win.bind(sequence, lambda e, h=handler: h())
        win.bind("<Key>", self._on_key)

    @property
    def text_row(self):
        """Hàng định dạng chữ (font, cỡ, đậm, nghiêng...) hiện khi đang dùng công cụ chữ."""
        return self.tool == "text" or self.editing is not None

    @property
    def bg_row(self):
        """Hàng công cụ tách nền (chọn thêm màu nền / vùng nền, tẩy nền, chỉnh độ nhạy, cắt sát viền)."""
        return self.tool in ("bg_color", "bg_wand", "bg_eraser")

    def _bar_dims(self, layout):
        """Cỡ thanh công cụ: rộng ít nhất bằng các nút (và bằng vùng ảnh), cao một dải (thêm hàng chữ nếu cần)."""
        u = self.u
        extra = BAR_H if any(item["y0"] >= RIB * u - 1 for item in layout) else 0
        width = max(round(max(item["x1"] for item in layout) + 6 * u), self.stage_size[0])
        return width, round((RIB + extra) * u)

    def _update_bar(self):
        """Dựng lại thanh công cụ (thêm / bớt hàng định dạng chữ), đổi cỡ và đặt lại chỗ nếu cần."""
        if self.closed:
            return
        self.layout = self._layout()
        size = self._bar_dims(self.layout)
        if size != self.bar_size:
            grow = size[1] - self.bar_size[1]
            self.bar_size = size
            self.bar.configure(width=size[0], height=size[1])
            # thêm / bớt hàng định dạng chữ: cửa sổ nở lên trên (bớt thì thu xuống), ảnh đứng yên
            self._place_window(self.win_pos[0], self.win_pos[1] - grow, fit=True)
            self._hide_tip()
        self._draw_bar()

    def _shape_tip(self, kind):
        key = KEY_OF.get(kind)
        name = f"{geo.NAMES[kind]} ({key})" if key else geo.NAMES[kind]
        return f"{name}: {LAYER_HINT}"

    def _layout(self):
        """Vị trí các nút trên thanh công cụ: danh sách {key, x0, x1, y0, y1, tip, action}."""
        u, items = self.u, []
        x = 6 * u

        def add(key, x0, w, y0, y1, tip, action):
            items.append({"key": key, "x0": x0, "x1": x0 + w * u, "y0": y0 * u, "y1": y1 * u,
                          "tip": tip, "action": action})

        def column(cells, w):
            nonlocal x
            for (y0, y1), cell in zip(ROWS, cells):
                if cell:
                    add(cell[0], x, w, y0, y1, cell[1], cell[2])
            x += (w + 2) * u

        def big(cell, w, below=None):
            """Nút lớn cao hai hàng; below: phần dưới là nút mở danh sách."""
            nonlocal x
            key, tip, action = cell
            if below:
                add(key, x, w, ROWS[0][0], SPLIT, tip, action)
                add(below[0], x, w, SPLIT, ROWS[1][1], below[1], below[2])
            else:
                add(key, x, w, ROWS[0][0], ROWS[1][1], tip, action)
            x += (w + 2) * u

        def separator():
            nonlocal x
            items.append({"key": ("sep",), "x0": x + 3 * u, "x1": x + 4 * u, "y0": ROWS[0][0] * u,
                          "y1": ROWS[1][1] * u, "tip": "", "action": None})
            x += 9 * u

        def tool(kind, tip=None):
            return ("tool", kind), tip or TOOL_TIPS[kind], lambda: self.set_tool(kind)

        def menu(which, tip):
            return ("menu", which), tip, lambda: self._popup(("menu", which))

        big(tool("select"), 44, menu("select", "Kiểu chọn, chọn cả ảnh, xóa vùng chọn"))
        separator()
        column([(("crop",), TOOL_TIPS["crop"], self.crop), (("resize",), TOOL_TIPS["resize"], self.resize_dialog)], 32)
        column([menu("rotate", "Xoay ảnh (hoặc vùng chọn)"), menu("flip", "Lật ảnh (hoặc vùng chọn)")], 44)
        big((("removebg",), TOOL_TIPS["removebg"], self.remove_bg), 44,
            menu("removebg", "Tùy chọn tách nền: kiểu tách, chấm xóa vùng, độ nhạy, cắt sát viền"))
        separator()
        for cells in ((tool("pencil"), tool("eraser")), (tool("fill"), tool("picker")),
                      (tool("text"), tool("zoom")), (tool("move"), None)):
            column(cells, 32)
        separator()
        brush_key = KEY_OF.get(self.brush)
        big(tool(self.brush, BRUSH_NAMES[self.brush] + (f" ({brush_key})" if brush_key else "")), 48,
            menu("brush", "Chọn loại cọ"))
        separator()
        shown = [kind for kind, _ in geo.GALLERY[:VISIBLE_SHAPES]] + [self.extra_shape]
        half = (len(shown) + 1) // 2
        for i in range(half):
            column([tool(shown[i], self._shape_tip(shown[i])),
                    tool(shown[i + half], self._shape_tip(shown[i + half])) if i + half < len(shown) else None], 26)
        big(menu("shapes", "Tất cả các hình"), 14)
        separator()
        column([menu("outline", "Viền hình: nét liền, nét đứt, không viền"),
                menu("fill", "Tô hình: không tô, tô đặc, tô mờ (bằng Màu 2)")], 52)
        big(menu("size", "Cỡ nét"), 40)
        separator()
        column([(("slot", 1), "Màu 1: màu nét vẽ và chữ (bấm rồi chọn màu trong bảng)", lambda: self.set_slot(1)),
                (("slot", 2), "Màu 2: màu tô hình (chuột phải vào bảng màu cũng chọn Màu 2)",
                 lambda: self.set_slot(2))], 30)
        half = len(COLORS) // 2
        for i in range(half):
            column([(("color", c), f"{n} ({i + 1 + row * half})" if i + row * half < 9 else n,
                     lambda c=c: self.pick_palette(c))
                    for row, (c, n) in enumerate(((COLORS[i], COLOR_NAMES[i]),
                                                   (COLORS[i + half], COLOR_NAMES[i + half])))], 22)
        column([(("editcolor",), "Chọn màu bất kỳ", self.edit_color),
                (("swap",), "Đổi chỗ Màu 1 và Màu 2", self.swap_colors)], 30)
        separator()
        column([(("undo",), "Hoàn tác (Ctrl+Z)", self.undo), (("redo",), "Làm lại (Ctrl+Y)", self.redo)], 32)
        separator()
        copy_w = self.bar_font.measure(COPY_TEXT) / u + 42
        add(("copy",), x, copy_w, *ROWS[0], "Chép ảnh rồi dán (Ctrl+V) vào Zalo, email… (Ctrl+C)", self.copy)
        half_w = (copy_w - 2) / 2
        add(("save",), x, half_w, *ROWS[1], "Lưu ảnh ra file (Ctrl+S)", self.save)
        add(("close",), x + (half_w + 2) * u, half_w, *ROWS[1], "Đóng (Esc)", self.close)
        x += (copy_w + 2) * u
        if self.text_row:
            x, y0 = 6 * u, RIB

            def text_item(key, w, tip, action):
                nonlocal x
                add(key, x, w, y0, y0 + BAR_H, tip, action)
                x += (w + 2) * u

            text_item(("font",), 150, "Phông chữ", lambda: self._popup(("font",)))
            text_item(("size",), 104, "Cỡ chữ (Tự động: vừa đủ đọc trong khung hình)", lambda: self._popup(("size",)))
            x += 7 * u
            for name, tip in (("bold", "In đậm (Ctrl+B)"), ("italic", "In nghiêng (Ctrl+I)"),
                              ("underline", "Gạch chân (Ctrl+U)"), ("strike", "Gạch ngang chữ"),
                              ("bg", "Nền sau chữ: dễ đọc trên ảnh nhiều chi tiết")):
                text_item(("style", name), 32, tip, lambda n=name: self._toggle_style(n))
            x += 7 * u
            items.append({"key": ("hint",), "x0": x, "x1": x + self.field_font.measure(TEXT_HINT), "y0": y0 * u,
                          "y1": (y0 + BAR_H) * u, "tip": "", "action": None})
        elif self.bg_row:
            x, y0 = 6 * u, RIB

            def bg_item(key, w, tip, action):
                nonlocal x
                add(key, x, w, y0, y0 + BAR_H, tip, action)
                x += (w + 4) * u

            bg_item(("bg_auto",), 90, "Tự động xóa nền viền ngoài và lỗ trống bên trong (B)", self.remove_bg)
            x += 4 * u
            bg_item(("bg_tool", "bg_color"), 104, TOOL_TIPS["bg_color"], lambda: self.set_tool("bg_color"))
            bg_item(("bg_tool", "bg_wand"), 90, TOOL_TIPS["bg_wand"], lambda: self.set_tool("bg_wand"))
            bg_item(("bg_tool", "bg_eraser"), 80, TOOL_TIPS["bg_eraser"], lambda: self.set_tool("bg_eraser"))
            x += 4 * u
            lbl_w = self.field_font.measure("Độ nhạy") / u + 4
            items.append({"key": ("bg_tol_label",), "x0": x, "x1": x + lbl_w * u, "y0": y0 * u,
                          "y1": (y0 + BAR_H) * u, "tip": "", "action": None})
            x += (lbl_w + 4) * u
            bg_item(("bg_tol_dec",), 24, "Giảm độ nhạy tách nền",
                    lambda: self.step_bg_tolerance(-bgremove.TOLERANCE_STEP))
            bg_item(("bg_tol",), 54, "Độ nhạy tách nền: tăng nếu nền hơi loang / chuyển màu, giảm nếu ăn lẹm vào hình",
                    lambda: self._popup(("bg_tol",)))
            bg_item(("bg_tol_inc",), 24, "Tăng độ nhạy tách nền",
                    lambda: self.step_bg_tolerance(bgremove.TOLERANCE_STEP))
            x += 6 * u
            bg_item(("bg_trim",), 90, "Cắt bỏ phần viền trong suốt thừa quanh hình", self.trim_transparent)
            x += 6 * u
            items.append({"key": ("bg_hint",), "x0": x, "x1": x + self.field_font.measure(BG_HINT), "y0": y0 * u,
                          "y1": (y0 + BAR_H) * u, "tip": "", "action": None})
        return items

    # ---------- vẽ thanh công cụ ----------
    def _photo_icon(self, name, color, w, h=None):
        key = (name, color, w, h)
        photo = self._icons.get(key)
        if photo is None:
            photo = self._icons[key] = ImageTk.PhotoImage(icon_image(name, color, w, h), master=self.win)
        return photo

    def _put_icon(self, name, color, px, cx, cy):
        self.bar.create_image(round(cx), round(cy), image=self._photo_icon(name, color, max(8, round(px * self.u))))

    def _cell_bg(self, item, selected, hover, fill=None):
        u = self.u
        if selected or hover or fill:
            _round_rect(self.bar, item["x0"], item["y0"], item["x1"], item["y1"], 5 * u,
                        fill=fill or (SELECTED_BG if selected else HOVER_BG))

    def _draw_bar(self):
        c, u = self.bar, self.u
        c.delete("all")
        if self.bar_size[1] > RIB * u * 1.2:  # đường chia dải công cụ và hàng định dạng chữ
            c.create_line(6 * u, RIB * u, self.bar_size[0] - 6 * u, RIB * u, fill=BAR_EDGE)
        for item in self.layout:
            key, x0, x1, y0, y1 = item["key"], item["x0"], item["x1"], item["y0"], item["y1"]
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            hover = key == self.hover
            kind = key[0]
            if kind == "sep":
                c.create_line(cx, y0 + 6 * u, cx, y1 - 6 * u, fill=BAR_EDGE, width=max(1, round(u)))
            elif kind == "tool":
                selected = key[1] == self.tool
                self._cell_bg(item, selected, hover)
                fg = ACCENT_FG if selected else BAR_FG
                tall = y1 - y0 > 40 * u
                px = 28 if tall else (18 if key[1] in geo.NAMES else 20)
                if key[1] in BRUSH_NAMES and tall:
                    self.bar.create_image(round(cx), round(cy), image=self._photo_icon(
                        key[1], fg, round(36 * u), round(26 * u)))
                else:
                    self._put_icon(key[1], fg, px, cx, cy)
            elif kind == "menu":
                self._draw_menu_button(item, key[1], hover)
            elif kind == "slot":
                color = self.color if key[1] == 1 else self.color2
                active = key[1] == self.slot
                self._cell_bg(item, active, hover)
                r = 9 * u
                _round_rect(c, cx - r, cy - r, cx + r, cy + r, 4 * u, fill=color, outline="#80868b")
                c.create_text(cx + r - 1 * u, cy + r - 1 * u, text=str(key[1]), font=(UI_FONT, 7, "bold"),
                              fill=BAR_BG if sum(ImageColor.getrgb(color)[:3]) > 380 else "#ffffff", anchor="se")
            elif kind == "color":
                r = 7 * u
                current = self.color if self.slot == 1 else self.color2
                ring = ACCENT_FG if key[1] == current else (HOVER_BG if hover else None)
                if ring:
                    c.create_oval(cx - r - 3 * u, cy - r - 3 * u, cx + r + 3 * u, cy + r + 3 * u,
                                  outline=ring, width=max(1, round(2 * u)))
                c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=key[1], outline="#80868b")
            elif kind == "copy":
                _round_rect(c, x0, y0 + 2 * u, x1, y1 - 2 * u, 6 * u, fill=COPY_HOVER if hover else COPY_BG)
                self._put_icon("copy", "#ffffff", 14, x0 + 15 * u, cy)
                c.create_text(x0 + 27 * u, cy, text=COPY_TEXT, font=self.bar_font, fill="#ffffff", anchor="w")
            elif kind in ("font", "size"):
                top, bottom = y0 + 8 * u, y1 - 8 * u
                _round_rect(c, x0, top, x1, bottom, 5 * u, fill=HOVER_BG if hover else FIELD_BG, outline=BAR_EDGE)
                if kind == "font":
                    label, font = self.text_style["font"], (self.text_style["font"], 10)
                else:
                    label, font = self._size_label(), self.field_font
                c.create_text(x0 + 9 * u, cy, text=label, font=font, fill=BAR_FG, anchor="w")
                self._put_icon("chevron", BAR_FG, 10, x1 - 11 * u, cy)
            elif kind == "style":
                selected = bool(self.text_style.get(key[1]))
                sub = dict(item, y0=y0 + 6 * u, y1=y1 - 6 * u)
                self._cell_bg(sub, selected, hover)
                color = ACCENT_FG if selected else BAR_FG
                if key[1] == "bg":
                    _round_rect(c, cx - 8 * u, cy - 7 * u, cx + 8 * u, cy + 7 * u, 3 * u, fill=color)
                    c.create_text(cx, cy, text="A", font=(UI_FONT, 9, "bold"), fill=BAR_BG)
                else:
                    letter, style = {"bold": ("B", "bold"), "italic": ("I", "italic"),
                                     "underline": ("U", "underline"), "strike": ("S", "overstrike")}[key[1]]
                    c.create_text(cx, cy, text=letter, font=(UI_FONT, 12, style), fill=color)
            elif kind == "removebg":
                selected = self.bg_row
                self._cell_bg(item, selected, hover)
                fg = ACCENT_FG if selected else BAR_FG
                icon = {"bg_wand": "bg_wand", "bg_eraser": "eraser"}.get(self.tool, "removebg")
                self._put_icon(icon, fg, 26, cx, cy)
            elif kind in ("bg_auto", "bg_trim"):
                enabled = kind != "bg_trim" or bgremove.has_transparency(self.image)
                top, bottom = y0 + 8 * u, y1 - 8 * u
                bg = (HOVER_BG if hover else FIELD_BG) if enabled else BAR_BG
                _round_rect(c, x0, top, x1, bottom, 5 * u, fill=bg, outline=BAR_EDGE)
                label = "Tách tự động" if kind == "bg_auto" else "Cắt sát viền"
                c.create_text(cx, cy, text=label, font=self.field_font, fill=BAR_FG if enabled else DIM_FG)
            elif kind == "bg_tool":
                selected = key[1] == self.tool
                top, bottom = y0 + 8 * u, y1 - 8 * u
                bg = SELECTED_BG if selected else (HOVER_BG if hover else FIELD_BG)
                _round_rect(c, x0, top, x1, bottom, 5 * u, fill=bg, outline=ACCENT_FG if selected else BAR_EDGE)
                fg = ACCENT_FG if selected else BAR_FG
                icon = {"bg_color": "picker", "bg_wand": "bg_wand", "bg_eraser": "eraser"}[key[1]]
                label = {"bg_color": "Chọn nền xóa", "bg_wand": "Xóa 1 vùng", "bg_eraser": "Tẩy nền"}[key[1]]
                self._put_icon(icon, fg, 14, x0 + 13 * u, cy)
                c.create_text(x0 + 24 * u, cy, text=label, font=self.field_font, fill=fg, anchor="w")
            elif kind == "bg_tol_label":
                c.create_text(cx, cy, text="Độ nhạy", font=self.field_font, fill="#9aa0a6")
            elif kind in ("bg_tol_dec", "bg_tol_inc"):
                enabled = (self.bg_tolerance > bgremove.MIN_TOLERANCE if kind == "bg_tol_dec"
                           else self.bg_tolerance < bgremove.MAX_TOLERANCE)
                top, bottom = y0 + 8 * u, y1 - 8 * u
                _round_rect(c, x0, top, x1, bottom, 5 * u,
                            fill=(HOVER_BG if hover else FIELD_BG) if enabled else BAR_BG, outline=BAR_EDGE)
                c.create_text(cx, cy, text="−" if kind == "bg_tol_dec" else "+", font=self.bar_font,
                              fill=BAR_FG if enabled else DIM_FG)
            elif kind == "bg_tol":
                top, bottom = y0 + 8 * u, y1 - 8 * u
                _round_rect(c, x0, top, x1, bottom, 5 * u, fill=HOVER_BG if hover else FIELD_BG, outline=BAR_EDGE)
                c.create_text(x0 + 10 * u, cy, text=str(self.bg_tolerance), font=self.field_font, fill=BAR_FG,
                              anchor="w")
                self._put_icon("chevron", BAR_FG, 10, x1 - 10 * u, cy)
            elif kind == "bg_hint":
                c.create_text(x0, cy, text=BG_HINT, font=self.field_font, fill="#9aa0a6", anchor="w")
            elif kind == "hint":
                c.create_text(x0, cy, text=TEXT_HINT, font=self.field_font, fill="#9aa0a6", anchor="w")
            else:  # crop, resize, editcolor, swap, undo, redo, save, close
                enabled = not (kind == "undo" and not self.history or kind == "redo" and not self.redo_stack)
                self._cell_bg(item, False, hover and enabled,
                              CLOSE_HOVER if hover and kind == "close" else None)
                name = {"editcolor": "palette"}.get(kind, kind)
                color = "#ffffff" if hover and kind == "close" else (BAR_FG if enabled else DIM_FG)
                self._put_icon(name, color, 18, cx, cy)

    def _draw_menu_button(self, item, which, hover):
        """Nút mở danh sách: biểu tượng (nếu có) và mũi tên nhỏ."""
        c, u = self.bar, self.u
        x0, x1, y0, y1 = item["x0"], item["x1"], item["y0"], item["y1"]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        self._cell_bg(item, False, hover)
        if which in ("select", "brush", "shapes", "removebg"):
            self._put_icon("chevron", BAR_FG, 10, cx, cy)
            return
        icon = {"rotate": "rotate", "flip": "flip", "outline": f"outline:{self.outline}",
                "fill": f"fill:{self.fill}", "size": "size"}[which]
        if which == "size":
            self._put_icon(icon, BAR_FG, 22, cx, cy - 6 * u)
            self._put_icon("chevron", BAR_FG, 10, cx, y1 - 10 * u)
            return
        color = self.color2 if which == "fill" and self.fill != "none" else BAR_FG
        self._put_icon(icon, color, 18, x0 + 14 * u, cy)
        if which in ("outline", "fill"):
            c.create_text(x0 + 26 * u, cy, text="Viền" if which == "outline" else "Tô", font=(UI_FONT, 9),
                          fill=BAR_FG, anchor="w")
        self._put_icon("chevron", BAR_FG, 9, x1 - 8 * u, cy)

    def _item_at(self, x, y=0):
        return next((item for item in self.layout if item["x0"] <= x <= item["x1"]
                     and item["y0"] <= y <= item["y1"] and item["action"]), None)

    def _bar_motion(self, event):
        item = self._item_at(event.x, event.y)
        self._set_hover(item["key"] if item else None, item)

    def _set_hover(self, key, item=None):
        if key == self.hover:
            return
        self.hover = key
        self._draw_bar()
        self._hide_tip()
        if item:
            self._later("tip", 450, lambda: self._show_tip(item))

    def _bar_press(self, event):
        """Bấm thanh công cụ: trúng nút thì chờ thả chuột; chỗ trống thì giữ để kéo cả cửa sổ (thanh tiêu đề)."""
        self._bar_pressed = self._item_at(event.x, event.y)
        if self._bar_pressed is None:
            self._hide_tip()
            self._move_start(event)

    def _bar_drag(self, event):
        if self._move_from is not None:
            self._move_drag(event)

    def _bar_release(self, event):
        if self._move_from is not None:
            self._move_end(event)
            return
        item, self._bar_pressed = self._item_at(event.x, event.y), None
        if item:
            self._hide_tip()
            item["action"]()
            self._refocus()

    def _bar_right(self, event):
        """Chuột phải vào bảng màu: chọn Màu 2 (như Paint)."""
        item = self._item_at(event.x, event.y)
        if item and item["key"][0] == "color":
            self.set_color2(item["key"][1])

    def _refocus(self):
        """Sau khi bấm thanh công cụ: bàn phím trở lại ảnh (để gõ chữ tiếp)."""
        if self.closed:
            return
        self.win.focus_force()
        self.canvas.focus_set()

    def _size_label(self):
        if not self.text_style["auto"]:
            return f"{self.text_style['pt']} pt"
        if self.editing is not None and self._text_lay is not None:
            return f"Tự động ({round(self._text_lay.px / pt_to_px(1, self.u))})"
        return "Tự động"

    def _popup(self, key):
        """Danh sách chọn, mở ngay dưới nút tương ứng trên thanh công cụ."""
        item = next(i for i in self.layout if i["key"] == key)
        if key == ("menu", "shapes"):  # mở ngay dưới thư viện hình
            item = next(i for i in self.layout if i["key"] == ("tool", geo.GALLERY[0][0]))
        if self._menu is not None:
            self._menu.destroy()
        menu = tk.Menu(self.win, tearoff=0, bg=FIELD_BG, fg=BAR_FG, activebackground=SELECTED_BG,
                       activeforeground="#ffffff", selectcolor=ACCENT_FG, bd=0, relief="flat", font=(UI_FONT, 10))
        images = []
        var = tk.StringVar(master=menu)
        u = self.u

        def image(name, w=20, h=None):
            photo = ImageTk.PhotoImage(icon_image(name, BAR_FG, round(w * u), round((h or w) * u)), master=menu)
            images.append(photo)
            return photo

        def choice(label, value, command, icon=None, **kw):
            options = {"image": icon, "compound": "left"} if icon else {}
            menu.add_radiobutton(label="  " + label, variable=var, value=value, command=command, **options, **kw)

        which = key[-1]
        if key == ("font",):
            var.set(self.text_style["font"])
            for family in self.fonts:
                menu.add_radiobutton(label=family, font=(family, 11), variable=var, value=family,
                                     command=lambda f=family: self.set_text_style(font=f))
        elif key == ("size",):
            var.set("auto" if self.text_style["auto"] else str(self.text_style["pt"]))
            menu.add_radiobutton(label="Tự động (vừa khung hình)", variable=var, value="auto",
                                 command=lambda: self.set_text_style(auto=True))
            menu.add_separator()
            for pt in TEXT_SIZES:
                menu.add_radiobutton(label=f"{pt} pt", variable=var, value=str(pt),
                                     command=lambda p=pt: self.set_text_style(auto=False, pt=p))
        elif which == "select":
            var.set(self.select_mode)
            choice("Chọn hình chữ nhật", "rect", lambda: self.set_select_mode("rect"), image("select"))
            choice("Chọn tự do (vẽ đường bao)", "free", lambda: self.set_select_mode("free"), image("pencil"))
            menu.add_separator()
            menu.add_command(label="  Chọn cả ảnh            Ctrl+A", command=self.select_all)
            state = "normal" if self.sel is not None else "disabled"
            menu.add_command(label="  Xóa vùng chọn          Delete", command=self.delete_selection, state=state)
            menu.add_command(label="  Cắt ảnh theo vùng chọn", command=self.crop, state=state)
        elif which == "rotate":
            for label, op in (("Xoay phải 90°", Image.Transpose.ROTATE_270), ("Xoay trái 90°", Image.Transpose.ROTATE_90),
                              ("Xoay 180°", Image.Transpose.ROTATE_180)):
                menu.add_command(label="  " + label, command=lambda o=op: self.transform(o))
        elif which == "flip":
            for label, op in (("Lật dọc (trên xuống dưới)", Image.Transpose.FLIP_TOP_BOTTOM),
                              ("Lật ngang (trái sang phải)", Image.Transpose.FLIP_LEFT_RIGHT)):
                menu.add_command(label="  " + label, command=lambda o=op: self.transform(o))
        elif key == ("bg_tol",):
            tol_var = tk.IntVar(master=menu, value=self.bg_tolerance)
            for _k, label, value in bgremove.TOLERANCES:
                menu.add_radiobutton(label=f"  {value} — {label}", variable=tol_var, value=value,
                                     command=lambda v=value: self.set_bg_tolerance(v))
        elif which == "removebg":
            var.set(self.tool if self.tool in ("bg_color", "bg_wand", "bg_eraser") else self.bg_mode)
            choice(BG_MODES[0][1], "smart", lambda: self.remove_bg("smart"), image("removebg"))
            choice(BG_MODES[1][1], "edge", lambda: self.remove_bg("edge"), image("removebg"))
            menu.add_separator()
            choice("Chọn màu nền để xóa (xóa nhiều nền)", "bg_color", lambda: self.set_tool("bg_color"),
                   image("picker"))
            choice("Chấm xóa từng vùng nền (chỉ 1 vùng)", "bg_wand", lambda: self.set_tool("bg_wand"), image("bg_wand"))
            choice("Tẩy nền bằng cọ (kéo chuột)", "bg_eraser", lambda: self.set_tool("bg_eraser"), image("eraser"))
            menu.add_separator()
            tol_var = tk.IntVar(master=menu, value=self.bg_tolerance)
            for _key, label, value in bgremove.TOLERANCES:
                menu.add_radiobutton(label=f"  Độ nhạy: {label}", variable=tol_var, value=value,
                                     command=lambda v=value: self.set_bg_tolerance(v))
            menu.add_separator()
            trim_state = "normal" if bgremove.has_transparency(self.image) else "disabled"
            menu.add_command(label="  Cắt sát viền trong suốt", image=image("trim"), compound="left",
                             command=self.trim_transparent, state=trim_state)
        elif which == "brush":
            var.set(self.brush if self.tool in BRUSH_NAMES else "")
            for kind, name in BRUSHES:
                choice(name, kind, lambda k=kind: self.set_tool(k), image(kind, 44, 22))
        elif which == "shapes":
            var.set(self.tool)
            for i, (kind, name) in enumerate(geo.GALLERY):
                choice(name, kind, lambda k=kind: self.set_tool(k), image(kind, 22), columnbreak=i and i % 6 == 0)
        elif which == "outline":
            var.set(self.outline)
            for value, name in OUTLINES:
                choice(name, value, lambda v=value: self.set_outline(v), image(f"outline:{value}"))
        elif which == "fill":
            var.set(self.fill)
            for value, name in FILLS:
                choice(name, value, lambda v=value: self.set_fill(v), image(f"fill:{value}"))
        elif which == "size":
            var.set(str(self.width_base))
            for size in SIZES:
                choice(f"{size} px", str(size), lambda s=size: self.set_width(s), image(f"size:{size}", 56, 18))
        self._menu_images = images
        self._menu_open = True
        try:
            menu.tk_popup(round(self.bar_pos[0] + item["x0"]), round(self.bar_pos[1] + item["y1"] + 2 * u))
        finally:
            menu.grab_release()
            self._menu_open = False
            self._outside_pressed = self._mouse_pressed()
            self._outside_ignore_until = time.monotonic() + 0.15
            self._menu = menu  # giữ tới lần mở sau (lệnh của menu chạy sau khi tk_popup trả về)

    def _show_tip(self, item):
        if self.closed or self.hover != item["key"]:
            return
        self._hide_tip()
        tip = tk.Toplevel(self.root)
        tip.overrideredirect(True)
        tip.attributes("-topmost", True)
        tk.Label(tip, text=item["tip"], bg=TIP_BG, fg="#ffffff", font=(UI_FONT, 9), padx=8, pady=4).pack()
        tip.update_idletasks()
        bx, by = self.bar_pos
        gap, height = round(6 * self.u), tip.winfo_reqheight()
        x = round(bx + (item["x0"] + item["x1"]) / 2 - tip.winfo_reqwidth() / 2)
        y = by - height - gap  # phía trên cửa sổ: không che ảnh
        if item["y0"] >= RIB * self.u - 1 or y < self.work[1]:
            y = round(by + item["y1"] + gap)
        tip.geometry(f"+{x}+{y}")
        self._tip = tip

    def _hide_tip(self):
        self._cancel("tip")
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None

    def _later(self, name, ms, fn):
        self._cancel(name)
        self._jobs[name] = self.root.after(ms, fn)

    def _cancel(self, name):
        job = self._jobs.pop(name, None)
        if job:
            self.root.after_cancel(job)

    # ---------- hiện cửa sổ ----------
    def _mouse_pressed(self):
        return any(selection.key_down(vk) for vk in (selection.VK_LBUTTON, selection.VK_RBUTTON, selection.VK_MBUTTON))

    def _inside_window(self, point):
        x, y = point
        left, top = self.win_pos
        width, height = self.window_size
        return left <= x < left + width and top <= y < top + height

    def _poll_outside(self):
        """Bấm chuột ra ngoài khung cửa sổ chụp: đóng ngay tương tự nhấn Esc (trừ khi đang mở menu/hộp thoại/kéo)."""
        if self.closed:
            return
        pressed = self._mouse_pressed()
        busy = (self._menu_open or self._dialog_open or self._dragging or self._move_from is not None
                or self._text_drag is not None or time.monotonic() < self._outside_ignore_until)
        if not busy and pressed and not self._outside_pressed and not self._inside_window(selection.cursor_pos()):
            self.close(ask=False)
            return
        self._outside_pressed = pressed
        self._later("outside", OUTSIDE_POLL_MS, self._poll_outside)

    def show(self):
        win = self.win
        _open_editors.add(self)
        win.deiconify()
        self._place_window(*self.win_pos)  # dời / đặt cỡ lại sau khi hiện (Windows có thể bỏ lệnh lúc ẩn)
        win.update_idletasks()
        _round_corners(win)
        win.lift()
        win.focus_force()
        self.canvas.focus_set()
        self._outside_pressed = self._mouse_pressed()
        self._outside_ignore_until = time.monotonic() + 0.12
        self._later("outside", OUTSIDE_POLL_MS, self._poll_outside)

    # ---------- lựa chọn ----------
    def set_tool(self, kind):
        self._deactivate()
        if kind != "text":
            self._finish_text()
        if kind != self.tool:
            self._finish_pending()
        if kind != "select":
            self._drop_selection()
        self._cancel_crop()
        self._cancel_bg_erase()
        if kind in DRAW_TOOLS:
            self.last_draw_tool = kind
        if kind in BRUSH_NAMES:
            self.brush = kind
        if kind in geo.NAMES and kind not in [k for k, _ in geo.GALLERY[:VISIBLE_SHAPES]]:
            self.extra_shape = kind
        self.tool = kind
        self._apply_cursor()
        self._update_bar()

    def _apply_cursor(self, cursor=None):
        if self.closed:
            return
        cursor = cursor or {"eraser": ERASER_CURSOR, "move": MOVE_CURSOR, "text": TEXT_CURSOR,
                            "picker": "tcross", "bg_color": "tcross", "bg_wand": "tcross",
                            "bg_eraser": ERASER_CURSOR, "zoom": "sizing"}.get(self.tool, self.draw_cursor)
        try:
            self.canvas.configure(cursor=cursor)
        except tk.TclError:
            self.canvas.configure(cursor=self.draw_cursor)

    def set_color(self, color):
        """Đổi Màu 1; đang gõ chữ thì đổi màu chữ đó luôn."""
        self.color = color
        if self.editing is not None:
            self.editing[0].color = color
            self._render_text(self.editing)
        if self.active is None and self.tool in ("eraser", "move", "bg_color", "bg_wand", "bg_eraser"):
            self.set_tool(self.last_draw_tool)
        self._restyle_active(color=color)
        self._draw_bar()

    def set_color2(self, color):
        self.color2 = color
        if self.active is not None and self.active[0].fill:
            self._restyle_active(fill=color)
        self._draw_bar()

    def set_slot(self, slot):
        self.slot = slot
        self._draw_bar()

    def pick_palette(self, color):
        """Bấm bảng màu: đặt màu cho ô màu đang chọn (Màu 1 hoặc Màu 2)."""
        (self.set_color if self.slot == 1 else self.set_color2)(color)

    def swap_colors(self):
        color, color2 = self.color, self.color2
        self.set_color2(color)
        self.set_color(color2)

    def edit_color(self):
        from tkinter import colorchooser
        current = self.color if self.slot == 1 else self.color2
        result = self._dialog(lambda: colorchooser.askcolor(color=current, parent=self.win, title="Chọn màu"))
        if result and result[1]:
            self.pick_palette(result[1])

    def set_width(self, base):
        self.width_base = base
        if self.active is None and self.tool in ("eraser", "move", "text", "bg_color", "bg_wand"):
            self.set_tool(self.last_draw_tool)
        self._restyle_active(width=base * self.u)
        self._draw_bar()

    def set_outline(self, value):
        self.outline = value
        if self.active is None and self.tool not in geo.NAMES:
            self.set_tool(self.last_draw_tool if self.last_draw_tool in geo.NAMES else "rect")
        self._restyle_active(**self._paint_style(self.active[0].kind) if self.active else {})
        self._draw_bar()

    def set_fill(self, value):
        self.fill = value
        if self.active is None and self.tool not in geo.FILLABLE:
            self.set_tool(self.last_draw_tool if self.last_draw_tool in geo.FILLABLE else "rect")
        self._restyle_active(**self._paint_style(self.active[0].kind) if self.active else {})
        self._draw_bar()

    def set_select_mode(self, mode):
        self.select_mode = mode
        self.set_tool("select")

    def set_text_style(self, **changes):
        """Đổi định dạng chữ (font, cỡ, đậm, nghiêng...): cho chữ đang gõ và các chữ viết sau."""
        self.text_style.update(changes)
        if self.editing is not None:
            self.editing[0].style.update(changes)
            self._render_text(self.editing)
        self._draw_bar()
        self.root.after_idle(self._refocus)

    def _toggle_style(self, name):
        if self.text_row:
            self.set_text_style(**{name: not self.text_style[name]})

    def _on_key(self, event):
        if self.editing is not None:
            return self._text_key(event)
        return self._shortcut(event)

    def _shortcut(self, event):
        if event.state & CONTROL_MASK:  # đang giữ Ctrl: đã có phím riêng
            return
        keysym = getattr(event, "keysym", "")
        if keysym == "Delete":
            if self.active is not None:
                self.delete_active()
                return
            self.delete_selection()
            return
        if keysym in ("Return", "KP_Enter"):
            self._finish_pending()
            return
        key = (event.char or "").lower()
        if key == "b":
            self.remove_bg()
            return
        if key in SHORTCUTS:
            self.set_tool(SHORTCUTS[key])
        elif key and key in "123456789":
            self.pick_palette(COLORS[int(key) - 1])

    # ---------- tọa độ ----------
    def _cpos(self, event):
        """Vị trí chuột trên ảnh hiển thị (tính cả phần đã cuộn khi phóng to)."""
        return self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)

    def _to_image(self, event, margin=None):
        x, y = self._cpos(event)
        margin = self.width_base * self.u / 2 if margin is None else margin
        return clamp_point((x / self.scale, y / self.scale), self.image.size, margin)

    def _pixel(self, event):
        x, y = self._cpos(event)
        width, height = self.image.size
        return min(max(int(x / self.scale), 0), width - 1), min(max(int(y / self.scale), 0), height - 1)

    # ---------- di chuyển cửa sổ, phóng to ----------
    def _move_start(self, event):
        """Bắt đầu dời cửa sổ: chuột phải trên ảnh, công cụ Di chuyển, chỗ trống thanh tiêu đề, phần kính mờ."""
        self.canvas.focus_set()
        self._move_from = (event.x_root, event.y_root, self.rect[0], self.rect[1])
        self._apply_cursor(MOVE_CURSOR)

    def _move_drag(self, event):
        if self._move_from is None:
            return
        sx, sy, x0, y0 = self._move_from
        self.move_to(x0 + event.x_root - sx, y0 + event.y_root - sy)

    def _move_end(self, _event):
        self._move_from = None
        self._apply_cursor()  # trả lại con trỏ của công cụ đang chọn

    def _right_press(self, event):
        if self.tool == "zoom":
            self.zoom_out(self._cpos(event))
        else:
            self._move_start(event)

    def move_to(self, x, y, fit=False):
        """Dời cửa sổ cho góc trên trái của ảnh nằm tại (x, y) (fit: cửa sổ lọt hẳn trong màn hình)."""
        b, (ix, iy) = self.border, self.image_at
        self._place_window(round(x) - b - ix, round(y) - b - self.bar_size[1] - iy, fit)

    def _wheel(self, event):
        if self.closed:
            return
        steps = 1 if event.delta > 0 else -1
        if event.state & CONTROL_MASK:
            x = self.canvas.canvasx(event.x_root - self.canvas.winfo_rootx())
            y = self.canvas.canvasy(event.y_root - self.canvas.winfo_rooty())
            (self.zoom_in if steps > 0 else self.zoom_out)((x, y))
        elif event.state & SHIFT_MASK:
            self.canvas.xview_scroll(-steps * round(60 * self.u), "units")
        else:
            self.canvas.yview_scroll(-steps * round(60 * self.u), "units")

    def _view_pixels(self, scale):
        return self.image.width * self.image.height * scale * scale

    def zoom_in(self, focus=None):
        for level in ZOOMS:
            if level > self.scale + 1e-6:
                if self._view_pixels(level) <= MAX_VIEW_PIXELS:
                    self._zoom_to(level, focus)
                return

    def zoom_out(self, focus=None):
        lower = [z for z in ZOOMS if self.fit - 1e-6 <= z < self.scale - 1e-6]
        target = lower[-1] if lower else (self.fit if self.scale > self.fit + 1e-6 else None)
        if target is not None:
            self._zoom_to(target, focus)

    def zoom_fit(self):
        if abs(self.scale - self.fit) > 1e-6:
            self._zoom_to(self.fit)

    def _zoom_to(self, scale, focus=None):
        """Đổi mức phóng, giữ điểm dưới chuột (focus, tọa độ ảnh hiển thị) đứng yên nếu được."""
        c = self.canvas
        if focus is None:
            focus = (c.canvasx(self.view_size[0] / 2), c.canvasy(self.view_size[1] / 2))
        wx, wy = focus[0] - c.canvasx(0), focus[1] - c.canvasy(0)
        ix, iy = focus[0] / self.scale, focus[1] / self.scale
        x0, y0 = self.rect[:2]
        self.scale = scale
        self._update_base()
        self._relayout()
        self._rerender()
        self.move_to(x0, y0, fit=True)
        dw, dh = self.display_size
        c.xview_moveto(max(0.0, (ix * scale - wx) / dw))
        c.yview_moveto(max(0.0, (iy * scale - wy) / dh))

    # ---------- chuột trên ảnh ----------
    def _press(self, event):
        self.canvas.focus_set()
        self._down = True
        tool = self.tool
        if tool == "move":
            if not self._pick_layer(event):
                self._deactivate()
                self._move_start(event)
            return
        if tool == "eraser":
            self.erasing, self._erase_marked = True, False
            self._erase_at(*self._cpos(event))
            return
        if tool == "text":
            self._text_press(event)
            return
        if tool == "select":
            self._sel_press(event)
            return
        if tool == "crop":
            self._crop_from = self._to_image(event, 0)
            self._draw_crop(self._crop_from)
            return
        if tool == "bg_eraser":
            self._bg_erase_pts = [self._to_image(event, 0)]
            self._draw_bg_erase_preview()
            return
        if tool in ("fill", "picker", "zoom", "bg_color", "bg_wand"):
            self._down = False
            {"fill": self._fill_at, "picker": self._pick_at, "bg_color": self._erase_bg_color_at,
             "bg_wand": self._erase_bg_at}.get(tool, lambda e: self.zoom_in(self._cpos(e)))(event)
            return
        point = self._to_image(event)
        shape = self.current
        if shape is not None and shape.kind == "curve" and self.bend in (1, 2):
            self._bend_from = list(shape.points)
            shape.points = geo.bend(self._bend_from, point, self.bend)
            self._redraw_current()
            return
        if shape is not None and shape.kind == "polygon":
            shape.points.append(point)
            self._redraw_current()
            return
        if self._pick_layer(event, pick=False):  # tay nắm của hình đang chọn
            return
        self._deactivate()  # bấm ra ngoài hình đang chọn: bỏ chọn, vẽ hình mới
        self._finish_pending()
        # Bấm trúng hình đã vẽ: thả chuột mà chưa kéo thì chọn lại hình đó (kéo thì vẽ hình mới như thường).
        self._click_pick = None if event.state & CONTROL_MASK else self.entry_at(*self._cpos(event), LAYER_KINDS)
        self.current, self.bend = self._new_shape(tool, point), 0
        self._redraw_current()

    def _paint_style(self, kind):
        """Kiểu tô và viền theo thanh công cụ cho một hình loại kind."""
        fill = self.color2 if kind in geo.FILLABLE and self.fill != "none" else ""
        return {"fill": fill, "fill_alpha": SOFT_ALPHA if self.fill == "soft" else 255,
                "dash": self.outline == "dash" and kind not in BRUSH_KINDS, "outline": self.outline != "none" or not fill}

    def _new_shape(self, kind, point):
        width = self.width_base * self.u
        shape = Shape(kind, self.color, width, [point] if kind in BRUSH_KINDS else [point, point],
                      **self._paint_style(kind))
        if kind == "marker":
            shape.width = max(width * 3, 10 * self.u)
        elif kind == "calligraphy":
            shape.width = max(width * 2, 6 * self.u)
        elif kind == "airbrush":
            shape.style["seed"] = random.randrange(1 << 30)
        return shape

    def _drag(self, event):
        if self._move_from is not None:
            self._move_drag(event)
            return
        if self._grip is not None:
            self._grip_drag(event)
            return
        if self.erasing:
            self._erase_at(*self._cpos(event))
            return
        if self._text_drag is not None:
            self._text_drag_to(event)
            return
        if self._sel_drag is not None or self._sel_new is not None:
            self._sel_motion(event)
            return
        if self._crop_from is not None:
            self._draw_crop(self._to_image(event, 0))
            return
        if self._bg_erase_pts is not None:
            point = self._to_image(event, 0)
            last = self._bg_erase_pts[-1]
            if math.hypot(point[0] - last[0], point[1] - last[1]) * self.scale >= 1.5:
                self._bg_erase_pts.append(point)
                self._draw_bg_erase_preview()
            return
        shape = self.current
        if shape is None:
            return
        point = self._to_image(event)
        kind = shape.kind
        if kind in BRUSH_KINDS:
            last = shape.points[-1]
            gap = max(2.0, spray_radius(shape.width) * self.scale * 0.5) if kind == "airbrush" else 1.5
            if math.hypot(point[0] - last[0], point[1] - last[1]) * self.scale < gap:
                return
            shape.points.append(point)
            self._extend_current()
            return
        if kind == "curve" and self.bend in (1, 2):
            shape.points = geo.bend(self._bend_from or shape.points, point, self.bend)
        else:
            anchor = shape.points[-2] if kind == "polygon" and len(shape.points) > 1 else shape.points[0]
            if event.state & SHIFT_MASK:
                point = clamp_point(constrain(kind, anchor, point), self.image.size, shape.width / 2)
            shape.points[-1] = point
        self._redraw_current()

    def _release(self, event):
        self._down = False
        if self._move_from is not None:
            self._move_end(event)
            return
        if self._grip is not None:
            self._grip_end()
            return
        if self.erasing:
            self.erasing = False
            return
        if self._text_drag is not None:
            drag, self._text_drag = self._text_drag, None
            if not drag[3] and self.editing is not None:  # bấm (không kéo) vào chữ: đặt con trỏ tại đó
                self._caret_at(*self._cpos(event))
            return
        if self._sel_drag is not None or self._sel_new is not None:
            self._sel_release()
            return
        if self._crop_from is not None:
            self._crop_release()
            return
        if self._bg_erase_pts is not None:
            self._bg_erase_release()
            return
        shape = self.current
        if shape is None:
            return
        pick, self._click_pick = self._click_pick, None
        if pick is not None and is_tiny(shape) and any(e is pick for e in self.entries):
            self._cancel_current()
            self._activate(pick)
            return
        if shape.kind == "curve":  # như Paint: kéo đường thẳng, rồi kéo hai lần nữa để uốn
            if self.bend == 0:
                if is_tiny(shape):
                    self._cancel_current()
                else:
                    self.bend = 1
                return
            if self.bend == 1:
                self.bend = 2
                return
            self._commit_current()
            return
        if shape.kind == "polygon":  # kéo cạnh đầu (hoặc bấm từng đỉnh), bấm đúp / bấm lại điểm đầu để khép
            pts = shape.points
            if len(pts) == 2 and is_tiny(shape):
                shape.points = [pts[0]]
                self._redraw_current()
            elif len(pts) >= 4 and math.dist(pts[-1], pts[0]) * self.scale <= 8 * self.u:
                pts.pop()
                self._close_polygon()
            return
        self._commit_current()

    def _double(self, event):
        """Bấm đúp: khép đa giác; bấm đúp vào chữ khi đang cầm công cụ vẽ: chuyển sang sửa chữ đó."""
        if self.current is not None and self.current.kind == "polygon":
            self._down = False
            if len(self.current.points) > 1 and math.dist(self.current.points[-1], self.current.points[-2]) < 2:
                self.current.points.pop()
            self._close_polygon()
            return
        if self.tool in DRAW_TOOLS and self.text_entry_at(*self._cpos(event)):
            self._cancel_current()  # lần bấm đầu của cú đúp có thể đã bắt đầu một hình
            self.set_tool("text")
        self._press(event)

    def _motion(self, event):
        """Đang cầm tẩy: con trỏ thành bàn tay khi nằm trên một nét vẽ (bấm là xóa nét đó).
        Công cụ chữ: trên chữ đã viết thì con trỏ bốn mũi tên (bấm để sửa, kéo để dời).
        Công cụ chọn: trên vùng chọn thì con trỏ bốn mũi tên (kéo để dời)."""
        x, y = self._cpos(event)
        if self.tool == "eraser":
            self._apply_cursor("hand2" if self.entry_at(x, y) else ERASER_CURSOR)
        elif self.tool == "text" and self._text_drag is None:
            self._apply_cursor(MOVE_CURSOR if self.text_entry_at(x, y) else TEXT_CURSOR)
        elif self.tool == "select" and not self._down:
            inside = self.sel is not None and self._in_sel((x / self.scale, y / self.scale))
            self._apply_cursor(MOVE_CURSOR if inside else self.draw_cursor)
        elif not self._down and (self.tool in DRAW_TOOLS or self.tool == "move"):
            grip = self.grip_at(x, y)
            if grip:
                self._apply_cursor(GRIP_CURSORS[grip])
            elif (self.current is None and not event.state & CONTROL_MASK
                  and self.entry_at(x, y, LAYER_KINDS) is not None):
                self._apply_cursor("hand2")  # bấm để chọn lại hình này
            else:
                self._apply_cursor()

    # ---------- hình đang vẽ ----------
    def _preview_items(self, shape):
        """Vẽ nhanh hình đang kéo bằng nét của canvas (thả chuột thì vẽ lại cho mịn)."""
        s, c = self.scale, self.canvas
        w = max(1.0, shape.width * s)
        color = _blend(shape.color, "#ffffff", 0.45) if shape.kind == "marker" else shape.color

        def flat(points):
            return [v for x, y in points for v in (x * s, y * s)]

        items = []
        if shape.kind == "airbrush":
            for i in range(len(shape.points)):
                items += self._spray_items(shape, i)
            return items
        if shape.kind == "calligraphy":
            for i in range(1, max(2, len(shape.points))):
                items += self._nib_items(shape, i)
            return items
        if shape.kind == "arrow":
            p0, p1 = [(x * s, y * s) for x, y in shape.points[::len(shape.points) - 1]]
            shaft_end, head = arrow_geometry(p0, p1, w)
            segments = geo.dashes([p0, shaft_end], False, *_dash_pattern(w)) if shape.dash else [[p0, shaft_end]]
            items += [c.create_line(*[v for p in seg for v in p], fill=color, width=w, capstyle="round")
                      for seg in segments if len(seg) > 1]
            items.append(c.create_polygon(*[v for p in head for v in p], fill=color, outline=color))
            return items
        paths = shape_paths(shape)
        if shape.fill and shape.kind in geo.FILLABLE:
            for pts, closed in paths:
                if closed and len(pts) > 2:
                    items.append(c.create_polygon(*flat(pts), fill=shape.fill, outline="",
                                                  stipple="gray50" if shape.fill_alpha < 255 else ""))
        if shape.outline or not shape.fill:
            for pts, closed in paths:
                pts = pts + pts[:1] if closed else pts
                for seg in (geo.dashes([(x * s, y * s) for x, y in pts], False, *_dash_pattern(w))
                            if shape.dash else [[(x * s, y * s) for x, y in pts]]):
                    coords = [v for p in seg for v in p]
                    if len(coords) == 2:
                        coords += coords
                    items.append(c.create_line(*coords, fill=color, width=w, capstyle="round", joinstyle="round"))
        return items

    def _spray_items(self, shape, index):
        s = self.scale
        dots, r = spray_dots(shape, index)
        r = max(0.6, r * s)
        return [self.canvas.create_oval(x * s - r, y * s - r, x * s + r, y * s + r, fill=shape.color, outline="")
                for x, y in dots]

    def _nib_items(self, shape, index):
        s = self.scale
        pts = shape.points
        a, b = pts[max(0, index - 1)], pts[min(index, len(pts) - 1)]
        half = shape.width * s * 0.5 * 0.7071
        nx, ny = half, -half
        coords = [a[0] * s + nx, a[1] * s + ny, b[0] * s + nx, b[1] * s + ny, b[0] * s - nx, b[1] * s - ny,
                  a[0] * s - nx, a[1] * s - ny]
        return [self.canvas.create_polygon(*coords, fill=shape.color, outline=shape.color)]

    def _redraw_current(self):
        self._delete_items(self.current_items)
        self.current_items = self._preview_items(self.current) if self.current is not None else []

    def _extend_current(self):
        """Cọ đang kéo: thêm nét cho đoạn mới (phun sơn, thư pháp), các cọ khác vẽ lại cả nét."""
        shape = self.current
        if shape.kind == "airbrush":
            self.current_items += self._spray_items(shape, len(shape.points) - 1)
        elif shape.kind == "calligraphy":
            self.current_items += self._nib_items(shape, len(shape.points) - 1)
        else:
            self._redraw_current()

    def _cancel_current(self):
        self._delete_items(self.current_items)
        self.current, self.current_items, self.bend = None, [], 0

    def _commit_current(self):
        shape = self.current
        self._cancel_current()
        if shape is not None and not is_tiny(shape):
            entry = self._add_shape(shape)
            if shape.kind in RESIZABLE:
                self._activate(entry)

    def _close_polygon(self):
        shape = self.current
        if shape is not None and len(shape.points) >= 3:
            shape.style["closed"] = True
            self._commit_current()
        else:
            self._cancel_current()

    def _finish_pending(self):
        """Đường cong đang chờ uốn, đa giác đang chờ thêm đỉnh: chốt luôn như hiện tại."""
        if self.current is None or self._down:
            return
        if self.current.kind == "polygon":
            self._close_polygon()
        else:
            self._commit_current()

    def _add_shape(self, shape):
        self._checkpoint()
        entry = [shape, []]
        self.entries.append(entry)
        self._render_entry(entry)
        return entry

    # ---------- hình vừa vẽ: tay nắm đổi cỡ, dời, đổi màu / nét (như Paint) ----------
    def _activate(self, entry):
        self.active = entry
        self._draw_grips()

    def _pick_layer(self, event, pick=True):
        """Bấm vào tay nắm của hình đang chọn, hoặc (pick) vào một hình đã vẽ: chọn hình đó và bắt đầu kéo
        (dời; kéo tay nắm thì đổi cỡ). Trả về True nếu đã xử lý cú bấm."""
        x, y = self._cpos(event)
        grip = self.grip_at(x, y)
        if grip:
            self._grip_start(grip, event)
            return True
        entry = self.entry_at(x, y, LAYER_KINDS) if pick else None
        if entry is None:
            return False
        self._activate(entry)
        self._grip_start("body", event)
        return True

    def reorder_active(self, top):
        """Ctrl+] / Ctrl+[: đưa hình đang chọn lên trên cùng / xuống dưới cùng các hình (như layer)."""
        entry = self.active
        if entry is None or self._grip is not None or len(self.entries) < 2:
            return
        others = [e for e in self.entries if e is not entry]
        order = others + [entry] if top else [entry] + others
        if order == self.entries:
            return
        self._checkpoint()
        self.entries = order
        for e in order:
            for item in e[1]:
                self.canvas.tag_raise(item)
        self.canvas.tag_raise("overlay")

    def _deactivate(self):
        """Chốt hình vừa vẽ: bỏ tay nắm (hình vẫn còn trên ảnh, hoàn tác được như cũ)."""
        if self._grip is not None:
            self._grip_end()
        self.active = None
        if hasattr(self, "canvas"):
            self.canvas.delete("grip")
            if not self.closed:
                self._apply_cursor()

    def _grip_points(self, shape):
        """Các tay nắm trên ảnh hiển thị: {tên: (x, y)}. Hình kéo khung: 4 góc và 4 cạnh; đường thẳng: 2 đầu."""
        s = self.scale
        if shape.kind in ("line", "arrow"):
            (x0, y0), (x1, y1) = shape.points[0], shape.points[-1]
            return {"p0": (x0 * s, y0 * s), "p1": (x1 * s, y1 * s)}
        left, top, right, bottom = self._grip_frame(shape)
        mx, my = (left + right) / 2, (top + bottom) / 2
        return {"nw": (left, top), "n": (mx, top), "ne": (right, top), "e": (right, my),
                "se": (right, bottom), "s": (mx, bottom), "sw": (left, bottom), "w": (left, my)}

    def _grip_frame(self, shape):
        """Khung nét đứt quanh hình kéo khung (trên ảnh hiển thị): cách ra ngoài nét vẽ, tay nắm nằm trên khung."""
        pad = shape.width * self.scale / 2 + 3 * self.u
        left, top, right, bottom = [v * self.scale for v in _box(shape.points)]
        return left - pad, top - pad, right + pad, bottom + pad

    def _draw_grips(self):
        c = self.canvas
        c.delete("grip")
        if self.active is None:
            return
        shape = self.active[0]
        grips = self._grip_points(shape)
        if shape.kind not in ("line", "arrow"):  # khung nét đứt quanh hình, cách ra ngoài nét vẽ
            box = self._grip_frame(shape)
            for color, dash in (("#ffffff", ()), ("#202124", (4, 3))):
                c.create_rectangle(*box, outline=color, width=1, dash=dash, tags=("overlay", "grip"))
        h = GRIP_SIZE * self.u / 2
        for x, y in grips.values():
            c.create_rectangle(x - h, y - h, x + h, y + h, fill="#ffffff", outline="#1a73e8", width=1,
                               tags=("overlay", "grip"))

    def grip_at(self, x, y):
        """Tay nắm tại điểm (x, y) trên ảnh hiển thị: tên tay nắm, "body" (trong hình: kéo để dời) hoặc None."""
        if self.active is None:
            return None
        shape = self.active[0]
        reach = GRIP_SIZE * self.u / 2 + GRIP_REACH * self.u / 2
        grips = self._grip_points(shape)
        name = min(grips, key=lambda k: math.dist(grips[k], (x, y)))
        if math.dist(grips[name], (x, y)) <= reach:
            return name
        if shape.kind in ("line", "arrow"):
            (ax, ay), (bx, by) = grips["p0"], grips["p1"]
            length2 = (bx - ax) ** 2 + (by - ay) ** 2
            t = 0.0 if not length2 else max(0.0, min(1.0, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / length2))
            near = math.dist((x, y), (ax + t * (bx - ax), ay + t * (by - ay)))
            return "body" if near <= max(shape.width * self.scale / 2, GRIP_REACH * self.u) else None
        left, top, right, bottom = self._grip_frame(shape)
        return "body" if left <= x <= right and top <= y <= bottom else None

    def _grip_start(self, grip, event):
        x, y = self._cpos(event)
        self._grip = [grip, list(self.active[0].points), (x / self.scale, y / self.scale), self._state(), False]

    def _grip_drag(self, event):
        grip, start_points, (sx, sy), before, moved = self._grip
        entry = self.active
        x, y = self._cpos(event)
        x, y = x / self.scale, y / self.scale
        if not moved:
            if math.hypot(x - sx, y - sy) * self.scale < 2:
                return
            self._checkpoint(before)  # hoàn tác: về đúng hình trước khi kéo
            entry[0] = copy.copy(entry[0])  # hình cũ nằm trong lịch sử hoàn tác: không sửa thẳng vào nó
            entry[0].style = dict(entry[0].style)
            self._grip[4] = True
            for item in entry[1]:
                self.canvas.itemconfigure(item, state="hidden")
        shape = entry[0]
        size, margin = self.image.size, shape.width / 2
        if grip == "body":
            xs, ys = [p[0] for p in start_points], [p[1] for p in start_points]
            dx = min(max(x - sx, -min(xs)), size[0] - max(xs))  # dời cả hình, không lọt ra ngoài ảnh
            dy = min(max(y - sy, -min(ys)), size[1] - max(ys))
            shape.points = [(px + dx, py + dy) for px, py in start_points]
        elif grip in ("p0", "p1"):
            points = list(start_points)
            index = 0 if grip == "p0" else -1
            point = (start_points[index][0] + x - sx, start_points[index][1] + y - sy)
            if event.state & SHIFT_MASK:
                point = constrain(shape.kind, points[-1 - index], point)
            points[index] = clamp_point(point, size, margin)
            shape.points = points
        else:  # góc / cạnh đi theo chuột (tính theo quãng đã kéo: bấm lệch tay nắm chút cũng không giật)
            old = _box(start_points)
            left, top, right, bottom = old
            x, y = clamp_point((old[0 if "w" in grip else 2] + x - sx, old[1 if "n" in grip else 3] + y - sy),
                               size, margin)
            if "w" in grip:
                left = x
            if "e" in grip:
                right = x
            if "n" in grip:
                top = y
            if "s" in grip:
                bottom = y
            if event.state & SHIFT_MASK and len(grip) == 2:  # giữ Shift ở góc: giữ đúng tỉ lệ cũ
                old_w, old_h = old[2] - old[0], old[3] - old[1]
                if old_w > 0 and old_h > 0:
                    fixed_x, fixed_y = (right if "w" in grip else left), (bottom if "n" in grip else top)
                    ratio = max(abs(x - fixed_x) / old_w, abs(y - fixed_y) / old_h)
                    nx = fixed_x + math.copysign(old_w * ratio, x - fixed_x or 1)
                    ny = fixed_y + math.copysign(old_h * ratio, y - fixed_y or 1)
                    nx, ny = clamp_point((nx, ny), size, margin)
                    left, right = (nx, fixed_x) if "w" in grip else (fixed_x, nx)
                    top, bottom = (ny, fixed_y) if "n" in grip else (fixed_y, ny)
            if shape.kind in geo.BOX_KINDS and len(start_points) == 2:
                shape.points = [(left, top), (right, bottom)]
            else:  # cọ, đường cong, đa giác: co giãn mọi điểm theo khung mới
                shape.points = fit_points(start_points, old, (left, top, right, bottom))
        self._delete_items(self.current_items)
        self.current_items = self._preview_items(shape)
        self._draw_grips()

    def _grip_end(self):
        grip, self._grip = self._grip, None
        if grip is None or not grip[4]:
            return
        self._delete_items(self.current_items)
        self.current_items = []
        entry = self.active
        for item in entry[1]:
            self.canvas.itemconfigure(item, state="normal")
        self._render_entry(entry)  # vẽ lại mịn, giữ nguyên lớp cũ
        self._draw_grips()

    def _restyle_active(self, **changes):
        """Đổi màu, nét, kiểu tô / viền khi hình vừa vẽ còn tay nắm: áp luôn cho hình đó (như Paint)."""
        entry = self.active
        if entry is None or self._grip is not None:
            return
        shape = entry[0]
        changes = {k: v for k, v in changes.items() if getattr(shape, k) != v}
        if not changes:
            return
        self._checkpoint()
        entry[0] = copy.copy(shape)
        entry[0].style = dict(shape.style)
        for name, value in changes.items():
            setattr(entry[0], name, value)
        self._render_entry(entry)
        self._draw_grips()

    def delete_active(self):
        """Phím Delete khi hình vừa vẽ còn tay nắm: xóa hình đó."""
        entry = self.active
        if entry is None or self._grip is not None:
            return
        self._deactivate()
        self._checkpoint()
        self._delete_items(entry[1])
        entry[1] = []
        self.entries = [e for e in self.entries if e is not entry]

    # ---------- hình đã vẽ trên canvas ----------
    def _render_entry(self, entry):
        """Vẽ (lại) một hình đã chốt lên canvas: ảnh mịn đúng như ảnh sẽ chép ra, giữ nguyên lớp."""
        if self.closed:
            return
        got = shape_sprite(entry[0], self.image.size, self.scale)
        if got is None:
            self._delete_items(entry[1])
            entry[1] = []
            return
        sprite, x, y = got
        photo = ImageTk.PhotoImage(sprite, master=self.win)
        if entry[1]:
            item = entry[1][0]
            self._delete_items(entry[1][1:])
            self.canvas.itemconfigure(item, image=photo)
            self.canvas.coords(item, x, y)
        else:
            item = self.canvas.create_image(x, y, image=photo, anchor="nw")
            self.canvas.tag_raise("overlay")
        entry[1] = [item]
        self._photos[item] = photo
        self._sprites[item] = (sprite, x, y)

    def _rerender(self):
        """Vẽ lại mọi thứ trên ảnh theo mức phóng mới."""
        for entry in self.entries:
            if entry is self.editing:
                self._render_text(entry)
            else:
                self._render_entry(entry)
        self._draw_sel()
        self._draw_grips()
        if self.current is not None:
            self._redraw_current()

    def entry_at(self, x, y, kinds=None):
        """Hình nằm trên cùng tại điểm (x, y) trên ảnh hiển thị, hoặc None. Bấm trong lòng khung / vòng tròn
        không tô thì không tính: phải bấm trúng nét (chữ thì bấm vào đâu trong khối chữ cũng được)."""
        r = ERASE_RADIUS * self.u
        for entry in reversed(self.entries):
            if (kinds is None or entry[0].kind in kinds) and self._hits(entry, x, y, r):
                return entry
        return None

    def _hits(self, entry, x, y, r):
        for item in entry[1]:
            info = self._sprites.get(item)
            if info is None or entry[0].kind == "text":
                box = self.canvas.bbox(item)
                if box and box[0] - r <= x <= box[2] + r and box[1] - r <= y <= box[3] + r:
                    return True
                continue
            sprite, sx, sy = info
            area = (max(0, math.floor(x - r - sx)), max(0, math.floor(y - r - sy)),
                    min(sprite.width, math.ceil(x + r - sx)), min(sprite.height, math.ceil(y + r - sy)))
            if area[2] > area[0] and area[3] > area[1] and sprite.crop(area).getchannel("A").getextrema()[1] > 40:
                return True
        return False

    def text_entry_at(self, x, y):
        return self.entry_at(x, y, ("text",))

    def _delete_items(self, items):
        for item in items:
            self.canvas.delete(item)
            self._photos.pop(item, None)
            self._sprites.pop(item, None)

    def _erase_at(self, x, y):
        entry = self.entry_at(x, y)
        if entry is None:
            return
        if not (self.erasing and self._erase_marked):  # kéo tẩy qua nhiều nét: hoàn tác một lần là đủ
            self._checkpoint()
            self._erase_marked = self.erasing
        self._delete_items(entry[1])
        entry[1] = []
        self.entries = [e for e in self.entries if e is not entry]
        self._apply_cursor(ERASER_CURSOR)

    @property
    def shapes(self):
        return [entry[0] for entry in self.entries]

    # ---------- hoàn tác / làm lại ----------
    @property
    def _dragging(self):
        """Đang giữ chuột kéo một hình, tẩy, vùng chọn, khung cắt hay cọ tẩy nền."""
        return self._down and (self.current is not None or self.erasing or self._grip is not None
                               or self._sel_drag is not None
                               or self._sel_new is not None or self._crop_from is not None
                               or self._bg_erase_pts is not None)

    def _state(self):
        return self.image, tuple(self.shapes)

    def _checkpoint(self, state=None):
        """Ghi trạng thái hiện tại (trước khi đổi) để hoàn tác."""
        self.history.append(state or self._state())
        del self.history[:-HISTORY_LIMIT]
        self.redo_stack.clear()
        self.copied = False
        if not self.closed:
            self._draw_bar()

    def undo(self):
        """Hoàn tác lần vẽ, tẩy, sửa chữ, cắt, xoay... gần nhất (đang gõ chữ: chốt chữ đó rồi hoàn tác nó;
        đường cong / đa giác đang vẽ dở: bỏ nó)."""
        self._finish_text()
        if self.closed or self._dragging:
            return
        if self.current is not None:
            self._cancel_current()
            return
        self._deactivate()
        self._cancel_crop()
        self._drop_selection()
        if self.history:
            self.redo_stack.append(self._state())
            self._restore(self.history.pop())

    def redo(self):
        self._finish_text()
        if self.closed or self._dragging or not self.redo_stack:
            return
        self._cancel_current()
        self._deactivate()
        self._drop_selection()
        self.history.append(self._state())
        self._restore(self.redo_stack.pop())

    def _restore(self, state):
        image, shapes = state
        if image is not self.image:
            self._set_image(image, shapes)
        else:
            old = {id(entry[0]): entry for entry in self.entries}
            entries = []
            for shape in shapes:
                entries.append(old.pop(id(shape), None) or [shape, []])
            for entry in old.values():
                self._delete_items(entry[1])
                entry[1] = []
            self.entries = entries
            for entry in entries:  # đúng thứ tự lớp cũ
                if not entry[1]:
                    self._render_entry(entry)
                for item in entry[1]:
                    self.canvas.tag_raise(item)
            self.canvas.tag_raise("overlay")
        self.copied = self.image is self.original and not self.entries
        if self.image is self.original:
            self._last_bg_color = None
        self._draw_bar()

    def _set_image(self, image, shapes=()):
        """Thay ảnh (cắt, xoay, đổi cỡ, gộp hình vào ảnh...) và các hình vẽ trên nó."""
        self._deactivate()
        resized = image.size != self.image.size
        self.image = image
        for entry in self.entries:
            self._delete_items(entry[1])
        self.entries = [[shape, []] for shape in shapes]
        if resized:
            x0, y0 = self.rect[:2]
            self.fit = self.scale = fit_scale(image.size, self.room)
            self.canvas.xview_moveto(0)
            self.canvas.yview_moveto(0)
            self._update_base()
            self._relayout()
            self.move_to(x0, y0, fit=True)
        else:
            self._update_base()
        for entry in self.entries:
            self._render_entry(entry)
        self._draw_sel()

    def _flat(self):
        return render(self.image, self.shapes)

    # ---------- vùng chọn ----------
    def _sel_press(self, event):
        x, y = self._cpos(event)
        p = (x / self.scale, y / self.scale)
        if self.sel is not None and self._in_sel(p):
            if self.sel["float"] is None:
                self._lift()
            self._sel_drag = (p, self.sel["box"])
            return
        self._drop_selection()
        q = clamp_point(p, self.image.size)
        self._sel_new = [q, q] if self.select_mode == "rect" else [q]
        self._draw_sel_outline(self._sel_new, closed=self.select_mode == "rect")

    def _sel_motion(self, event):
        x, y = self._cpos(event)
        p = (x / self.scale, y / self.scale)
        if self._sel_drag is not None:
            (sx, sy), (left, top, right, bottom) = self._sel_drag
            dx, dy = round(p[0] - sx), round(p[1] - sy)
            self.sel["box"] = (left + dx, top + dy, right + dx, bottom + dy)
            self._draw_sel()
            return
        q = clamp_point(p, self.image.size)
        if self.select_mode == "rect":
            self._sel_new[-1] = q
        elif math.dist(q, self._sel_new[-1]) * self.scale >= 2:
            self._sel_new.append(q)
        self._draw_sel_outline(self._sel_new, closed=self.select_mode == "rect")

    def _sel_release(self):
        if self._sel_drag is not None:
            self._sel_drag = None
            return
        points, self._sel_new = self._sel_new, None
        self.canvas.delete("sel")
        width, height = self.image.size
        if self.select_mode == "rect":
            points = [points[0], (points[0][0], points[-1][1]), points[-1], (points[-1][0], points[0][1])]
        left, top, right, bottom = geo.bounds(points)
        box = (max(0, math.floor(left)), max(0, math.floor(top)), min(width, math.ceil(right)),
               min(height, math.ceil(bottom)))
        if box[2] - box[0] < 2 or box[3] - box[1] < 2 or len(points) < 3:
            return
        mask = path = None
        if self.select_mode == "free":
            path = [(x - box[0], y - box[1]) for x, y in points]
            mask = Image.new("L", (box[2] - box[0], box[3] - box[1]), 0)
            ImageDraw.Draw(mask).polygon(path, fill=255)
            if not mask.getbbox():
                return
        self.sel = {"box": box, "mask": mask, "path": path, "float": None}
        self._draw_sel()

    def _in_sel(self, point):
        left, top, right, bottom = self.sel["box"]
        return left <= point[0] < right and top <= point[1] < bottom

    def _lift(self):
        """Nhấc điểm ảnh trong vùng chọn lên để dời / xoay (gộp hình vẽ vào ảnh trước); chỗ cũ tô Màu 2 (hoặc trong suốt nếu ảnh RGBA)."""
        sel = self.sel
        self._finish_text()
        self._checkpoint()
        flat = self._flat()
        piece = flat.crop(sel["box"]).convert("RGBA")
        if sel["mask"] is not None:
            piece.putalpha(ImageChops.darker(piece.getchannel("A"), sel["mask"]))
        hole = flat.copy()
        fill_val = (0, 0, 0, 0) if flat.mode == "RGBA" else ImageColor.getrgb(self.color2)[:3]
        hole.paste(fill_val, sel["box"], sel["mask"])
        sel["float"] = piece
        self._set_image(hole, [])

    def _drop_selection(self):
        """Bỏ vùng chọn; điểm ảnh đang nhấc lên thì đặt xuống chỗ hiện tại."""
        sel, self.sel, self._sel_drag = self.sel, None, None
        if not hasattr(self, "canvas"):
            return
        self.canvas.delete("sel")
        if sel is not None and sel["float"] is not None:
            image = self.image.copy()
            if image.mode == "RGBA":
                layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
                layer.paste(sel["float"], sel["box"][:2])
                image = Image.alpha_composite(image, layer)
            else:
                image.paste(sel["float"], sel["box"][:2], sel["float"])
            self._set_image(image, self.shapes)

    def delete_selection(self):
        sel = self.sel
        if sel is None:
            return
        if sel["float"] is None:
            self._finish_text()
            self._checkpoint()
            flat = self._flat()
            fill_val = (0, 0, 0, 0) if flat.mode == "RGBA" else ImageColor.getrgb(self.color2)[:3]
            flat.paste(fill_val, sel["box"], sel["mask"])
            self.sel = None
            self._set_image(flat, [])
        else:  # đã nhấc lên (chỗ cũ đã tô Màu 2 hoặc xóa trong suốt): bỏ luôn phần nhấc lên
            self.sel = None
            self.canvas.delete("sel")

    def select_all(self):
        if self.editing is not None or self.closed:
            return
        self.set_tool("select")
        self._drop_selection()
        width, height = self.image.size
        self.sel = {"box": (0, 0, width, height), "mask": None, "path": None, "float": None}
        self._draw_sel()

    def _draw_sel_outline(self, points, closed):
        self.canvas.delete("sel")
        s = self.scale
        if closed:
            (x0, y0), (x1, y1) = points[0], points[-1]
            points = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
        coords = [v for x, y in points for v in (x * s, y * s)]
        if len(coords) < 4:
            coords += coords
        for color, dash in (("#ffffff", ()), ("#202124", (4, 3))):
            self.canvas.create_line(*coords, fill=color, width=1, dash=dash, tags=("overlay", "sel"))

    def _draw_sel(self):
        """Vùng chọn: viền nét đứt trắng đen (thấy trên mọi nền) và phần điểm ảnh đang nhấc lên (nếu có)."""
        if not hasattr(self, "canvas"):
            return
        self.canvas.delete("sel")
        sel = self.sel
        if sel is None:
            return
        s = self.scale
        left, top, right, bottom = sel["box"]
        if sel["float"] is not None:
            piece = sel["float"]
            if abs(s - 1) > 1e-6:
                piece = piece.resize((max(1, round(piece.width * s)), max(1, round(piece.height * s))),
                                     Image.Resampling.NEAREST if s >= 2 else Image.Resampling.LANCZOS)
            self._float_photo = ImageTk.PhotoImage(piece, master=self.win)
            self.canvas.create_image(round(left * s), round(top * s), image=self._float_photo, anchor="nw",
                                     tags=("overlay", "sel"))
        if sel["path"] is not None:
            points = [(left + x, top + y) for x, y in sel["path"]]
            points.append(points[0])
            coords = [v for x, y in points for v in (x * s, y * s)]
            for color, dash in (("#ffffff", ()), ("#202124", (4, 3))):
                self.canvas.create_line(*coords, fill=color, width=1, dash=dash, tags=("overlay", "sel"))
        box = (left * s, top * s, right * s - 1, bottom * s - 1)
        for color, dash in (("#ffffff", ()), ("#202124", (4, 3))):
            self.canvas.create_rectangle(*box, outline=color, width=1, dash=dash, tags=("overlay", "sel"))

    # ---------- ảnh: cắt, xoay, lật, đổi cỡ ----------
    def _draw_crop(self, point):
        self._crop_to = point
        self.canvas.delete("crop")
        if self._crop_from is None:
            return
        s, (dw, dh) = self.scale, self.display_size
        left, top, right, bottom = [v * s for v in geo.norm_box(self._crop_from, point)]
        for box in ((0, 0, dw, top), (0, bottom, dw, dh), (0, top, left, bottom), (right, top, dw, bottom)):
            if box[2] > box[0] and box[3] > box[1]:
                self.canvas.create_rectangle(*box, fill="#000000", outline="", stipple="gray50",
                                             tags=("overlay", "crop"))
        for color, dash in (("#ffffff", ()), ("#202124", (4, 3))):
            self.canvas.create_rectangle(left, top, right, bottom, outline=color, dash=dash, tags=("overlay", "crop"))

    def _cancel_crop(self):
        self._crop_from = self._crop_to = None
        if hasattr(self, "canvas"):
            self.canvas.delete("crop")

    def _crop_release(self):
        start, end = self._crop_from, self._crop_to or self._crop_from
        self._cancel_crop()
        width, height = self.image.size
        left, top, right, bottom = geo.norm_box(start, end)
        box = (max(0, math.floor(left)), max(0, math.floor(top)), min(width, math.ceil(right)),
               min(height, math.ceil(bottom)))
        if box[2] - box[0] < MIN_DRAG or box[3] - box[1] < MIN_DRAG:
            return
        self._crop_box(box)
        self.set_tool(self.last_draw_tool)

    def _crop_box(self, box, mask=None):
        """Chỉ giữ phần ảnh trong box. Hình vẽ dời theo (vẫn sửa được); chọn tự do: phần ngoài đường bao tô Màu 2."""
        self._finish_text()
        self._checkpoint()
        left, top = box[:2]
        if mask is None:
            self._set_image(self.image.crop(box), [shifted(s, -left, -top) for s in self.shapes])
            return
        flat = self._flat().crop(box)
        if flat.mode == "RGBA":
            image = flat.copy()
            image.putalpha(ImageChops.darker(image.getchannel("A"), mask))
        else:
            image = Image.new("RGB", flat.size, ImageColor.getrgb(self.color2)[:3])
            image.paste(flat, (0, 0), mask)
        self._set_image(image, [])

    def crop(self):
        """Nút Cắt: có vùng chọn thì chỉ giữ vùng chọn; chưa có thì chuyển sang kéo khung cắt."""
        if self.closed:
            return
        sel = self.sel
        if sel is None:
            self.set_tool("crop")
            return
        self._drop_selection()
        width, height = self.image.size
        left, top, right, bottom = sel["box"]
        box = (max(0, left), max(0, top), min(width, right), min(height, bottom))
        if box[2] - box[0] < 1 or box[3] - box[1] < 1:
            return
        alpha = sel["float"].getchannel("A") if sel["float"] is not None else sel["mask"]
        if alpha is not None:
            alpha = alpha.crop((box[0] - left, box[1] - top, box[2] - left, box[3] - top))
            if alpha.getextrema()[0] == 255:
                alpha = None
        self._crop_box(box, alpha)

    def transform(self, op):
        """Xoay / lật cả ảnh (hình vẽ gộp vào ảnh), hoặc chỉ vùng chọn nếu đang có."""
        if self.closed:
            return
        self._finish_text()
        self._finish_pending()
        if self.sel is not None:
            if self.sel["float"] is None:
                self._lift()
            sel = self.sel
            piece = sel["float"].transpose(op)
            left, top, right, bottom = sel["box"]
            nl, nt = round((left + right - piece.width) / 2), round((top + bottom - piece.height) / 2)
            sel.update(float=piece, box=(nl, nt, nl + piece.width, nt + piece.height), mask=None, path=None)
            self._draw_sel()
            return
        self._checkpoint()
        self._set_image(self._flat().transpose(op), [])

    def resize_image(self, width, height):
        self._finish_text()
        self._finish_pending()
        self._drop_selection()
        width, height = max(1, min(MAX_SIDE, int(width))), max(1, min(MAX_SIDE, int(height)))
        if (width, height) == self.image.size:
            return
        self._checkpoint()
        self._set_image(self._flat().resize((width, height), Image.Resampling.LANCZOS), [])

    def resize_dialog(self):
        """Hộp đổi cỡ ảnh: theo phần trăm hoặc điểm ảnh, giữ tỉ lệ."""
        if self.closed:
            return
        self._finish_text()
        self._finish_pending()
        self._hide_tip()
        w0, h0 = self.image.size
        dlg = tk.Toplevel(self.win)
        dlg.title("Đổi cỡ ảnh")
        dlg.configure(bg=BAR_BG, padx=16, pady=12)
        dlg.resizable(False, False)
        dlg.attributes("-topmost", True)
        dlg.transient(self.win)
        style = {"bg": BAR_BG, "fg": BAR_FG, "font": (UI_FONT, 10)}
        check = dict(style, selectcolor=FIELD_BG, activebackground=BAR_BG, activeforeground=BAR_FG)
        mode, keep = tk.StringVar(master=dlg, value="percent"), tk.BooleanVar(master=dlg, value=True)
        wv, hv = tk.StringVar(master=dlg, value="100"), tk.StringVar(master=dlg, value="100")
        busy = [False]
        tk.Label(dlg, text=f"Cỡ hiện tại: {w0} x {h0} điểm ảnh", **style).grid(row=0, column=0, columnspan=4,
                                                                               sticky="w", pady=(0, 8))

        def to_mode():
            busy[0] = True
            if mode.get() == "percent":
                wv.set("100"), hv.set("100")
            else:
                wv.set(str(w0)), hv.set(str(h0))
            busy[0] = False

        tk.Radiobutton(dlg, text="Phần trăm", variable=mode, value="percent", command=to_mode, **check).grid(
            row=1, column=0, columnspan=2, sticky="w")
        tk.Radiobutton(dlg, text="Điểm ảnh", variable=mode, value="pixels", command=to_mode, **check).grid(
            row=1, column=2, columnspan=2, sticky="w")
        entries = []
        for col, (label, var) in enumerate((("Ngang", wv), ("Dọc", hv))):
            tk.Label(dlg, text=label, **style).grid(row=2, column=col * 2, sticky="w", pady=6)
            entry = tk.Entry(dlg, textvariable=var, width=8, bg=FIELD_BG, fg=BAR_FG, insertbackground=BAR_FG,
                             relief="flat", font=(UI_FONT, 10))
            entry.grid(row=2, column=col * 2 + 1, sticky="w", padx=(6, 14))
            entries.append(entry)
        tk.Checkbutton(dlg, text="Giữ tỉ lệ", variable=keep, **check).grid(row=3, column=0, columnspan=4, sticky="w")

        def number(var):
            try:
                return float(var.get().replace(",", "."))
            except ValueError:
                return None

        def follow(source, target, ratio):
            if busy[0] or not keep.get():
                return
            value = number(source)
            if value is None:
                return
            busy[0] = True
            target.set(str(round(value * ratio)) if mode.get() == "pixels" else f"{value:g}")
            busy[0] = False

        wv.trace_add("write", lambda *a: follow(wv, hv, h0 / w0))
        hv.trace_add("write", lambda *a: follow(hv, wv, w0 / h0))
        result = []

        def ok(_=None):
            w, h = number(wv), number(hv)
            if not w or not h or w <= 0 or h <= 0:
                return
            if mode.get() == "percent":
                w, h = w0 * w / 100, h0 * h / 100
            result.append((round(w), round(h)))
            dlg.destroy()

        buttons = tk.Frame(dlg, bg=BAR_BG)
        buttons.grid(row=4, column=0, columnspan=4, sticky="e", pady=(12, 0))
        tk.Button(buttons, text="Đồng ý", command=ok, bg=COPY_BG, fg="#ffffff", relief="flat", padx=14,
                  activebackground=COPY_HOVER, activeforeground="#ffffff", font=(UI_FONT, 10)).pack(side="left")
        tk.Button(buttons, text="Hủy", command=dlg.destroy, bg=FIELD_BG, fg=BAR_FG, relief="flat", padx=14,
                  activebackground=HOVER_BG, activeforeground=BAR_FG, font=(UI_FONT, 10)).pack(side="left", padx=(8, 0))
        dlg.bind("<Return>", ok)
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.update_idletasks()
        dlg.geometry(f"+{self.bar_pos[0] + 60}+{self.bar_pos[1] + round(RIB * self.u)}")
        entries[0].focus_set()
        entries[0].select_range(0, "end")
        self._dialog_open = True
        try:
            dlg.grab_set()
            self.win.wait_window(dlg)
        finally:
            self._dialog_open = False
            self._outside_pressed = self._mouse_pressed()
            self._outside_ignore_until = time.monotonic() + 0.15
        if result and not self.closed:
            self.resize_image(*result[0])
        self._refocus()

    # ---------- tách nền ----------
    def set_bg_tolerance(self, value):
        self.bg_tolerance = max(bgremove.MIN_TOLERANCE, min(bgremove.MAX_TOLERANCE, int(value)))
        if not self.closed:
            self._draw_bar()

    def step_bg_tolerance(self, delta):
        self.set_bg_tolerance(self.bg_tolerance + delta)

    def remove_bg(self, mode=None):
        """Xóa nền ảnh (thành trong suốt RGBA) và mở thanh Chọn nền để xóa thêm nếu ảnh có nhiều nền."""
        if self.closed or self._dragging:
            return
        self._settle()
        if mode is not None:
            self.bg_mode = mode
        flat = self._flat()
        bg_color = bgremove.estimate_background(flat) or self._last_bg_color
        out, used_bg = bgremove.remove_background(
            flat, mode=self.bg_mode, tolerance=self.bg_tolerance, bg_color=bg_color, flood_fn=_gdi_flood)
        if used_bg is not None:
            self._last_bg_color = used_bg
        changed = not (out.mode == self.image.mode and not self.entries and out.tobytes() == self.image.tobytes())
        if changed:
            self._checkpoint()
            self._set_image(out, [])
        if not self.bg_row:
            self.set_tool("bg_color")
        else:
            self._draw_bar()

    def _erase_bg_color_at(self, event):
        """Bấm vào một màu nền trên ảnh: xóa toàn bộ các điểm trùng màu nền đó (hỗ trợ xóa nhiều nền liên tiếp)."""
        if self.closed:
            return
        xy = self._pixel(event)
        self._settle()
        flat = self._flat()
        out, target = bgremove.erase_color_at(flat, xy, tolerance=self.bg_tolerance)
        if target is None:
            return
        self._last_bg_color = target
        self._checkpoint()
        self._set_image(out, [])

    def _erase_bg_at(self, event):
        """Cây đũa xóa nền: bấm vào vùng liền màu nào thì xóa trong suốt vùng đó."""
        if self.closed:
            return
        xy = self._pixel(event)
        self._settle()
        flat = self._flat()
        out, target = bgremove.erase_region_at(flat, xy, tolerance=self.bg_tolerance, flood_fn=_gdi_flood)
        if target is None:
            return
        self._last_bg_color = target
        self._checkpoint()
        self._set_image(out, [])

    def _bg_eraser_radius(self):
        """Bán kính cọ tẩy nền (tính theo điểm ảnh gốc, đổi được qua nút Cỡ nét)."""
        return max(6.0, self.width_base * self.u * 2.2)

    def _draw_bg_erase_preview(self):
        self.canvas.delete("bg_erase")
        pts = self._bg_erase_pts
        if not pts:
            return
        s = self.scale
        r = max(2.0, self._bg_eraser_radius() * s)
        if len(pts) >= 2:
            coords = [v for x, y in pts for v in (x * s, y * s)]
            self.canvas.create_line(*coords, fill="#ffffff", width=r * 2, capstyle="round", joinstyle="round",
                                    stipple="gray50", tags=("overlay", "bg_erase"))
        cx, cy = pts[-1][0] * s, pts[-1][1] * s
        self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r, outline="#202124", width=1,
                                tags=("overlay", "bg_erase"))

    def _cancel_bg_erase(self):
        self._bg_erase_pts = None
        if hasattr(self, "canvas"):
            self.canvas.delete("bg_erase")

    def _bg_erase_release(self):
        pts = self._bg_erase_pts
        self._cancel_bg_erase()
        if not pts or self.closed:
            return
        self._finish_text()
        self._finish_pending()
        self._drop_selection()
        flat = self._flat()
        out = bgremove.erase_brush_stroke(flat, pts, radius=self._bg_eraser_radius())
        self._checkpoint()
        self._set_image(out, [])

    def trim_transparent(self):
        """Cắt sát các viền trong suốt thừa quanh chủ thể sau khi tách nền."""
        if self.closed or self._dragging:
            return
        self._settle()
        flat = self._flat()
        trimmed, _offset = bgremove.trim_transparent(flat)
        if trimmed.size == flat.size:
            return
        self._checkpoint()
        self._set_image(trimmed, [])

    # ---------- đổ màu, hút màu ----------
    def _fill_at(self, event):
        x, y = self._pixel(event)
        region = flood_region(self._flat(), (x, y))
        box = region.getbbox()
        if not box:
            return
        patch = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]), ImageColor.getrgb(self.color)[:3] + (255,))
        patch.putalpha(region.crop(box))
        self._add_shape(Shape("fill", self.color, 0, [(box[0], box[1])], patch=patch))

    def _pick_at(self, event):
        color = "#%02x%02x%02x" % self._flat().getpixel(self._pixel(event))[:3]
        self.pick_palette(color)
        self.set_tool(self.last_draw_tool)

    # ---------- viết chữ ----------
    def _text_press(self, event):
        """Công cụ chữ: bấm vào chữ đã viết thì sửa chữ đó (kéo để dời); bấm chỗ trống thì viết chữ mới."""
        x, y = self._cpos(event)
        entry = self.text_entry_at(x, y)
        if entry is None or entry is not self.editing:
            self._finish_text()
            if entry is None:
                self._new_text(x, y)
                return
            self._begin_edit(entry)
        self._text_drag = [x, y, entry[0].points[0], False]
        self._apply_cursor(MOVE_CURSOR)

    def _new_text(self, cx, cy):
        s, (width, height) = self.scale, self.image.size
        x, y = min(max(cx / s, 0), width), min(max(cy / s, 0), height)
        shape = Shape("text", self.color, 0, [(x, y)], style=dict(self.text_style, u=self.u))
        lay = text_layout(shape, self.image.size)
        shape.points[0] = (x - lay.pad, y - lay.pad - lay.line_h / 2)  # con trỏ nằm đúng chỗ bấm
        entry = [shape, []]
        self.entries.append(entry)
        self.editing, self.edit_before, self.caret = entry, None, 0
        self._render_text(entry)
        self._update_bar()

    def _begin_edit(self, entry):
        before = entry[0]
        entry[0] = copy.deepcopy(before)  # sửa trên bản sao: bản cũ nằm nguyên trong lịch sử hoàn tác
        self.editing, self.edit_before, self.caret = entry, before, len(before.text)
        # thanh công cụ hiện đúng định dạng của chữ đang sửa (như Word)
        self.text_style.update({k: v for k, v in before.style.items() if k in DEFAULT_TEXT_STYLE})
        self.color = before.color
        if self.tool != "text":
            self.set_tool("text")
        self._render_text(entry)
        self._update_bar()

    def _finish_text(self):
        """Chốt chữ đang gõ: ghi vào lịch sử để hoàn tác; chữ rỗng thì bỏ."""
        entry = self.editing
        if entry is None:
            return
        self.editing, self._text_drag, self._text_lay = None, None, None
        self._cancel("caret")
        self._delete_items(self._edit_items)
        self._edit_items = []
        shape, before, self.edit_before = entry[0], self.edit_before, None
        present = any(e is entry for e in self.entries)
        state = (self.image, tuple(before if e is entry else e[0] for e in self.entries
                                   if not (e is entry and before is None)))
        if not shape.text.strip():
            if present:
                self._delete_items(entry[1])
                entry[1] = []
                self.entries = [e for e in self.entries if e is not entry]
                if before is not None:  # xóa hết chữ của một chữ cũ: như tẩy nó (hoàn tác được)
                    self._checkpoint(state)
        elif before is None or before != shape:
            self._checkpoint(state)
        else:  # không đổi gì: giữ đúng hình cũ (lịch sử hoàn tác nhận ra nó)
            entry[0] = before
        if not self.closed:
            self._update_bar()

    def _text_drag_to(self, event):
        drag = self._text_drag
        if self.editing is None:
            return
        x, y = self._cpos(event)
        dx, dy = x - drag[0], y - drag[1]
        if not drag[3] and math.hypot(dx, dy) < MIN_DRAG:
            return
        drag[3] = True
        shape = self.editing[0]
        shape.points[0] = (drag[2][0] + dx / self.scale, drag[2][1] + dy / self.scale)
        lay = text_layout(shape, self.image.size)
        shape.points[0] = (lay.x, lay.y)  # kéo lố ra ngoài: chữ dừng ở mép ảnh
        self._render_text(self.editing)

    def _render_text(self, entry):
        """Vẽ (lại) khối chữ lên canvas, giữ nguyên lớp; chữ đang gõ có khung nét đứt và con trỏ."""
        if self.closed:
            return
        self._render_entry(entry)
        if entry is self.editing:
            lay = text_layout(entry[0], self.image.size)
            self._text_lay = lay
            self._draw_edit_box(lay)
            self._draw_bar()  # cỡ Tự động có thể vừa đổi

    def _caret_xy(self, lay):
        row, col = caret_row_col(self.editing[0].text, self.caret)
        line = lay.lines[row] if row < len(lay.lines) else ""
        return lay.x + lay.pad + lay.font.getlength(line[:col]), lay.y + lay.pad + row * lay.line_h

    def _draw_edit_box(self, lay):
        """Khung nét đứt quanh chữ đang gõ (trắng + tối: thấy được trên mọi nền) và con trỏ nhấp nháy."""
        self._delete_items(self._edit_items)
        c, s, u = self.canvas, self.scale, self.u
        m = 3 * u
        box = ((lay.x - m) * s, (lay.y - m) * s, (lay.x + lay.width + m) * s, (lay.y + lay.height + m) * s)
        cx, cy = self._caret_xy(lay)
        w = max(1, round(max(lay.px / 16, u) * s))
        self._edit_items = [
            c.create_rectangle(*box, outline="#ffffff", width=1, tags="overlay"),
            c.create_rectangle(*box, outline="#202124", width=1, dash=(4, 3), tags="overlay"),
            c.create_line(cx * s, cy * s, cx * s, (cy + lay.line_h) * s, fill=self.editing[0].color, width=w,
                          tags="overlay"),
        ]
        self._caret_on = True
        self._later("caret", 530, self._blink)

    def _blink(self):
        if self.closed or self.editing is None or not self._edit_items:
            return
        self._caret_on = not self._caret_on
        self.canvas.itemconfigure(self._edit_items[-1], state="normal" if self._caret_on else "hidden")
        self._later("caret", 530, self._blink)

    def _caret_at(self, x, y):
        """Đặt con trỏ chữ tại điểm (x, y) trên ảnh hiển thị."""
        lay = self._text_lay or text_layout(self.editing[0], self.image.size)
        x, y = x / self.scale - lay.x - lay.pad, y / self.scale - lay.y - lay.pad
        row = min(max(int(y // lay.line_h), 0), len(lay.lines) - 1)
        line = lay.lines[row]
        edges = [lay.font.getlength(line[:i]) for i in range(len(line) + 1)]
        col = min(range(len(edges)), key=lambda i: abs(edges[i] - x))
        self.caret = caret_index(self.editing[0].text, row, col)
        self._render_text(self.editing)

    def _insert_text(self, chunk):
        shape = self.editing[0]
        shape.text = shape.text[:self.caret] + chunk + shape.text[self.caret:]
        self.caret += len(chunk)
        self._render_text(self.editing)

    def _paste_text(self):
        """Ctrl+V khi đang gõ chữ: dán chữ từ clipboard."""
        if self.editing is None:
            return
        try:
            chunk = self.root.clipboard_get()
        except tk.TclError:
            return
        chunk = chunk.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
        self._insert_text("".join(ch for ch in chunk if ch == "\n" or ord(ch) >= 32))

    def _text_key(self, event):
        """Phím khi đang gõ chữ. Gõ tiếng Việt qua UniKey / bộ gõ Windows đều được (nhận ký tự Unicode)."""
        shape, key = self.editing[0], event.keysym
        text, i = shape.text, self.caret
        row, col = caret_row_col(text, i)
        if key == "BackSpace":
            if i > 0:
                shape.text, self.caret = text[:i - 1] + text[i:], i - 1
        elif key == "Delete":
            shape.text = text[:i] + text[i + 1:]
        elif key == "Left":
            self.caret = max(0, i - 1)
        elif key == "Right":
            self.caret = min(len(text), i + 1)
        elif key in ("Up", "Down"):
            self.caret = caret_index(text, row + (1 if key == "Down" else -1), col)
        elif key == "Home":
            self.caret = caret_index(text, row, 0)
        elif key == "End":
            self.caret = caret_index(text, row, len(text))
        elif key in ("Return", "KP_Enter"):
            self._insert_text("\n")
            return "break"
        elif event.char and ord(event.char[0]) >= 32 and event.char != "\x7f":
            self._insert_text(event.char)
            return "break"
        else:
            return "break"
        self._render_text(self.editing)
        return "break"

    # ---------- chép / lưu / đóng ----------
    def _settle(self):
        """Chốt mọi thứ đang dở (chữ, đường cong, đa giác, vùng chọn) trước khi chép / lưu."""
        self._finish_text()
        self._finish_pending()
        self._deactivate()
        self._cancel_crop()
        self._cancel_bg_erase()
        self._drop_selection()

    def result(self):
        return render(self.image, self.shapes)

    def _dialog(self, ask):
        """Hộp thoại hiện trên cùng: tạm bỏ "luôn trên cùng" của cửa sổ vẽ trong lúc hỏi."""
        self._hide_tip()
        self._dialog_open = True
        self.win.attributes("-topmost", False)
        try:
            return ask()
        finally:
            self._dialog_open = False
            self._outside_pressed = self._mouse_pressed()
            self._outside_ignore_until = time.monotonic() + 0.15
            if not self.closed:
                self.win.attributes("-topmost", True)
                self.win.lift()
                self.win.focus_force()

    def copy(self):
        if self._dragging or self.closed:
            return
        self._settle()
        if not copy_image(self.result(), self.win.winfo_id()):
            self._dialog(lambda: messagebox.showwarning(
                "Chưa chép được ảnh", "Clipboard đang bị phần mềm khác giữ. Hãy thử nhấn Ctrl+C lại.",
                parent=self.win))
            return
        self.copied = True
        if self.on_copied:
            self.on_copied((self.rect[0] + self.rect[2]) // 2, (self.rect[1] + self.rect[3]) // 2)
        self.close()

    def save(self):
        if self._dragging or self.closed:
            return
        self._settle()
        path = self._dialog(lambda: filedialog.asksaveasfilename(
            parent=self.win, title="Lưu ảnh", defaultextension=".png",
            initialfile=time.strftime("Anh chup %Y-%m-%d %H-%M-%S.png"),
            filetypes=[("Ảnh PNG", "*.png"), ("Ảnh JPEG", "*.jpg *.jpeg")]))
        if not path:
            return
        try:
            res = self.result()
            if path.lower().endswith((".jpg", ".jpeg")):
                bgremove.opaque_rgb(res).save(path, quality=92)
            else:
                res.save(path)
        except (OSError, ValueError) as e:
            reason = str(e)
            self._dialog(lambda: messagebox.showerror("Không lưu được ảnh", reason, parent=self.win))
            return
        self.copied = True

    def _escape(self):
        if self.editing is not None:  # đang gõ chữ: Esc là xong chữ đó
            self._finish_text()
            return
        if self.current is not None:  # đang kéo dở: bỏ hình đó; đường cong / đa giác đang chờ: chốt
            if self._down:
                self._down = False
                self._cancel_current()
            else:
                self._finish_pending()
            return
        if self.active is not None:  # hình vừa vẽ còn tay nắm: Esc chốt hình đó (như Paint)
            self._deactivate()
            return
        if self._crop_from is not None:
            self._cancel_crop()
            return
        if self.sel is not None:
            self._drop_selection()
            return
        if self.bg_row:  # đang mở thanh tách nền: Esc đóng thanh tách nền trước
            self.set_tool(self.last_draw_tool)
            return
        self.close(ask=False)  # Esc: thoát ngay, không hỏi

    def close(self, ask=True):
        """Đóng cửa sổ vẽ. ask: ảnh đã vẽ mà chưa chép / lưu thì hỏi lại (nút Đóng); Esc thì không hỏi."""
        if self.closed:
            return
        self._finish_text()
        if ask and not self.copied and not self._dialog(lambda: messagebox.askyesno(
                "Đóng ảnh đã vẽ?", "Ảnh đã vẽ chưa được chép hoặc lưu. Đóng và bỏ ảnh này?",
                icon="warning", default="no", parent=self.win)):
            return
        self.closed = True
        _open_editors.discard(self)
        for name in list(self._jobs):
            self._cancel(name)
        if self._tip is not None:
            self._tip.destroy()
        self._photos.clear()
        self._sprites.clear()
        self._icons.clear()
        self.win.destroy()


def toast(root, text, x, y, duration=1600):
    """Dòng báo nhỏ giữa vị trí (x, y), tự mờ dần rồi biến mất."""
    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.configure(bg=BAR_BG)
    tk.Label(win, text=text, bg=BAR_BG, fg="#ffffff", font=(UI_FONT, 11), padx=16, pady=8).pack()
    win.update_idletasks()
    win.geometry(f"+{x - win.winfo_reqwidth() // 2}+{y - win.winfo_reqheight() // 2}")
    _round_corners(win)
    jobs = _open_toasts[win] = []

    def fade(alpha):
        jobs.clear()
        if alpha <= 0:
            _drop_toast(win, jobs)
            return
        win.attributes("-alpha", alpha)
        jobs.append(win.after(40, lambda: fade(round(alpha - 0.1, 2))))

    jobs.append(win.after(duration, lambda: fade(1.0)))
    return win
