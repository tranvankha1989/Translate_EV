"""Tách nền ảnh chụp màn hình bằng Pillow (nhanh, gọn, không cần thư viện ngoài).

Hỗ trợ các chế độ:
- "smart" (mặc định): tách nền từ 4 mép ảnh ĐỒNG THỜI tự xóa các lỗ trống trùng màu nền nằm khép kín
  bên trong vật thể (như rãnh lưỡi dao, lỗ chữ O/A/B, khe giữa các nét vẽ) mà vẫn giữ nguyên bề mặt vật thể.
- "edge": chỉ tách nền từ mép ảnh (giữ nguyên mọi vùng cùng màu nằm khép kín bên trong — hợp với sticker).
- "all": xóa mọi điểm ảnh trong ngưỡng màu nền trên toàn ảnh.
- erase_region_at: xóa một vùng liền màu bất kỳ tại vị trí bấm chuột (cây đũa xóa nền).

Cạnh tiếp giáp được làm mịn alpha tự động theo độ tương phản và khử ám màu nền (color decontamination)
để khi dán ảnh lên nền màu khác không bị viền trắng / viền tối răng cưa.
"""
from collections import Counter, deque
import functools

from PIL import Image, ImageChops, ImageDraw, ImageFilter

TOLERANCES = (("low", "Nhẹ (nền phẳng, sắc nét)", 18),
              ("medium", "Vừa (mặc định)", 36),
              ("high", "Mạnh (nền hơi loang / ảnh nén)", 60),
              ("very_high", "Rất mạnh (nền chuyển sắc / kim loại)", 85))
DEFAULT_TOLERANCE = 36
DEFAULT_MODE = "smart"
MIN_TOLERANCE, MAX_TOLERANCE, TOLERANCE_STEP = 6, 120, 6

_CHECK_LIGHT = (255, 255, 255)
_CHECK_DARK = (216, 220, 224)
_INV_ALPHA = [0.0] + [255.0 / a for a in range(1, 256)]


def has_transparency(image):
    """Ảnh có ít nhất một điểm ảnh trong suốt / bán trong suốt hay không."""
    return image.mode == "RGBA" and image.getchannel("A").getextrema()[0] < 255


def opaque_rgb(image, bg=(255, 255, 255)):
    """Đưa ảnh RGBA về RGB bằng cách đặt lên nền phẳng bg (dùng cho JPEG và CF_DIB)."""
    if image.mode != "RGBA":
        return image.convert("RGB")
    canvas = Image.new("RGBA", image.size, bg + (255,))
    canvas.alpha_composite(image)
    return canvas.convert("RGB")


