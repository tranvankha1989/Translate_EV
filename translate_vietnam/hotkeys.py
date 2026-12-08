"""Phím tắt toàn cục bằng RegisterHotKey của Windows (không cần quyền admin).

Phím được ghi dạng chuỗi, ví dụ "f8", "ctrl+shift+t". Có thể đăng ký lại
khi app đang chạy (khi người dùng đổi phím trong Bảng điều khiển).

Tổ hợp có phím Win mà Windows đã giữ riêng (Win+Shift+A, Win+Shift+S...) thì RegisterHotKey không
đăng ký được: app nhận tổ hợp đó bằng hook bàn phím, chặn phím chính lại để việc của Windows không
chạy, và gõ một phím không gán để nhả Win không mở menu Start. Hook chỉ xem phím nào khớp tổ hợp
đã chọn, không ghi lại phím nào.
"""
import ctypes
import threading
from ctypes import wintypes
from queue import Empty, SimpleQueue

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.PeekMessageW.argtypes = [
    ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT,
]
user32.PeekMessageW.restype = wintypes.BOOL
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostThreadMessageW.restype = wintypes.BOOL
HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HANDLE
user32.UnhookWindowsHookEx.argtypes = [wintypes.HANDLE]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.CallNextHookEx.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.GetCurrentThreadId.restype = wintypes.DWORD

WM_HOTKEY = 0x0312
WM_APPLY = 0x8001  # WM_APP + 1: yêu cầu luồng phím tắt đăng ký lại
MOD = {"ctrl": 0x2, "alt": 0x1, "shift": 0x4, "win": 0x8}
MOD_ALIASES = {"control": "ctrl"}
MOD_NOREPEAT = 0x4000
VK_F1, VK_F24 = 0x70, 0x87
BLOCKED = {"alt+f4"}  # phím hệ thống, chiếm sẽ làm hỏng thao tác quen thuộc
WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_SYSKEYDOWN = 0x0100, 0x0104
MODIFIER_VKS = {0x10, 0x11, 0x12, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C}


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


def _split(spec: str):
    mods, key = [], None
    for part in spec.lower().replace(" ", "").split("+"):
        if not part:
            continue
        part = MOD_ALIASES.get(part, part)
        if part in MOD:
            if part not in mods:
                mods.append(part)
        elif key is None:
            key = part
        else:
            raise ValueError(f"Chỉ được một phím chính: {spec}")
    if key is None:
        raise ValueError(f"Thiếu phím chính: {spec}")
    return [m for m in MOD if m in mods], key


def normalize(spec: str) -> str:
    """Chuỗi chuẩn, ví dụ "Shift + Ctrl + T" -> "ctrl+shift+t". Chuỗi rỗng: không dùng phím."""
    if not spec or not spec.strip():
        return ""
    mods, key = _split(spec)
    parse("+".join(mods + [key]))  # kiểm tra hợp lệ
    return "+".join(mods + [key])


def parse(spec: str):
    """Trả về (modifiers, virtual key) cho RegisterHotKey."""
    mods, key = _split(spec)
    if key.startswith("f") and key[1:].isdigit():
        number = int(key[1:])
        if not 1 <= number <= 24:
            raise ValueError(f"Không có phím {key.upper()}")
        vk = VK_F1 + number - 1
    elif len(key) == 1 and key.isascii() and key.isalnum():
        if not {"ctrl", "alt", "win"} & set(mods):
            raise ValueError("Chữ cái và chữ số cần kèm Ctrl, Alt hoặc Win")
        vk = ord(key.upper())
    else:
        raise ValueError(f"Phím không hỗ trợ: {key}")
    if "+".join(mods + [key]) in BLOCKED:
        raise ValueError("Không dùng được Alt+F4 (phím đóng cửa sổ)")
    flags = MOD_NOREPEAT
    for m in mods:
        flags |= MOD[m]
    return flags, vk


