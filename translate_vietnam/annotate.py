"""Chụp màn hình và vẽ lên ảnh: khung chữ nhật, hình tròn, đường thẳng, mũi tên, bút vẽ tự do, viết chữ, tẩy.

Kéo chọn vùng màn hình (như khi dịch vùng), ảnh nằm yên đúng chỗ vừa chụp, không viền; đưa chuột vào
ảnh thì thanh công cụ nổi hiện lên (rê ra thì ẩn). Cục tẩy: bấm vào nét vẽ nào thì xóa nét đó. Viết chữ:
bấm vào ảnh rồi gõ, chọn font, cỡ chữ (Tự động: vừa khung hình), đậm, nghiêng, gạch chân, nền. Vẽ xong
nhấn Ctrl+C: ảnh đã vẽ vào clipboard, cửa sổ đóng, chỉ việc Ctrl+V vào Zalo, email, Word...
Không cần chụp rồi mở Paint. Mọi hàm giao diện chạy trên luồng giao diện (tkinter).
"""
import copy
import ctypes
import functools
import io
import math
import os
import time
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes
from dataclasses import dataclass, field
from tkinter import filedialog, messagebox

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont, ImageGrab, ImageTk

from . import cursors, selection

# (mã, chú thích, phím chọn nhanh)
TOOLS = (
    ("rect", "Khung chữ nhật", "r"),
    ("ellipse", "Hình tròn, elip", "o"),
    ("line", "Đường thẳng", "l"),
    ("arrow", "Mũi tên", "a"),
    ("pen", "Bút vẽ tự do", "p"),
    ("text", "Viết chữ: bấm vào ảnh rồi gõ; bấm vào chữ đã viết để sửa, kéo để dời", "t"),
    ("eraser", "Tẩy: bấm vào nét vẽ để xóa nét đó", "e"),
    ("move", "Di chuyển ảnh, hoặc kéo bằng chuột phải", "v"),
)
COLORS = ("#e53935", "#fbc02d", "#43a047", "#1e88e5", "#000000", "#ffffff")
COLOR_NAMES = ("Đỏ", "Vàng", "Xanh lá", "Xanh dương", "Đen", "Trắng")
WIDTHS = (("Mảnh", 2), ("Vừa", 4), ("Đậm", 7))  # điểm ảnh ở 100% (96 DPI)
DEFAULT_TOOL, DEFAULT_COLOR, DEFAULT_WIDTH = "rect", COLORS[0], WIDTHS[1][1]
MIN_DRAG = 3  # điểm ảnh: kéo ngắn hơn coi như bấm nhầm, không vẽ
SHIFT_MASK = 0x0001
ERASE_RADIUS = 6  # điểm ảnh: tẩy bấm gần nét vẽ chừng này là trúng
ERASER_CURSOR = "dotbox"
MOVE_CURSOR = "fleur"
BORDER = "#ffffff"  # viền mảnh quanh ảnh đã cắt
BACKDROP_TINT, BACKDROP_DIM = "#0b0f14", 0.4  # nền kính mờ: làm tối chừng này
# Thanh công cụ (là thanh tiêu đề của cửa sổ vẽ), nền tối
STAGE_PAD = 16  # ảnh nhỏ: cách trên dưới chừng này, phần thừa là kính mờ
BAR_H = 44  # mỗi hàng; công cụ chữ có thêm hàng định dạng thứ hai
BAR_BG, BAR_EDGE, BAR_FG, FIELD_BG = "#202124", "#3c4043", "#e8eaed", "#2d2e31"
HOVER_BG, SELECTED_BG, ACCENT_FG = "#3c4043", "#394a66", "#8ab4f8"
COPY_BG, COPY_HOVER, CLOSE_HOVER, TIP_BG = "#1a73e8", "#1b66c9", "#c42b1c", "#3c4043"
UI_FONT = "Segoe UI"
COPY_TEXT = "Sao chép"
# Biểu tượng của Windows (Segoe Fluent Icons / MDL2); máy không có font đó thì dùng ký tự thường.
_ICON_FONTS = ("Segoe Fluent Icons", "Segoe MDL2 Assets")
_FLUENT = {"pen": "", "eraser": "", "undo": "", "save": "", "close": "",
           "copy": "", "chevron": ""}
_PLAIN = {"pen": "✎", "eraser": "⌫", "undo": "↶", "save": "⤓", "close": "✕", "copy": "⧉", "chevron": "▾"}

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
TEXT_CURSOR = "xterm"
TEXT_HINT = "Enter: xuống dòng  ·  Esc: xong"
ICON_FONT, GLYPHS = "Segoe UI Symbol", dict(_PLAIN)


def _pick_icons(root):
    global ICON_FONT, GLYPHS
    families = set(tkfont.families(root))
    font = next((f for f in _ICON_FONTS if f in families), None)
    if font:
        ICON_FONT, GLYPHS = font, dict(_FLUENT)


@dataclass
class Shape:
    kind: str  # một trong TOOLS
    color: str
    width: float  # điểm ảnh của ảnh chụp
    points: list = field(default_factory=list)  # tọa độ trên ảnh chụp; hình thường có 2 điểm, bút có nhiều
    text: str = ""  # chữ: nội dung (\n là xuống dòng); points[0] là góc trên trái
    style: dict = field(default_factory=dict)  # chữ: font, auto, pt, bold, italic, underline, strike, bg, u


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
    """Giữ Shift: khung / elip thành hình vuông / tròn đều, đường thẳng / mũi tên bám góc 45°."""
    (x0, y0), (x1, y1) = start, end
    dx, dy = x1 - x0, y1 - y0
    if kind in ("rect", "ellipse"):
        side = max(abs(dx), abs(dy))
        return x0 + math.copysign(side, dx or 1), y0 + math.copysign(side, dy or 1)
    if kind in ("line", "arrow"):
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
    xs = [p[0] for p in shape.points]
    ys = [p[1] for p in shape.points]
    return max(xs) - min(xs) < MIN_DRAG and max(ys) - min(ys) < MIN_DRAG


