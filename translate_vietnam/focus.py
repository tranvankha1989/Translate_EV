"""Nhận biết đoạn vừa bôi đen nằm ở đâu, cho Ctrl+C hai lần.

- Trong ô nhập chữ (khung chat đang gõ, ô tìm kiếm, Notepad...): "edit", dịch vào clipboard để Ctrl+V.
- Ở chỗ chỉ đọc (tin nhắn trong khung chat, trang web, PDF, tài liệu...): "read", hiện bản dịch
  ngay dưới đoạn đã bôi đen, giống dịch vùng màn hình.

Dùng UI Automation của Windows (gọi COM thẳng bằng ctypes, không cần thư viện ngoài) để hỏi ô đang
có focus có nhận gõ chữ không và đoạn bôi đen nằm ở đâu trên màn hình. Không hỏi được thì xem cửa sổ
có con trỏ nhập chữ (caret) của Windows không; vẫn không rõ thì coi là chỗ đọc.
"""
import ctypes
from ctypes import wintypes

EDIT, READ = "edit", "read"

_ole32 = ctypes.OleDLL("ole32")
_oleaut32 = ctypes.WinDLL("oleaut32")
_user32 = ctypes.WinDLL("user32", use_last_error=True)

_oleaut32.VariantClear.argtypes = [ctypes.c_void_p]
_oleaut32.SafeArrayGetLBound.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_long)]
_oleaut32.SafeArrayGetUBound.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_long)]
_oleaut32.SafeArrayAccessData.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
_oleaut32.SafeArrayUnaccessData.argtypes = [ctypes.c_void_p]
_oleaut32.SafeArrayDestroy.argtypes = [ctypes.c_void_p]


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]

    @classmethod
    def parse(cls, text):
        guid = cls()
        _ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(guid))
        return guid


class VARIANT(ctypes.Structure):
    # vt + 3 ô dự trữ, rồi phần giá trị (2 con trỏ: 16 byte trên 32 bit, 24 byte trên 64 bit)
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort),
                ("r3", ctypes.c_ushort), ("data", ctypes.c_void_p * 2)]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hwndActive", wintypes.HWND),
                ("hwndFocus", wintypes.HWND), ("hwndCapture", wintypes.HWND),
                ("hwndMenuOwner", wintypes.HWND), ("hwndMoveSize", wintypes.HWND),
                ("hwndCaret", wintypes.HWND), ("rcCaret", wintypes.RECT)]


_user32.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.POINTER(GUITHREADINFO)]
_user32.GetGUIThreadInfo.restype = wintypes.BOOL
_user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]

CLSID_CUIAutomation = "{FF48DBA4-60EF-4201-AA87-54103EEF594E}"
IID_IUIAutomation = "{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}"
IID_IUIAutomationTextPattern = "{32EBA289-3583-42C9-9C59-3B6D9A1E9B6A}"
CLSCTX_INPROC_SERVER = 1
COINIT_MULTITHREADED = 0
RPC_E_CHANGED_MODE = -2147417850

VT_BOOL, VT_I4 = 11, 3
UIA_TextPatternId = 10014
UIA_ControlTypePropertyId = 30003
UIA_IsValuePatternAvailablePropertyId = 30043
UIA_ValueIsReadOnlyPropertyId = 30046
UIA_EditControlTypeId = 50004
UIA_IsReadOnlyAttributeId = 40015

# Số thứ tự hàm trong bảng vtable (theo UIAutomationClient.h; 0-2 là của IUnknown)
_RELEASE = 2
_AUTOMATION_GET_FOCUSED_ELEMENT = 8
_ELEMENT_GET_CURRENT_PROPERTY_VALUE = 10
_ELEMENT_GET_CURRENT_PATTERN_AS = 14
_TEXT_PATTERN_GET_SELECTION = 5
_RANGE_ARRAY_GET_LENGTH = 3
_RANGE_ARRAY_GET_ELEMENT = 4
_RANGE_GET_ATTRIBUTE_VALUE = 9
_RANGE_GET_BOUNDING_RECTANGLES = 10
_RANGE_GET_TEXT = 12
SELECTED_TEXT_PEEK = 64  # chỉ cần biết có chữ đang bôi đen trong ô hay không

_oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]


_P = ctypes.c_void_p  # mọi đối số con trỏ (byref) khai báo là con trỏ chung


