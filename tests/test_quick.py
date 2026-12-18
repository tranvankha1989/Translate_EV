"""Dịch vùng màn hình (giữ Shift): nhận biết giữ Shift, vị trí khung, dịch ảnh, luồng trong app."""
import base64
import hashlib
import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from tests.test_features import FakeResponse, FakeSession, gemini_ok
from translate_vietnam import app, config, keywatch, ocr, popup, region, selection, translator


class UnwrapTests(unittest.TestCase):
    def test_joins_lines_broken_mid_sentence(self):
        text = "Check the ink supply before\nreplacing the printhead. Then run\na nozzle check."
        self.assertEqual(selection.unwrap_lines(text),
                         "Check the ink supply before replacing the printhead. Then run a nozzle check.")

    def test_keeps_paragraphs_lists_and_sentence_ends(self):
        text = "Warning:\n\n- Turn off the power.\n- Wait 5 minutes.\n1) Open the cover\n\n\nDone."
        self.assertEqual(selection.unwrap_lines(text),
                         "Warning:\n\n- Turn off the power.\n- Wait 5 minutes.\n1) Open the cover\n\nDone.")

    def test_hyphenated_word_and_crlf(self):
        self.assertEqual(selection.unwrap_lines("The trans-\r\nlation is done.\r\n"), "The trans-lation is done.")
        self.assertEqual(selection.unwrap_lines("End of sentence.\nlowercase continues"),
                         "End of sentence. lowercase continues")
        self.assertEqual(selection.unwrap_lines("   \n  "), "")


class PlacementTests(unittest.TestCase):
    WORK = (0, 0, 1920, 1040)

    def test_below_region(self):
        self.assertEqual(selection.popup_position((500, 200, 900, 300), (400, 120), self.WORK), (500, 308))

    def test_above_region_when_no_room_below(self):
        self.assertEqual(selection.popup_position((500, 900, 900, 1000), (400, 120), self.WORK), (500, 772))

    def test_bottom_of_screen_when_region_is_tall(self):
        self.assertEqual(selection.popup_position((500, 50, 900, 1000), (400, 120), self.WORK), (500, 916))

    def test_stays_inside_screen_edges(self):
        self.assertEqual(selection.popup_position((1800, 200, 1900, 300), (400, 120), self.WORK)[0], 1516)
        # màn hình phụ bên trái (tọa độ âm)
        self.assertEqual(selection.popup_position((-1000, 100, -600, 200), (400, 120), (-1920, 0, 0, 1040)),
                         (-1000, 208))

    def test_moved_popup_stays_on_screen_when_it_grows(self):
        self.assertEqual(selection.keep_on_screen((300, 400), (400, 120), self.WORK), (300, 400))
        self.assertEqual(selection.keep_on_screen((1700, 980), (400, 300), self.WORK), (1516, 736))
        self.assertEqual(selection.keep_on_screen((-50, -20), (400, 120), self.WORK), (4, 4))

    def test_drag_in_any_direction(self):
        self.assertEqual(region.normalize((10, 50), (5, 20)), (5, 20, 10, 50))

    def test_wrapped_line_count(self):
        measure = len  # mỗi ký tự rộng 1 điểm ảnh
        self.assertEqual(popup.wrapped_line_count("one two three", 100, measure), 1)
        self.assertEqual(popup.wrapped_line_count("aaaa bbbb cccc", 9, measure), 2)
        self.assertEqual(popup.wrapped_line_count("a\n\nb", 10, measure), 3)
        self.assertEqual(popup.wrapped_line_count("x" * 25, 10, measure), 3)


class FakeTimers:
    def __init__(self):
        self.pending = []

    def __call__(self, seconds, fn):
        self.pending.append(fn)

    def fire(self):
        pending, self.pending = self.pending, []
        for fn in pending:
            fn()


