"""Nhận biết lúc người dùng nhấn Ctrl+X (cắt) để sửa chính tả đoạn vừa cắt, và lúc giữ riêng
một phím (mặc định Shift, người dùng chọn được) để mở khung chọn vùng màn hình cần dịch.

Dùng Raw Input của Windows ở chế độ chỉ nghe (RIDEV_INPUTSINK): app nhận một bản sao
của phím vừa nhấn, không chặn và không làm chậm bàn phím, không cần quyền quản trị.
App chỉ ghi lại thời điểm nhấn Ctrl+X, Ctrl+C và lúc giữ / nhả phím giữ, không lưu hay gửi phím
nào khác, và chỉ đăng ký nghe khi tính năng sửa chính tả hoặc giữ phím để dịch đang bật.
Chuột chỉ được nghe trong lúc đang giữ phím (để Shift+lăn chuột, Shift+bấm chuột không mở khung).

Riêng phím giữ có phím chính (Space, hoặc phím tự ghi như F8, Ctrl+Q): chỉ nghe thì lúc giữ Space
trang web / PDF sẽ cuộn đi, ô đang gõ có thêm dấu cách / chữ. Vì vậy khi chọn các phím này (và chỉ
khi đó) app đặt thêm một hook bàn phím: tạm giữ lại phím chính, nhả nhanh thì gõ lại phím đó, gõ phím
khác trong lúc giữ thì gõ phím chính trước rồi tới phím đó, giữ đủ lâu thì mở khung và bỏ phím đó.
"""
import ctypes
import os
import threading
import time
from ctypes import wintypes

from . import holdkeys

user32 =ctypes.WinDLL("user32", use_last_error=True)

WM_INPUT = 0x00FF
RIDEV_REMOVE = 0x00000001
RIDEV_INPUTSINK = 0x00000100
RID_INPUT = 0x10000003
RIM_TYPEMOUSE, RIM_TYPEKEYBOARD = 0, 1
RI_KEY_BREAK = 0x01
RI_KEY_E0 = 0x02  # phím mở rộng: Ctrl phải
SC_RSHIFT = 0x36  # mã quét của Shift phải
RI_MOUSE_PRESS = 0x0001 | 0x0004 | 0x0010 | 0x0040 | 0x0100  # nhấn nút trái / phải / giữa / phụ
RI_MOUSE_WHEEL_ANY = 0x0400 | 0x0800  # lăn chuột dọc / ngang
HID_USAGE_PAGE_GENERIC, HID_USAGE_MOUSE, HID_USAGE_KEYBOARD = 0x01, 0x02, 0x06
VK_LBUTTON, VK_RBUTTON, VK_MBUTTON = 0x01, 0x02, 0x04
VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN = 0x10, 0x11, 0x12, 0x5B, 0x5C
VK_LSHIFT, VK_RSHIFT, VK_LCONTROL, VK_RCONTROL = 0xA0, 0xA1, 0xA2, 0xA3
VK_C, VK_X, VK_INSERT, VK_SPACE, VK_PACKET = 0x43, 0x58, 0x2D, 0x20, 0xE7
CUT_WINDOW = 2.0  # giây: clipboard đổi trong khoảng này sau Ctrl+X mới tính là cắt
HOLD_SECONDS = 0.6  # giữ riêng phím giữ lâu chừng này thì mở khung chọn vùng màn hình
# Phím giữ (tên giống config.HOLD_KEYS): virtual key, chỉ tính phím bên phải.
HOLD_KEY_VK = {"shift": (VK_SHIFT, False), "rshift": (VK_SHIFT, True),
               "ctrl": (VK_CONTROL, False), "rctrl": (VK_CONTROL, True), "space": (VK_SPACE, False)}
