"""Phím giữ để dịch vùng màn hình: các phím có sẵn và phím người dùng tự ghi (tùy chỉnh).

Phím tùy chỉnh lưu dạng chuỗi: các phím bổ trợ (ctrl, alt, shift, win) rồi tối đa một phím chính,
nối bằng "+", ví dụ "alt", "ctrl+alt", "f8", "ctrl+q", "capslock". Phím chính không có tên riêng
lưu theo mã virtual key, ví dụ "vkc0".
Module này không gọi Windows: dùng được cho cả cài đặt, Bảng điều khiển và test.
"""

# Mã lưu trong cài đặt -> tên hiện cho người dùng.
PRESETS = {"shift": "Shift", "rshift": "Shift phải", "ctrl": "Ctrl", "rctrl": "Ctrl phải",
           "space": "Space (phím cách)"}
CUSTOM = "custom"
MODS = ("ctrl", "alt", "shift", "win")
MOD_LABELS = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win"}
# Virtual key của phím bổ trợ (cả trái, phải và mã chung) -> nhóm.
MOD_GROUP = {0x10: "shift", 0xA0: "shift", 0xA1: "shift", 0x11: "ctrl", 0xA2: "ctrl", 0xA3: "ctrl",
             0x12: "alt", 0xA4: "alt", 0xA5: "alt", 0x5B: "win", 0x5C: "win"}
_NAMED = {0x20: ("space", "Space"), 0x14: ("capslock", "Caps Lock"), 0x09: ("tab", "Tab"),
          0x0D: ("enter", "Enter"), 0x1B: ("esc", "Esc"), 0x08: ("backspace", "Backspace"),
          0x2D: ("insert", "Insert"), 0x2E: ("delete", "Delete"), 0x24: ("home", "Home"), 0x23: ("end", "End"),
          0x21: ("pageup", "Page Up"), 0x22: ("pagedown", "Page Down"), 0x26: ("up", "↑"),
          0x28: ("down", "↓"), 0x25: ("left", "←"), 0x27: ("right", "→"), 0x5D: ("menu", "Menu"),
          0x13: ("pause", "Pause"), 0x91: ("scrolllock", "Scroll Lock"), 0x90: ("numlock", "Num Lock"),
          0x2C: ("printscreen", "Print Screen"), 0xC0: ("backtick", "`"), 0xBD: ("minus", "-"),
          0xBB: ("equals", "="), 0xDB: ("lbracket", "["), 0xDD: ("rbracket", "]"), 0xDC: ("backslash", "\\"),
          0xBA: ("semicolon", ";"), 0xDE: ("quote", "'"), 0xBC: ("comma", ","), 0xBE: ("period", "."),
          0xBF: ("slash", "/"), 0x6A: ("num*", "Num *"), 0x6B: ("num+", "Num +"), 0x6D: ("num-", "Num -"),
          0x6E: ("num.", "Num ."), 0x6F: ("num/", "Num /")}
_VK_BY_NAME = {name: vk for vk, (name, _) in _NAMED.items()}


def key_name(vk):
    """Virtual key của phím chính -> tên lưu trong cài đặt."""
    if vk in _NAMED:
        return _NAMED[vk][0]
    if 0x70 <= vk <= 0x87:
        return f"f{vk - 0x70 + 1}"
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk).lower()
    if 0x60 <= vk <= 0x69:
        return f"num{vk - 0x60}"
    return f"vk{vk:02x}"


def key_vk(name):
    """Ngược lại của key_name; ValueError nếu không đọc được."""
    if name in _VK_BY_NAME:
        return _VK_BY_NAME[name]
    if len(name) == 1 and name.isascii() and name.isalnum():
        return ord(name.upper())
    if name[:1] == "f" and name[1:].isdigit() and 1 <= int(name[1:]) <= 24:
        return 0x70 + int(name[1:]) - 1
    if name[:3] == "num" and name[3:].isdigit() and len(name) == 4:
        return 0x60 + int(name[3:])
    if name[:2] == "vk":
        vk = int(name[2:], 16)
        if 0 < vk < 0xFF and vk not in MOD_GROUP and vk not in (0x01, 0x02, 0x04, 0x05, 0x06):
            return vk
    raise ValueError(f"Phím không hỗ trợ: {name}")


def parse(spec):
    """"ctrl+q" -> (frozenset({"ctrl"}), 0x51); "ctrl+alt" -> (frozenset({"ctrl", "alt"}), None).
    ValueError (lời nhắn tiếng Việt) nếu không dùng được."""
    mods, key = set(), None
    for part in (spec or "").lower().replace(" ", "").split("+"):
        if not part:
            continue
        if part in MODS:
            mods.add(part)
        elif key is None:
            key = key_vk(part)
        else:
            raise ValueError("Chỉ được một phím chính (kèm Ctrl / Alt / Shift / Win nếu muốn)")
    if not mods and key is None:
        raise ValueError("Chưa bấm phím nào")
    if mods == {"win"} and key is None:
        raise ValueError("Giữ riêng phím Win sẽ mở menu Start: hãy kèm thêm phím khác")
    return frozenset(mods), key


def make(mods, vk=None):
    """Nhóm phím bổ trợ + phím chính -> chuỗi lưu (đã kiểm tra)."""
    spec = "+".join([m for m in MODS if m in mods] + ([key_name(vk)] if vk is not None else []))
    parse(spec)
    return spec


def display(spec):
    """"ctrl+q" -> "Ctrl + Q"."""
    try:
        mods, vk = parse(spec)
    except ValueError:
        return "?"
    parts = [MOD_LABELS[m] for m in MODS if m in mods]
    if vk is not None:
        parts.append(key_label(vk))
    return " + ".join(parts)


def key_label(vk):
    """Tên phím chính hiện cho người dùng, ví dụ 0x14 -> "Caps Lock", 0x51 -> "Q"."""
    name = key_name(vk)
    if vk in _NAMED:
        return _NAMED[vk][1]
    if name[:2] == "vk":
        return f"Phím {vk:#04x}"
    if name[:3] == "num":
        return f"Num {name[3:]}"
    return name.upper()


def label(key, custom=""):
    """Tên phím giữ hiện cho người dùng (cài đặt region_hold_key, region_hold_custom)."""
    if key == CUSTOM:
        return display(custom)
    return PRESETS.get(key, PRESETS["shift"])


def valid(key, custom=""):
    if key == CUSTOM:
        try:
            parse(custom)
        except ValueError:
            return False
        return True
    return key in PRESETS


def from_recorded(mods, vk=None, right=frozenset()):
    """Phím người dùng vừa bấm trong hộp ghi phím -> (region_hold_key, region_hold_custom).
    mods: nhóm phím bổ trợ; right: nhóm nào bấm phím bên phải. Trùng phím có sẵn thì dùng phím có sẵn."""
    spec = make(mods, vk)
    preset = {"shift": "shift", "ctrl": "ctrl", "space": "space"}.get(spec)
    if preset in ("shift", "ctrl") and preset in right:
        preset = "r" + preset
    return (preset, "") if preset else (CUSTOM, spec)