class KeyHoldTests(unittest.TestCase):
    SHIFT, C = keywatch.VK_SHIFT, keywatch.VK_C

    def make(self, alone=True, key_name="shift"):
        self.now = 0.0
        self.timers = FakeTimers()
        self.fired, self.watch = [], []
        hold = keywatch.KeyHold(key_name=key_name, start_timer=self.timers, alone=lambda: alone,
                                clock=lambda: self.now)
        hold.enabled = True
        hold.on_hold = lambda: self.fired.append(True)
        hold.watch_mouse = self.watch.append
        return hold

    def test_holding_shift_alone_opens_once(self):
        hold = self.make()
        hold.key(self.SHIFT, True)
        self.now = 0.5
        hold.key(self.SHIFT, True)  # Windows tự lặp phím: không hẹn giờ thêm
        self.assertEqual(len(self.timers.pending), 1)
        hold.mouse(0)  # chỉ di chuột: vẫn mở
        self.timers.fire()
        self.assertEqual(self.fired, [True])
        self.assertEqual(self.watch, [True])  # nghe chuột từ lúc bắt đầu giữ Shift
        hold.key(self.SHIFT, False)
        self.assertEqual(self.watch, [True, False])

    def test_other_key_while_holding_does_not_open(self):
        hold = self.make()
        hold.key(self.SHIFT, True)
        hold.key(self.C, True)  # Shift+C: gõ chữ hoa
        self.timers.fire()
        self.assertEqual(self.fired, [])
        self.assertEqual(self.watch, [True, False])

    def test_mouse_wheel_or_click_while_holding_does_not_open(self):
        for flags in (0x0400, 0x0001):  # Shift+lăn chuột, Shift+bấm chuột trái
            hold = self.make()
            hold.key(self.SHIFT, True)
            hold.mouse(flags)
            self.timers.fire()
            self.assertEqual(self.fired, [])
            self.assertEqual(self.watch, [True, False])

    def test_released_early_or_pressed_again(self):
        hold = self.make()
        hold.key(self.SHIFT, True)
        hold.key(self.SHIFT, False)
        self.timers.fire()
        self.assertEqual(self.fired, [])  # nhả trước khi đủ thời gian
        hold.key(self.SHIFT, True)
        hold.key(self.SHIFT, False)
        self.now = 0.2
        hold.key(self.SHIFT, True)
        self.timers.fire()
        self.assertEqual(self.fired, [True])  # chỉ lần giữ cuối cùng được tính

    def test_missed_key_up_does_not_block_next_hold(self):
        hold = self.make()
        hold.key(self.SHIFT, True)
        self.timers.fire()
        self.now = 5.0
        hold.key(self.SHIFT, True)  # lần nhả trước bị mất (ví dụ màn hình khóa)
        self.timers.fire()
        self.assertEqual(self.fired, [True, True])

    def test_disabled_or_with_shift_does_nothing(self):
        hold = self.make(alone=False)  # đang giữ thêm Shift / nút chuột
        hold.key(self.SHIFT, True)
        self.timers.fire()
        self.assertEqual(self.fired, [])
        hold = self.make()
        hold.enabled = False
        hold.key(self.SHIFT, True)
        self.assertEqual(self.timers.pending, [])

    def test_right_shift_only(self):
        hold = self.make(key_name="rshift")
        hold.key(self.SHIFT, True, right=False)  # Shift trái: không tính
        self.assertEqual(self.timers.pending, [])
        hold.key(self.SHIFT, False, right=False)
        hold.key(self.SHIFT, True, right=True)
        self.timers.fire()
        self.assertEqual(self.fired, [True])

    def test_left_shift_while_holding_right_shift_does_not_open(self):
        hold = self.make(key_name="rshift")
        hold.key(self.SHIFT, True, right=True)
        hold.key(self.SHIFT, True, right=False)
        self.timers.fire()
        self.assertEqual(self.fired, [])

    def test_ctrl_key_ignores_shift(self):
        hold = self.make(key_name="ctrl")
        hold.key(self.SHIFT, True)
        hold.key(self.SHIFT, False)
        self.assertEqual(self.timers.pending, [])
        hold.key(keywatch.VK_CONTROL, True, right=True)  # Ctrl phải cũng là Ctrl
        self.timers.fire()
        self.assertEqual(self.fired, [True])

    def test_key_can_be_changed_while_running(self):
        hold = self.make()
        hold.key_name = "rctrl"
        hold.key(keywatch.VK_CONTROL, True, right=False)
        self.assertEqual(self.timers.pending, [])
        hold.key(keywatch.VK_CONTROL, False, right=False)
        hold.key(keywatch.VK_CONTROL, True, right=True)
        self.timers.fire()
        self.assertEqual(self.fired, [True])

    def test_alone_checks_the_chosen_key(self):
        def alone(name, down):
            with patch.object(keywatch, "_down", side_effect=lambda vk: vk in down):
                return keywatch._key_alone(name)
        k = keywatch
        self.assertTrue(alone("shift", {k.VK_SHIFT, k.VK_RSHIFT}))
        self.assertFalse(alone("shift", {k.VK_SHIFT, k.VK_CONTROL}))  # Ctrl+Shift của bộ gõ
        self.assertTrue(alone("rshift", {k.VK_SHIFT, k.VK_RSHIFT}))
        self.assertFalse(alone("rshift", {k.VK_SHIFT, k.VK_LSHIFT}))
        self.assertFalse(alone("rshift", {k.VK_SHIFT, k.VK_LSHIFT, k.VK_RSHIFT}))
        self.assertTrue(alone("ctrl", {k.VK_CONTROL, k.VK_LCONTROL}))
        self.assertFalse(alone("ctrl", {k.VK_CONTROL, k.VK_MENU}))  # AltGr
        self.assertTrue(alone("rctrl", {k.VK_CONTROL, k.VK_RCONTROL}))
        self.assertFalse(alone("rctrl", {k.VK_CONTROL, k.VK_LCONTROL}))
        self.assertFalse(alone("shift", {k.VK_SHIFT, k.VK_LBUTTON}))
        # Space bị hook giữ lại: Windows không thấy nhấn, hỏi hook
        with patch.object(keywatch.key_gate, "state", keywatch.KeyGate.WAITING):
            self.assertTrue(alone("space", set()))
            self.assertFalse(alone("space", {k.VK_SHIFT}))
        self.assertFalse(alone("space", {k.VK_SPACE}))