# Lúc mở khung: phím phải đang được nhấn, các phím không được nhấn cùng (ngoài Alt / Win / nút chuột).
# Space bị hook giữ lại nên Windows không thấy nó đang nhấn: hỏi hook (None).
_HOLD_STATE = {"shift": (VK_SHIFT, (VK_CONTROL,)), "rshift": (VK_RSHIFT, (VK_LSHIFT, VK_CONTROL)),
               "ctrl": (VK_CONTROL, (VK_SHIFT,)), "rctrl": (VK_RCONTROL, (VK_LCONTROL, VK_SHIFT)),
               "space": (None, (VK_SHIFT, VK_CONTROL))}

# Hook bàn phím (chỉ dùng khi phím giữ là Space)
WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_SYSKEYDOWN = 0x0100, 0x0104
LLKHF_EXTENDED, LLKHF_INJECTED, LLKHF_UP = 0x01, 0x10, 0x80
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x0001, 0x0002, 0x0004
INJECT_TAG = 0x54564E53  # đánh dấu phím app tự gõ lại, để hook cho qua
VK_MASK = 0xE8  # phím không gán: gõ để nhả Alt / Win không mở menu / Start


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wintypes.USHORT), ("usUsage", wintypes.USHORT),
                ("dwFlags", wintypes.DWORD), ("hwndTarget", wintypes.HWND)]


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", wintypes.DWORD), ("dwSize", wintypes.DWORD),
                ("hDevice", wintypes.HANDLE), ("wParam", wintypes.WPARAM)]


class RAWKEYBOARD(ctypes.Structure):
    _fields_ = [("MakeCode", wintypes.USHORT), ("Flags", wintypes.USHORT), ("Reserved", wintypes.USHORT),
                ("VKey", wintypes.USHORT), ("Message", wintypes.UINT), ("ExtraInformation", wintypes.ULONG)]


class RAWMOUSE(ctypes.Structure):
    # usFlags rồi tới một union 4 byte: có 2 byte đệm ở giữa.
    _fields_ = [("usFlags", wintypes.USHORT), ("_pad", wintypes.USHORT),
                ("usButtonFlags", wintypes.USHORT), ("usButtonData", wintypes.USHORT),
                ("ulRawButtons", wintypes.ULONG), ("lLastX", wintypes.LONG), ("lLastY", wintypes.LONG),
                ("ulExtraInformation", wintypes.ULONG)]


class _RAWDATA(ctypes.Union):
    _fields_ = [("keyboard", RAWKEYBOARD), ("mouse", RAWMOUSE)]


class RAWINPUT(ctypes.Structure):
    _anonymous_ = ("data",)
    _fields_ = [("header", RAWINPUTHEADER), ("data", _RAWDATA)]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):  # chỉ để INPUT có đúng kích thước
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTDATA(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("data",)
    _fields_ = [("type", wintypes.DWORD), ("data", _INPUTDATA)]


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HANDLE
user32.UnhookWindowsHookEx.argtypes = [wintypes.HANDLE]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.CallNextHookEx.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
_kernel32.GetModuleHandleW.restype = wintypes.HMODULE

user32.RegisterRawInputDevices.argtypes =[ctypes.POINTER(RAWINPUTDEVICE), wintypes.UINT, wintypes.UINT]
user32.RegisterRawInputDevices.restype = wintypes.BOOL
user32.GetRawInputData.argtypes = [wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p,
                                   ctypes.POINTER(wintypes.UINT), wintypes.UINT]
user32.GetRawInputData.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
WINEVENTPROC = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND, wintypes.LONG,
                                  wintypes.LONG, wintypes.DWORD, wintypes.DWORD)
user32.SetWinEventHook.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE, WINEVENTPROC,
                                   wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]
user32.SetWinEventHook.restype = wintypes.HANDLE
EVENT_SYSTEM_FOREGROUND = 0x0003
WINEVENT_OUTOFCONTEXT = 0x0000

_lock = threading.Lock()
_last_cut = float("-inf")
_last_copy = float("-inf")
_OWN_PID = os.getpid()


