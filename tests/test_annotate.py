import math
import struct
import unittest
from unittest.mock import patch

from PIL import Image

from translate_vietnam import annotate, app, config, cursors, region
from translate_vietnam.annotate import Shape


class GeometryTests(unittest.TestCase):
    def test_shift_makes_square_and_circle(self):
        self.assertEqual(annotate.constrain("rect", (10, 10), (40, 20)), (40, 40))
        self.assertEqual(annotate.constrain("ellipse", (50, 50), (30, 45)), (30, 30))

    def test_shift_snaps_lines_to_45_degrees(self):
        x, y = annotate.constrain("line", (0, 0), (100, 8))
        self.assertAlmostEqual(y, 0)
        self.assertAlmostEqual(x, math.hypot(100, 8))
        x, y = annotate.constrain("arrow", (0, 0), (50, 60))
        self.assertAlmostEqual(x, y)
        self.assertEqual(annotate.constrain("pen", (0, 0), (3, 7)), (3, 7))

    def test_arrow_head_points_at_end(self):
        shaft_end, head = annotate.arrow_geometry((0, 0), (100, 0), 4)
        self.assertEqual(head[0], (100, 0))
        self.assertLess(shaft_end[0], 100)
        self.assertAlmostEqual(head[1][0], head[2][0])
        self.assertAlmostEqual(head[1][1], -head[2][1])

    def test_short_arrow_head_fits_length(self):
        _, head = annotate.arrow_geometry((0, 0), (5, 0), 10)
        self.assertGreaterEqual(min(p[0] for p in head), 0)
        self.assertEqual(annotate.arrow_geometry((3, 3), (3, 3), 4), ((3, 3), [(3, 3)] * 3))

    def test_click_without_drag_is_tiny(self):
        self.assertTrue(annotate.is_tiny(Shape("rect", "#f00", 4, [(10, 10), (11, 12)])))
        self.assertFalse(annotate.is_tiny(Shape("line", "#f00", 4, [(10, 10), (10, 30)])))

    def test_fit_scale(self):
        self.assertEqual(annotate.fit_scale((400, 300), (1000, 800)), 1.0)
        self.assertEqual(annotate.fit_scale((2000, 500), (1000, 800)), 0.5)


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.image = Image.new("RGB", (200, 120), "white")

    def test_no_shapes_returns_copy(self):
        out = annotate.render(self.image, [])
        self.assertEqual(out.size, (200, 120))
        self.assertEqual(out.getpixel((50, 50)), (255, 255, 255))

    def test_rectangle_outline_drawn_inside_left_white(self):
        out = annotate.render(self.image, [Shape("rect", "#ff0000", 4, [(20, 20), (120, 90)])])
        r, g, b = out.getpixel((20, 50))
        self.assertGreater(r, 200)
        self.assertLess(g, 60)
        self.assertEqual(out.getpixel((70, 55)), (255, 255, 255))
        self.assertEqual(self.image.getpixel((20, 50)), (255, 255, 255))  # ảnh gốc không bị vẽ đè

    def test_ellipse_line_arrow_and_pen(self):
        shapes = [Shape("ellipse", "#0000ff", 4, [(10, 10), (90, 90)]),
                  Shape("line", "#00ff00", 4, [(100, 10), (190, 10)]),
                  Shape("arrow", "#ff0000", 4, [(100, 60), (190, 60)]),
                  Shape("pen", "#000000", 4, [(100, 100), (120, 105), (140, 100)])]
        out = annotate.render(self.image, shapes)
        self.assertLess(out.getpixel((50, 10))[0], 60)  # đỉnh elip màu xanh dương
        self.assertEqual(out.getpixel((50, 50)), (255, 255, 255))  # elip không tô ruột
        self.assertGreater(out.getpixel((150, 10))[1], 200)
        self.assertGreater(out.getpixel((186, 60))[0], 200)  # đầu mũi tên
        self.assertLess(sum(out.getpixel((120, 105))), 200)

    def test_large_image_uses_less_supersampling(self):
        self.assertEqual(annotate.supersample((200, 100)), 4)
        self.assertEqual(annotate.supersample((3840, 2160)), 1)


class ClipboardFormatTests(unittest.TestCase):
    def test_dib_is_bmp_without_file_header(self):
        image = Image.new("RGB", (3, 2), "red")
        dib = annotate.dib_bytes(image)
        self.assertEqual(int.from_bytes(dib[:4], "little"), 40)  # BITMAPINFOHEADER
        self.assertEqual(int.from_bytes(dib[4:8], "little"), 3)
        self.assertEqual(int.from_bytes(dib[8:12], "little", signed=True), 2)

    def test_copy_fails_cleanly_when_clipboard_is_busy(self):
        with patch.object(annotate.user32, "OpenClipboard", return_value=False), \
                patch.object(annotate.time, "sleep"):
            self.assertFalse(annotate.copy_image(Image.new("RGB", (2, 2)), attempts=2))