class KeyGateTests(unittest.TestCase):
    SPACE, A = keywatch.VK_SPACE, 0x41
    TAG = keywatch.INJECT_TAG

    def setUp(self):
        self.now = 0.0
        self.timers = FakeTimers()
        self.fired, self.sent, self.mods = [], [], frozenset()
        self.gate = None
        self.hold = keywatch.KeyHold(key_name="space", start_timer=self.timers,
                                     alone=lambda: self.gate.holding(), clock=lambda: self.now)
        self.hold.enabled = True
        self.hold.on_hold = lambda: self.fired.append(True)
        self.gate = keywatch.KeyGate(self.hold, send=self.sent.extend, mods_now=lambda: self.mods)

    def press(self, vk, down, extra=0):
        return self.gate.on_key(vk, 0x39 if vk == self.SPACE else 0x1E, 0, extra, down)

    def typed(self):
        return [(vk, up) for vk, _, _, _, up in self.sent]

    def test_tap_types_one_space_on_release(self):
        self.assertTrue(self.press(self.SPACE, True))  # chặn: chưa gõ, chưa cuộn trang
        self.assertEqual(self.sent, [])
        self.assertTrue(self.press(self.SPACE, False))
        self.assertEqual(self.typed(), [(self.SPACE, False), (self.SPACE, True)])
        self.assertTrue(all(extra == self.TAG for *_, extra, _ in self.sent))
        self.assertFalse(self.press(self.SPACE, True, extra=self.TAG))  # dấu cách app gõ lại: cho qua
        self.timers.fire()
        self.assertEqual(self.fired, [])

    def test_hold_opens_region_and_swallows_space(self):
        self.press(self.SPACE, True)
        self.now = 0.5
        self.assertTrue(self.press(self.SPACE, True))  # Windows tự lặp phím: vẫn chặn
        self.timers.fire()
        self.assertEqual(self.fired, [True])
        self.assertTrue(self.press(self.SPACE, True))
        self.assertTrue(self.press(self.SPACE, False))
        self.assertEqual(self.sent, [])  # không gõ dấu cách nào
        self.assertTrue(self.press(self.SPACE, True))  # lần nhấn sau giữ lại như thường
        self.assertTrue(self.press(self.SPACE, False))
        self.assertEqual(self.typed(), [(self.SPACE, False), (self.SPACE, True)])

    def test_fast_typing_keeps_order(self):
        self.press(self.SPACE, True)
        self.assertTrue(self.press(self.A, True))  # phím đè nhau: chặn rồi gõ lại sau dấu cách
        self.assertEqual(self.typed(), [(self.SPACE, False), (self.A, False)])
        self.assertFalse(self.press(self.A, False))
        self.assertFalse(self.press(self.SPACE, False))  # Space đã gõ: nhả phím đi qua
        self.timers.fire()
        self.assertEqual(self.fired, [])

    def test_with_modifier_passes_through(self):
        self.mods = frozenset({"ctrl"})  # Ctrl+Space, Shift+Space...
        self.assertFalse(self.press(self.SPACE, True))
        self.assertFalse(self.press(self.SPACE, False))
        self.timers.fire()
        self.assertEqual((self.sent, self.fired), ([], []))

    def test_mouse_while_holding_lets_space_through(self):
        self.press(self.SPACE, True)
        self.hold.mouse(0x0001)
        self.assertFalse(self.press(self.SPACE, True))  # lần lặp tiếp theo thành Space bình thường
        self.assertFalse(self.press(self.SPACE, False))
        self.timers.fire()
        self.assertEqual((self.sent, self.fired), ([], []))

    def test_released_before_timer_does_not_open(self):
        self.press(self.SPACE, True)
        self.press(self.SPACE, False)
        self.timers.fire()
        self.assertEqual(self.fired, [])
        self.assertEqual(len(self.sent), 2)