def classify_key(vk, *, ctrl, alt=False, shift=False, win=False):
    """Một lần nhấn phím: "cut" (Ctrl+X), "copy" (Ctrl+C, Ctrl+Insert) hoặc None."""
    if not ctrl or alt or win:
        return None  # Ctrl+Alt là AltGr trên một số bàn phím: không phải lệnh cắt
    if vk == VK_X and not shift:
        return "cut"
    if vk in (VK_C, VK_INSERT):
        return "copy"
    return None


def record(kind, now=None):
    global _last_cut, _last_copy
    now = time.monotonic() if now is None else now
    with _lock:
        if kind == "cut":
            _last_cut = now
        elif kind == "copy":
            _last_copy = now


def cut_pending(now=None) -> bool:
    """Lần nhấn gần nhất là Ctrl+X và mới trong CUT_WINDOW giây."""
    now = time.monotonic() if now is None else now
    with _lock:
        return _last_cut >= _last_copy and 0 <= now - _last_cut <= CUT_WINDOW


def consume_cut():
    """Đã nhận lần cắt này: các lần clipboard đổi sau đó là copy bình thường."""
    global _last_cut
    with _lock:
        _last_cut = float("-inf")


def read_event(lparam):
    """Đọc WM_INPUT: ("key", virtual key, đang nhấn xuống, là phím bên phải), ("mouse", cờ nút chuột)
    hoặc None."""
    header_size = ctypes.sizeof(RAWINPUTHEADER)
    size = wintypes.UINT(0)
    if user32.GetRawInputData(lparam, RID_INPUT, None, ctypes.byref(size), header_size) != 0 or not size.value:
        return None
    buffer = ctypes.create_string_buffer(max(size.value, ctypes.sizeof(RAWINPUT)))
    if user32.GetRawInputData(lparam, RID_INPUT, buffer, ctypes.byref(size), header_size) in (0, 0xFFFFFFFF):
        return None
    raw = RAWINPUT.from_buffer(buffer)
    if raw.header.dwType == RIM_TYPEKEYBOARD:
        kb = raw.keyboard
        right = ((kb.VKey == VK_SHIFT and kb.MakeCode == SC_RSHIFT)
                 or (kb.VKey == VK_CONTROL and bool(kb.Flags & RI_KEY_E0)))
        return "key", kb.VKey, not kb.Flags & RI_KEY_BREAK, right
    if raw.header.dwType == RIM_TYPEMOUSE:
        return "mouse", raw.mouse.usButtonFlags
    return None


def _down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def _foreground_is_own_app():
    """Cắt chữ trong chính Bảng điều khiển (ví dụ ô API key) thì không sửa."""
    return _is_own_window(user32.GetForegroundWindow())


def _is_own_window(hwnd):
    if not hwnd:
        return False
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value == _OWN_PID


def _mods_now():
    """Các nhóm phím bổ trợ đang nhấn: {"ctrl", "alt", "shift", "win"}."""
    return frozenset(group for group, vks in (("ctrl", (VK_CONTROL,)), ("alt", (VK_MENU,)), ("shift", (VK_SHIFT,)),
                                              ("win", (VK_LWIN, VK_RWIN))) if any(_down(vk) for vk in vks))


def _key_alone(name):
    """Lúc này chỉ có phím giữ name đang được nhấn: không kèm phím bổ trợ khác hay nút chuột."""
    if any(_down(vk) for vk in (VK_LBUTTON, VK_RBUTTON, VK_MBUTTON)):
        return False
    if name == holdkeys.CUSTOM:
        combo = hold.combo()
        if not combo:
            return False
        mods, key = combo
        return _mods_now() == mods and (key is None or key_gate.holding())
    held, excluded = _HOLD_STATE.get(name, _HOLD_STATE["shift"])
    held_now = key_gate.holding() if held is None else _down(held)
    return held_now and not any(_down(vk) for vk in excluded + (VK_MENU, VK_LWIN, VK_RWIN))


def _start_timer(seconds, fn):
    timer = threading.Timer(seconds, fn)
    timer.daemon = True
    timer.start()


