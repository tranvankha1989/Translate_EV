import math
import unittest
from unittest.mock import patch

from PIL import Image

from translate_vietnam import annotate, app, config, region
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


if __name__ == "__main__":
    unittest.main()
