"""Chụp màn hình và vẽ lên ảnh: khung chữ nhật, hình tròn, đường thẳng, mũi tên, bút vẽ tự do.

Kéo chọn vùng màn hình (như khi dịch vùng), ảnh mở trong cửa sổ nhỏ có thanh công cụ vẽ. Vẽ xong
nhấn Ctrl+C: ảnh đã vẽ vào clipboard, cửa sổ đóng, chỉ việc Ctrl+V vào Zalo, email, Word...
Không cần chụp rồi mở Paint. Mọi hàm giao diện chạy trên luồng giao diện (tkinter).
"""
import ctypes
import io
import math
import time
import tkinter as tk
from ctypes import wintypes
from dataclasses import dataclass, field
from tkinter import filedialog, messagebox

from PIL import Image, ImageDraw, ImageTk

from . import selection

# (mã, biểu tượng, chú thích, phím chọn nhanh)
TOOLS = (
    ("rect", "▭", "Khung chữ nhật (R)", "r"),
    ("ellipse", "◯", "Hình tròn, elip (O)", "o"),
    ("line", "╱", "Đường thẳng (L)", "l"),
    ("arrow", "➜", "Mũi tên (A)", "a"),
    ("pen", "✎", "Bút vẽ tự do (P)", "p"),
)
COLORS = ("#e53935", "#fbc02d", "#43a047", "#1e88e5", "#000000", "#ffffff")
COLOR_NAMES = ("Đỏ", "Vàng", "Xanh lá", "Xanh dương", "Đen", "Trắng")
WIDTHS = (("Mảnh", 2), ("Vừa", 4), ("Đậm", 7))  # điểm ảnh ở 100% (96 DPI)
DEFAULT_TOOL, DEFAULT_COLOR, DEFAULT_WIDTH = "rect", COLORS[0], WIDTHS[1][1]
MIN_DRAG = 3  # điểm ảnh: kéo ngắn hơn coi như bấm nhầm, không vẽ
SHIFT_MASK = 0x0001
TOOLBAR_BG = "#f3f3f3"
AROUND_BG = "#9aa3ad"  # nền quanh ảnh nhỏ hơn thanh công cụ
SELECTED_BG = "#cfe0fc"
CHROME_SPACE = 150  # điểm ảnh dành cho thanh tiêu đề, thanh công cụ và dòng gợi ý
HINT = ("Kéo chuột để vẽ · Giữ Shift: hình vuông, tròn đều, đường thẳng góc · Ctrl+Z: hoàn tác · "
        "Ctrl+C: chép ảnh rồi dán (Ctrl+V) vào Zalo, email…")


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

def fit_scale(size, area):
    """Ảnh lớn hơn màn hình thì thu nhỏ khi hiển thị (ảnh chép ra vẫn đủ cỡ gốc)."""
    (width, height), (avail_w, avail_h) = size, area
    return min(1.0, avail_w / max(1, width), avail_h / max(1, height))