class KeyHold:
    """Nhận ra lúc người dùng giữ riêng phím giữ (key_name, mặc định Shift) đủ lâu: không kèm phím khác,
    nút chuột hay lăn chuột.

    key() / mouse() chạy trên luồng nhận Raw Input; on_hold() chạy trên luồng hẹn giờ.
    Mỗi lần giữ phím chỉ gọi on_hold một lần.
    """

    def __init__(self, *, key_name="shift", custom="", seconds=HOLD_SECONDS, start_timer=None, alone=None,
                 clock=time.monotonic, mods_now=None):
        self.enabled = False
        self.on_hold = None
        self.watch_mouse = None  # hàm(bool): nghe chuột chỉ trong lúc đang giữ phím
        self.mask_keys = None  # hàm(): gõ phím "che" để nhả Alt / Win không mở menu (phím tùy chỉnh)
        self.key_name = key_name  # đổi được lúc đang chạy (cài đặt "Phím giữ")
        self.custom = custom  # phím tự ghi khi key_name là "custom", ví dụ "ctrl+alt", "f8"
        self.seconds = seconds
        self._start_timer = start_timer or _start_timer
        self._alone = alone or (lambda: _key_alone(self.key_name))
        self._clock = clock
        self._mods_now = mods_now or _mods_now
        self._parsed = (None, None)
        self._lock = threading.Lock()
        self._token = 0
        self._holding = False
        self._spoiled = False  # lần giữ này đã kèm phím / chuột khác, hoặc đã mở khung
        self._fired = False  # lần giữ này đã mở khung
        self._last_press = float("-inf")

    def reset(self):
        """Quên lần giữ phím đang dở (ngừng nghe giữa chừng: có thể không thấy lúc nhả phím)."""
        with self._lock:
            self._token += 1  # hẹn giờ đang chờ không mở khung nữa
            self._holding = self._spoiled = False

    @property
    def fired(self):
        return self._fired

    @property
    def spoiled(self):
        return self._spoiled and not self._fired

    def combo(self):
        """Phím tùy chỉnh: (nhóm phím bổ trợ, virtual key của phím chính hoặc None); None nếu không dùng."""
        if self.key_name != holdkeys.CUSTOM:
            return None
        spec, parsed = self._parsed
        if spec != self.custom:
            try:
                parsed = holdkeys.parse(self.custom)
            except ValueError:
                parsed = None
            self._parsed = (self.custom, parsed)
        return parsed

    def gate_target(self):
        """Phím chính hook phải giữ lại (Space, hoặc phím chính của phím tùy chỉnh): (vk, nhóm phím bổ trợ)."""
        if self.key_name == "space":
            return VK_SPACE, frozenset()
        combo = self.combo()
        if combo and combo[1] is not None:
            return combo[1], combo[0]
        return None

    def _is_hold_key(self, vk, down, right):
        if self.key_name != holdkeys.CUSTOM:
            hold_vk, right_only = HOLD_KEY_VK.get(self.key_name, HOLD_KEY_VK["shift"])
            return vk == hold_vk and (right or not right_only)
        combo = self.combo()
        if not combo:
            return False
        mods, key = combo
        if key is not None:
            return vk == key
        group = holdkeys.MOD_GROUP.get(vk)
        if group not in mods:
            return False
        if not down:
            return True  # nhả một phím của tổ hợp
        now = set(self._mods_now())
        now.add(group)
        return now == mods  # đủ các phím của tổ hợp, không thừa phím bổ trợ nào

    def key(self, vk, down, right=False):
        if not self.enabled:
            return
        watch = token = None
        is_hold_key = self._is_hold_key(vk, down, right)
        with self._lock:
            now = self._clock()
            if is_hold_key:
                repeat = down and self._holding and now - self._last_press < 1.5
                self._last_press = now
                if repeat:
                    return  # Windows tự lặp phím khi đang giữ
                self._holding, self._spoiled, watch = down, False, down
                if down:
                    self._fired = False
                    self._token += 1
                    token = self._token
            elif down and self._holding and not self._spoiled:
                self._spoiled, watch = True, False  # gõ chữ hoa, Shift+mũi tên, Ctrl+C, Ctrl+Shift (bộ gõ)...
        if watch is not None and self.watch_mouse:
            self.watch_mouse(watch)
        if token is not None:
            self._start_timer(self.seconds, lambda: self._fire(token))

    def mouse(self, button_flags):
        if not button_flags & (RI_MOUSE_PRESS | RI_MOUSE_WHEEL_ANY):
            return
        with self._lock:
            if not self._holding or self._spoiled:
                return
            self._spoiled = True  # Shift+lăn chuột (cuộn ngang), Shift+bấm (bôi đen), Ctrl+lăn (phóng to)...
        if self.watch_mouse:
            self.watch_mouse(False)

    def _fire(self, token):
        with self._lock:
            ready = self.enabled and self._holding and not self._spoiled and token == self._token
            if ready:
                self._spoiled = True
                self._fired = bool(self._alone())  # kiểm tra trong khóa: hook đọc fired ngay sau đó
        if not (ready and self._fired):
            return
        combo = self.combo()
        if combo and combo[0] & {"alt", "win"} and self.mask_keys:
            self.mask_keys()  # nhả Alt sau đó không mở menu, nhả Win không mở Start
        if self.on_hold:
            self.on_hold()


