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


class ToolbarPlacementTests(unittest.TestCase):
    WORK = (0, 0, 1920, 1040)

    def test_above_image_centered(self):
        self.assertEqual(annotate.toolbar_position((400, 300, 1100, 600), (600, 44), self.WORK, 8),
                         (450, 248))

    def test_below_when_no_room_above_then_inside(self):
        self.assertEqual(annotate.toolbar_position((400, 10, 1100, 600), (600, 44), self.WORK, 8), (450, 608))
        self.assertEqual(annotate.toolbar_position((0, 0, 1920, 1040), (600, 44), self.WORK, 8), (660, 8))

    def test_kept_on_screen(self):
        self.assertEqual(annotate.toolbar_position((0, 300, 100, 400), (600, 44), self.WORK, 8)[0], 8)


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
        self.assertLess(self.ed.bar_pos[1], 150)  # thanh công cụ đi theo, vẫn phía trên ảnh
        self.ed.move_to(5000, -5000)
        x, y = self.ed.rect[:2]
        self.assertEqual((x, y), (800 - 60, -200 + 60))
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
        self.assertEqual(self.ed.tool, annotate.DEFAULT_TOOL)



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