def spec_from_vk(vk: int, *, ctrl=False, alt=False, shift=False, win=False) -> str:
    """Đổi phím người dùng vừa nhấn (virtual key + phím bổ trợ) thành chuỗi phím."""
    if VK_F1 <= vk <= VK_F24:
        key = f"f{vk - VK_F1 + 1}"
    elif 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        key = chr(vk).lower()
    else:
        raise ValueError("Chỉ hỗ trợ F1–F24, chữ cái hoặc chữ số (kèm Ctrl/Alt/Win)")
    mods = [name for name, on in (("ctrl", ctrl), ("alt", alt), ("shift", shift), ("win", win)) if on]
    return normalize("+".join(mods + [key]))


def display(spec: str) -> str:
    """Chuỗi hiển thị, ví dụ "ctrl+shift+t" -> "Ctrl+Shift+T", "shift+win+a" -> "Win+Shift+A"."""
    if not spec:
        return "Không dùng"
    parts = spec.split("+")
    parts = [p for p in parts if p == "win"] + [p for p in parts if p != "win"]  # Windows viết Win trước
    return "+".join(p.upper() if len(p) == 1 or p[0] == "f" and p[1:].isdigit() else p.capitalize()
                    for p in parts)


class HookMatcher:
    """Nhận tổ hợp phím có Win mà Windows đã giữ riêng, qua hook bàn phím. Không gọi Windows trực tiếp:
    mods_now() trả về nhóm phím bổ trợ đang nhấn, fire(callback) chạy việc, mask() gõ phím không gán."""

    def __init__(self, mods_now, fire, mask):
        self.mods_now, self.fire, self.mask = mods_now, fire, mask
        self.bindings = {}  # (frozenset phím bổ trợ, virtual key) -> callback
        self.swallowed = set()  # phím chính đã chặn: chặn luôn phím lặp và lúc nhả

    def on_key(self, vk, down, own=False):
        """Trả về True nếu chặn phím này. own: phím app tự gõ (phím không gán), cho qua."""
        if own:
            return False
        if not down:
            if vk in self.swallowed:
                self.swallowed.discard(vk)
                return True
            return False
        if vk in self.swallowed:
            return True  # Windows tự lặp phím khi đang giữ
        if vk in MODIFIER_VKS or not self.bindings:
            return False
        mods = self.mods_now()
        callback = self.bindings.get((mods, vk))
        if callback is None:
            return False
        self.swallowed.add(vk)
        if mods & {"win", "alt"}:
            self.mask()  # nhả Win / Alt sau đó không mở menu Start / thanh menu
        self.fire(callback)
        return True


