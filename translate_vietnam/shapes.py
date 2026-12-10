"""Hình học các hình vẽ kiểu Paint (không cần giao diện): đa giác đều, ngôi sao, mũi tên khối, khung chú thích,
trái tim, tia chớp, đường cong Bézier, nét đứt.

Mọi hình "kéo khung" được định nghĩa trong ô vuông đơn vị [0, 1] x [0, 1] (y hướng xuống) rồi kéo giãn vào khung
người dùng vừa kéo; kết quả là danh sách đường (điểm, khép kín hay không) dùng chung cho xem trước trên màn hình và
ảnh chép ra.
"""
import math

# Thư viện hình, theo thứ tự trên thanh công cụ: (mã, tên)
GALLERY = (
    ("line", "Đường thẳng"), ("arrow", "Mũi tên chỉ"), ("curve", "Đường cong"), ("rect", "Hình chữ nhật"),
    ("ellipse", "Hình tròn, elip"), ("roundrect", "Hình chữ nhật bo góc"), ("polygon", "Đa giác"),
    ("triangle", "Tam giác"), ("rtriangle", "Tam giác vuông"), ("diamond", "Hình thoi"), ("pentagon", "Ngũ giác"),
    ("hexagon", "Lục giác"), ("arrow_r", "Mũi tên khối phải"), ("arrow_l", "Mũi tên khối trái"),
    ("arrow_u", "Mũi tên khối lên"), ("arrow_d", "Mũi tên khối xuống"), ("star4", "Sao 4 cánh"),
    ("star5", "Sao 5 cánh"), ("star6", "Sao 6 cánh"), ("callout_rect", "Khung chú thích chữ nhật"),
    ("callout_oval", "Khung chú thích bầu dục"), ("callout_cloud", "Khung chú thích đám mây"),
    ("heart", "Trái tim"), ("lightning", "Tia chớp"),
)
NAMES = dict(GALLERY)
# vẽ bằng cách kéo một khung (giữ Shift: khung vuông)
BOX_KINDS = frozenset(kind for kind, _ in GALLERY if kind not in ("line", "arrow", "curve", "polygon"))
LINE_KINDS = frozenset(("line", "arrow", "curve"))  # đường hở: không tô
FILLABLE = BOX_KINDS | {"polygon"}