def _box(points):
    (x0, y0), (x1, y1) = points[0], points[-1]
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def _draw(draw, shape, k):
    """Vẽ một hình lên ImageDraw, phóng k lần (vẽ to rồi thu nhỏ cho nét mịn, không răng cưa)."""
    w = max(1, round(shape.width * k))
    points = [(x * k, y * k) for x, y in shape.points]
    color = shape.color

    def dot(point):
        r = w / 2
        draw.ellipse((point[0] - r, point[1] - r, point[0] + r, point[1] + r), fill=color)

    if shape.kind in ("rect", "ellipse"):
        left, top, right, bottom = _box(points)
        half = w / 2  # nét nằm giữa đường biên, giống lúc xem trên màn hình
        box = (left - half, top - half, right + half, bottom + half)
        if shape.kind == "rect":
            draw.rectangle(box, outline=color, width=w)
        else:
            draw.ellipse(box, outline=color, width=w)
    elif shape.kind == "line":
        draw.line(points[:1] + points[-1:], fill=color, width=w)
        dot(points[0])
        dot(points[-1])
    elif shape.kind == "arrow":
        shaft_end, head = arrow_geometry(points[0], points[-1], w)
        draw.line([points[0], shaft_end], fill=color, width=w)
        dot(points[0])
        draw.polygon(head, fill=color)
    elif shape.kind == "pen":
        if len(points) > 1:
            draw.line(points, fill=color, width=w, joint="curve")
        dot(points[0])
        dot(points[-1])


def supersample(size):
    """Hệ số vẽ phóng to: ảnh càng lớn càng phóng ít để không tốn bộ nhớ."""
    pixels = size[0] * size[1]
    return next((k for k in (4, 3, 2) if pixels * k * k <= 24_000_000), 1)


def render(image, shapes):
    """Ảnh chụp + các hình đã vẽ -> ảnh RGB mới, nét vẽ mịn."""
    base = image.convert("RGBA")
    if not shapes:
        return base.convert("RGB")
    k = supersample(base.size)
    layer = draw = None

    def flush():  # nét vẽ gom lại từ trước tới giờ: thu nhỏ rồi dán lên ảnh
        nonlocal base, layer, draw
        if layer is not None:
            if k > 1:
                layer = layer.resize(base.size, Image.Resampling.LANCZOS)
            base = Image.alpha_composite(base, layer)
            layer = draw = None

    for shape in shapes:
        if shape.kind == "text":  # chữ dán đúng thứ tự: nét vẽ sau chữ vẫn đè lên chữ
            if not shape.text:
                continue
            flush()
            lay = text_layout(shape, base.size)
            base.alpha_composite(text_sprite(shape, lay), (max(0, round(lay.x)), max(0, round(lay.y))))
            continue
        if layer is None:
            layer = Image.new("RGBA", (base.width * k, base.height * k), (0, 0, 0, 0))
            draw = ImageDraw.Draw(layer)
        _draw(draw, shape, k)
    flush()
    return base.convert("RGB")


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
    image.convert("RGB").save(buffer, "BMP")
    return buffer.getvalue()[14:]


def png_bytes(image):
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, "PNG")
    return buffer.getvalue()


def copy_image(image, hwnd=None, attempts=10):
    """Đặt ảnh vào clipboard (dạng DIB và PNG). Trả về False nếu app khác đang giữ clipboard."""
    formats = [(CF_DIB, dib_bytes(image)), (user32.RegisterClipboardFormatW("PNG"), png_bytes(image))]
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