class HotkeyManager:
    """Một luồng riêng giữ các phím tắt; apply() đăng ký lại toàn bộ."""

    def __init__(self):
        from . import keywatch  # gõ phím không gán, đọc phím bổ trợ đang nhấn

        self._thread_id = None
        self._callbacks = {}
        self._hook = None
        self._hook_proc = HOOKPROC(self._keyboard_hook)  # giữ tham chiếu, không bị thu hồi
        self.matcher = HookMatcher(keywatch._mods_now, lambda cb: threading.Thread(target=cb, daemon=True).start(),
                                   keywatch._mask_keys)
        self._own_tag = keywatch.INJECT_TAG
        self._requests = SimpleQueue()
        ready = threading.Event()
        threading.Thread(target=self._loop, args=(ready,), daemon=True).start()
        ready.wait(5)

    def _loop(self, ready):
        msg = wintypes.MSG()
        # Tạo hàng đợi message cho luồng trước khi nhận PostThreadMessage.
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        self._thread_id = kernel32.GetCurrentThreadId()
        ready.set()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                callback = self._callbacks.get(msg.wParam)
                if callback:
                    threading.Thread(target=callback, daemon=True).start()
            elif msg.message == WM_APPLY:
                while True:
                    try:
                        bindings, done = self._requests.get_nowait()
                    except Empty:
                        break
                    done(self._register(bindings))

    def _keyboard_hook(self, code, wparam, lparam):
        try:
            if code == 0:
                info = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                if self.matcher.on_key(info.vkCode, wparam in (WM_KEYDOWN, WM_SYSKEYDOWN),
                                       own=info.dwExtraInfo == self._own_tag):
                    return 1
        except Exception:
            pass
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _set_hook(self, enabled):
        """Đặt / gỡ hook bàn phím (trên luồng phím tắt, luồng này có vòng nhận message)."""
        if enabled and not self._hook:
            self._hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._hook_proc,
                                                  kernel32.GetModuleHandleW(None), 0)
        elif not enabled and self._hook:
            user32.UnhookWindowsHookEx(self._hook)
            self._hook = None
            self.matcher.swallowed.clear()
        return bool(self._hook) == enabled

    def _register(self, bindings):
        for hotkey_id in list(self._callbacks):
            user32.UnregisterHotKey(None, hotkey_id)
        self._callbacks = {}
        hooked = {}
        errors = {}
        for hotkey_id, (name, (spec, callback)) in enumerate(bindings.items(), 1):
            if not spec:
                continue
            try:
                flags, vk = parse(spec)
            except ValueError as e:
                errors[name] = str(e)
                continue
            if user32.RegisterHotKey(None, hotkey_id, flags, vk):
                self._callbacks[hotkey_id] = callback
            elif flags & MOD["win"]:
                # Windows giữ riêng tổ hợp này (Win+Shift+A...): nhận bằng hook bàn phím
                mods = frozenset(m for m in MOD if flags & MOD[m])
                hooked[(mods, vk)] = (name, callback)
            else:
                errors[name] = "đang bị phần mềm khác chiếm"
        self.matcher.bindings = {key: callback for key, (_, callback) in hooked.items()}
        if not self._set_hook(bool(hooked)):
            for name, _ in hooked.values():
                errors[name] = "không khởi tạo được phím tắt"
        return errors

    def apply(self, bindings, timeout=3):
        """bindings: {tên: (chuỗi phím, callback)}. Trả về {tên: lý do lỗi}."""
        result = {}
        finished = threading.Event()

        def done(errors):
            result.update(errors)
            finished.set()

        self._requests.put((bindings, done))
        if not self._thread_id or not user32.PostThreadMessageW(self._thread_id, WM_APPLY, 0, 0):
            return {name: "không khởi tạo được phím tắt" for name, (spec, _) in bindings.items() if spec}
        if not finished.wait(timeout):
            return {name: "hết thời gian đăng ký phím" for name, (spec, _) in bindings.items() if spec}
        return result


class KeyCapture:
    """Hộp ghi phím đang mở: một luồng riêng đặt hook bàn phím, giữ lại mọi phím khi cửa sổ của app
    đang được chọn (để ghi được cả tổ hợp Windows giữ riêng như Win+Shift+A, nhấn Win không mở Start).
    Luồng riêng có vòng nhận message nên hook luôn trả lời ngay, Windows không bỏ qua hook.
    events: hàng đợi (virtual key, nhấn?) để giao diện lấy ra."""

    def __init__(self, is_own_foreground):
        self.events = SimpleQueue()
        self._is_own = is_own_foreground
        self._held = set()  # phím đang nhấn của tổ hợp đang ghi
        self._proc = HOOKPROC(self._hook_proc)
        self._thread_id = None
        self.active = False
        ready = threading.Event()
        threading.Thread(target=self._loop, args=(ready,), daemon=True).start()
        ready.wait(2)

    def wants(self, vk, down, own):
        """Có giữ phím này cho hộp ghi phím không. Tổ hợp đã bắt đầu trong hộp thì giữ tới khi nhả hết phím,
        kể cả khi cửa sổ khác (ví dụ Snipping Tool) nhảy lên giữa chừng."""
        if down:
            if own or self._held:
                self._held.add(vk)
                return True
            return False
        if vk in self._held:
            self._held.discard(vk)
            return True
        return own

    def _hook_proc(self, code, wparam, lparam):
        try:
            if code == 0:
                info = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                down = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
                if self.wants(info.vkCode, down, self._is_own()):
                    self.events.put((info.vkCode, down))
                    return 1
        except Exception:
            pass
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _loop(self, ready):
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        self._thread_id = kernel32.GetCurrentThreadId()
        hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
        self.active = bool(hook)
        ready.set()
        if not hook:
            return
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        user32.UnhookWindowsHookEx(hook)
        self.active = False

    def stop(self):
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, 0x0012, 0, 0)  # WM_QUIT
            self._thread_id = None