hold = KeyHold()
_listen_hwnd = None


def _watch_mouse(enabled):
    """Nghe nút chuột / lăn chuột trong lúc đang giữ phím. Gọi trên luồng sở hữu cửa sổ nghe."""
    if enabled and not _listen_hwnd:
        return
    device = RAWINPUTDEVICE(HID_USAGE_PAGE_GENERIC, HID_USAGE_MOUSE,
                            RIDEV_INPUTSINK if enabled else RIDEV_REMOVE, _listen_hwnd if enabled else None)
    user32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(RAWINPUTDEVICE))


hold.watch_mouse = _watch_mouse


def _send_keys(events):
    """Gõ lại các phím (vk, scan, cờ của hook, dwExtraInfo, nhả phím) theo đúng thứ tự."""
    inputs = (INPUT * len(events))()
    for item, (vk, scan, flags, extra, up) in zip(inputs, events):
        item.type = INPUT_KEYBOARD
        ki_flags = (KEYEVENTF_EXTENDEDKEY if flags & LLKHF_EXTENDED else 0) | (KEYEVENTF_KEYUP if up else 0)
        if vk == VK_PACKET:  # chữ Unicode do bộ gõ (UniKey, EVKey...) gửi
            vk, ki_flags = 0, ki_flags | KEYEVENTF_UNICODE
        item.ki = KEYBDINPUT(vk, scan, ki_flags, 0, extra)
    user32.SendInput(len(events), inputs, ctypes.sizeof(INPUT))


def _mask_keys():
    _send_keys([(VK_MASK, 0, 0, INJECT_TAG, False), (VK_MASK, 0, 0, INJECT_TAG, True)])


hold.mask_keys = _mask_keys


def release_masked(vk, scan, flags):
    """Hook đã chặn lần nhả Alt / Win của phím tắt chỉ gồm phím bổ trợ: gõ phím không gán rồi mới nhả,
    để Windows không mở thanh menu / menu Start."""
    _send_keys([(VK_MASK, 0, 0, INJECT_TAG, False), (VK_MASK, 0, 0, INJECT_TAG, True),
                (vk, scan, flags, INJECT_TAG, True)])


def send_copy():
    """Gõ Ctrl+C để copy đoạn đang bôi đen (phím dịch tùy chỉnh). Ctrl đang được giữ thì chỉ gõ C."""
    c = (VK_C, user32.MapVirtualKeyW(VK_C, 0), 0, INJECT_TAG)
    ctrl = (VK_LCONTROL, user32.MapVirtualKeyW(VK_LCONTROL, 0), 0, INJECT_TAG)
    keys = [c + (False,), c + (True,)]
    if not _down(VK_CONTROL):
        keys = [ctrl + (False,)] + keys + [ctrl + (True,)]
    _send_keys(keys)