class SnipWiringTests(unittest.TestCase):
    def setUp(self):
        self.ui = []
        patcher = patch.object(app, "ui_call", self.ui.append)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_default_hotkey_and_binding(self):
        self.assertEqual(config.DEFAULTS["hotkey_snip"], "ctrl+alt+d")
        self.assertIn("hotkey_snip", app.HOTKEY_KEYS)
        settings = config.Settings(path=__file__ + ".missing.json")
        with patch.object(app, "settings", settings):
            self.assertEqual(app.hotkey_bindings()["hotkey_snip"], ("ctrl+alt+d", app.start_snip))

    def test_snip_opens_picker_with_its_own_hint(self):
        started = []

        class Picker:
            def start(self, on_done, hint=region.HINT):
                started.append((on_done, hint))

        with patch.object(app, "region_picker", Picker()), patch.object(app, "quick_popup", None):
            app.start_snip()
            for fn in self.ui:
                fn()
        self.assertEqual(started, [(app.on_snip_picked, app.SNIP_HINT)])

    def test_cancelled_or_failed_capture_opens_no_editor(self):
        with patch.object(annotate, "Editor") as editor, patch.object(app, "notify") as notify:
            app.on_snip_picked(None, None)
            app.on_snip_picked((0, 0, 10, 10), None)
        editor.assert_not_called()
        notify.assert_called_once()

    def _pick(self, copied):
        """Chụp xong một vùng: trả về (thứ tự các bước, ảnh đã chép, dòng báo đã hiện)."""
        steps, toasts = [], []
        image = Image.new("RGB", (40, 30), "red")

        class Editor:
            def __init__(self, *args, **kwargs):
                steps.append("editor")
                self.rect, self.u = (100, 100, 140, 130), 1.0

            def show(self):
                steps.append("show")

            def _refocus(self):
                steps.append("refocus")

        def copy(img, *args, **kwargs):
            steps.append("copy")
            self.assertIs(img, image)
            return copied

        with patch.object(annotate, "Editor", Editor), patch.object(annotate, "copy_image", copy), \
                patch.object(annotate, "toast", lambda root, text, x, y, **kw: toasts.append((text, x))), \
                patch.object(app, "log"):
            app.on_snip_picked((100, 100, 140, 130), image)
        return steps, toasts

    def test_capture_is_copied_before_editor_opens(self):
        steps, toasts = self._pick(copied=True)
        self.assertEqual(steps, ["copy", "editor", "show", "refocus"])  # dòng báo không lấy mất bàn phím
        self.assertEqual(toasts, [(app.SNIP_COPIED, 120)])

    def test_busy_clipboard_still_opens_editor_without_toast(self):
        steps, toasts = self._pick(copied=False)
        self.assertEqual(steps, ["copy", "editor", "show"])
        self.assertEqual(toasts, [])