class OwnWindowListeningTests(unittest.TestCase):
    """Cửa sổ của app được chọn: tạm gỡ Raw Input bàn phím để UniKey bỏ dấu được (hook + Raw Input
    trong cùng tiến trình làm UniKey gõ ra nguyên văn "tieengs")."""

    def setUp(self):
        self.calls = []
        self.ok = True
        for name in ("_own_foreground", "_listen_hwnd"):
            self.addCleanup(setattr, keywatch, name, getattr(keywatch, name))
        keywatch._own_foreground, keywatch._listen_hwnd = False, None
        for target, value in (("_register_keyboard", self.register), ("_set_gate_hook", lambda enabled: True),
                              ("_watch_mouse", lambda enabled: None)):
            patcher = patch.object(keywatch, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def register(self, hwnd, enabled):
        self.calls.append((hwnd, enabled))
        return self.ok

    def test_own_window_pauses_and_other_app_resumes(self):
        self.assertTrue(keywatch.set_listening(42, True))
        self.assertEqual(self.calls, [(42, True)])
        with patch.object(keywatch.hold, "reset") as reset:
            self.assertTrue(keywatch.set_own_foreground(True))
        reset.assert_called_once()  # lúc nhả phím giữ không còn được báo
        self.assertTrue(keywatch.set_own_foreground(True))  # vẫn cửa sổ của app: không đăng ký lại
        self.assertTrue(keywatch.set_own_foreground(False))
        self.assertEqual(self.calls, [(42, True), (42, False), (42, True)])

    def test_turning_on_inside_own_window_waits_for_other_app(self):
        keywatch.set_own_foreground(True)
        self.assertTrue(keywatch.set_listening(42, True))
        self.assertEqual(self.calls, [])
        self.assertEqual(keywatch._listen_hwnd, 42)
        keywatch.set_own_foreground(False)
        self.assertEqual(self.calls, [(42, True)])

    def test_not_listening_registers_nothing(self):
        keywatch.set_own_foreground(True)
        keywatch.set_own_foreground(False)
        self.assertEqual(self.calls, [])

    def test_failed_resume_is_reported(self):
        keywatch.set_listening(42, True)
        keywatch.set_own_foreground(True)
        self.ok = False
        errors = []
        with patch.object(keywatch, "_is_own_window", return_value=False), \
                patch.object(keywatch, "on_listen_error", lambda: errors.append(1)):
            keywatch._on_foreground(None, keywatch.EVENT_SYSTEM_FOREGROUND, 7, 0, 0, 0, 0)
        self.assertEqual(errors, [1])

    def test_hold_reset_forgets_pending_hold(self):
        timers = FakeTimers()
        fired = []
        hold = keywatch.KeyHold(start_timer=timers, alone=lambda: True)
        hold.enabled, hold.on_hold = True, lambda: fired.append(1)
        hold.key(keywatch.VK_SHIFT, True)
        hold.reset()
        timers.fire()
        self.assertEqual(fired, [])
        self.assertFalse(hold._holding)


class TranslateImageTests(unittest.TestCase):
    def setUp(self):
        translator.clear_gemini_cache()
        translator._google_cached.cache_clear()
        translator.configure(gemini_api_key="", gemini_backup_keys=[], gemini_model="", gemini_domain="")
        translator.configure(gemini_api_key="test-key", gemini_model="gemini-3.5-flash-lite",
                             gemini_domain="Kỹ thuật máy in công nghiệp")
        self.addCleanup(translator.configure, gemini_api_key="", gemini_backup_keys=[],
                        gemini_model="", gemini_domain="")

    def no_ocr(self, png):
        raise AssertionError("không cần Windows đọc chữ")

    def test_gemini_reads_and_translates_image(self):
        session = FakeSession(gemini_ok("Kiểm tra đầu in."))
        with patch.object(translator, "_session", return_value=session):
            self.assertEqual(translator.translate_image(b"PNGDATA", ocr=self.no_ocr), "Kiểm tra đầu in.")
            self.assertEqual(translator.translate_image(b"PNGDATA", ocr=self.no_ocr), "Kiểm tra đầu in.")
        self.assertEqual(len(session.calls), 1)  # lần hai lấy từ bộ nhớ, không tốn lượt
        body = session.calls[0][1]["json"]
        parts = body["contents"][0]["parts"]
        self.assertEqual(parts[0]["inlineData"], {"mimeType": "image/png",
                                                  "data": base64.b64encode(b"PNGDATA").decode()})
        self.assertEqual(parts[1]["text"], translator.IMAGE_PROMPT)
        instruction = body["systemInstruction"]["parts"][0]["text"]
        self.assertIn("Kỹ thuật máy in công nghiệp", instruction)
        self.assertIn("otherwise translate it into Vietnamese", instruction)

    def test_source_line_is_removed(self):
        session = FakeSession(gemini_ok("SOURCE: en\nKiểm tra đầu in."))
        with patch.object(translator, "_session", return_value=session):
            self.assertEqual(translator.translate_image(b"PNGDATA", ocr=self.no_ocr), "Kiểm tra đầu in.")
        instruction = session.calls[0][1]["json"]["systemInstruction"]["parts"][0]["text"]
        self.assertIn("SOURCE: en", instruction)

    def test_vietnamese_image_translated_to_english_is_kept(self):
        session = FakeSession(gemini_ok("**SOURCE:** vi\nCheck the printhead."))
        with patch.object(translator, "_session", return_value=session):
            self.assertEqual(translator.translate_image(b"PNGDATA", ocr=self.no_ocr), "Check the printhead.")
        self.assertEqual(len(session.calls), 1)

    def test_english_image_returned_untranslated_is_translated_again(self):
        # Lỗi người dùng gặp: chụp chữ tiếng Anh, Gemini chỉ chép lại tiếng Anh; phải chụp lần hai mới ra tiếng Việt.
        session = FakeSession(gemini_ok("SOURCE: en\nClean the nozzle."), gemini_ok("Vệ sinh đầu phun."))
        with patch.object(translator, "_session", return_value=session), \
                patch.object(translator, "_google_cached", side_effect=AssertionError("no Google")):
            self.assertEqual(translator.translate_image(b"PNGDATA", ocr=self.no_ocr), "Vệ sinh đầu phun.")
        self.assertEqual(len(session.calls), 2)
        second = session.calls[1][1]["json"]
        self.assertIn("into Vietnamese", second["systemInstruction"]["parts"][0]["text"])
        self.assertIn("Clean the nozzle.", second["contents"][0]["parts"][0]["text"])
        self.assertNotIn((translator.IMAGE_PROMPT, ("image", hashlib.sha1(b"PNGDATA").hexdigest(),
                                                    translator.gemini_domain), translator.gemini_model),
                         translator._gemini_cache)

    def test_vietnamese_image_returned_untranslated_is_translated_again(self):
        session = FakeSession(gemini_ok("SOURCE: vi\nKiểm tra áp suất mực"), gemini_ok("Check the ink pressure"))
        with patch.object(translator, "_session", return_value=session), \
                patch.object(translator, "_google_cached", side_effect=AssertionError("no Google")):
            self.assertEqual(translator.translate_image(b"PNGDATA", ocr=self.no_ocr), "Check the ink pressure")
        self.assertIn("into English", session.calls[1][1]["json"]["systemInstruction"]["parts"][0]["text"])

    def test_untranslated_image_falls_back_to_google(self):
        quota = FakeResponse(429, {"error": {"code": 429, "message": "Quota exceeded"}})
        session = FakeSession(gemini_ok("SOURCE: en\nClean the nozzle."), quota)
        with patch.object(translator, "_session", return_value=session), \
                patch.object(translator, "_google_cached", side_effect=lambda c, t: (f"google-{t}:{c}", "en")):
            self.assertEqual(translator.translate_image(b"PNGDATA", ocr=self.no_ocr), "google-vi:Clean the nozzle.")

    def test_no_text_in_image(self):
        with patch.object(translator, "_session", return_value=FakeSession(gemini_ok("NO_TEXT"))):
            with self.assertRaises(translator.NoTextFound):
                translator.translate_image(b"blank", ocr=self.no_ocr)

    def test_quota_error_falls_back_to_windows_ocr_and_google(self):
        quota = FakeResponse(429, {"error": {"code": 429, "message": "Quota exceeded"}})
        with patch.object(translator, "_session", return_value=FakeSession(quota)), \
                patch.object(translator, "_google_cached", side_effect=lambda c, t: (f"google:{c}", "en")):
            result = translator.translate_image(b"img", ocr=lambda png: "Check the pump.")
        self.assertEqual(result, "google:Check the pump.")

    def test_without_key_uses_ocr_and_reports_empty(self):
        translator.configure(gemini_api_key="")
        with patch.object(translator, "_session", side_effect=AssertionError("no Gemini")):
            with self.assertRaises(translator.NoTextFound):
                translator.translate_image(b"img", ocr=lambda png: "  ")


class FakePopup:
    def __init__(self):
        self.calls = []

    def open(self, request, anchor, width_hint=None):
        self.calls.append(("open", request, anchor, width_hint))

    def finish(self, request, message, title=""):
        self.calls.append(("finish", request, message, title))

    def close(self):
        self.calls.append(("close",))


class RegionFlowTests(unittest.TestCase):
    BOX = (10, 20, 210, 70)

    def setUp(self):
        self.settings = config.Settings(os.path.join(tempfile.mkdtemp(), "config.json"))
        self.popup = FakePopup()
        self.ui = []
        for p in (
            patch.object(app, "settings", self.settings),
            patch.object(app, "quick_popup", self.popup),
            patch.object(app, "ui_call", side_effect=self.ui.append),
            patch.object(app, "save_gemini_usage"),
            patch.object(app, "log"),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.image = Image.new("RGB", (200, 50), "white")

    def run_ui(self):
        for fn in self.ui:
            fn()
        return [c for c in self.popup.calls if c[0] != "close"]

    def test_translation_shown_below_region(self):
        with patch.object(translator, "translate_image", return_value="Kiểm tra đầu in.") as translate_image:
            app.translate_region(self.BOX, self.image)
        self.assertTrue(translate_image.call_args[0][0].startswith(b"\x89PNG"))
        calls = self.run_ui()
        request = calls[0][1]
        self.assertEqual(calls[0], ("open", request, self.BOX, 200))  # khung rộng theo vùng đã chọn
        self.assertEqual(calls[-1], ("finish", request, "Kiểm tra đầu in.", "Tiếng Việt"))

    def test_windows_ocr_route_is_labelled(self):
        def fake(png, *, ocr, is_cancelled):
            return "Kiểm tra bơm." if ocr(png) == "Check the pump." else "sai"

        with patch.object(translator, "translate_image", side_effect=fake), \
                patch.object(app.ocr, "windows_ocr", return_value="Check the\npump.") as windows_ocr:
            app.translate_region(self.BOX, self.image)
        enlarged = Image.open(io.BytesIO(windows_ocr.call_args[0][0]))
        self.assertEqual(enlarged.size, (400, 100))  # ảnh nhỏ được phóng to cho Windows đọc
        finish = self.run_ui()[-1]
        self.assertEqual(finish[2], "Kiểm tra bơm.")
        self.assertIn("Windows đọc chữ", finish[3])

    def test_errors_are_shown_in_popup(self):
        cases = [
            (translator.NoTextFound(), "Không thấy chữ"),
            (ocr.OcrError("no OCR"), "bộ đọc chữ của Windows"),
            (RuntimeError("offline"), "Không dịch được"),
        ]
        for error, expected in cases:
            self.ui.clear()
            self.popup.calls.clear()
            with patch.object(translator, "translate_image", side_effect=error):
                app.translate_region(self.BOX, self.image)
            self.assertIn(expected, self.run_ui()[-1][2])
        self.ui.clear()
        app.translate_region(self.BOX, None)
        self.assertIn("Không chụp được", self.run_ui()[-1][2])

    def test_large_image_is_shrunk_for_gemini(self):
        png = app.png_bytes(Image.new("RGB", (5000, 100), "white"), max_side=app.REGION_MAX_SIDE)
        self.assertEqual(Image.open(io.BytesIO(png)).size, (2400, 48))

    def test_hold_ctrl_closes_old_popup_and_starts_picker(self):
        started = []

        class Picker:
            def start(self, on_done):
                started.append(on_done)

        with patch.object(app, "region_picker", Picker()):
            app.start_region_pick()
            for fn in self.ui:
                fn()
        self.assertEqual(self.popup.calls, [("close",)])
        self.assertEqual(started, [app.on_region_picked])

    def test_settings_hotkey_and_keyboard_listening(self):
        self.assertTrue(config.DEFAULTS["region_on_hold"])
        self.assertEqual(config.DEFAULTS["hotkey_region"], "")
        self.assertEqual(app.hotkey_bindings()["hotkey_region"], ("", app.start_region_pick))
        self.assertIn("hotkey_region", app.HOTKEY_KEYS)
        self.addCleanup(setattr, keywatch.hold, "enabled", keywatch.hold.enabled)
        with patch.object(app, "listener_hwnd", None):
            app.apply_keywatch()
            self.assertTrue(keywatch.hold.enabled)
            self.settings.update(region_on_hold=False)
            app.apply_keywatch()
            self.assertFalse(keywatch.hold.enabled)

    def test_hold_key_and_time_settings(self):
        self.assertEqual((config.DEFAULTS["region_hold_key"], config.DEFAULTS["region_hold_ms"]), ("shift", 600))
        self.assertEqual(set(config.HOLD_KEYS), set(keywatch.HOLD_KEY_VK))
        for attr in ("enabled", "key_name", "seconds"):
            self.addCleanup(setattr, keywatch.hold, attr, getattr(keywatch.hold, attr))
        with patch.object(app, "listener_hwnd", None):
            app.apply_keywatch()
            self.assertEqual((keywatch.hold.key_name, keywatch.hold.seconds), ("shift", 0.6))
            app.Controller().set_option("region_hold_key", "rctrl")
            app.Controller().set_option("region_hold_ms", 1000)
            self.assertEqual((keywatch.hold.key_name, keywatch.hold.seconds), ("rctrl", 1.0))
        self.assertEqual((self.settings["region_hold_key"], self.settings["region_hold_ms"]), ("rctrl", 1000))

    def test_bad_hold_settings_fall_back_to_default(self):
        path = os.path.join(tempfile.mkdtemp(), "config.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"region_hold_key": "alt", "region_hold_ms": 99999}, f)
        s = config.Settings(path)
        self.assertEqual((s["region_hold_key"], s["region_hold_ms"]), ("shift", 600))
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"region_hold_key": "rshift", "region_hold_ms": 1500}, f)
        s = config.Settings(path)
        self.assertEqual((s["region_hold_key"], s["region_hold_ms"]), ("rshift", 1500))

    def test_custom_hold_and_translate_key_settings(self):
        path = os.path.join(tempfile.mkdtemp(), "config.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"region_hold_key": "custom", "region_hold_custom": "ctrl+alt",
                       "trigger": "key", "trigger_key": "ctrl+q"}, f)
        s = config.Settings(path)
        self.assertEqual((s["region_hold_key"], s["region_hold_custom"], s["trigger"]), ("custom", "ctrl+alt", "key"))
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"region_hold_key": "custom", "region_hold_custom": "win", "trigger": "key"}, f)
        s = config.Settings(path)
        self.assertEqual((s["region_hold_key"], s["trigger"]), ("shift", "double"))  # Win riêng, thiếu phím dịch

    def test_controller_sets_custom_hold_key(self):
        for attr in ("enabled", "key_name", "custom", "seconds"):
            self.addCleanup(setattr, keywatch.hold, attr, getattr(keywatch.hold, attr))
        self.addCleanup(setattr, app, "keys_paused", False)

        class Hotkeys:
            def apply(self, bindings):
                return {}

        with patch.object(app, "listener_hwnd", None), patch.object(app, "hotkey_manager", Hotkeys()):
            app.Controller().set_hold_key("custom", "alt")
            self.assertEqual((keywatch.hold.key_name, keywatch.hold.custom), ("custom", "alt"))
            app.Controller().pause_keys(True)  # đang ghi phím trong Bảng điều khiển
            self.assertFalse(keywatch.hold.enabled)
            with patch.object(app, "register_hotkeys", return_value={}):
                app.Controller().pause_keys(False)
            self.assertTrue(keywatch.hold.enabled)
            app.Controller().set_hold_key("shift")
        self.assertEqual((self.settings["region_hold_key"], self.settings["region_hold_custom"]), ("shift", ""))