class Editor:
    """Một cửa sổ vẽ cho một ảnh chụp; box: vùng màn hình đã chụp (để đặt cửa sổ đúng chỗ đó)."""

    def __init__(self, root, image, box, window_icon=None, on_copied=None):
        self.root, self.image, self.box = root, image.convert("RGB"), box
        self.on_copied = on_copied  # hàm(x, y): vừa chép ảnh, (x, y) là giữa cửa sổ (để hiện thông báo)
        self.dpi = max(1.0, root.winfo_fpixels("1i") / 96)
        self.tool, self.color = DEFAULT_TOOL, DEFAULT_COLOR
        self.width_base = DEFAULT_WIDTH
        self.shapes, self.items = [], []  # items[i]: các id trên canvas của shapes[i]
        self.current, self.current_items = None, []
        self.copied = True  # chưa vẽ gì: đóng không cần hỏi
        self.closed = False

        left, top, right, bottom = box
        work = selection.work_area((left + right) // 2, (top + bottom) // 2)
        self.work = work
        self.scale = fit_scale(self.image.size, (work[2] - work[0] - 24, work[3] - work[1] - CHROME_SPACE * self.dpi))
        shown = self.image
        if self.scale < 1:
            shown = self.image.resize((max(1, round(self.image.width * self.scale)),
                                       max(1, round(self.image.height * self.scale))), Image.Resampling.LANCZOS)
        self._build(shown, window_icon)

    # ---------- dựng giao diện ----------
    def _build(self, shown, window_icon):
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.title("Vẽ lên ảnh chụp – Translate Vietnam")
        win.configure(bg=AROUND_BG)
        win.resizable(False, False)
        if window_icon is not None:
            win.iconphoto(False, window_icon)
        win.protocol("WM_DELETE_WINDOW", self.close)
        self.win = win

        bar = tk.Frame(win, bg=TOOLBAR_BG)
        bar.pack(fill="x", side="top")
        font = ("Segoe UI Symbol", 13)
        self.tool_buttons = {}
        for kind, glyph, tip, _ in TOOLS:
            button = tk.Label(bar, text=glyph, font=font, bg=TOOLBAR_BG, width=2, cursor="hand2")
            button.pack(side="left", padx=(4 if kind == TOOLS[0][0] else 1, 1), pady=4)
            button.bind("<Button-1>", lambda e, k=kind: self.set_tool(k))
            self._tip(button, tip)
            self.tool_buttons[kind] = button
        self._separator(bar)
        self.color_buttons = {}
        for color, name in zip(COLORS, COLOR_NAMES):
            swatch = tk.Frame(bar, bg=TOOLBAR_BG, highlightthickness=2, highlightbackground=TOOLBAR_BG, cursor="hand2")
            swatch.pack(side="left", padx=1, pady=4)
            inner = tk.Frame(swatch, bg=color, width=18, height=18, highlightthickness=1,
                             highlightbackground="#7a7a7a")
            inner.pack(padx=1, pady=1)
            for widget in (swatch, inner):
                widget.bind("<Button-1>", lambda e, c=color: self.set_color(c))
            self._tip(inner, f"Màu {name.lower()}")
            self.color_buttons[color] = swatch
        self._separator(bar)
        self.width_buttons = {}
        for name, base in WIDTHS:
            sample = tk.Canvas(bar, width=28, height=24, bg=TOOLBAR_BG, highlightthickness=0, cursor="hand2")
            sample.create_line(5, 12, 23, 12, width=base, capstyle="round")
            sample.pack(side="left", padx=1, pady=4)
            sample.bind("<Button-1>", lambda e, b=base: self.set_width(b))
            self._tip(sample, f"Nét {name.lower()}")
            self.width_buttons[base] = sample
        self._separator(bar)
        undo = tk.Label(bar, text="↶", font=font, bg=TOOLBAR_BG, width=2, cursor="hand2")
        undo.pack(side="left", padx=1, pady=4)
        undo.bind("<Button-1>", lambda e: self.undo())
        self._tip(undo, "Hoàn tác (Ctrl+Z)")

        tk.Button(bar, text="Đóng", command=self.close, relief="flat", bg="#e4e4e4", activebackground="#d6d6d6",
                  font=("Segoe UI", 9), padx=8).pack(side="right", padx=(2, 6), pady=4)
        tk.Button(bar, text="Lưu…", command=self.save, relief="flat", bg="#e4e4e4", activebackground="#d6d6d6",
                  font=("Segoe UI", 9), padx=8).pack(side="right", padx=2, pady=4)
        tk.Button(bar, text="Sao chép (Ctrl+C)", command=self.copy, relief="flat", bg="#0b57d0", fg="#ffffff",
                  activebackground="#0842a0", activeforeground="#ffffff", font=("Segoe UI", 9, "bold"),
                  padx=10).pack(side="right", padx=(8, 2), pady=4)

        self.hint = tk.Label(win, text=HINT, bg=TOOLBAR_BG, fg="#5f6b7a", font=("Segoe UI", 8), anchor="w",
                             justify="left")
        self.hint.pack(fill="x", side="bottom")

        self.photo = ImageTk.PhotoImage(shown)
        self.canvas = tk.Canvas(win, width=shown.width, height=shown.height, highlightthickness=0, bd=0,
                                cursor="crosshair", bg=AROUND_BG)
        self.canvas.pack(side="top", padx=0, pady=0, expand=True)
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        self.hint.configure(wraplength=max(shown.width, bar.winfo_reqwidth()) - 12)

        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        win.bind("<Control-c>", lambda e: self.copy())
        win.bind("<Control-C>", lambda e: self.copy())
        win.bind("<Control-z>", lambda e: self.undo())
        win.bind("<Control-Z>", lambda e: self.undo())
        win.bind("<Control-s>", lambda e: self.save())
        win.bind("<Control-S>", lambda e: self.save())
        win.bind("<Escape>", lambda e: self._escape())
        win.bind("<Key>", self._shortcut)
        self.set_tool(self.tool)
        self.set_color(self.color)
        self.set_width(self.width_base)

    @staticmethod
    def _separator(bar):
        tk.Frame(bar, bg="#cfcfcf", width=1, height=22).pack(side="left", padx=6, pady=4)

    def _tip(self, widget, text):
        """Chú thích nhỏ hiện trên dòng gợi ý khi rê chuột lên nút."""
        widget.bind("<Enter>", lambda e: self.hint.configure(text=text), add="+")
        widget.bind("<Leave>", lambda e: self.hint.configure(text=HINT), add="+")

    def show(self):
        """Hiện cửa sổ sao cho ảnh nằm đúng chỗ vừa chụp (nếu vừa màn hình), rồi lấy focus."""
        win = self.win
        win.attributes("-alpha", 0.0)  # hiện trong suốt để đo vị trí ảnh trong cửa sổ, đặt xong mới hiện rõ
        win.geometry(f"+{self.work[0]}+{self.work[1]}")
        win.deiconify()
        win.after(60, self._place)

    def _place(self):
        win = self.win
        if self.closed:
            return
        win.update_idletasks()
        left, top = self.box[:2]
        # geometry "+x+y" và winfo_x / winfo_y tính theo mép ngoài cửa sổ (gồm thanh tiêu đề)
        x = win.winfo_x() + left - self.canvas.winfo_rootx()
        y = win.winfo_y() + top - self.canvas.winfo_rooty()
        outer_w = win.winfo_rootx() - win.winfo_x() + win.winfo_width() + 8
        outer_h = win.winfo_rooty() - win.winfo_y() + win.winfo_height() + 8
        wl, wt, wr, wb = self.work
        x = max(wl, min(x, wr - outer_w))
        y = max(wt, min(y, wb - outer_h))
        win.geometry(f"+{x}+{y}")
        win.update_idletasks()  # dời ngay: lift / focus trước khi Tk dời cửa sổ sẽ làm mất lệnh dời
        win.attributes("-alpha", 1.0)
        win.attributes("-topmost", True)
        win.lift()
        win.focus_force()
        self.canvas.focus_set()
        win.after(400, lambda: self.closed or win.attributes("-topmost", False))  # để còn chuyển sang Zalo

    # ---------- lựa chọn ----------
    def set_tool(self, kind):
        self.tool = kind
        for k, button in self.tool_buttons.items():
            button.configure(bg=SELECTED_BG if k == kind else TOOLBAR_BG)

    def set_color(self, color):
        self.color = color
        for c, swatch in self.color_buttons.items():
            swatch.configure(highlightbackground="#0b57d0" if c == color else TOOLBAR_BG)

    def set_width(self, base):
        self.width_base = base
        for b, sample in self.width_buttons.items():
            sample.configure(bg=SELECTED_BG if b == base else TOOLBAR_BG)

    def _shortcut(self, event):
        if event.state & 0x0004:  # đang giữ Ctrl: đã có phím riêng
            return
        key = (event.char or "").lower()
        for kind, _, _, letter in TOOLS:
            if key == letter:
                self.set_tool(kind)
                return
        if key in "123456" and key:
            self.set_color(COLORS[int(key) - 1])

    # ---------- vẽ ----------
    def _to_image(self, event):
        return event.x / self.scale, event.y / self.scale

    def _press(self, event):
        self.canvas.focus_set()
        point = self._to_image(event)
        self.current = Shape(self.tool, self.color, self.width_base * self.dpi, [point, point])
        self._redraw_current()

    def _drag(self, event):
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
                point = constrain(shape.kind, shape.points[0], point)
            shape.points[-1] = point
        self._redraw_current()

    def _release(self, event):
        shape, self.current = self.current, None
        if shape is None:
            return
        if is_tiny(shape):
            for item in self.current_items:
                self.canvas.delete(item)
        else:
            self.shapes.append(shape)
            self.items.append(self.current_items)
            self.copied = False
        self.current_items = []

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
        if self.current is not None or not self.shapes:
            return
        self.shapes.pop()
        for item in self.items.pop():
            self.canvas.delete(item)
        self.copied = not self.shapes

    # ---------- chép / lưu / đóng ----------
    def result(self):
        return render(self.image, self.shapes)

    def copy(self):
        if self.current is not None:
            return
        if not copy_image(self.result(), self.win.winfo_id()):
            messagebox.showwarning("Chưa chép được ảnh",
                                   "Clipboard đang bị phần mềm khác giữ. Hãy thử nhấn Ctrl+C lại.", parent=self.win)
            return
        self.copied = True
        if self.on_copied:
            self.on_copied(self.win.winfo_rootx() + self.win.winfo_width() // 2,
                           self.win.winfo_rooty() + self.win.winfo_height() // 2)
        self.close()

    def save(self):
        if self.current is not None:
            return
        path = filedialog.asksaveasfilename(
            parent=self.win, title="Lưu ảnh", defaultextension=".png",
            initialfile=time.strftime("Anh chup %Y-%m-%d %H-%M-%S.png"),
            filetypes=[("Ảnh PNG", "*.png"), ("Ảnh JPEG", "*.jpg *.jpeg")])
        if not path:
            return
        try:
            self.result().save(path, quality=92) if path.lower().endswith((".jpg", ".jpeg")) \
                else self.result().save(path)
        except (OSError, ValueError) as e:
            messagebox.showerror("Không lưu được ảnh", str(e), parent=self.win)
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
        if not self.copied and not messagebox.askyesno(
                "Đóng ảnh đã vẽ?", "Ảnh đã vẽ chưa được chép hoặc lưu. Đóng và bỏ ảnh này?",
                icon="warning", default="no", parent=self.win):
            return
        self.closed = True
        self.win.destroy()


def toast(root, text, x, y, duration=1600):
    """Dòng báo nhỏ giữa vị trí (x, y), tự mờ dần rồi biến mất."""
    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.configure(bg="#1f2328")
    tk.Label(win, text=text, bg="#1f2328", fg="#ffffff", font=("Segoe UI", 11), padx=16, pady=8).pack()
    win.update_idletasks()
    win.geometry(f"+{x - win.winfo_reqwidth() // 2}+{y - win.winfo_reqheight() // 2}")

    def fade(alpha):
        if alpha <= 0:
            win.destroy()
            return
        win.attributes("-alpha", alpha)
        win.after(40, lambda: fade(round(alpha - 0.1, 2)))

    win.after(duration, lambda: fade(1.0))
    return win