class NewCaptureClearsOldTests(unittest.TestCase):
    """Chụp lần nữa: cửa sổ vẽ và dòng báo của lần trước đóng hẳn trước khi phủ mờ (không chớp màn hình,
    không lọt vào ảnh mới)."""

    def setUp(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.started = []
        test = self

        class Picker:
            active = False

            def start(self, on_done, hint=region.HINT):
                test.started.append((on_done, hint))

        for name, value in (("region_picker", Picker()), ("quick_popup", None), ("tk_root", self.root)):
            patcher = patch.object(app, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _editor(self):
        ed = annotate.Editor(self.root, Image.new("RGB", (300, 200), "white"), (100, 100, 400, 300),
                             screen=(Image.new("RGB", (800, 600), "gray"), (0, 0)))
        ed.show()
        return ed

    def _wait(self, ms):
        end = self.root.tk.call("clock", "milliseconds") + ms
        while self.root.tk.call("clock", "milliseconds") < end:
            self.root.update()

    def test_old_editor_and_toast_close_before_overlay(self):
        ed = self._editor()
        ed.copied = False  # đã vẽ mà chưa chép: chụp mới vẫn đóng, không hỏi (như bấm ra ngoài)
        tip = annotate.toast(self.root, "Đã chép ảnh", 200, 200)
        app.open_picker(app.on_snip_picked, hint=app.SNIP_HINT)
        self.assertTrue(ed.closed)
        self.assertFalse(tip.winfo_exists())
        self.assertEqual(self.started, [])  # chờ cửa sổ cũ biến khỏi màn hình rồi mới phủ mờ
        self._wait(app.CLEAR_MS + 80)
        self.assertEqual(self.started, [(app.on_snip_picked, app.SNIP_HINT)])
        self.assertFalse(annotate._open_editors or annotate._open_toasts)

    def test_nothing_open_starts_overlay_at_once(self):
        self._editor().close(ask=False)
        app.open_picker(app.on_snip_picked, hint=app.SNIP_HINT)
        self.assertEqual(self.started, [(app.on_snip_picked, app.SNIP_HINT)])

    def test_editor_with_open_dialog_is_left_alone(self):
        ed = self._editor()
        ed._dialog_open = True
        self.addCleanup(ed.close, False)
        self.assertFalse(annotate.close_all())
        self.assertFalse(ed.closed)
        ed._dialog_open = False

    def test_faded_toast_forgets_itself(self):
        tip = annotate.toast(self.root, "x", 10, 10, duration=1)
        self._wait(600)
        self.assertFalse(tip.winfo_exists())
        self.assertNotIn(tip, annotate._open_toasts)


class CrosshairCursorTests(unittest.TestCase):
    def test_white_core_black_outline_clear_centre(self):
        image = cursors.crosshair_image(32)
        self.assertEqual(image.getpixel((16, 16))[3], 0)  # tâm hở: thấy điểm đang chọn
        self.assertEqual(image.getpixel((16, 8)), (255, 255, 255, 255))
        self.assertEqual(image.getpixel((15, 8)), (0, 0, 0, 255))
        self.assertEqual(image.getpixel((17, 8)), (0, 0, 0, 255))
        self.assertEqual(image.getpixel((8, 16)), (255, 255, 255, 255))
        self.assertEqual(image.getpixel((0, 0))[3], 0)
        self.assertEqual(cursors.crosshair_image(64).getpixel((32, 16))[:3], (255, 255, 255))

    def test_cur_file_layout(self):
        data = cursors.cur_bytes(cursors.crosshair_image(32), (16, 16))
        reserved, kind, count = struct.unpack("<HHH", data[:6])
        self.assertEqual((reserved, kind, count), (0, 2, 1))  # 2: tệp con trỏ
        width, height, _, _, hx, hy, size, offset = struct.unpack("<BBBBHHII", data[6:22])
        self.assertEqual((width, height, hx, hy, offset), (32, 32, 16, 16, 22))
        self.assertEqual(size, len(data) - 22)
        self.assertEqual(struct.unpack("<IiiHH", data[22:38]), (40, 32, 64, 1, 32))
        self.assertEqual(len(data), 22 + 40 + 32 * 32 * 4 + 4 * 32)

    def test_cursor_file_written_once_and_loads_in_tk(self):
        import os
        import tempfile
        import tkinter as tk
        base = tempfile.mkdtemp()
        spaced = os.path.join(base, "co dau cach")
        spec = cursors.crosshair.__wrapped__(1.0, spaced)
        self.assertEqual(spec, ("@" + os.path.join(spaced, "crosshair32.cur").replace("\\", "/"),))
        self.assertTrue(os.path.exists(spec[0][1:]))
        accented = cursors.crosshair.__wrapped__(1.0, os.path.join(base, "Trần Văn"))
        self.assertTrue(accented == cursors.FALLBACK or accented[0].isascii())  # tên ngắn 8.3, không dấu
        import gc
        root = tk.Tk()
        try:
            canvas = tk.Canvas(root)
            canvas.configure(cursor=spec)  # đường dẫn có dấu cách vẫn nạp được
            canvas.configure(cursor=accented)
            cursors.apply(canvas)
        finally:
            root.destroy()
            del canvas, root
            gc.collect()  # Tk phải được dọn trên luồng chính, không để luồng khác dọn khi thoát
        self.assertEqual(cursors.cursor_size(1.5), 64)
        self.assertEqual(cursors.cursor_size(9), 96)

    def test_accented_folder_without_short_name_moves_to_plain_folder(self):
        import os
        import tempfile
        base = tempfile.mkdtemp()
        plain = os.path.join(base, "public")
        with patch.object(cursors, "candidate_folders", return_value=[os.path.join(base, "Trần"), plain]), \
                patch.object(cursors, "short_path", side_effect=lambda p: p):
            spec = cursors.crosshair.__wrapped__(1.0)
        self.assertEqual(spec, ("@" + os.path.join(plain, "crosshair32.cur").replace("\\", "/"),))

    def test_falls_back_to_builtin_cross(self):
        with patch.object(cursors.os, "makedirs", side_effect=OSError):
            folder = __file__ + ".missing"
            self.assertEqual(cursors.crosshair.__wrapped__(1.0, folder), cursors.FALLBACK)


class SnipKeyTests(unittest.TestCase):
    def setUp(self):
        import os
        import tempfile
        self.settings = config.Settings(os.path.join(tempfile.mkdtemp(), "config.json"))
        self.taken = set()
        self.applied = []
        test = self

        class Hotkeys:
            def apply(self, bindings):
                test.applied.append({k: spec for k, (spec, _) in bindings.items() if spec})
                return {k: "đang bị phần mềm khác chiếm" for k, (spec, _) in bindings.items()
                        if spec and spec in test.taken}

        for p in (patch.object(app, "settings", self.settings), patch.object(app, "hotkey_manager", Hotkeys()),
                  patch.object(app, "icon", None), patch.object(app, "log"), patch.object(app, "keys_paused", False)):
            p.start()
            self.addCleanup(p.stop)

    def test_custom_key_is_saved_and_registered(self):
        self.assertIsNone(app.Controller().set_snip_key("f6"))
        self.assertEqual(self.settings["hotkey_snip"], "f6")
        self.assertEqual(self.applied[-1]["hotkey_snip"], "f6")

    def test_key_used_by_another_feature_is_refused(self):
        error = app.Controller().set_snip_key("f8")
        self.assertIn("Sang tiếng Việt", error)
        self.assertEqual(self.settings["hotkey_snip"], "ctrl+alt+d")

    def test_key_taken_by_other_software_keeps_old_key(self):
        self.taken.add("ctrl+alt+s")
        error = app.Controller().set_snip_key("ctrl+alt+s")
        self.assertIn("phần mềm khác", error)
        self.assertEqual(self.settings["hotkey_snip"], "ctrl+alt+d")
        self.assertEqual(self.applied[-1]["hotkey_snip"], "ctrl+alt+d")

    def test_recorder_open_keeps_hotkeys_released(self):
        self.taken.add("ctrl+alt+s")
        with patch.object(app, "keys_paused", True):
            app.Controller().set_snip_key("ctrl+alt+s")
        self.assertEqual(self.applied[-1], {})

    def test_no_hotkey(self):
        self.assertIsNone(app.Controller().set_snip_key(""))
        self.assertNotIn("hotkey_snip", self.applied[-1])


class WinComboTests(unittest.TestCase):
    """Tổ hợp có Win mà Windows giữ riêng (Win+Shift+A): nhận qua hook bàn phím."""

    def setUp(self):
        from translate_vietnam import hotkeys
        self.hotkeys = hotkeys
        self.mods = frozenset()
        self.fired, self.masked = [], []
        self.m = hotkeys.HookMatcher(lambda: self.mods, self.fired.append, lambda: self.masked.append(1))
        self.m.bindings = {(frozenset({"shift", "win"}), 0x41): "snip"}

    def test_recorded_and_shown_win_first(self):
        spec = self.hotkeys.spec_from_vk(0x41, shift=True, win=True)
        self.assertEqual(spec, "shift+win+a")
        self.assertEqual(self.hotkeys.display(spec), "Win+Shift+A")
        self.assertEqual(self.hotkeys.display("ctrl+shift+t"), "Ctrl+Shift+T")

    def test_combo_fires_once_and_swallows_key_repeat_and_release(self):
        self.mods = frozenset({"shift", "win"})
        self.assertFalse(self.m.on_key(0x5B, True))  # phím Win đi qua bình thường
        self.assertTrue(self.m.on_key(0x41, True))
        self.assertTrue(self.m.on_key(0x41, True))  # lặp phím
        self.assertTrue(self.m.on_key(0x41, False))
        self.assertEqual(self.fired, ["snip"])
        self.assertEqual(self.masked, [1])  # nhả Win không mở menu Start
        self.assertTrue(self.m.on_key(0x41, True))  # bấm lại lần nữa: chạy lần nữa
        self.assertEqual(self.fired, ["snip", "snip"])

    def test_other_keys_and_modifiers_pass(self):
        self.mods = frozenset({"win"})
        self.assertFalse(self.m.on_key(0x41, True))  # Win+A của Windows vẫn chạy
        self.mods = frozenset({"shift", "win"})
        self.assertFalse(self.m.on_key(0x42, True))
        self.assertFalse(self.m.on_key(0x41, True, own=True))  # phím app tự gõ
        self.assertEqual(self.fired, [])

    def test_recorder_reads_keys_from_hook(self):
        from translate_vietnam import panel

        class Recorder(panel.KeyRecorder):
            def __init__(self):  # không dựng cửa sổ: chỉ thử phần đọc phím
                self.down, self.mods, self.vk, self.right, self.value = set(), set(), None, set(), None
                self.accepted = []
                self.save_button = self.note = self.win = type("W", (), {
                    "configure": lambda *a, **k: None, "focus_force": lambda *a: None})()
                self.chord_var = type("V", (), {"set": lambda *a: None})()
                self.accept = lambda mods, vk, right: self.accepted.append((mods, vk, right)) or ("x", "x", "")

        r = Recorder()
        for vk, down in ((0x5C, True), (0xA0, True), (0x41, True), (0x41, False), (0xA0, False), (0x5C, False)):
            r.hook_key(vk, down)
        self.assertEqual(r.accepted, [(frozenset({"win", "shift"}), 0x41, frozenset({"win"}))])


class TapKeyTests(unittest.TestCase):
    """Phím tắt chỉ gồm phím bổ trợ (Alt, Ctrl+Alt): nhấn rồi nhả nhanh, không kèm phím khác."""

    LALT, LCTRL, LSHIFT = 0xA4, 0xA2, 0xA0

    def setUp(self):
        from translate_vietnam import hotkeys
        self.now = 0.0
        self.held = set()
        self.fired, self.released = [], []
        self.m = hotkeys.HookMatcher(lambda: frozenset(self.held), self.fired.append, lambda: None,
                                     lambda vk, scan, flags: self.released.append(vk), clock=lambda: self.now)
        self.m.taps = {frozenset({"alt"}): "alt", frozenset({"ctrl", "alt"}): "ctrl+alt",
                       frozenset({"shift"}): "shift"}

    def press(self, vk, group=None):
        blocked = self.m.on_key(vk, True)
        if group:
            self.held.add(group)
        return blocked

    def release(self, vk, group=None):
        blocked = self.m.on_key(vk, False)
        if group:
            self.held.discard(group)
        return blocked

    def test_alt_tap_fires_and_masks_release(self):
        self.assertFalse(self.press(self.LALT, "alt"))
        self.assertTrue(self.release(self.LALT, "alt"))  # app tự nhả Alt sau phím che: không mở thanh menu
        self.assertEqual((self.fired, self.released), (["alt"], [self.LALT]))

    def test_shift_tap_passes_release(self):
        self.press(self.LSHIFT, "shift")
        self.assertFalse(self.release(self.LSHIFT, "shift"))
        self.assertEqual((self.fired, self.released), (["shift"], []))

    def test_two_modifiers_fire_once(self):
        self.press(self.LCTRL, "ctrl")
        self.press(self.LALT, "alt")
        self.press(self.LALT, "alt")  # lặp phím khi giữ
        self.release(self.LCTRL, "ctrl")
        self.release(self.LALT, "alt")
        self.assertEqual(self.fired, ["ctrl+alt"])

    def test_with_other_key_or_held_long_does_nothing(self):
        self.press(self.LALT, "alt")
        self.assertFalse(self.m.on_key(0x09, True))  # Alt+Tab vẫn như thường
        self.m.on_key(0x09, False)
        self.assertFalse(self.release(self.LALT, "alt"))
        self.press(self.LSHIFT, "shift")
        self.now += 2  # giữ lâu: phím giữ để chọn vùng
        self.release(self.LSHIFT, "shift")
        self.assertEqual(self.fired, [])

    def test_own_keys_ignored(self):
        self.assertFalse(self.m.on_key(self.LALT, True, own=True))
        self.assertFalse(self.m.on_key(self.LALT, False, own=True))
        self.assertEqual(self.fired, [])


class PanelHotkeyTests(unittest.TestCase):
    def test_checked_hotkey(self):
        from translate_vietnam import panel
        self.assertEqual(panel.checked_hotkey(frozenset({"alt"}), None), "alt")
        self.assertEqual(panel.checked_hotkey(frozenset(), 0x75), "f6")
        for mods, vk in ((frozenset({"ctrl"}), 0x43), (frozenset({"shift"}), 0x2D), (frozenset(), 0x41)):
            with self.assertRaises(ValueError):
                panel.checked_hotkey(mods, vk)
        self.assertIn("nhả nhanh Alt", panel.hotkey_note("alt", "dịch"))
        self.assertEqual(panel.hotkey_note("f6", "app tự copy và dịch luôn", "Bôi đen chữ rồi "),
                         "Bôi đen chữ rồi bấm F6 để app tự copy và dịch luôn.")


class KeyCaptureTests(unittest.TestCase):
    def test_combo_started_in_recorder_is_kept_when_focus_moves(self):
        from translate_vietnam import hotkeys
        capture = hotkeys.KeyCapture.__new__(hotkeys.KeyCapture)
        capture._held = set()
        self.assertTrue(capture.wants(0x5B, True, own=True))  # Win trong hộp ghi phím
        self.assertTrue(capture.wants(0xA0, True, own=False))  # cửa sổ khác vừa nhảy lên: vẫn giữ
        self.assertTrue(capture.wants(0x53, True, own=False))
        for vk in (0x53, 0xA0, 0x5B):
            self.assertTrue(capture.wants(vk, False, own=False))
        self.assertFalse(capture.wants(0x41, True, own=False))  # đã nhả hết: phím ở app khác đi qua


class WindowLayoutTests(unittest.TestCase):
    def test_small_image_centered_with_glass_around(self):
        self.assertEqual(annotate.stage_layout((300, 200), 766, 16), (766, 232, 233, 16, True))

    def test_wide_image_fills_window_without_glass(self):
        self.assertEqual(annotate.stage_layout((1000, 500), 766, 16), (1000, 500, 0, 0, False))
        self.assertEqual(annotate.stage_layout((766, 40), 766, 16), (766, 40, 0, 0, False))

    def test_fit_inside_work_area(self):
        self.assertEqual(annotate.fit_inside(-50, 900, (800, 300), (0, 0, 1920, 1040)), (0, 740))
        self.assertEqual(annotate.fit_inside(100, 100, (800, 300), (0, 0, 1920, 1040)), (100, 100))


class EraserTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.ed = annotate.Editor(self.root, Image.new("RGB", (300, 200), "white"), (100, 100, 400, 300),
                                  screen=(Image.new("RGB", (800, 600), "gray"), (0, 0)))
        self.ed.scale = 1.0
        for kind, a, b in (("rect", (20, 20), (120, 100)), ("line", (20, 150), (250, 150))):
            self.ed.set_tool(kind)
            self.ed.current = Shape(kind, "#ff0000", 4, [a, b])
            self.ed._redraw_current()
            self.ed._release(None)

    def kinds(self):
        return [s.kind for s in self.ed.shapes]

    def test_click_on_stroke_erases_it_and_undo_restores(self):
        self.ed._erase_at(70, 70)  # trong lòng khung, không trúng nét: không xóa
        self.assertEqual(self.kinds(), ["rect", "line"])
        self.ed._erase_at(120, 60)  # trúng cạnh phải của khung
        self.assertEqual(self.kinds(), ["line"])
        self.ed._erase_at(200, 152)
        self.assertEqual(self.kinds(), [])
        self.ed.undo()
        self.assertEqual(self.kinds(), ["line"])
        self.ed.undo()
        self.assertEqual(self.kinds(), ["rect", "line"])  # trở lại đúng thứ tự cũ
        self.assertFalse(self.ed.copied)

    def test_erased_shapes_are_not_copied(self):
        self.ed._erase_at(200, 152)
        out = self.ed.result()
        self.assertEqual(out.getpixel((200, 150)), (255, 255, 255))
        self.assertNotEqual(out.getpixel((120, 60)), (255, 255, 255))

    def test_move_image_keeps_part_on_screen_and_toolbar_follows(self):
        self.ed._shortcut(type("E", (), {"state": 0, "char": "v"})())
        self.assertEqual(self.ed.tool, "move")
        self.ed.move_to(250, 150)
        self.assertEqual(self.ed.rect, (250, 150, 550, 350))
        self.assertLess(self.ed.bar_pos[1], 150)  # thanh tiêu đề đi theo, vẫn phía trên ảnh
        self.ed.move_to(5000, -5000)
        self.assertEqual(self.ed.win_pos, (800 - 60, 0))  # còn một phần trên màn hình, thanh tiêu đề không lọt lên trên
        self.assertEqual(len(self.ed.shapes), 2)  # di chuyển không đụng tới nét vẽ

    def test_drawing_past_the_edge_stops_at_the_edge(self):
        ed = self.ed
        ed.set_tool("ellipse")
        ed._press(type("E", (), {"x": 250, "y": 100, "state": 0})())
        ed._drag(type("E", (), {"x": 420, "y": 260, "state": 0x100})())
        ed._release(None)
        half = ed.width_base * ed.u / 2  # nét dừng sát mép, không lòi ra ngoài
        self.assertEqual(ed.shapes[-1].points[-1], (300 - half, 200 - half))

    def test_eraser_shortcut_and_colour_returns_to_drawing(self):
        self.ed._shortcut(type("E", (), {"state": 0, "char": "e"})())
        self.assertEqual(self.ed.tool, "eraser")
        self.ed.set_color(annotate.COLORS[2])
        self.assertEqual(self.ed.tool, "line")  # quay về công cụ vẽ vừa dùng



def key(keysym, char="", state=0):
    return type("K", (), {"keysym": keysym, "char": char, "state": state})()


def click(x, y, state=0):
    return type("E", (), {"x": x, "y": y, "state": state})()


class TextLayoutTests(unittest.TestCase):
    def shape(self, text, at=(20, 20), **style):
        return Shape("text", "#e53935", 0, [at], text=text, style=dict(annotate.DEFAULT_TEXT_STYLE, **style))

    def test_auto_size_follows_frame_size(self):
        small = annotate.auto_text_px((300, 150))
        mid = annotate.auto_text_px((800, 500))
        big = annotate.auto_text_px((1920, 1080))
        self.assertLess(small, mid)
        self.assertLess(mid, big)
        self.assertLessEqual(big, 48)
        self.assertLessEqual(annotate.auto_text_px((1000, 30)), 30 * 0.45)  # ảnh dẹt: chữ không cao quá ảnh

    def test_auto_size_shrinks_long_text_to_fit_inside_image(self):
        short = annotate.text_layout(self.shape("Lỗi ở đây"), (1200, 700))
        long = annotate.text_layout(self.shape("Vui lòng kiểm tra lại mật khẩu và tên đăng nhập của bạn nhé, rồi bấm nút Đăng nhập thêm một lần nữa"),
                                    (1200, 700))
        self.assertLess(long.px, short.px)
        self.assertGreaterEqual(long.px, 12)  # không nhỏ tới mức khó đọc
        self.assertLessEqual(long.x + long.width, 1200)

    def test_manual_size_is_points_like_word_and_kept_inside(self):
        lay = annotate.text_layout(self.shape("Xin chào", at=(580, 290), auto=False, pt=24), (600, 300))
        self.assertEqual(lay.px, 32)  # 24 pt = 32 điểm ảnh ở 100%
        self.assertLessEqual(lay.x + lay.width, 600)
        self.assertLessEqual(lay.y + lay.height, 300)

    def test_multiline_and_background_padding(self):
        one = annotate.text_layout(self.shape("A"), (600, 300))
        two = annotate.text_layout(self.shape("A\nB"), (600, 300))
        self.assertAlmostEqual(two.height, one.height * 2)
        padded = annotate.text_layout(self.shape("A", bg=True), (600, 300))
        self.assertGreater(padded.pad, 0)
        self.assertGreater(padded.width, one.width)

    def test_render_draws_text_with_styles(self):
        white = Image.new("RGB", (400, 200), "white")
        plain = annotate.render(white, [self.shape("Chữ", bold=False)])
        bold = annotate.render(white, [self.shape("Chữ", bold=True)])
        self.assertNotEqual(plain.getbbox(), None)
        dark = lambda im: sum(1 for p in im.getdata() if p != (255, 255, 255))
        self.assertGreater(dark(plain), 50)
        self.assertGreater(dark(bold), dark(plain))  # in đậm: nét dày hơn
        under = annotate.render(white, [self.shape("Chữ", bold=False, underline=True)])
        self.assertGreater(dark(under), dark(plain))
        backed = annotate.render(Image.new("RGB", (400, 200), "black"), [self.shape("Chữ", bg=True)])
        self.assertGreater(min(backed.getpixel((22, 22))), 200)  # nền sáng sau chữ đỏ trên ảnh tối

    def test_text_layered_between_strokes(self):
        white = Image.new("RGB", (200, 100), "white")
        text = self.shape("■■■■", at=(10, 10), bg=True)
        over = Shape("rect", "#000000", 30, [(0, 0), (200, 100)])
        out = annotate.render(white, [text, over])
        self.assertEqual(out.getpixel((5, 5)), (0, 0, 0))  # khung vẽ sau đè lên chữ

    def test_caret_helpers(self):
        self.assertEqual(annotate.caret_row_col("ab\ncd", 4), (1, 1))
        self.assertEqual(annotate.caret_index("ab\ncd", 1, 9), 5)
        self.assertEqual(annotate.caret_index("ab\ncd", -3, 1), 1)
        self.assertEqual(annotate.available_fonts()[0], "Segoe UI")


class TextToolTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.ed = annotate.Editor(self.root, Image.new("RGB", (400, 240), "white"), (100, 100, 500, 340),
                                  screen=(Image.new("RGB", (900, 700), "gray"), (0, 0)))
        self.ed.scale = 1.0

    def type(self, text):
        for ch in text:
            if ch == "\n":
                self.ed._on_key(key("Return"))
            else:
                self.ed._on_key(key("??", ch))

    def write(self, x, y, text):
        self.ed._press(click(x, y))
        self.ed._release(click(x, y))
        self.type(text)

    def test_text_tool_shows_format_row(self):
        h = self.ed.bar_size[1]
        self.ed._shortcut(type("E", (), {"state": 0, "char": "t"})())
        self.assertEqual(self.ed.tool, "text")
        self.assertEqual(self.ed.bar_size[1], h + round(annotate.BAR_H * self.ed.u))  # thêm hàng định dạng chữ
        keys = [item["key"] for item in self.ed.layout]
        for k in (("font",), ("size",), ("style", "bold"), ("style", "italic"), ("style", "underline")):
            self.assertIn(k, keys)
        self.ed.set_tool("rect")
        self.assertEqual(self.ed.bar_size[1], h)

    def test_type_vietnamese_backspace_newline_and_undo(self):
        self.ed.set_tool("text")
        self.write(50, 60, "Lỗi ở đâyx")
        self.ed._on_key(key("BackSpace"))
        self.type("\nDòng 2")
        self.assertEqual(self.ed.editing[0].text, "Lỗi ở đây\nDòng 2")
        self.ed._escape()  # Esc: xong chữ, không đóng cửa sổ
        self.assertFalse(self.ed.closed)
        self.assertIsNone(self.ed.editing)
        self.assertEqual([s.text for s in self.ed.shapes], ["Lỗi ở đây\nDòng 2"])
        self.assertFalse(self.ed.copied)
        self.assertNotEqual(self.ed.result().getpixel((52, 60)), None)
        self.ed.undo()
        self.assertEqual(self.ed.shapes, [])

    def test_letters_are_typed_not_tool_shortcuts(self):
        self.ed.set_tool("text")
        self.write(50, 60, "rev1")
        self.assertEqual(self.ed.tool, "text")
        self.assertEqual(self.ed.color, annotate.COLORS[0])
        self.assertEqual(self.ed.editing[0].text, "rev1")

    def test_empty_text_is_dropped(self):
        self.ed.set_tool("text")
        self.ed._press(click(50, 60))
        self.ed._release(click(50, 60))
        self.ed._press(click(300, 200))  # bấm chỗ khác: chữ rỗng bỏ, bắt đầu chữ mới
        self.ed._release(click(300, 200))
        self.ed._finish_text()
        self.assertEqual(self.ed.shapes, [])
        self.assertEqual(self.ed.history, [])

    def test_formatting_applies_to_text_being_typed(self):
        self.ed.set_tool("text")
        self.write(50, 60, "Chú ý")
        self.ed._toggle_style("italic")
        self.ed.set_text_style(auto=False, pt=28, font="Arial")
        self.ed.set_color(annotate.COLORS[3])
        self.assertEqual(self.ed.tool, "text")
        shape = self.ed.editing[0]
        self.assertTrue(shape.style["italic"])
        self.assertEqual((shape.style["pt"], shape.style["font"], shape.color), (28, "Arial", annotate.COLORS[3]))
        self.ed._finish_text()
        self.ed.set_tool("text")
        self.write(50, 160, "Sau")
        self.assertTrue(self.ed.editing[0].style["italic"])  # chữ viết sau giữ định dạng vừa chọn

    def test_click_existing_text_edits_and_drag_moves_with_undo(self):
        self.ed.set_tool("text")
        self.write(50, 60, "Cũ")
        self.ed._finish_text()
        shape = self.ed.shapes[0]
        lay = annotate.text_layout(shape, self.ed.image.size)
        inside = (lay.x + 5, lay.y + lay.height / 2)
        self.ed._press(click(*inside))
        self.ed._release(click(*inside))
        self.assertEqual(self.ed.editing[0], shape)  # sửa trên bản sao, bản cũ giữ cho hoàn tác
        self.ed._on_key(key("End"))
        self.type(" mới")
        self.ed._finish_text()
        self.assertEqual(self.ed.shapes[0].text, "Cũ mới")
        self.ed._press(click(*inside))  # kéo chữ đi chỗ khác
        self.ed._drag(click(inside[0] + 100, inside[1] + 80))
        self.ed._release(click(inside[0] + 100, inside[1] + 80))
        self.ed._finish_text()
        self.assertAlmostEqual(self.ed.shapes[0].points[0][0], lay.x + 100)
        self.ed.undo()
        self.assertAlmostEqual(self.ed.shapes[0].points[0][0], lay.x)
        self.ed.undo()
        self.assertEqual(self.ed.shapes[0].text, "Cũ")
        self.assertEqual(len(self.ed.canvas.find_withtag("all")), 2)  # ảnh nền + đúng một khối chữ

    def test_eraser_removes_text_and_double_click_edits(self):
        self.ed.set_tool("text")
        self.write(50, 60, "Xóa tôi")
        self.ed.set_tool("rect")  # đổi công cụ: chữ được chốt
        self.assertEqual(len(self.ed.shapes), 1)
        lay = annotate.text_layout(self.ed.shapes[0], self.ed.image.size)
        inside = (lay.x + 8, lay.y + lay.height / 2)
        self.ed._double(click(*inside))
        self.assertEqual(self.ed.tool, "text")
        self.assertIsNotNone(self.ed.editing)
        self.ed.set_tool("eraser")
        self.ed._erase_at(*inside)
        self.assertEqual(self.ed.shapes, [])
        self.ed.undo()
        self.assertEqual([s.text for s in self.ed.shapes], ["Xóa tôi"])

    def test_copy_finishes_text_first(self):
        self.ed.set_tool("text")
        self.write(50, 60, "Gửi khách")
        with patch.object(annotate, "copy_image", return_value=True) as copied:
            self.ed.copy()
        out = copied.call_args[0][0]
        self.assertGreater(sum(1 for p in out.getdata() if p != (255, 255, 255)), 50)
        self.assertTrue(self.ed.closed)


class FrostedBackdropTests(unittest.TestCase):
    def test_frosted_is_blurred_and_darker_same_size(self):
        screen = Image.new("RGB", (400, 300), "white")
        for x in range(0, 400, 20):
            for y in range(300):
                screen.putpixel((x, y), (0, 0, 0))
        out = annotate.frosted(screen)
        self.assertEqual(out.size, (400, 300))
        self.assertLess(max(out.getpixel((200, 150))), 230)  # tối đi
        values = [out.getpixel((x, 150))[0] for x in range(100, 140)]
        self.assertLess(max(values) - min(values), 60)  # sọc đen trắng đã nhòe

    def test_editor_is_one_window_glass_only_around_small_image(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        shot = (Image.new("RGB", (1600, 900), "gray"), (0, 0))
        ed = annotate.Editor(root, Image.new("RGB", (300, 200), "white"), (500, 400, 800, 600), screen=shot)
        ed.show()
        root.update()
        self.assertTrue(ed.glass)  # ảnh nhỏ hơn thanh công cụ: phần thừa là kính mờ
        self.assertEqual(ed.rect, (500, 400, 800, 600))  # ảnh nằm đúng chỗ vừa chụp
        width, height = ed.window_size
        self.assertEqual(width, ed.bar_size[0] + 2 * ed.border)
        self.assertEqual((root.winfo_screenwidth() > 0, ed.win.winfo_width()), (True, width))
        # giữ chuột ở chỗ trống trên thanh tiêu đề rồi kéo: dời cả cửa sổ
        x_empty = ed.bar_size[0] - 3
        press = type("E", (), {"x": x_empty, "y": 10, "x_root": 900, "y_root": 300})()
        ed._bar_press(press)
        ed._bar_drag(type("E", (), {"x": x_empty, "y": 10, "x_root": 950, "y_root": 330})())
        ed._bar_release(type("E", (), {"x": x_empty, "y": 10, "x_root": 950, "y_root": 330})())
        self.assertEqual(ed.rect[:2], (550, 430))
        # công cụ chữ: thêm hàng định dạng, cửa sổ nở lên trên, ảnh đứng yên
        ed.set_tool("text")
        self.assertEqual(ed.rect[:2], (550, 430))
        # Esc: thoát ngay, không hỏi, dù đã vẽ
        ed.copied = False
        with patch.object(annotate.messagebox, "askyesno", side_effect=AssertionError("không được hỏi")):
            ed._escape()
        self.assertTrue(ed.closed)

    def test_large_image_fills_window_without_glass(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        shot = (Image.new("RGB", (1600, 900), "gray"), (0, 0))
        ed = annotate.Editor(root, Image.new("RGB", (1400, 400), "white"), (100, 200, 1500, 600), screen=shot)
        ed.scale = 1.0
        ed._relayout()
        self.assertFalse(ed.glass)
        self.assertEqual(ed.window_size, (1400 + 2 * ed.border, ed.bar_size[1] + 400 + 2 * ed.border))
        ed.copied = True
        ed.close()

    def test_click_outside_closes_like_escape_unless_busy(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        shot = (Image.new("RGB", (1600, 900), "gray"), (0, 0))
        ed = annotate.Editor(root, Image.new("RGB", (300, 200), "white"), (400, 300, 700, 500), screen=shot)
        ed._outside_ignore_until = 0.0
        ed._outside_pressed = False
        inside = (ed.win_pos[0] + 20, ed.win_pos[1] + 20)
        outside = (10, 10)
        self.assertTrue(ed._inside_window(inside))
        self.assertFalse(ed._inside_window(outside))

        # Bấm chuột bên trong khung: không đóng
        with patch.object(annotate.selection, "key_down", side_effect=lambda vk: vk == annotate.selection.VK_LBUTTON), \
                patch.object(annotate.selection, "cursor_pos", return_value=inside):
            ed._poll_outside()
        self.assertFalse(ed.closed)

        # Đang mở menu / hộp thoại rồi bấm bên ngoài: không đóng
        ed._outside_pressed = False
        ed._menu_open = True
        with patch.object(annotate.selection, "key_down", side_effect=lambda vk: vk == annotate.selection.VK_LBUTTON), \
                patch.object(annotate.selection, "cursor_pos", return_value=outside):
            ed._poll_outside()
        self.assertFalse(ed.closed)
        ed._menu_open = False

        ed._outside_pressed = False
        ed._dialog_open = True
        with patch.object(annotate.selection, "key_down", side_effect=lambda vk: vk == annotate.selection.VK_LBUTTON), \
                patch.object(annotate.selection, "cursor_pos", return_value=outside):
            ed._poll_outside()
        self.assertFalse(ed.closed)
        ed._dialog_open = False

        # Bấm chuột ra ngoài khung bình thường: đóng ngay không hỏi (như Esc)
        ed._outside_pressed = False
        ed.copied = False
        with patch.object(annotate.messagebox, "askyesno", side_effect=AssertionError("không được hỏi")), \
                patch.object(annotate.selection, "key_down", side_effect=lambda vk: vk == annotate.selection.VK_LBUTTON), \
                patch.object(annotate.selection, "cursor_pos", return_value=outside):
            ed._poll_outside()
        self.assertTrue(ed.closed)

    def test_clamp_and_keep_visible(self):
        self.assertEqual(annotate.clamp_point((-5, 250), (300, 200)), (0, 200))
        self.assertEqual(annotate.clamp_point((10, 20), (300, 200)), (10, 20))
        self.assertEqual(annotate.clamp_point((400, -9), (300, 200), margin=2), (298, 2))
        self.assertEqual(annotate.keep_visible(-1000, 50, (300, 200), (0, 0, 1920, 1080)), (-240, 50))


class NoConsoleFlashTests(unittest.TestCase):
    def test_windows_version_is_read_without_running_cmd(self):
        import platform
        import subprocess
        import sys
        import translate_vietnam  # noqa: F401  (vá platform khi nạp package)
        with patch.object(subprocess, "Popen", side_effect=AssertionError("không được chạy cmd")):
            release, version, _, _ = platform.win32_ver()
        self.assertEqual(version, "{}.{}.{}".format(*sys.getwindowsversion().platform_version))


if __name__ == "__main__":
    unittest.main()