class KeyGate:
    """Khi phím giữ có phím chính (Space, hoặc phím tùy chỉnh như F8, Ctrl+Q): hook bàn phím giữ lại
    phím chính cho tới khi biết người dùng muốn gì. Phím chính lấy từ hold.gate_target().

    - Nhả trước khi đủ thời gian giữ: gõ lại phím đó (lúc nhả phím), ví dụ một dấu cách, Ctrl+Q.
    - Nhấn phím khác lúc đang giữ (gõ nhanh, phím đè nhau): gõ phím chính rồi tới phím đó, đúng thứ tự.
    - Bấm / lăn chuột lúc đang giữ: lần lặp phím tiếp theo cho phím chính đi qua như bình thường.
    - Phím bổ trợ đang nhấn khác với tổ hợp đã chọn (Ctrl+Space đổi bộ gõ...): cho qua, không giữ.
    - Giữ đủ lâu (khung chọn vùng đã mở): bỏ phím đó, không gõ gì.

    on_key() chạy trên luồng của hook (luồng cửa sổ ẩn) và trả về True nếu chặn phím.
    """

    IDLE, WAITING, PASSED, SWALLOW = range(4)

    def __init__(self, hold_, *, send=None, mods_now=None):
        self.hold = hold_
        self._send = send or _send_keys
        self._mods_now = mods_now or _mods_now
        self.state = self.IDLE
        self._scan = self._flags = 0

    def holding(self):
        return self.state == self.WAITING

    def reset(self):
        self.state = self.IDLE

    def _main(self, vk, up):
        return vk, self._scan, self._flags & LLKHF_EXTENDED, INJECT_TAG, up

    def on_key(self, vk, scan, flags, extra, down):
        if extra == INJECT_TAG:
            return False  # phím app vừa gõ lại
        target = self.hold.gate_target()
        if not target:
            self.state = self.IDLE
            return False
        key, mods = target
        if vk != key:
            if down and self.state == self.WAITING:
                self.state = self.PASSED
                self.hold.key(vk, True)  # phím khác: không mở khung
                self._send([self._main(key, False), (vk, scan, flags, extra, False)])
                return True
            return False
        if down:
            if self.state == self.IDLE:
                self._scan, self._flags = scan, flags
                self.state = self.WAITING if self._mods_now() == mods else self.PASSED
            elif self.state == self.WAITING:
                if self.hold.fired:
                    self.state = self.SWALLOW
                elif self.hold.spoiled:
                    self.state = self.PASSED  # phím lặp này thành lần nhấn bình thường
            self.hold.key(key, True)
            return self.state in (self.WAITING, self.SWALLOW)
        self.hold.key(key, False)  # trước khi xem fired: khung không thể mở sau lúc này
        state, self.state = self.state, self.IDLE
        if state == self.WAITING and not self.hold.fired:
            self._send([self._main(key, False), self._main(key, True)])  # nhấn nhanh: gõ lại phím đó
        return state in (self.WAITING, self.SWALLOW)


key_gate = KeyGate(hold)
_hook = None


@HOOKPROC
def _keyboard_hook(code, wparam, lparam):
    try:
        if code == 0:
            info = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            down = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
            if key_gate.on_key(info.vkCode, info.scanCode, info.flags, info.dwExtraInfo, down):
                return 1
    except Exception:
        pass
    return user32.CallNextHookEx(None, code, wparam, lparam)


def _set_gate_hook(enabled):
    """Đặt / gỡ hook giữ phím chính của phím giữ (Space, F8, Ctrl+Q...). Gọi trên luồng có vòng nhận message (cửa sổ ẩn)."""
    global _hook
    if enabled and not _hook:
        key_gate.reset()
        _hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, _keyboard_hook, _kernel32.GetModuleHandleW(None), 0)
    elif not enabled and _hook:
        user32.UnhookWindowsHookEx(_hook)
        _hook = None
        key_gate.reset()
    return bool(_hook) == bool(enabled)