class HoldKeysTests(unittest.TestCase):
    def test_parse_and_display(self):
        from translate_vietnam import holdkeys as h
        self.assertEqual(h.parse("ctrl+q"), (frozenset({"ctrl"}), 0x51))
        self.assertEqual(h.parse("alt+ctrl"), (frozenset({"ctrl", "alt"}), None))
        self.assertEqual(h.parse("capslock"), (frozenset(), 0x14))
        self.assertEqual(h.display("shift+ctrl+f8"), "Ctrl + Shift + F8")
        self.assertEqual(h.display("vkc0"), "`")
        for bad in ("", "win", "ctrl+q+w", "nope"):
            with self.assertRaises(ValueError):
                h.parse(bad)

    def test_recorded_keys_map_to_presets(self):
        from translate_vietnam import holdkeys as h
        self.assertEqual(h.from_recorded({"ctrl"}, None, {"ctrl"}), ("rctrl", ""))
        self.assertEqual(h.from_recorded({"shift"}), ("shift", ""))
        self.assertEqual(h.from_recorded(set(), 0x20), ("space", ""))
        self.assertEqual(h.from_recorded({"alt", "ctrl"}), ("custom", "ctrl+alt"))
        self.assertEqual(h.from_recorded({"ctrl"}, 0x51), ("custom", "ctrl+q"))
        self.assertEqual(h.label("custom", "ctrl+alt"), "Ctrl + Alt")