def _normalize(points):
    """Kéo giãn các điểm cho vừa khít ô đơn vị."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    x0, y0 = min(xs), min(ys)
    w, h = (max(xs) - x0) or 1, (max(ys) - y0) or 1
    return [((x - x0) / w, (y - y0) / h) for x, y in points]


def _regular(n, inner=None):
    """Đa giác đều n đỉnh (inner: ngôi sao n cánh, inner là tỉ lệ bán kính trong), đỉnh hướng lên."""
    count = n * 2 if inner else n
    points = []
    for i in range(count):
        angle = math.radians(-90 + i * 360 / count)
        r = inner if inner and i % 2 else 1.0
        points.append((math.cos(angle) * r, math.sin(angle) * r))
    return _normalize(points)


_ARROW_R = [(0, .28), (.58, .28), (.58, 0), (1, .5), (.58, 1), (.58, .72), (0, .72)]
UNIT = {
    "triangle": [(.5, 0), (1, 1), (0, 1)],
    "rtriangle": [(0, 0), (1, 1), (0, 1)],
    "diamond": [(.5, 0), (1, .5), (.5, 1), (0, .5)],
    "pentagon": _regular(5),
    "hexagon": [(.25, 0), (.75, 0), (1, .5), (.75, 1), (.25, 1), (0, .5)],
    "arrow_r": _ARROW_R,
    "arrow_l": [(1 - x, y) for x, y in _ARROW_R],
    "arrow_u": [(y, 1 - x) for x, y in _ARROW_R],
    "arrow_d": [(y, x) for x, y in _ARROW_R],
    "star4": _regular(4, 0.32),
    "star5": _regular(5, 0.40),
    "star6": _regular(6, 0.56),
    "lightning": _normalize([(.32, 0), (.74, 0), (.52, .37), (.8, .37), (.2, 1), (.38, .54), (.14, .54)]),
}


def _map(points, box):
    left, top, right, bottom = box
    w, h = right - left, bottom - top
    return [(left + x * w, top + y * h) for x, y in points]


def norm_box(p, q):
    (x0, y0), (x1, y1) = p, q
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def _steps(length, per=3.0, low=8, high=180):
    return int(min(high, max(low, length / per)))


def ellipse_points(box, start=0.0, sweep=360.0, n=None):
    """Các điểm trên elip nội tiếp khung, từ góc start (độ, 90 là đáy vì y hướng xuống) quét sweep độ."""
    left, top, right, bottom = box
    cx, cy, rx, ry = (left + right) / 2, (top + bottom) / 2, (right - left) / 2, (bottom - top) / 2
    if n is None:
        n = _steps(math.pi * (rx + ry) * abs(sweep) / 360, per=2.5)
    closed = abs(sweep) >= 360
    count = n if closed else n + 1
    return [(cx + rx * math.cos(math.radians(start + sweep * i / n)),
             cy + ry * math.sin(math.radians(start + sweep * i / n))) for i in range(count)]


def _arc(cx, cy, r, start, n=6):
    """Cung 90° bán kính r quanh (cx, cy) từ góc start (độ)."""
    return [(cx + r * math.cos(math.radians(start + 90 * i / n)), cy + r * math.sin(math.radians(start + 90 * i / n)))
            for i in range(n + 1)]


def _round_corners(box, r):
    """Bốn góc bo của hình chữ nhật, theo chiều kim đồng hồ: trên phải, dưới phải, dưới trái, trên trái."""
    left, top, right, bottom = box
    r = max(0.0, min(r, (right - left) / 2, (bottom - top) / 2))
    n = max(2, min(10, int(r / 2)))
    return (_arc(right - r, top + r, r, -90, n), _arc(right - r, bottom - r, r, 0, n),
            _arc(left + r, bottom - r, r, 90, n), _arc(left + r, top + r, r, 180, n))


def round_rect_points(box, r):
    tr, br, bl, tl = _round_corners(box, r)
    return tr + br + bl + tl


def _bump(a, b, center, height):
    """Một ngấn mây: đường cong từ a tới b phồng ra phía ngoài (xa center)."""
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy) or 1
    nx, ny = -dy / length, dx / length
    if (mx - center[0]) * nx + (my - center[1]) * ny < 0:
        nx, ny = -nx, -ny
    cx, cy = mx + nx * length * height, my + ny * length * height
    return [((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * cx + t * t * b[0],
             (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * cy + t * t * b[1]) for t in (i / 8 for i in range(8))]


def _cloud_unit():
    bumps, points = 10, []
    ring = [(math.cos(math.radians(-72 + i * 360 / bumps)), math.sin(math.radians(-72 + i * 360 / bumps)))
            for i in range(bumps)]
    for i in range(bumps):
        points += _bump(ring[i], ring[(i + 1) % bumps], (0, 0), 0.75)
    return _normalize(points)


_CLOUD = _cloud_unit()
_CLOUD_BUBBLES = ((.27, .86, .065, .05), (.18, .935, .045, .035), (.11, .975, .028, .02))


def _heart_unit():
    points = []
    for i in range(96):
        t = 2 * math.pi * i / 96
        points.append((16 * math.sin(t) ** 3,
                       -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))))
    return _normalize(points)


_HEART = _heart_unit()


def box_paths(kind, box):
    """Hình kéo khung -> danh sách (điểm, khép kín) trên ảnh. Phần tử đầu là thân hình (để tô và viền)."""
    left, top, right, bottom = box
    w, h = right - left, bottom - top
    if kind == "rect":
        return [([(left, top), (right, top), (right, bottom), (left, bottom)], True)]
    if kind == "ellipse":
        return [(ellipse_points(box), True)]
    if kind == "roundrect":
        return [(round_rect_points(box, min(w, h) * 0.18), True)]
    if kind == "callout_rect":
        body = (left, top, right, top + h * 0.76)
        tr, br, bl, tl = _round_corners(body, min(w, h * 0.76) * 0.14)
        base = body[3]
        tail = [(left + w * 0.40, base), (left + w * 0.12, bottom), (left + w * 0.22, base)]
        return [(tr + br + tail + bl + tl, True)]
    if kind == "callout_oval":
        body = (left, top, right, top + h * 0.8)
        return [(ellipse_points(body, 128, 344) + [(left + w * 0.12, bottom)], True)]
    if kind == "callout_cloud":
        body = (left, top, right, top + h * 0.78)
        paths = [(_map(_CLOUD, body), True)]
        for cx, cy, rx, ry in _CLOUD_BUBBLES:
            paths.append((ellipse_points((left + (cx - rx) * w, top + (cy - ry) * h,
                                          left + (cx + rx) * w, top + (cy + ry) * h), n=24), True))
        return paths
    if kind == "heart":
        return [(_map(_HEART, box), True)]
    return [(_map(UNIT[kind], box), True)]


# ---------------------------------------------------------------- đường cong

def bezier(p0, c1, c2, p3, n=None):
    if n is None:
        n = _steps(math.dist(p0, c1) + math.dist(c1, c2) + math.dist(c2, p3), per=3, low=12, high=160)
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
        out.append((a * p0[0] + b * c1[0] + c * c2[0] + d * p3[0], a * p0[1] + b * c1[1] + c * c2[1] + d * p3[1]))
    return out


def curve_points(points):
    """Đường cong: [đầu, cuối] (chưa uốn: đường thẳng) hoặc [đầu, cuối, điều khiển 1, điều khiển 2]."""
    if len(points) < 4:
        return [points[0], points[-1]]
    p0, p3, c1, c2 = points[:4]
    return bezier(p0, c1, c2, p3)


def bend(points, mouse, stage):
    """Uốn đường cong như Paint. Lần uốn 1: cả cong đi qua chỗ chuột. Lần uốn 2: chỉ nửa gần chuột đi qua đó."""
    p0, p3 = points[0], points[1]
    if stage == 1 or len(points) < 4:
        c = ((mouse[0] - 0.125 * (p0[0] + p3[0])) / 0.75, (mouse[1] - 0.125 * (p0[1] + p3[1])) / 0.75)
        return [p0, p3, c, c]
    c1, c2 = points[2], points[3]
    third, two_thirds = bezier(p0, c1, c2, p3, 3)[1:3]
    if math.dist(mouse, third) <= math.dist(mouse, two_thirds):  # B(1/3) = 8/27 p0 + 12/27 c1 + 6/27 c2 + 1/27 p3
        c1 = tuple((27 * m - 8 * a - 6 * b - d) / 12 for m, a, b, d in zip(mouse, p0, c2, p3))
    else:  # B(2/3) = 1/27 p0 + 6/27 c1 + 12/27 c2 + 8/27 p3
        c2 = tuple((27 * m - a - 6 * b - 8 * d) / 12 for m, a, b, d in zip(mouse, p0, c1, p3))
    return [p0, p3, c1, c2]


# ---------------------------------------------------------------- nét đứt, hình gần đúng

def dashes(points, closed, on, off):
    """Chia đường thành các đoạn nét đứt dài on, cách off."""
    pts = list(points) + ([points[0]] if closed and points else [])
    if len(pts) < 2 or on <= 0:
        return [pts]
    out, cur, drawing, left = [], [pts[0]], True, on
    for a, b in zip(pts, pts[1:]):
        seg, pos = math.dist(a, b), 0.0
        while seg - pos > left:
            pos += left
            t = pos / seg
            p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            if drawing:
                cur.append(p)
                out.append(cur)
            else:
                cur = [p]
            drawing = not drawing
            left = on if drawing else off
        left -= seg - pos
        if drawing:
            cur.append(b)
    if drawing and len(cur) > 1:
        out.append(cur)
    return out


def bounds(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def inside_polygon(point, polygon):
    """Điểm nằm trong đa giác (luật chẵn lẻ)."""
    x, y = point
    inside = False
    j = len(polygon) - 1
    for i in range(len(polygon)):
        (xi, yi), (xj, yj) = polygon[i], polygon[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-9) + xi:
            inside = not inside
        j = i
    return inside