def handle_raw_input(lparam):
    """Gọi trong window procedure khi nhận WM_INPUT. Không bao giờ ném lỗi."""
    try:
        event = read_event(lparam)
        if not event:
            return
        if event[0] == "mouse":
            hold.mouse(event[1])
            return
        _, vk, down, right = event
        target = hold.gate_target() if _hook else None
        if not (target and vk == target[0]):  # phím hook giữ lại: hook đã báo cho hold
            hold.key(vk, down, right)
        if not down:
            return
        kind = classify_key(vk, ctrl=_down(VK_CONTROL), alt=_down(VK_MENU),
                            shift=_down(VK_SHIFT), win=_down(VK_LWIN) or _down(VK_RWIN))
        if kind and not _foreground_is_own_app():
            record(kind)
    except Exception:
        pass


_own_foreground = False  # cửa sổ của app đang được chọn: Raw Input bàn phím đang tạm gỡ
_foreground_hook = None


def _register_keyboard(hwnd, enabled) -> bool:
    device = RAWINPUTDEVICE(HID_USAGE_PAGE_GENERIC, HID_USAGE_KEYBOARD,
                            RIDEV_INPUTSINK if enabled else RIDEV_REMOVE, hwnd if enabled else None)
    return bool(user32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(RAWINPUTDEVICE)))


def set_listening(hwnd, enabled) -> bool:
    """Bật / tắt nghe bàn phím cho cửa sổ ẩn hwnd. Gọi trên luồng sở hữu cửa sổ đó."""
    global _listen_hwnd
    if enabled and _own_foreground:
        ok = True  # cửa sổ của app đang được chọn: đăng ký khi người dùng chuyển sang app khác
    else:
        ok = _register_keyboard(hwnd, enabled)
    _listen_hwnd = hwnd if enabled and ok else None
    if not enabled:
        consume_cut()
        _watch_mouse(False)
    ok = _set_gate_hook(bool(_listen_hwnd) and hold.enabled and hold.gate_target() is not None) and ok
    return ok


def set_own_foreground(own) -> bool:
    """Cửa sổ của app (cửa sổ vẽ, Bảng điều khiển...) vừa được chọn / vừa rời đi.

    Khi tiến trình vừa có hook bàn phím (phím giữ Space, phím tắt có Win) vừa đăng ký Raw Input bàn phím,
    UniKey / EVKey không bỏ dấu được trong cửa sổ của chính tiến trình đó (gõ "tieengs" ra nguyên văn).
    Trong cửa sổ của app không cần nghe phím (Ctrl+X, giữ phím chỉ dùng cho app khác), nên tạm gỡ
    Raw Input bàn phím, chuyển sang app khác thì đăng ký lại. Trả về False nếu đăng ký lại không được.
    Gọi trên luồng sở hữu cửa sổ nghe."""
    global _own_foreground
    own = bool(own)
    if own == _own_foreground:
        return True
    _own_foreground = own
    if not _listen_hwnd:
        return True
    if own:
        hold.reset()  # lúc nhả phím không còn được báo
        consume_cut()
    return _register_keyboard(_listen_hwnd, not own) or own


@WINEVENTPROC
def _on_foreground(_hook_handle, _event, hwnd, _object, _child, _thread, _time):
    try:
        if not set_own_foreground(_is_own_window(hwnd)) and on_listen_error:
            on_listen_error()
    except Exception:
        pass


on_listen_error = None  # hàm(): đăng ký lại Raw Input không được (app ghi log)


def watch_foreground() -> bool:
    """Theo dõi cửa sổ đang được chọn để gọi set_own_foreground. Gọi một lần trên luồng cửa sổ nghe
    (luồng có vòng nhận message: Windows gọi lại trên luồng này)."""
    global _foreground_hook
    if not _foreground_hook:
        _foreground_hook = user32.SetWinEventHook(EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND, None,
                                                  _on_foreground, 0, 0, WINEVENT_OUTOFCONTEXT)
    set_own_foreground(_foreground_is_own_app())
    return bool(_foreground_hook)
