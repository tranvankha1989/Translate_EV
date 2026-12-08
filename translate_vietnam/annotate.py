"""Chụp màn hình và vẽ lên ảnh: khung chữ nhật, hình tròn, đường thẳng, mũi tên, bút vẽ tự do, tẩy.

Kéo chọn vùng màn hình (như khi dịch vùng), ảnh nằm yên đúng chỗ vừa chụp, không viền; đưa chuột vào
ảnh thì thanh công cụ nổi hiện lên (rê ra thì ẩn). Cục tẩy: bấm vào nét vẽ nào thì xóa nét đó. Vẽ xong
nhấn Ctrl+C: ảnh đã vẽ vào clipboard, cửa sổ đóng, chỉ việc Ctrl+V vào Zalo, email, Word...
Không cần chụp rồi mở Paint. Mọi hàm giao diện chạy trên luồng giao diện (tkinter).
"""
import ctypes
import io
import math
import time
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes
from dataclasses import dataclass, field
from tkinter import filedialog, messagebox

from PIL import Image, ImageDraw, ImageFilter, ImageGrab, ImageTk

from . import selection

# (mã, chú thích, phím chọn nhanh)
TOOLS = (
    ("rect", "Khung chữ nhật", "r"),
    ("ellipse", "Hình tròn, elip", "o"),
    ("line", "Đường thẳng", "l"),
    ("arrow", "Mũi tên", "a"),
    ("pen", "Bút vẽ tự do", "p"),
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
HIDE_AFTER = 0.35  # giây chuột ở ngoài ảnh thì ẩn thanh công cụ
# Thanh công cụ nổi, nền tối
BAR_H = 44
BAR_BG, BAR_EDGE, BAR_FG = "#202124", "#3c4043", "#e8eaed"
HOVER_BG, SELECTED_BG, ACCENT_FG = "#3c4043", "#394a66", "#8ab4f8"
COPY_BG, COPY_HOVER, CLOSE_HOVER, TIP_BG = "#1a73e8", "#1b66c9", "#c42b1c", "#3c4043"
UI_FONT = "Segoe UI"
COPY_TEXT = "Sao chép"
# Biểu tượng của Windows (Segoe Fluent Icons / MDL2); máy không có font đó thì dùng ký tự thường.
_ICON_FONTS = ("Segoe Fluent Icons", "Segoe MDL2 Assets")
_FLUENT = {"pen": "", "eraser": "", "undo": "", "save": "", "close": "",
           "copy": ""}
_PLAIN = {"pen": "✎", "eraser": "⌫", "undo": "↶", "save": "⤓", "close": "✕", "copy": "⧉"}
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
    layer = Image.new("RGBA", (base.width * k, base.height * k), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for shape in shapes:
        _draw(draw, shape, k)
    if k > 1:
        layer = layer.resize(base.size, Image.Resampling.LANCZOS)
    return Image.alpha_composite(base, layer).convert("RGB")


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


def toolbar_position(image_rect, bar_size, work, gap):
    """Góc trên trái của thanh công cụ: giữa phía trên ảnh; không đủ chỗ thì dưới ảnh, rồi nằm trong ảnh."""
    (left, top, right, bottom), (width, height), (wl, wt, wr, wb) = image_rect, bar_size, work
    x = max(wl + gap, min((left + right - width) // 2, wr - width - gap))
    if top - gap - height >= wt:
        return x, top - gap - height
    if bottom + gap + height <= wb:
        return x, bottom + gap
    return x, max(wt, top) + gap


def _inside(point, rect, margin=0):
    x, y = point
    left, top, right, bottom = rect
    return left - margin <= x <= right + margin and top - margin <= y <= bottom + margin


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
    """Một ảnh chụp đang vẽ: phía sau là nền kính mờ phủ cả màn hình, ảnh đã cắt nằm đúng chỗ vừa chụp,
    có viền mảnh, kéo đi chỗ khác được. Thanh công cụ nổi phía trên ảnh, hiện khi đưa chuột vào ảnh
    (hoặc thanh công cụ), rê chuột ra thì ẩn.

    screen: (ảnh toàn màn hình, (x, y) góc trên trái) cho nền kính mờ; None: tự chụp màn hình."""

    def __init__(self, root, image, box, window_icon=None, on_copied=None, screen=None):
        _pick_icons(root)
        self.root, self.image, self.box = root, image.convert("RGB"), box
        self.on_copied = on_copied  # hàm(x, y): vừa chép ảnh, (x, y) là giữa ảnh (để hiện thông báo)
        self.u = max(1.0, root.winfo_fpixels("1i") / 96)  # điểm ảnh cho mỗi đơn vị giao diện ở 100%
        self.tool, self.color, self.width_base = DEFAULT_TOOL, DEFAULT_COLOR, DEFAULT_WIDTH
        self.entries = []  # [hình, các id trên canvas] theo thứ tự vẽ
        self.history = []  # ("add", entry) hoặc ("erase", vị trí, entry): để hoàn tác
        self.current, self.current_items = None, []
        self.erasing = False
        self.copied = True  # chưa vẽ gì: đóng không cần hỏi
        self.closed = False
        self.bar_shown = False
        self.hover = None
        self._outside_since = None
        self._jobs = {}
        self._tip = None
        self._move_from = None
        self.border = max(1, round(self.u))

        left, top, right, bottom = box
        self.work = selection.work_area((left + right) // 2, (top + bottom) // 2)
        wl, wt, wr, wb = self.work
        self.scale = fit_scale(self.image.size, (wr - wl - 16, wb - wt - 16))
        shown = self.image
        if self.scale < 1:
            shown = self.image.resize((max(1, round(self.image.width * self.scale)),
                                       max(1, round(self.image.height * self.scale))), Image.Resampling.LANCZOS)
            x, y = wl + (wr - wl - shown.width) // 2, wt + (wb - wt - shown.height) // 2
        else:
            x, y = left, top
        self.rect = (x, y, x + shown.width, y + shown.height)
        self._build_backdrop(screen)
        self._build_image(shown)
        self._build_bar()

    # ---------- dựng giao diện ----------
    def _build_backdrop(self, screen):
        """Nền kính mờ phủ mọi màn hình: thấy lờ mờ phía sau, biết rõ ảnh nào đã được cắt."""
        if screen is None:
            x, y, width, height = selection.virtual_screen()
            try:
                shot = ImageGrab.grab(bbox=(x, y, x + width, y + height), all_screens=True)
            except Exception:
                shot = Image.new("RGB", (max(1, width), max(1, height)), BACKDROP_TINT)
        else:
            shot, (x, y) = screen
        self.screen = (x, y, shot.width, shot.height)
        back = tk.Toplevel(self.root)
        back.withdraw()
        back.overrideredirect(True)
        back.attributes("-topmost", True)
        back.geometry(f"{shot.width}x{shot.height}+{x}+{y}")
        self.backdrop_photo = ImageTk.PhotoImage(frosted(shot), master=back)
        canvas = tk.Canvas(back, width=shot.width, height=shot.height, highlightthickness=0, bd=0)
        canvas.pack()
        canvas.create_image(0, 0, image=self.backdrop_photo, anchor="nw")
        canvas.bind("<ButtonPress>", lambda e: self._raise())  # bấm ra ngoài ảnh: ảnh vẫn nằm trên
        self._bind_keys(back)
        self.backdrop = back

    def _build_image(self, shown):
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=BORDER)
        self.win = win
        self.photo = ImageTk.PhotoImage(shown, master=win)
        self.canvas = tk.Canvas(win, width=shown.width, height=shown.height, highlightthickness=0, bd=0,
                                cursor="crosshair")
        self.canvas.pack(padx=self.border, pady=self.border)
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Motion>", self._motion)
        self.canvas.bind("<ButtonPress-3>", self._move_start)  # chuột phải: kéo ảnh đi chỗ khác
        self.canvas.bind("<B3-Motion>", self._move_drag)
        self.canvas.bind("<ButtonRelease-3>", self._move_end)
        self._bind_keys(win)

    def _raise(self):
        if self.closed:
            return
        self.win.lift()
        if self.bar_shown:
            self.bar_win.lift()

    def _bind_keys(self, win):
        for sequence, handler in (("<Control-c>", self.copy), ("<Control-C>", self.copy),
                                  ("<Control-z>", self.undo), ("<Control-Z>", self.undo),
                                  ("<Control-s>", self.save), ("<Control-S>", self.save),
                                  ("<Escape>", self._escape)):
            win.bind(sequence, lambda e, h=handler: h())
        win.bind("<Key>", self._shortcut)

    def _build_bar(self):
        u = self.u
        bar = tk.Toplevel(self.root)
        bar.withdraw()
        bar.overrideredirect(True)
        bar.attributes("-topmost", True)
        bar.configure(bg=BAR_BG)
        self.bar_win = bar
        self.bar_font = tkfont.Font(root=self.root, family=UI_FONT, size=9, weight="bold")
        self.layout = self._layout()
        width = round(self.layout[-1]["x1"] + 6 * u)
        self.bar_size = (width, round(BAR_H * u))
        self.bar = tk.Canvas(bar, width=self.bar_size[0], height=self.bar_size[1], bg=BAR_BG, highlightthickness=1,
                             highlightbackground=BAR_EDGE, bd=0)
        self.bar.pack()
        self.bar.bind("<Motion>", self._bar_motion)
        self.bar.bind("<Leave>", lambda e: self._set_hover(None))
        self.bar.bind("<ButtonRelease-1>", self._bar_click)
        self._bind_keys(bar)
        self._place_bar()
        self._draw_bar()

    def _place_bar(self):
        """Thanh công cụ phía trên ảnh (tính cả viền), theo màn hình đang chứa ảnh."""
        b = self.border + round(8 * self.u)
        left, top, right, bottom = self.rect
        self.work = selection.work_area((left + right) // 2, (top + bottom) // 2)
        self.bar_pos = toolbar_position(self.rect, self.bar_size, self.work, b)
        self.bar_win.geometry(f"{self.bar_size[0]}x{self.bar_size[1]}+{self.bar_pos[0]}+{self.bar_pos[1]}")

    def _layout(self):
        """Vị trí các nút trên thanh công cụ: danh sách {key, x0, x1, tip, action}."""
        u, items, x = self.u, [], 6 * self.u

        def add(key, size, tip, action):
            nonlocal x
            items.append({"key": key, "x0": x, "x1": x + size * u, "tip": tip, "action": action})
            x += (size + 2) * u

        def separator():
            nonlocal x
            items.append({"key": ("sep",), "x0": x + 3 * u, "x1": x + 4 * u, "tip": "", "action": None})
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
        return items

    # ---------- vẽ thanh công cụ ----------
    def _draw_bar(self):
        c, u = self.bar, self.u
        c.delete("all")
        top, bottom = 4 * u, self.bar_size[1] - 4 * u
        cy = self.bar_size[1] / 2
        for item in self.layout:
            key, x0, x1 = item["key"], item["x0"], item["x1"]
            cx = (x0 + x1) / 2
            hover = key == self.hover
            kind = key[0]
            if kind == "sep":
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
        elif kind == "move":  # bốn mũi tên
            shape = (4 * u, 4.5 * u, 2.2 * u)
            c.create_line(cx - s * 1.05, cy, cx + s * 1.05, cy, fill=color, width=w, arrow="both", arrowshape=shape)
            c.create_line(cx, cy - s * 1.05, cx, cy + s * 1.05, fill=color, width=w, arrow="both", arrowshape=shape)
        else:
            c.create_text(cx, cy, text=GLYPHS[kind], font=(ICON_FONT, 12), fill=color)

    def _item_at(self, x):
        return next((item for item in self.layout if item["x0"] <= x <= item["x1"] and item["action"]), None)

    def _bar_motion(self, event):
        item = self._item_at(event.x)
        self._set_hover(item["key"] if item else None, item)

    def _set_hover(self, key, item=None):
        if key == self.hover:
            return
        self.hover = key
        self._draw_bar()
        self._hide_tip()
        if item:
            self._later("tip", 450, lambda: self._show_tip(item))

    def _bar_click(self, event):
        item = self._item_at(event.x)
        if item:
            self._hide_tip()
            item["action"]()

    def _show_tip(self, item):
        if self.closed or not self.bar_shown or self.hover != item["key"]:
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
        y = by - height - gap  # thanh công cụ trên ảnh: chú thích hiện phía trên, không che ảnh
        if by >= self.rect[1] or y < self.work[1]:
            y = by + self.bar_size[1] + gap
        tip.geometry(f"+{x}+{y}")
        self._tip = tip

    def _hide_tip(self):
        self._cancel("tip")
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None

    # ---------- hiện / ẩn thanh công cụ theo chuột ----------
    def _later(self, name, ms, fn):
        self._cancel(name)
        self._jobs[name] = self.root.after(ms, fn)

    def _cancel(self, name):
        job = self._jobs.pop(name, None)
        if job:
            self.root.after_cancel(job)

    def _track(self):
        """Chuột trong ảnh, trên thanh công cụ hoặc khoảng giữa hai thứ: hiện thanh; ra ngoài một lúc: ẩn."""
        if self.closed:
            return
        pointer = self.root.winfo_pointerxy()
        bx, by = self.bar_pos
        bar = (bx, by, bx + self.bar_size[0], by + self.bar_size[1])
        between = (min(self.rect[0], bar[0]), min(self.rect[1], bar[1]),
                   max(self.rect[2], bar[2]), max(self.rect[3], bar[3]))
        near = (_inside(pointer, self.rect, 12 * self.u) or _inside(pointer, bar, 12 * self.u)
                or (_inside(pointer, between) and (pointer[0] >= max(self.rect[0], bar[0]) - 12 * self.u
                                                   and pointer[0] <= min(self.rect[2], bar[2]) + 12 * self.u)))
        if near or self.current is not None or self.erasing or self._move_from is not None:
            self._outside_since = None
            self._show_bar()
        elif self.bar_shown:
            now = time.monotonic()
            self._outside_since = self._outside_since or now
            if now - self._outside_since >= HIDE_AFTER:
                self._hide_bar()
        self._later("track", 80, self._track)

    def _show_bar(self):
        if self.bar_shown:
            return
        self.bar_shown = True
        self._fade(0.0, 1.0)

    def _hide_bar(self):
        if not self.bar_shown:
            return
        self.bar_shown = False
        self._hide_tip()
        self._set_hover(None)
        self._fade(1.0, 0.0)

    def _fade(self, alpha, target):
        bar = self.bar_win
        if self.closed:
            return
        if alpha <= 0 and target == 0:
            bar.withdraw()
            return
        if alpha == 0 and target > 0:
            bar.attributes("-alpha", 0.0)
            bar.deiconify()
            bar.lift()
        bar.attributes("-alpha", max(0.0, min(1.0, alpha)))
        if alpha != target:
            step = 0.25 if target > alpha else -0.25
            self._later("fade", 20, lambda: self._fade(round(alpha + step, 2), target))

    # ---------- hiện cửa sổ ----------
    def show(self):
        win, b = self.win, self.border
        x, y, right, bottom = self.rect
        self.backdrop.deiconify()
        self.backdrop.update_idletasks()  # nền mờ hiện trước, ảnh và thanh công cụ nằm trên nó
        win.geometry(f"{right - x + 2 * b}x{bottom - y + 2 * b}+{x - b}+{y - b}")
        win.deiconify()
        win.update_idletasks()  # dời / đặt cỡ ngay, trước lift / focus (nếu không Windows bỏ lệnh dời)
        _round_corners(self.bar_win)
        win.lift()
        win.focus_force()
        self.canvas.focus_set()
        self._show_bar()
        self._later("track", 400, self._track)

    # ---------- lựa chọn ----------
    def set_tool(self, kind):
        self.tool = kind
        self.canvas.configure(cursor={"eraser": ERASER_CURSOR, "move": MOVE_CURSOR}.get(kind, "crosshair"))
        self._draw_bar()

    def set_color(self, color):
        self.color = color
        if self.tool in ("eraser", "move"):
            self.set_tool(DEFAULT_TOOL)
        self._draw_bar()

    def set_width(self, base):
        self.width_base = base
        if self.tool in ("eraser", "move"):
            self.set_tool(DEFAULT_TOOL)
        self._draw_bar()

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

    def move_to(self, x, y):
        """Đặt góc trên trái của ảnh tại (x, y); ảnh luôn còn một phần trên màn hình."""
        left, top, right, bottom = self.rect
        x, y = keep_visible(round(x), round(y), (right - left, bottom - top), self.screen)
        self.rect = (x, y, x + right - left, y + bottom - top)
        self.win.geometry(f"+{x - self.border}+{y - self.border}")
        self._place_bar()

    def _press(self, event):
        self.canvas.focus_set()
        if self.tool == "move":
            self._move_start(event)
            return
        if self.tool == "eraser":
            self.erasing = True
            self._erase_at(event.x, event.y)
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
        """Đang cầm tẩy: con trỏ thành bàn tay khi nằm trên một nét vẽ (bấm là xóa nét đó)."""
        if self.tool == "eraser":
            self.canvas.configure(cursor="hand2" if self.entry_at(event.x, event.y) else ERASER_CURSOR)

    def entry_at(self, x, y):
        """Nét vẽ nằm trên cùng tại điểm (x, y) trên canvas, hoặc None. Bấm trong lòng khung / vòng tròn
        không tính: phải bấm trúng nét."""
        r = ERASE_RADIUS * self.u
        hits = set(self.canvas.find_overlapping(x - r, y - r, x + r, y + r))
        for entry in reversed(self.entries):
            if hits.intersection(entry[1]):
                return entry
        return None

    def _erase_at(self, x, y):
        entry = self.entry_at(x, y)
        if entry is None:
            return
        index = self.entries.index(entry)
        for item in entry[1]:
            self.canvas.delete(item)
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
        """Hoàn tác lần vẽ hoặc lần tẩy gần nhất."""
        if self.current is not None or self.erasing or not self.history:
            return
        action = self.history.pop()
        if action[0] == "add":
            entry = action[1]
            for item in entry[1]:
                self.canvas.delete(item)
            self.entries.remove(entry)
        else:
            _, index, entry = action
            entry[1] = self._canvas_items(entry[0])
            self.entries.insert(index, entry)
        self.copied = not self.entries

    @property
    def shapes(self):
        return [entry[0] for entry in self.entries]

    # ---------- chép / lưu / đóng ----------
    def result(self):
        return render(self.image, self.shapes)

    def _dialog(self, ask):
        """Hộp thoại hiện trên cùng: tạm bỏ "luôn trên cùng" của nền mờ và ảnh trong lúc hỏi."""
        self._hide_bar()
        for window in (self.backdrop, self.win):
            window.attributes("-topmost", False)
        try:
            return ask()
        finally:
            if not self.closed:
                for window in (self.backdrop, self.win):
                    window.attributes("-topmost", True)
                self.win.lift()
                self.win.focus_force()

    def copy(self):
        if self.current is not None or self.closed:
            return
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
        if self.current is not None:  # đang kéo dở: bỏ hình đó
            for item in self.current_items:
                self.canvas.delete(item)
            self.current, self.current_items = None, []
            return
        self.close()

    def close(self):
        if self.closed:
            return
        if not self.copied and not self._dialog(lambda: messagebox.askyesno(
                "Đóng ảnh đã vẽ?", "Ảnh đã vẽ chưa được chép hoặc lưu. Đóng và bỏ ảnh này?",
                icon="warning", default="no", parent=self.win)):
            return
        self.closed = True
        for name in list(self._jobs):
            self._cancel(name)
        if self._tip is not None:
            self._tip.destroy()
        self.bar_win.destroy()
        self.win.destroy()
        self.backdrop.destroy()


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