def _call(obj, index, argtypes=(), *args):
    """Gọi hàm thứ index của đối tượng COM obj (c_void_p). Lỗi HRESULT thì ném OSError."""
    vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    prototype = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)
    return prototype(vtable[index])(obj, *args)


def _release(obj):
    if obj:
        ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(
            ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents[_RELEASE])(obj)


def _bool_property(element, prop):
    value = VARIANT()
    try:
        _call(element, _ELEMENT_GET_CURRENT_PROPERTY_VALUE, (ctypes.c_int, _P), prop, ctypes.byref(value))
        if value.vt == VT_BOOL:
            return ctypes.c_short.from_buffer(value, 8).value != 0
        return None
    finally:
        _oleaut32.VariantClear(ctypes.byref(value))


def _int_property(element, prop):
    value = VARIANT()
    try:
        _call(element, _ELEMENT_GET_CURRENT_PROPERTY_VALUE, (ctypes.c_int, _P), prop, ctypes.byref(value))
        if value.vt == VT_I4:
            return ctypes.c_int.from_buffer(value, 8).value
        return None
    finally:
        _oleaut32.VariantClear(ctypes.byref(value))


def _doubles(safearray):
    """SAFEARRAY gồm các số double -> list; hủy mảng sau khi đọc."""
    if not safearray:
        return []
    try:
        low, high = ctypes.c_long(), ctypes.c_long()
        _oleaut32.SafeArrayGetLBound(safearray, 1, ctypes.byref(low))
        _oleaut32.SafeArrayGetUBound(safearray, 1, ctypes.byref(high))
        count = high.value - low.value + 1
        if count <= 0:
            return []
        data = ctypes.c_void_p()
        if _oleaut32.SafeArrayAccessData(safearray, ctypes.byref(data)) != 0:
            return []
        try:
            return list((ctypes.c_double * count).from_address(data.value))
        finally:
            _oleaut32.SafeArrayUnaccessData(safearray)
    finally:
        _oleaut32.SafeArrayDestroy(safearray)


def union_rects(numbers):
    """[trái, trên, rộng, cao, trái, trên, ...] (UI Automation) -> (trái, trên, phải, dưới) bao tất cả.

    Bỏ khung rỗng; không còn khung nào thì None.
    """
    boxes = []
    for i in range(0, len(numbers) - 3, 4):
        left, top, width, height = numbers[i:i + 4]
        if width > 0 and height > 0:
            boxes.append((left, top, left + width, top + height))
    if not boxes:
        return None
    return (round(min(b[0] for b in boxes)), round(min(b[1] for b in boxes)),
            round(max(b[2] for b in boxes)), round(max(b[3] for b in boxes)))


def _range_text(text_range):
    bstr = ctypes.c_void_p()
    try:
        _call(text_range, _RANGE_GET_TEXT, (ctypes.c_int, _P), SELECTED_TEXT_PEEK, ctypes.byref(bstr))
        return ctypes.wstring_at(bstr.value) if bstr.value else ""
    except OSError:
        return ""
    finally:
        if bstr.value:
            _oleaut32.SysFreeString(bstr)


def _range_read_only(text_range):
    """Đoạn chữ này có sửa được không: True (chỉ đọc), False (gõ được), None (không rõ / lẫn cả hai)."""
    value = VARIANT()
    try:
        _call(text_range, _RANGE_GET_ATTRIBUTE_VALUE, (ctypes.c_int, _P), UIA_IsReadOnlyAttributeId,
              ctypes.byref(value))
        if value.vt == VT_BOOL:
            return ctypes.c_short.from_buffer(value, 8).value != 0
        return None
    except OSError:
        return None
    finally:
        _oleaut32.VariantClear(ctypes.byref(value))