class Editor:
    """Một ảnh chụp đang vẽ, trong một cửa sổ gọn như cửa sổ thường: thanh công cụ ở trên cùng là thanh tiêu
    đề (giữ chuột ở chỗ trống trên thanh rồi kéo để dời cửa sổ), ảnh nằm bên dưới. Ảnh nhỏ hơn thanh công cụ:
    phần thừa xung quanh là kính mờ (thấy lờ mờ phía sau), ảnh có viền mảnh; ảnh lớn thì lấp kín, không có
    kính mờ. Không phủ mờ cả màn hình: các app khác vẫn dùng bình thường. Ảnh nằm đúng chỗ vừa chụp nếu đủ chỗ.

    screen: (ảnh toàn màn hình, (x, y) góc trên trái) làm kính mờ; None: tự chụp màn hình."""

    def __init__(self, root, image, box, window_icon=None, on_copied=None, screen=None):
        _pick_icons(root)
        self.root, self.image, self.box = root, image.convert("RGB"), box
        self.on_copied = on_copied  # hàm(x, y): vừa chép ảnh, (x, y) là giữa ảnh (để hiện thông báo)
        self.u = max(1.0, root.winfo_fpixels("1i") / 96)  # điểm ảnh cho mỗi đơn vị giao diện ở 100%
        self.tool, self.color, self.width_base = DEFAULT_TOOL, DEFAULT_COLOR, DEFAULT_WIDTH
        self.entries = []  # [hình, các id trên canvas] theo thứ tự vẽ
        self.history = []  # ("add", entry), ("erase", vị trí, entry), ("edit", entry, chữ cũ): để hoàn tác
        self.current, self.current_items = None, []
        self.erasing = False
        self.copied = True  # chưa vẽ gì: đóng không cần hỏi
        self.closed = False
        self.hover = None
        self._jobs = {}
        self._tip = None
        self._move_from = None
        self._bar_pressed = None
        self.border = max(1, round(self.u))
        # chữ
        self.fonts = available_fonts() or list(TEXT_FONTS)
        self.text_style = dict(DEFAULT_TEXT_STYLE)
        if self.text_style["font"] not in self.fonts:
            self.text_style["font"] = self.fonts[0]
        self.last_draw_tool = DEFAULT_TOOL  # chọn màu / nét khi đang tẩy, chữ: quay về công cụ vẽ này
        self.editing = None  # entry chữ đang gõ
        self.edit_before = None  # bản sao chữ trước khi sửa (None: chữ mới)
        self.caret = 0
        self._caret_on = True
        self._edit_items = []
        self._text_drag = None  # [x, y bắt đầu, góc chữ lúc bắt đầu, đã kéo chưa]
        self._text_lay = None  # bố cục chữ đang gõ (để hiện cỡ Tự động trên thanh công cụ)
        self._photos = {}  # id ảnh chữ trên canvas -> PhotoImage (giữ để không bị dọn)
        self._menu_open = False

        self.bar_font = tkfont.Font(root=root, family=UI_FONT, size=9, weight="bold")
        self.field_font = tkfont.Font(root=root, family=UI_FONT, size=9)
        self.stage_size = (0, 0)
        self.layout = self._layout()
        self.bar_size = self._bar_dims(self.layout)
        left, top, right, bottom = box
        self.work = selection.work_area((left + right) // 2, (top + bottom) // 2)
        wl, wt, wr, wb = self.work
        b = self.border
        # ảnh lớn hơn màn hình thì thu nhỏ khi hiển thị, chừa chỗ cho thanh công cụ hai hàng
        room = (wr - wl - 2 * b - 16, wb - wt - round(2 * BAR_H * self.u) - 2 * b - 16)
        self.scale = fit_scale(self.image.size, room)
        shown = self.image
        if self.scale < 1:
            shown = self.image.resize((max(1, round(self.image.width * self.scale)),
                                       max(1, round(self.image.height * self.scale))), Image.Resampling.LANCZOS)
        self._grab_screen(screen)
        self._build_window(shown)
        if self.scale < 1:
            self.move_to(wl + (wr - wl - shown.width) // 2, wt + (wb - wt - shown.height) // 2, fit=True)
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

    def _build_window(self, shown):
        u, b = self.u, self.border
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=BAR_EDGE)  # viền mảnh quanh cửa sổ
        self.win = win
        stage_w, stage_h, ix, iy, glass = stage_layout(shown.size, self.bar_size[0], round(STAGE_PAD * u))
        self.stage_size, self.image_at, self.glass = (stage_w, stage_h), (ix, iy), glass
        self.bar_size = self._bar_dims(self.layout)
        # thanh tiêu đề = thanh công cụ
        self.bar = tk.Canvas(win, width=self.bar_size[0], height=self.bar_size[1], bg=BAR_BG, highlightthickness=0,
                             bd=0)
        self.bar.pack(padx=b, pady=(b, 0))
        self.bar.bind("<Motion>", self._bar_motion)
        self.bar.bind("<Leave>", lambda e: self._set_hover(None))
        self.bar.bind("<ButtonPress-1>", self._bar_press)
        self.bar.bind("<B1-Motion>", self._bar_drag)
        self.bar.bind("<ButtonRelease-1>", self._bar_release)
        # vùng ảnh: nền kính mờ (ảnh nhỏ) + ảnh ở giữa
        self.stage = tk.Canvas(win, width=stage_w, height=stage_h, bg=BAR_BG, highlightthickness=0, bd=0)
        self.stage.pack(padx=b, pady=(0, b))
        self.glass_item = self.stage.create_image(0, 0, anchor="nw")
        for button in ("1", "3"):  # kéo phần kính mờ: dời cửa sổ
            self.stage.bind(f"<ButtonPress-{button}>", self._move_start)
            self.stage.bind(f"<B{button}-Motion>", self._move_drag)
            self.stage.bind(f"<ButtonRelease-{button}>", self._move_end)
        frame_b = b if glass else 0  # viền mảnh quanh ảnh khi có kính mờ: biết rõ ảnh đã cắt
        frame = tk.Frame(self.stage, bg=BORDER, bd=0, highlightthickness=0)
        self.photo = ImageTk.PhotoImage(shown, master=win)
        self.canvas = tk.Canvas(frame, width=shown.width, height=shown.height, highlightthickness=0, bd=0)
        self.draw_cursor = cursors.crosshair(self.u)  # chữ thập trắng viền đen: thấy rõ trên mọi ảnh
        try:
            self.canvas.configure(cursor=self.draw_cursor)
        except tk.TclError:
            self.draw_cursor = cursors.FALLBACK
            self.canvas.configure(cursor=self.draw_cursor)
        self.canvas.pack(padx=frame_b, pady=frame_b)
        self.stage.create_window(ix - frame_b, iy - frame_b, window=frame, anchor="nw")
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<Double-Button-1>", self._double)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Motion>", self._motion)
        self.canvas.bind("<ButtonPress-3>", self._move_start)  # chuột phải: kéo ảnh đi chỗ khác
        self.canvas.bind("<B3-Motion>", self._move_drag)
        self.canvas.bind("<ButtonRelease-3>", self._move_end)
        self._bind_keys(win)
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
        width, height = self.canvas.winfo_reqwidth(), self.canvas.winfo_reqheight()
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

    def _bind_keys(self, win):
        for sequence, handler in (("<Control-c>", self.copy), ("<Control-C>", self.copy),
                                  ("<Control-z>", self.undo), ("<Control-Z>", self.undo),
                                  ("<Control-s>", self.save), ("<Control-S>", self.save),
                                  ("<Control-v>", self._paste_text), ("<Control-V>", self._paste_text),
                                  ("<Control-b>", lambda: self._toggle_style("bold")),
                                  ("<Control-B>", lambda: self._toggle_style("bold")),
                                  ("<Control-i>", lambda: self._toggle_style("italic")),
                                  ("<Control-I>", lambda: self._toggle_style("italic")),
                                  ("<Control-u>", lambda: self._toggle_style("underline")),
                                  ("<Control-U>", lambda: self._toggle_style("underline")),
                                  ("<Control-Return>", self._finish_text),
                                  ("<Escape>", self._escape)):
            win.bind(sequence, lambda e, h=handler: h())
        win.bind("<Key>", self._on_key)

    @property
    def text_row(self):
        """Hàng định dạng chữ (font, cỡ, đậm, nghiêng...) hiện khi đang dùng công cụ chữ."""
        return self.tool == "text" or self.editing is not None

    def _bar_dims(self, layout):
        """Cỡ thanh công cụ: rộng ít nhất bằng các nút (và bằng vùng ảnh), cao một hoặc hai hàng."""
        rows = 2 if any(item["y0"] > 0 for item in layout) else 1
        width = max(round(max(item["x1"] for item in layout) + 6 * self.u), self.stage_size[0])
        return width, round(rows * BAR_H * self.u)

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

    def _layout(self):
        """Vị trí các nút trên thanh công cụ: danh sách {key, x0, x1, y0, y1, tip, action}."""
        u, items, x, y0 = self.u, [], 6 * self.u, 0

        def add(key, size, tip, action):
            nonlocal x
            items.append({"key": key, "x0": x, "x1": x + size * u, "y0": y0, "y1": y0 + BAR_H * u,
                          "tip": tip, "action": action})
            x += (size + 2) * u

        def separator():
            nonlocal x
            items.append({"key": ("sep",), "x0": x + 3 * u, "x1": x + 4 * u, "y0": y0, "y1": y0 + BAR_H * u,
                          "tip": "", "action": None})
            x += 9 * u

        for kind, tip, letter in TOOLS:
            add(("tool", kind), 32, f"{tip} ({letter.upper()})", lambda k=kind: self.set_tool(k))
        separator()
        for index, (color, name) in enumerate(zip(COLORS, COLOR_NAMES)):
            add(("color", color), 24, f"Màu {name.lower()} ({index + 1})", lambda c=color: self.set_color(c))
        separator()
        for name, base in WIDTHS:
            add(("width", base), 30, f"Nét {name.lower()}", lambda b=base: self.set_width(b))
        separator()
        add(("undo",), 32, "Hoàn tác (Ctrl+Z)", self.undo)
        separator()
        text_w = self.bar_font.measure(COPY_TEXT) / u
        add(("copy",), text_w + 42, "Chép ảnh rồi dán (Ctrl+V) vào Zalo, email… (Ctrl+C)", self.copy)
        add(("save",), 32, "Lưu ảnh ra file (Ctrl+S)", self.save)
        add(("close",), 32, "Đóng (Esc)", self.close)
        if self.text_row:
            x, y0 = 6 * u, BAR_H * u
            add(("font",), 150, "Phông chữ", lambda: self._popup("font"))
            add(("size",), 104, "Cỡ chữ (Tự động: vừa đủ đọc trong khung hình)", lambda: self._popup("size"))
            separator()
            for name, tip in (("bold", "In đậm (Ctrl+B)"), ("italic", "In nghiêng (Ctrl+I)"),
                              ("underline", "Gạch chân (Ctrl+U)"), ("strike", "Gạch ngang chữ"),
                              ("bg", "Nền sau chữ: dễ đọc trên ảnh nhiều chi tiết")):
                add(("style", name), 32, tip, lambda n=name: self._toggle_style(n))
            separator()
            items.append({"key": ("hint",), "x0": x, "x1": x + self.field_font.measure(TEXT_HINT), "y0": y0,
                          "y1": y0 + BAR_H * u, "tip": "", "action": None})
        return items

    # ---------- vẽ thanh công cụ ----------
    def _draw_bar(self):
        c, u = self.bar, self.u
        c.delete("all")
        if self.bar_size[1] > BAR_H * u * 1.5:  # đường chia giữa hai hàng
            c.create_line(6 * u, BAR_H * u, self.bar_size[0] - 6 * u, BAR_H * u, fill=BAR_EDGE)
        for item in self.layout:
            key, x0, x1 = item["key"], item["x0"], item["x1"]
            top, bottom = item["y0"] + 4 * u, item["y1"] - 4 * u
            cx, cy = (x0 + x1) / 2, (item["y0"] + item["y1"]) / 2
            hover = key == self.hover
            kind = key[0]
            if kind in ("font", "size"):
                _round_rect(c, x0, top + 2 * u, x1, bottom - 2 * u, 5 * u, fill=HOVER_BG if hover else FIELD_BG,
                            outline=BAR_EDGE)
                if kind == "font":
                    label, font = self.text_style["font"], (self.text_style["font"], 10)
                else:
                    label, font = self._size_label(), self.field_font
                c.create_text(x0 + 9 * u, cy, text=label, font=font, fill=BAR_FG, anchor="w")
                c.create_text(x1 - 11 * u, cy, text=GLYPHS["chevron"], font=(ICON_FONT, 8), fill=BAR_FG)
            elif kind == "style":
                selected = bool(self.text_style.get(key[1]))
                if selected or hover:
                    _round_rect(c, x0, top, x1, bottom, 6 * u, fill=SELECTED_BG if selected else HOVER_BG)
                color = ACCENT_FG if selected else BAR_FG
                if key[1] == "bg":
                    _round_rect(c, cx - 8 * u, cy - 7 * u, cx + 8 * u, cy + 7 * u, 3 * u, fill=color)
                    c.create_text(cx, cy, text="A", font=(UI_FONT, 9, "bold"), fill=BAR_BG)
                else:
                    letter, style = {"bold": ("B", "bold"), "italic": ("I", "italic"),
                                     "underline": ("U", "underline"), "strike": ("S", "overstrike")}[key[1]]
                    c.create_text(cx, cy, text=letter, font=(UI_FONT, 12, style), fill=color)
            elif kind == "hint":
                c.create_text(x0, cy, text=TEXT_HINT, font=self.field_font, fill="#9aa0a6", anchor="w")
            elif kind == "sep":
                c.create_line(cx, top + 4 * u, cx, bottom - 4 * u, fill=BAR_EDGE, width=max(1, round(u)))
            elif kind == "tool":
                selected = key[1] == self.tool
                if selected or hover:
                    _round_rect(c, x0, top, x1, bottom, 6 * u, fill=SELECTED_BG if selected else HOVER_BG)
                self._icon(key[1], cx, cy, ACCENT_FG if selected else BAR_FG)
            elif kind == "color":
                r = 7 * u
                if key[1] == self.color:
                    c.create_oval(cx - r - 3.5 * u, cy - r - 3.5 * u, cx + r + 3.5 * u, cy + r + 3.5 * u,
                                  outline=ACCENT_FG, width=max(1, round(2 * u)))
                elif hover:
                    c.create_oval(cx - r - 3.5 * u, cy - r - 3.5 * u, cx + r + 3.5 * u, cy + r + 3.5 * u,
                                  outline=HOVER_BG, width=max(1, round(2 * u)))
                c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=key[1], outline="#80868b")
            elif kind == "width":
                selected = key[1] == self.width_base
                if selected or hover:
                    _round_rect(c, x0, top, x1, bottom, 6 * u, fill=SELECTED_BG if selected else HOVER_BG)
                c.create_line(cx - 8 * u, cy, cx + 8 * u, cy, width=max(1, round(key[1] * u)), capstyle="round",
                              fill=ACCENT_FG if selected else BAR_FG)
            elif kind == "copy":
                _round_rect(c, x0, top + u, x1, bottom - u, 6 * u, fill=COPY_HOVER if hover else COPY_BG)
                c.create_text(x0 + 15 * u, cy, text=GLYPHS["copy"], font=(ICON_FONT, 10), fill="#ffffff")
                c.create_text(x0 + 27 * u, cy, text=COPY_TEXT, font=self.bar_font, fill="#ffffff", anchor="w")
            else:
                if hover:
                    _round_rect(c, x0, top, x1, bottom, 6 * u, fill=CLOSE_HOVER if kind == "close" else HOVER_BG)
                self._icon(kind, cx, cy, "#ffffff" if hover and kind == "close" else BAR_FG)

    def _icon(self, kind, cx, cy, color):
        c, u = self.bar, self.u
        s, w = 7 * u, max(1, round(1.7 * u))
        if kind == "rect":
            c.create_rectangle(cx - s, cy - s * 0.72, cx + s, cy + s * 0.72, outline=color, width=w)
        elif kind == "ellipse":
            c.create_oval(cx - s * 0.95, cy - s * 0.95, cx + s * 0.95, cy + s * 0.95, outline=color, width=w)
        elif kind == "line":
            c.create_line(cx - s, cy + s * 0.8, cx + s, cy - s * 0.8, fill=color, width=w, capstyle="round")
        elif kind == "arrow":
            c.create_line(cx - s, cy + s * 0.8, cx + s, cy - s * 0.8, fill=color, width=w,
                          arrow="last", arrowshape=(6 * u, 7 * u, 3 * u))
        elif kind == "text":
            c.create_text(cx, cy, text="T", font=("Times New Roman", 15, "bold"), fill=color)
        elif kind == "move":  # bốn mũi tên
            shape = (4 * u, 4.5 * u, 2.2 * u)
            c.create_line(cx - s * 1.05, cy, cx + s * 1.05, cy, fill=color, width=w, arrow="both", arrowshape=shape)
            c.create_line(cx, cy - s * 1.05, cx, cy + s * 1.05, fill=color, width=w, arrow="both", arrowshape=shape)
        else:
            c.create_text(cx, cy, text=GLYPHS[kind], font=(ICON_FONT, 12), fill=color)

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

    def _popup(self, which):
        """Danh sách chọn font / cỡ chữ, mở ngay dưới ô tương ứng trên thanh công cụ."""
        item = next(i for i in self.layout if i["key"] == (which,))
        if getattr(self, "_menu", None) is not None:
            self._menu.destroy()
        menu = tk.Menu(self.win, tearoff=0, bg=FIELD_BG, fg=BAR_FG, activebackground=SELECTED_BG,
                       activeforeground="#ffffff", selectcolor=ACCENT_FG, bd=0, relief="flat")
        var = tk.StringVar(master=menu)
        if which == "font":
            var.set(self.text_style["font"])
            for family in self.fonts:
                menu.add_radiobutton(label=family, font=(family, 11), variable=var, value=family,
                                     command=lambda f=family: self.set_text_style(font=f))
        else:
            var.set("auto" if self.text_style["auto"] else str(self.text_style["pt"]))
            menu.add_radiobutton(label="Tự động (vừa khung hình)", font=(UI_FONT, 10), variable=var, value="auto",
                                 command=lambda: self.set_text_style(auto=True))
            menu.add_separator()
            for pt in TEXT_SIZES:
                menu.add_radiobutton(label=f"{pt} pt", font=(UI_FONT, 10), variable=var, value=str(pt),
                                     command=lambda p=pt: self.set_text_style(auto=False, pt=p))
        self._menu_open = True
        try:
            menu.tk_popup(round(self.bar_pos[0] + item["x0"]), round(self.bar_pos[1] + item["y1"] - 4 * self.u))
        finally:
            menu.grab_release()
            self._menu_open = False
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
        if item["y0"] > 0 or y < self.work[1]:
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
    def show(self):
        win = self.win
        win.deiconify()
        self._place_window(*self.win_pos)  # dời / đặt cỡ lại sau khi hiện (Windows có thể bỏ lệnh lúc ẩn)
        win.update_idletasks()
        _round_corners(win)
        win.lift()
        win.focus_force()
        self.canvas.focus_set()

    # ---------- lựa chọn ----------
    def set_tool(self, kind):
        if kind != "text":
            self._finish_text()
        if kind not in ("eraser", "move", "text"):
            self.last_draw_tool = kind
        self.tool = kind
        self.canvas.configure(cursor={"eraser": ERASER_CURSOR, "move": MOVE_CURSOR,
                                      "text": TEXT_CURSOR}.get(kind, self.draw_cursor))
        self._update_bar()

    def set_color(self, color):
        """Đổi màu; đang gõ chữ thì đổi màu chữ đó luôn."""
        self.color = color
        if self.editing is not None:
            self.editing[0].color = color
            self._render_text(self.editing)
        if self.tool in ("eraser", "move"):
            self.set_tool(self.last_draw_tool)
        self._draw_bar()

    def set_width(self, base):
        self.width_base = base
        if self.tool in ("eraser", "move", "text"):
            self.set_tool(self.last_draw_tool)
        self._draw_bar()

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
        if event.state & 0x0004:  # đang giữ Ctrl: đã có phím riêng
            return
        key = (event.char or "").lower()
        for kind, _, letter in TOOLS:
            if key == letter:
                self.set_tool(kind)
                return
        if key and key in "123456":
            self.set_color(COLORS[int(key) - 1])

    # ---------- vẽ và tẩy ----------
    def _to_image(self, event):
        return clamp_point((event.x / self.scale, event.y / self.scale), self.image.size,
                           self.width_base * self.u / 2)

    # ---------- di chuyển ảnh ----------
    def _move_start(self, event):
        """Bắt đầu dời cửa sổ: chuột phải trên ảnh, công cụ Di chuyển, chỗ trống thanh tiêu đề, phần kính mờ."""
        self.canvas.focus_set()
        self._move_from = (event.x_root, event.y_root, self.rect[0], self.rect[1])
        self.canvas.configure(cursor=MOVE_CURSOR)

    def _move_drag(self, event):
        if self._move_from is None:
            return
        sx, sy, x0, y0 = self._move_from
        self.move_to(x0 + event.x_root - sx, y0 + event.y_root - sy)

    def _move_end(self, _event):
        self._move_from = None
        self.set_tool(self.tool)  # trả lại con trỏ của công cụ đang chọn

    def move_to(self, x, y, fit=False):
        """Dời cửa sổ cho góc trên trái của ảnh nằm tại (x, y) (fit: cửa sổ lọt hẳn trong màn hình)."""
        b, (ix, iy) = self.border, self.image_at
        self._place_window(round(x) - b - ix, round(y) - b - self.bar_size[1] - iy, fit)

    def _press(self, event):
        self.canvas.focus_set()
        if self.tool == "move":
            self._move_start(event)
            return
        if self.tool == "eraser":
            self.erasing = True
            self._erase_at(event.x, event.y)
            return
        if self.tool == "text":
            self._text_press(event)
            return
        point = self._to_image(event)
        self.current = Shape(self.tool, self.color, self.width_base * self.u, [point, point])
        self._redraw_current()

    def _drag(self, event):
        if self._move_from is not None:
            self._move_drag(event)
            return
        if self.erasing:
            self._erase_at(event.x, event.y)
            return
        if self._text_drag is not None:
            self._text_drag_to(event)
            return
        shape = self.current
        if shape is None:
            return
        point = self._to_image(event)
        if shape.kind == "pen":
            last = shape.points[-1]
            if math.hypot(point[0] - last[0], point[1] - last[1]) * self.scale < 1.5:
                return
            shape.points.append(point)
        else:
            if event.state & SHIFT_MASK:
                point = clamp_point(constrain(shape.kind, shape.points[0], point), self.image.size, shape.width / 2)
            shape.points[-1] = point
        self._redraw_current()

    def _release(self, event):
        if self._move_from is not None:
            self._move_end(event)
            return
        if self.erasing:
            self.erasing = False
            return
        if self._text_drag is not None:
            drag, self._text_drag = self._text_drag, None
            if not drag[3] and self.editing is not None:  # bấm (không kéo) vào chữ: đặt con trỏ tại đó
                self._caret_at(event.x, event.y)
            return
        shape, self.current = self.current, None
        if shape is None:
            return
        if is_tiny(shape):
            for item in self.current_items:
                self.canvas.delete(item)
        else:
            entry = [shape, self.current_items]
            self.entries.append(entry)
            self.history.append(("add", entry))
            self.copied = False
        self.current_items = []

    def _motion(self, event):
        """Đang cầm tẩy: con trỏ thành bàn tay khi nằm trên một nét vẽ (bấm là xóa nét đó).
        Công cụ chữ: trên chữ đã viết thì con trỏ bốn mũi tên (bấm để sửa, kéo để dời)."""
        if self.tool == "eraser":
            self.canvas.configure(cursor="hand2" if self.entry_at(event.x, event.y) else ERASER_CURSOR)
        elif self.tool == "text" and self._text_drag is None:
            self.canvas.configure(cursor=MOVE_CURSOR if self.text_entry_at(event.x, event.y) else TEXT_CURSOR)

    def entry_at(self, x, y, kinds=None):
        """Nét vẽ nằm trên cùng tại điểm (x, y) trên canvas, hoặc None. Bấm trong lòng khung / vòng tròn
        không tính: phải bấm trúng nét (chữ thì bấm vào đâu trong khối chữ cũng được)."""
        r = ERASE_RADIUS * self.u
        hits = set(self.canvas.find_overlapping(x - r, y - r, x + r, y + r))
        for entry in reversed(self.entries):
            if (kinds is None or entry[0].kind in kinds) and hits.intersection(entry[1]):
                return entry
        return None

    def text_entry_at(self, x, y):
        return self.entry_at(x, y, ("text",))

    def _delete_items(self, items):
        for item in items:
            self.canvas.delete(item)
            self._photos.pop(item, None)

    def _erase_at(self, x, y):
        entry = self.entry_at(x, y)
        if entry is None:
            return
        index = self.entries.index(entry)
        self._delete_items(entry[1])
        del self.entries[index]
        self.history.append(("erase", index, entry))
        self.copied = False
        self.canvas.configure(cursor=ERASER_CURSOR)

    def _redraw_current(self):
        for item in self.current_items:
            self.canvas.delete(item)
        self.current_items = self._canvas_items(self.current)

    def _canvas_items(self, shape):
        """Vẽ hình lên canvas (tọa độ hiển thị) để xem trước; ảnh chép ra được vẽ lại bằng render()."""
        if shape.kind == "text":
            entry = [shape, []]
            self._render_text(entry)
            return entry[1]
        s = self.scale
        w = max(1.0, shape.width * s)
        points = [(x * s, y * s) for x, y in shape.points]
        c, color = self.canvas, shape.color
        if shape.kind in ("rect", "ellipse"):
            box = _box(points)
            make = c.create_rectangle if shape.kind == "rect" else c.create_oval
            return [make(*box, outline=color, width=w)]
        if shape.kind == "line":
            return [c.create_line(*points[0], *points[-1], fill=color, width=w, capstyle="round")]
        if shape.kind == "arrow":
            shaft_end, head = arrow_geometry(points[0], points[-1], w)
            return [c.create_line(*points[0], *shaft_end, fill=color, width=w, capstyle="round"),
                    c.create_polygon(*[v for p in head for v in p], fill=color, outline=color)]
        flat = [v for p in points for v in p]
        if len(points) == 1:
            flat += flat
        return [c.create_line(*flat, fill=color, width=w, capstyle="round", joinstyle="round", smooth=True)]

    def undo(self):
        """Hoàn tác lần vẽ, lần tẩy hoặc lần sửa chữ gần nhất (đang gõ chữ: chốt chữ đó rồi hoàn tác nó)."""
        self._finish_text()
        if self.current is not None or self.erasing or not self.history:
            return
        action = self.history.pop()
        if action[0] == "add":
            entry = action[1]
            self._delete_items(entry[1])
            entry[1] = []
            self.entries.remove(entry)
        elif action[0] == "edit":  # chữ đã sửa / dời: trả về như trước
            _, entry, before = action
            entry[0] = before
            self._render_text(entry)
        else:
            _, index, entry = action
            entry[1] = self._canvas_items(entry[0])
            self.entries.insert(index, entry)
            if index + 1 < len(self.entries) and self.entries[index + 1][1]:  # nằm lại đúng lớp cũ
                for item in entry[1]:
                    self.canvas.tag_lower(item, self.entries[index + 1][1][0])
        self.copied = not self.entries

    @property
    def shapes(self):
        return [entry[0] for entry in self.entries]

    # ---------- viết chữ ----------
    def _text_press(self, event):
        """Công cụ chữ: bấm vào chữ đã viết thì sửa chữ đó (kéo để dời); bấm chỗ trống thì viết chữ mới."""
        entry = self.text_entry_at(event.x, event.y)
        if entry is None or entry is not self.editing:
            self._finish_text()
            if entry is None:
                self._new_text(event)
                return
            self._begin_edit(entry)
        self._text_drag = [event.x, event.y, entry[0].points[0], False]
        self.canvas.configure(cursor=MOVE_CURSOR)

    def _double(self, event):
        """Bấm đúp vào chữ khi đang cầm công cụ vẽ khác: chuyển sang sửa chữ đó."""
        if self.tool not in ("eraser", "move", "text") and self.text_entry_at(event.x, event.y):
            for item in self.current_items:  # lần bấm đầu của cú đúp có thể đã bắt đầu một hình
                self.canvas.delete(item)
            self.current, self.current_items = None, []
            self.set_tool("text")
        self._press(event)

    def _new_text(self, event):
        s, (width, height) = self.scale, self.image.size
        x, y = min(max(event.x / s, 0), width), min(max(event.y / s, 0), height)
        shape = Shape("text", self.color, 0, [(x, y)], style=dict(self.text_style, u=self.u))
        lay = text_layout(shape, self.image.size)
        shape.points[0] = (x - lay.pad, y - lay.pad - lay.line_h / 2)  # con trỏ nằm đúng chỗ bấm
        entry = [shape, []]
        self.entries.append(entry)
        self.editing, self.edit_before, self.caret = entry, None, 0
        self._render_text(entry)
        self._update_bar()

    def _begin_edit(self, entry):
        shape = entry[0]
        self.editing, self.edit_before, self.caret = entry, copy.deepcopy(shape), len(shape.text)
        # thanh công cụ hiện đúng định dạng của chữ đang sửa (như Word)
        self.text_style.update({k: v for k, v in shape.style.items() if k in DEFAULT_TEXT_STYLE})
        self.color = shape.color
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
        if not shape.text.strip():
            if entry in self.entries:
                index = self.entries.index(entry)
                self._delete_items(entry[1])
                entry[1] = []
                del self.entries[index]
                if before is not None:  # xóa hết chữ của một chữ cũ: như tẩy nó (hoàn tác được)
                    entry[0] = before
                    self.history.append(("erase", index, entry))
                    self.copied = False
        elif before is None:
            self.history.append(("add", entry))
            self.copied = False
        elif before != shape:
            self.history.append(("edit", entry, before))
            self.copied = False
        if not self.closed:
            self._update_bar()

    def _text_drag_to(self, event):
        drag = self._text_drag
        if self.editing is None:
            return
        dx, dy = event.x - drag[0], event.y - drag[1]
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
        shape, s = entry[0], self.scale
        lay = text_layout(shape, self.image.size)
        sprite = text_sprite(shape, lay)
        if s < 1:
            sprite = sprite.resize((max(1, round(sprite.width * s)), max(1, round(sprite.height * s))),
                                   Image.Resampling.LANCZOS)
        photo = ImageTk.PhotoImage(sprite, master=self.win)
        x, y = lay.x * s, lay.y * s
        if entry[1]:
            item = entry[1][0]
            self.canvas.itemconfigure(item, image=photo)
            self.canvas.coords(item, x, y)
        else:
            item = self.canvas.create_image(x, y, image=photo, anchor="nw")
            entry[1] = [item]
        self._photos[item] = photo
        if entry is self.editing:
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
            c.create_rectangle(*box, outline="#ffffff", width=1),
            c.create_rectangle(*box, outline="#202124", width=1, dash=(4, 3)),
            c.create_line(cx * s, cy * s, cx * s, (cy + lay.line_h) * s, fill=self.editing[0].color, width=w),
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
        """Đặt con trỏ chữ tại điểm (x, y) trên canvas."""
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
    def result(self):
        return render(self.image, self.shapes)

    def _dialog(self, ask):
        """Hộp thoại hiện trên cùng: tạm bỏ "luôn trên cùng" của cửa sổ vẽ trong lúc hỏi."""
        self._hide_tip()
        self.win.attributes("-topmost", False)
        try:
            return ask()
        finally:
            if not self.closed:
                self.win.attributes("-topmost", True)
                self.win.lift()
                self.win.focus_force()

    def copy(self):
        if self.current is not None or self.closed:
            return
        self._finish_text()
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
        if self.current is not None or self.closed:
            return
        self._finish_text()
        path = self._dialog(lambda: filedialog.asksaveasfilename(
            parent=self.win, title="Lưu ảnh", defaultextension=".png",
            initialfile=time.strftime("Anh chup %Y-%m-%d %H-%M-%S.png"),
            filetypes=[("Ảnh PNG", "*.png"), ("Ảnh JPEG", "*.jpg *.jpeg")]))
        if not path:
            return
        try:
            if path.lower().endswith((".jpg", ".jpeg")):
                self.result().save(path, quality=92)
            else:
                self.result().save(path)
        except (OSError, ValueError) as e:
            reason = str(e)
            self._dialog(lambda: messagebox.showerror("Không lưu được ảnh", reason, parent=self.win))
            return
        self.copied = True

    def _escape(self):
        if self.editing is not None:  # đang gõ chữ: Esc là xong chữ đó
            self._finish_text()
            return
        if self.current is not None:  # đang kéo dở: bỏ hình đó
            for item in self.current_items:
                self.canvas.delete(item)
            self.current, self.current_items = None, []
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
        for name in list(self._jobs):
            self._cancel(name)
        if self._tip is not None:
            self._tip.destroy()
        self._photos.clear()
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

    def fade(alpha):
        if alpha <= 0:
            win.destroy()
            return
        win.attributes("-alpha", alpha)
        win.after(40, lambda: fade(round(alpha - 0.1, 2)))

    win.after(duration, lambda: fade(1.0))
    return win