class CustomHoldTests(unittest.TestCase):
    ALT, CTRL, Q = keywatch.VK_MENU, keywatch.VK_CONTROL, 0x51

    def make(self, custom):
        self.timers, self.fired, self.sent, self.masked = FakeTimers(), [], [], []
        self.mods = frozenset()
        self.gate = None
        hold = keywatch.KeyHold(key_name="custom", custom=custom, start_timer=self.timers, clock=lambda: 0.0,
                                mods_now=lambda: self.mods, alone=lambda: True)
        hold.enabled = True
        hold.on_hold = lambda: self.fired.append(True)
        hold.mask_keys = lambda: self.masked.append(True)
        self.gate = keywatch.KeyGate(hold, send=self.sent.extend, mods_now=lambda: self.mods)
        return hold

    def test_modifier_combo_opens_when_all_keys_held(self):
        hold = self.make("ctrl+alt")
        self.assertIsNone(hold.gate_target())  # chỉ phím bổ trợ: không cần hook
        hold.key(self.CTRL, True)
        self.assertEqual(self.timers.pending, [])  # mới có Ctrl
        self.mods = frozenset({"ctrl"})
        hold.key(self.ALT, True)
        self.timers.fire()
        self.assertEqual((self.fired, self.masked), ([True], [True]))  # nhả Alt không mở menu

    def test_modifier_combo_with_extra_key_does_not_open(self):
        hold = self.make("alt")
        hold.key(self.ALT, True)
        hold.key(0x09, True)  # Alt+Tab
        self.timers.fire()
        self.assertEqual(self.fired, [])
        self.mods = frozenset({"shift"})
        hold.key(self.ALT, True)  # Shift+Alt (đổi bộ gõ): không phải tổ hợp đã chọn
        self.timers.fire()
        self.assertEqual(self.fired, [])

    def test_main_key_combo_is_held_back(self):
        hold = self.make("ctrl+q")
        self.assertEqual(hold.gate_target(), (self.Q, frozenset({"ctrl"})))
        self.mods = frozenset({"ctrl"})
        self.assertTrue(self.gate.on_key(self.Q, 0x10, 0, 0, True))  # Ctrl+Q: giữ lại
        self.assertTrue(self.gate.on_key(self.Q, 0x10, 0, 0, False))  # nhả nhanh: gõ lại Q (Ctrl vẫn giữ)
        self.assertEqual([(vk, up) for vk, *_, up in self.sent], [(self.Q, False), (self.Q, True)])
        self.mods = frozenset()
        self.assertFalse(self.gate.on_key(self.Q, 0x10, 0, 0, True))  # Q không kèm Ctrl: gõ chữ bình thường
        self.assertFalse(self.gate.on_key(self.Q, 0x10, 0, 0, False))
        self.mods = frozenset({"ctrl"})
        self.gate.on_key(self.Q, 0x10, 0, 0, True)
        self.timers.fire()
        self.assertEqual(self.fired, [True])
        self.assertTrue(self.gate.on_key(self.Q, 0x10, 0, 0, False))
        self.assertEqual(len(self.sent), 2)


class TranslateKeyTests(unittest.TestCase):
    def test_key_trigger_translates_only_after_the_key(self):
        self.assertEqual(app.classify_copy("key", "x", 10.0, None, 0.0), "ignore")  # Ctrl+C bình thường
        self.assertEqual(app.classify_copy("key", "x", 10.5, None, 0.0, key_copy_at=10.0), "translate")
        self.assertEqual(app.classify_copy("key", "x", 12.0, None, 0.0, key_copy_at=10.0), "ignore")
        self.assertEqual(app.classify_change(app.OFF, "key", False, "x", 10.5, None, 0.0, 10.0), "ignore")

    def test_translate_key_binding_only_when_chosen(self):
        settings = config.Settings(os.path.join(tempfile.mkdtemp(), "config.json"))
        with patch.object(app, "settings", settings):
            settings.update(trigger="double", trigger_key="ctrl+q")
            self.assertEqual(app.hotkey_bindings()["trigger_key"][0], "")
            settings.update(trigger="key")
            self.assertEqual(app.hotkey_bindings()["trigger_key"], ("ctrl+q", app.copy_and_translate))


if __name__ == "__main__":
    unittest.main()
