"""Con trỏ chữ thập dễ thấy trên mọi nền: lõi trắng, viền đen.

Dấu chữ thập có sẵn của Windows (IDC_CROSS) là loại "đảo màu" mảnh một điểm ảnh: trên lớp phủ
mờ màu xám tối nó trùng màu với nền nên gần như không thấy. Ở đây tự tạo tệp .cur (ảnh màu 32 bit
có kênh trong suốt) một lần trong LOCALAPPDATA rồi dùng cho Tk qua "@đường_dẫn".
"""
import functools
import os
import struct

from PIL import Image, ImageDraw

FALLBACK = "crosshair"
ARM = 11  # điểm ảnh: độ dài mỗi nhánh tính từ tâm
GAP = 2  # khoảng hở quanh tâm để thấy điểm đang chọn


def crosshair_image(size=32):
    """Ảnh RGBA của con trỏ: tâm ở (size // 2, size // 2)."""
    scale = max(1, size // 32)
    c, arm, gap = size // 2, ARM * scale, GAP * scale
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    core = scale  # độ dày lõi trắng; viền đen dày thêm `scale` mỗi bên
    for color, grow in (((0, 0, 0, 255), scale), ((255, 255, 255, 255), 0)):
        half = core // 2 + grow
        for a, b in ((c - arm, c - gap - 1), (c + gap + 1, c + arm)):
            draw.rectangle((a - grow, c - half, b + grow, c - half + core - 1 + 2 * grow), fill=color)
            draw.rectangle((c - half, a - grow, c - half + core - 1 + 2 * grow, b + grow), fill=color)
    return image


def cur_bytes(image, hotspot):
    """Ảnh RGBA -> nội dung tệp .cur (một ảnh BMP 32 bit kèm mặt nạ AND rỗng)."""
    width, height = image.size
    pixels = image.convert("RGBA").transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes("raw", "BGRA")
    mask_row = ((width + 31) // 32) * 4
    header = struct.pack("<IiiHHIIiiII", 40, width, height * 2, 1, 32, 0,
                         len(pixels) + mask_row * height, 0, 0, 0, 0)
    body = header + pixels + bytes(mask_row * height)
    entry = struct.pack("<BBBBHHII", width % 256, height % 256, 0, 0, hotspot[0], hotspot[1], len(body), 22)
    return struct.pack("<HHH", 0, 2, 1) + entry + body


def cursor_size(scale=1.0):
    return 32 * max(1, min(3, round(scale)))


def short_path(path):
    """Tên ngắn 8.3 của Windows (chỉ chữ không dấu); không có thì trả lại nguyên đường dẫn."""
    try:
        import ctypes
        buffer = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.kernel32.GetShortPathNameW(path, buffer, len(buffer)):
            return buffer.value
    except Exception:
        pass
    return path


def candidate_folders():
    """Nơi đặt tệp con trỏ: thư mục của app trước, rồi các thư mục chung (đường dẫn không dấu)."""
    env = os.environ.get
    yield os.path.join(env("LOCALAPPDATA") or os.path.expanduser("~"), "TranslateVietnam")
    for base in (env("PUBLIC"), env("ProgramData")):
        if base:
            yield os.path.join(base, "TranslateVietnam")


def write_cursor(folder, size):
    """Ghi tệp .cur vào folder (khi chưa có hoặc khác); trả về đường dẫn Tk nạp được, hoặc None."""
    path = os.path.join(folder, f"crosshair{size}.cur")
    data = cur_bytes(crosshair_image(size), (size // 2, size // 2))
    try:
        with open(path, "rb") as f:
            same = f.read() == data
    except OSError:
        same = False
    if not same:
        os.makedirs(folder, exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
    path = path if path.isascii() else short_path(path)
    return path if path.isascii() else None  # Tk nạp tệp con trỏ bằng hàm ANSI: chữ có dấu thì hỏng


@functools.lru_cache(maxsize=None)
def crosshair(scale=1.0, folder=None):
    """Giá trị cursor= cho Tk. Không tạo được tệp thì dùng dấu chữ thập có sẵn."""
    size = cursor_size(scale)
    for place in [folder] if folder else candidate_folders():
        try:
            path = write_cursor(place, size)
        except Exception:
            continue
        if path:
            # Tk tách giá trị cursor như một danh sách: bọc trong tuple để đường dẫn có dấu cách vẫn đúng
            return ("@" + path.replace("\\", "/"),)
    return FALLBACK


def apply(widget, scale=1.0):
    """Đặt con trỏ chữ thập cho widget; Tk không nạp được tệp thì quay về con trỏ có sẵn."""
    try:
        widget.configure(cursor=crosshair(scale))
    except Exception:
        widget.configure(cursor=FALLBACK)