def _selection(element):
    """(có chữ đang bôi đen trong ô không: True / False / None nếu ô không cho hỏi,
    đoạn bôi đen chỉ đọc không: True / False / None, khung đoạn bôi đen)."""
    pattern = ctypes.c_void_p()
    ranges = ctypes.c_void_p()
    try:
        iid = GUID.parse(IID_IUIAutomationTextPattern)
        _call(element, _ELEMENT_GET_CURRENT_PATTERN_AS, (ctypes.c_int, _P, _P), UIA_TextPatternId,
              ctypes.byref(iid), ctypes.byref(pattern))
        if not pattern:
            return None, None, None
        _call(pattern, _TEXT_PATTERN_GET_SELECTION, (_P,), ctypes.byref(ranges))
        if not ranges:
            return None, None, None
        length = ctypes.c_int()
        _call(ranges, _RANGE_ARRAY_GET_LENGTH, (_P,), ctypes.byref(length))
        numbers, selected, read_only = [], False, set()
        for i in range(length.value):
            text_range = ctypes.c_void_p()
            _call(ranges, _RANGE_ARRAY_GET_ELEMENT, (ctypes.c_int, _P), i, ctypes.byref(text_range))
            try:
                if _range_text(text_range).strip():
                    selected = True
                    read_only.add(_range_read_only(text_range))
                rects = ctypes.c_void_p()
                _call(text_range, _RANGE_GET_BOUNDING_RECTANGLES, (_P,), ctypes.byref(rects))
                numbers += _doubles(rects.value)
            finally:
                _release(text_range)
        flag = read_only.pop() if len(read_only) == 1 else None
        return selected, flag, union_rects(numbers) if selected else None
    except OSError:
        return None, None, None
    finally:
        _release(ranges)
        _release(pattern)


def classify(control_type, value_available, value_read_only, has_selection=None, text_read_only=None):
    """Đoạn bôi đen nằm trong ô nhập chữ (EDIT), ở chỗ chỉ đọc (READ), hay chưa đủ thông tin (None).

    text_read_only: chính đoạn đang bôi đen cho biết nó sửa được hay không (thuộc tính IsReadOnly của
    đoạn chữ). Tin nhất, nên xét trước: khung gõ tin nhắn của Zalo, Messenger... là ô "rich-input"
    (contenteditable), Windows không báo là ô nhập chữ nhưng chữ trong đó vẫn báo là sửa được.

    has_selection False: ô có focus là ô gõ chữ nhưng không có chữ nào được bôi đen trong đó, tức đoạn
    vừa copy nằm chỗ khác (nhiều app chat giữ focus ở khung gõ khi bôi đen một tin nhắn) -> READ.
    """
    if has_selection and text_read_only is not None:
        return READ if text_read_only else EDIT
    editable = ((value_available and value_read_only is False)
                or (control_type == UIA_EditControlTypeId and value_read_only is not True))
    if editable:
        return READ if has_selection is False else EDIT
    if control_type is None and value_available is None:
        return None
    return READ


def _uia_probe():
    """(EDIT / READ / None, khung đoạn bôi đen hoặc None) theo UI Automation."""
    automation = ctypes.c_void_p()
    element = ctypes.c_void_p()
    try:
        clsid, iid = GUID.parse(CLSID_CUIAutomation), GUID.parse(IID_IUIAutomation)
        _ole32.CoCreateInstance(ctypes.byref(clsid), None, CLSCTX_INPROC_SERVER, ctypes.byref(iid),
                                ctypes.byref(automation))
        _call(automation, _AUTOMATION_GET_FOCUSED_ELEMENT, (_P,), ctypes.byref(element))
        if not element:
            return None, None
        selected, text_read_only, rect = _selection(element)
        kind = classify(_int_property(element, UIA_ControlTypePropertyId),
                        _bool_property(element, UIA_IsValuePatternAvailablePropertyId),
                        _bool_property(element, UIA_ValueIsReadOnlyPropertyId), selected, text_read_only)
        return kind, rect
    except OSError:
        return None, None
    finally:
        _release(element)
        _release(automation)


def _caret_rect():
    """Khung con trỏ nhập chữ (caret) của Windows trong cửa sổ đang dùng, hoặc None."""
    info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    if not _user32.GetGUIThreadInfo(0, ctypes.byref(info)) or not info.hwndCaret:
        return None
    r = info.rcCaret
    top_left, bottom_right = wintypes.POINT(r.left, r.top), wintypes.POINT(r.right, r.bottom)
    _user32.ClientToScreen(info.hwndCaret, ctypes.byref(top_left))
    _user32.ClientToScreen(info.hwndCaret, ctypes.byref(bottom_right))
    return top_left.x, top_left.y, bottom_right.x, bottom_right.y


def probe():
    """(EDIT hoặc READ, khung đoạn bôi đen (trái, trên, phải, dưới) hoặc None). Chạy được trên mọi luồng."""
    try:
        hr = _ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
        initialized = hr >= 0
    except OSError as e:
        initialized = False
        if getattr(e, "winerror", None) != RPC_E_CHANGED_MODE:
            return READ, None
    try:
        kind, rect = _uia_probe()
    finally:
        if initialized:
            _ole32.CoUninitialize()
    if kind is None:
        kind = EDIT if _caret_rect() else READ
    return kind, rect