@functools.lru_cache(maxsize=16)
def _checker_tile(cell):
    """Ô caro 128x128 (bội số của 2*cell) dựng sẵn để ghép nhanh lên mọi cỡ ảnh."""
    cell = max(4, int(cell))
    step = cell * 2
    side = max(step, (128 // step) * step)
    tile = Image.new("RGB", (side, side), _CHECK_LIGHT)
    draw = ImageDraw.Draw(tile)
    for y in range(0, side, cell):
        row = (y // cell) % 2
        for x in range(0, side, cell):
            if ((x // cell) + row) % 2:
                draw.rectangle((x, y, x + cell - 1, y + cell - 1), fill=_CHECK_DARK)
    return tile


def checkerboard(size, cell=8):
    """Nền caro trắng-xám cỡ size để hiển thị rõ vùng trong suốt của ảnh đã tách nền."""
    width, height = max(1, int(size[0])), max(1, int(size[1]))
    tile = _checker_tile(max(4, int(cell)))
    tw, th = tile.size
    canvas = Image.new("RGB", (width, height), _CHECK_LIGHT)
    for y in range(0, height, th):
        for x in range(0, width, tw):
            canvas.paste(tile, (x, y))
    return canvas


def estimate_background(image):
    """Ước lượng màu nền chủ đạo (R, G, B) dọc theo 4 mép ảnh, bỏ qua điểm đã trong suốt.

    Trả về None nếu toàn bộ viền ảnh đã trong suốt (không còn điểm đục để lấy mẫu).
    """
    rgba = image.convert("RGBA")
    width, height = rgba.size
    px = rgba.load()
    samples = []
    step_x = max(1, width // 200)
    step_y = max(1, height // 200)
    for x in range(0, width, step_x):
        for y in (0, height - 1):
            r, g, b, a = px[x, y]
            if a > 128:
                samples.append((r, g, b))
    for y in range(0, height, step_y):
        for x in (0, width - 1):
            r, g, b, a = px[x, y]
            if a > 128:
                samples.append((r, g, b))
    if not samples:
        return None
    buckets = Counter((r >> 3, g >> 3, b >> 3) for r, g, b in samples)
    top = buckets.most_common(1)[0][0]
    cluster = [c for c in samples if max(abs((c[0] >> 3) - top[0]), abs((c[1] >> 3) - top[1]),
                                         abs((c[2] >> 3) - top[2])) <= 1]
    n = len(cluster)
    return (round(sum(c[0] for c in cluster) / n),
            round(sum(c[1] for c in cluster) / n),
            round(sum(c[2] for c in cluster) / n))


def _color_distance(rgb, color):
    """Khoảng cách màu theo kênh lệch lớn nhất (0..255) giữa từng điểm ảnh với color."""
    r, g, b = ImageChops.difference(rgb, Image.new("RGB", rgb.size, color)).split()
    return ImageChops.lighter(ImageChops.lighter(r, g), b)


def _flood_mask(allowed, xy, flood_fn=None):
    """Vùng 255 liền với xy trong mặt nạ nhị phân allowed (255: đi qua được)."""
    region = None
    if flood_fn is not None:
        try:
            region = flood_fn(allowed, xy)
        except (OSError, ValueError):
            region = None
    if region is None:
        region = allowed.copy()
        ImageDraw.floodfill(region, xy, 128)
        region = region.point(lambda v: 255 if v == 128 else 0)
    return region


def _estimate_fg_contrast(dist, fg_mask, tolerance):
    """Đo độ tương phản của chủ thể so với nền (phân vị 70%) để tự căn dải làm mịn cạnh."""
    hist = dist.histogram(fg_mask)
    total = sum(hist[tolerance + 1:])
    if total == 0:
        return min(180, tolerance * 3)
    target = total * 0.7
    acc = 0
    for val in range(tolerance + 1, 256):
        acc += hist[val]
        if acc >= target:
            return val
    return 180


def _decontaminate(rgb, alpha, bg_color):
    """Ghép alpha vào rgb và khử ám màu nền trên các điểm bán trong suốt (0 < a < 255)."""
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    semi = alpha.point(lambda v: 255 if 0 < v < 255 else 0)
    box = semi.getbbox()
    if not box:
        return out
    sub_a = alpha.crop(box)
    sub_rgba = bytearray(out.crop(box).tobytes())
    ab = sub_a.tobytes()
    br, bg_c, bb = bg_color
    inv = _INV_ALPHA
    for i, a in enumerate(ab):
        if 0 < a < 255:
            f = inv[a]
            j = i * 4
            v0 = int(br + (sub_rgba[j] - br) * f + 0.5)
            v1 = int(bg_c + (sub_rgba[j + 1] - bg_c) * f + 0.5)
            v2 = int(bb + (sub_rgba[j + 2] - bb) * f + 0.5)
            sub_rgba[j] = 0 if v0 < 0 else (255 if v0 > 255 else v0)
            sub_rgba[j + 1] = 0 if v1 < 0 else (255 if v1 > 255 else v1)
            sub_rgba[j + 2] = 0 if v2 < 0 else (255 if v2 > 255 else v2)
    out.paste(Image.frombytes("RGBA", sub_a.size, bytes(sub_rgba)), box[:2])
    return out


def _soft_alpha_table(lo, hi):
    span = max(1, hi - lo)
    return [0 if v <= lo else (255 if v >= hi else round((v - lo) * 255 / span)) for v in range(256)]


def clean_small_debris(alpha, min_ratio=0.02, dominant_ratio=0.72):
    """Tự động dọn các mẩu chữ/rác rời rạc quanh chủ thể chính (khi có 1 chủ thể chiếm ưu thế >= 72% phần nổi)."""
    width, height = alpha.size
    scale = min(1.0, 360.0 / max(1, width, height))
    sw, sh = max(1, round(width * scale)), max(1, round(height * scale))
    small = alpha.point(lambda v: 255 if v > 20 else 0).resize((sw, sh), Image.Resampling.NEAREST)
    px = small.tobytes()
    visited = bytearray(sw * sh)
    comps = []
    for idx in range(sw * sh):
        if px[idx] and not visited[idx]:
            queue = deque([idx])
            visited[idx] = 1
            cells = []
            while queue:
                cur = queue.popleft()
                cells.append(cur)
                cy, cx = divmod(cur, sw)
                if cx > 0 and px[cur - 1] and not visited[cur - 1]:
                    visited[cur - 1] = 1
                    queue.append(cur - 1)
                if cx + 1 < sw and px[cur + 1] and not visited[cur + 1]:
                    visited[cur + 1] = 1
                    queue.append(cur + 1)
                if cy > 0 and px[cur - sw] and not visited[cur - sw]:
                    visited[cur - sw] = 1
                    queue.append(cur - sw)
                if cy + 1 < sh and px[cur + sw] and not visited[cur + sw]:
                    visited[cur + sw] = 1
                    queue.append(cur + sw)
            comps.append(cells)
    if len(comps) <= 1:
        return alpha
    comps.sort(key=len, reverse=True)
    total = sum(len(c) for c in comps)
    largest = len(comps[0])
    if largest / max(1, total) < dominant_ratio:
        return alpha
    threshold = max(12, round(largest * min_ratio))
    keep_buf = bytearray(sw * sh)
    for comp in comps:
        if len(comp) >= threshold:
            for cell in comp:
                keep_buf[cell] = 255
    keep = Image.frombytes("L", (sw, sh), bytes(keep_buf))
    keep = keep.filter(ImageFilter.MaxFilter(3)).resize((width, height), Image.Resampling.NEAREST)
    return ImageChops.darker(alpha, keep)


def erase_brush_stroke(image, points, radius):
    """Tẩy nền bằng cọ tròn dọc theo danh sách điểm points (làm trong suốt trực tiếp các phần nền sót)."""
    rgba = image.convert("RGBA")
    if not points:
        return rgba
    width, height = rgba.size
    mask = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(mask)
    r = max(1.0, float(radius))
    diameter = max(2, round(r * 2))
    if len(points) >= 2:
        draw.line(points, fill=255, width=diameter, joint="curve")
    for x, y in (points if len(points) <= 2 else (points[0], points[-1])):
        draw.ellipse((x - r, y - r, x + r, y + r), fill=255)
    # Làm mềm nhẹ mép cọ tẩy 1px cho mượt
    if r >= 4:
        mask = mask.filter(ImageFilter.GaussianBlur(0.8))
    keep = ImageChops.invert(mask)
    out = rgba.copy()
    out.putalpha(ImageChops.darker(rgba.getchannel("A"), keep))
    return out


def remove_background(image, mode=DEFAULT_MODE, tolerance=DEFAULT_TOLERANCE, bg_color=None, flood_fn=None):
    """Tách nền ảnh -> (ảnh RGBA đã xóa nền, màu nền đã dùng).

    - mode="smart" (mặc định): loang nền từ 4 mép ảnh, tự xóa các lỗ trống thực sự (>= 5px, không đục nét chữ mảnh)
      và dọn sạch các mẩu rác/chữ rời rạc xung quanh chủ thể chính.
    - mode="edge": chỉ loang từ 4 mép ảnh, giữ nguyên phần khép kín bên trong.
    - mode="all": xóa mọi điểm trong ngưỡng màu nền trên toàn ảnh.
    """
    rgba = image.convert("RGBA")
    orig_alpha = rgba.getchannel("A")
    rgb = rgba.convert("RGB")
    if bg_color is None:
        bg_color = estimate_background(rgba)
    if bg_color is None:
        return rgba, None
    tol = max(1, min(200, int(tolerance)))
    width, height = rgb.size
    dist = _color_distance(rgb, bg_color)
    allowed = dist.point(lambda v: 255 if v <= tol else 0)
    # Nếu ảnh đã có vùng trong suốt sẵn, cho phép loang xuyên qua vùng đó (để tăng độ nhạy vẫn ăn tiếp được)
    if orig_alpha.getextrema()[0] < 255:
        already_clear = orig_alpha.point(lambda v: 255 if v == 0 else 0)
        allowed = ImageChops.lighter(allowed, already_clear)

    if mode in ("edge", "smart"):
        padded = Image.new("L", (width + 2, height + 2), 255)
        padded.paste(allowed, (1, 1))
        outer = _flood_mask(padded, (0, 0), flood_fn=flood_fn).crop((1, 1, width + 1, height + 1))
        if mode == "smart":
            # Lọc hình thái (MinFilter 5) để bỏ qua nét chữ/viền mảnh (<5px), chỉ giữ lỗ trống nền thực sự
            hole_tol = max(10, min(tol, round(tol * 0.65)))
            hole_core = dist.point(lambda v: 255 if v <= hole_tol else 0)
            eroded = hole_core.filter(ImageFilter.MinFilter(5))
            holes = ImageChops.darker(eroded.filter(ImageFilter.MaxFilter(7)), allowed)
            bg_mask = ImageChops.lighter(outer, holes)
        else:
            bg_mask = outer
    else:
        bg_mask = allowed

    fg_mask = ImageChops.invert(bg_mask)
    fg_dist = _estimate_fg_contrast(dist, fg_mask, tol)
    lo = max(6, min(tol, tol // 2))
    hi = max(tol + 12, min(195, round(fg_dist * 0.85)))
    soft = dist.point(_soft_alpha_table(lo, hi))

    # Chỉ làm mịn alpha trên vành biên 2px quanh vùng nền (giữ nguyên phần thân vật thể đặc 100%)
    rim = ImageChops.subtract(bg_mask.filter(ImageFilter.MaxFilter(5)), bg_mask)
    alpha = Image.new("L", (width, height), 255)
    alpha.paste(0, mask=bg_mask)
    alpha.paste(soft, mask=rim)

    alpha = ImageChops.darker(alpha, orig_alpha)
    if mode in ("edge", "smart"):
        alpha = clean_small_debris(alpha)
    return _decontaminate(rgb, alpha, bg_color), bg_color


def _sample_color_at(rgba, x, y):
    """Lấy màu tại (x, y), lấy trung bình các điểm đục lân cận 3x3 gần màu để tránh nhiễu hạt ảnh."""
    width, height = rgba.size
    r0, g0, b0, a0 = rgba.getpixel((x, y))
    if a0 == 0:
        return None
    px = rgba.load()
    near = []
    for ny in range(max(0, y - 1), min(height, y + 2)):
        for nx in range(max(0, x - 1), min(width, x + 2)):
            r, g, b, a = px[nx, ny]
            if a > 128 and max(abs(r - r0), abs(g - g0), abs(b - b0)) <= 24:
                near.append((r, g, b))
    if not near:
        return (r0, g0, b0)
    n = len(near)
    return (round(sum(c[0] for c in near) / n),
            round(sum(c[1] for c in near) / n),
            round(sum(c[2] for c in near) / n))


def erase_color_at(image, xy, tolerance=DEFAULT_TOLERANCE):
    """Xóa toàn bộ điểm ảnh cùng màu với vị trí bấm xy (dùng để xóa thêm nền thứ 2, thứ 3...)."""
    rgba = image.convert("RGBA")
    x, y = int(xy[0]), int(xy[1])
    width, height = rgba.size
    if not (0 <= x < width and 0 <= y < height):
        return rgba, None
    target = _sample_color_at(rgba, x, y)
    if target is None:
        return rgba, None
    tol = max(1, min(200, int(tolerance)))
    orig_alpha = rgba.getchannel("A")
    rgb = rgba.convert("RGB")
    dist = _color_distance(rgb, target)
    opaque = orig_alpha.point(lambda v: 255 if v > 0 else 0)
    bg_mask = ImageChops.darker(dist.point(lambda v: 255 if v <= tol else 0), opaque)
    if not bg_mask.getbbox():
        return rgba, None

    fg_mask = ImageChops.darker(ImageChops.invert(bg_mask), opaque)
    fg_dist = _estimate_fg_contrast(dist, fg_mask, tol)
    lo = max(6, min(tol, tol // 2))
    hi = max(tol + 12, min(195, round(fg_dist * 0.85)))
    soft = dist.point(_soft_alpha_table(lo, hi))
    rim = ImageChops.subtract(bg_mask.filter(ImageFilter.MaxFilter(5)), bg_mask)
    alpha = Image.new("L", (width, height), 255)
    alpha.paste(0, mask=bg_mask)
    alpha.paste(soft, mask=rim)
    alpha = ImageChops.darker(alpha, orig_alpha)
    return _decontaminate(rgb, alpha, target), target


def erase_region_at(image, xy, tolerance=DEFAULT_TOLERANCE, flood_fn=None):
    """Xóa vùng nền liền màu tại tọa độ xy (cây đũa xóa nền) -> (ảnh RGBA mới, màu tại xy hoặc None)."""
    rgba = image.convert("RGBA")
    x, y = int(xy[0]), int(xy[1])
    width, height = rgba.size
    if not (0 <= x < width and 0 <= y < height):
        return rgba, None
    target = _sample_color_at(rgba, x, y)
    if target is None:
        return rgba, None
    tol = max(1, min(200, int(tolerance)))
    orig_alpha = rgba.getchannel("A")
    rgb = rgba.convert("RGB")
    dist = _color_distance(rgb, target)
    opaque = orig_alpha.point(lambda v: 255 if v > 0 else 0)
    allowed = ImageChops.darker(dist.point(lambda v: 255 if v <= tol else 0), opaque)
    bg_mask = _flood_mask(allowed, (x, y), flood_fn=flood_fn)
    if not bg_mask.getbbox():
        return rgba, None

    fg_mask = ImageChops.darker(ImageChops.invert(bg_mask), opaque)
    fg_dist = _estimate_fg_contrast(dist, fg_mask, tol)
    lo = max(6, min(tol, tol // 2))
    hi = max(tol + 12, min(195, round(fg_dist * 0.85)))
    soft = dist.point(_soft_alpha_table(lo, hi))
    rim = ImageChops.subtract(bg_mask.filter(ImageFilter.MaxFilter(5)), bg_mask)
    alpha = Image.new("L", (width, height), 255)
    alpha.paste(0, mask=bg_mask)
    alpha.paste(soft, mask=rim)
    alpha = ImageChops.darker(alpha, orig_alpha)
    return _decontaminate(rgb, alpha, target), target


def trim_transparent(image, pad=0):
    """Cắt sát các viền trong suốt quanh chủ thể -> (ảnh đã cắt, (left, top)) hoặc (image, (0, 0))."""
    if image.mode != "RGBA":
        return image, (0, 0)
    box = image.getchannel("A").getbbox()
    if not box:
        return image, (0, 0)
    pad = max(0, int(pad))
    width, height = image.size
    box = (max(0, box[0] - pad), max(0, box[1] - pad),
           min(width, box[2] + pad), min(height, box[3] + pad))
    if box == (0, 0, width, height):
        return image, (0, 0)
    return image.crop(box), (box[0], box[1])
