"""Ctrl+C hai lần: ô nhập chữ thì chỉ dịch vào clipboard, chỗ chỉ đọc thì hiện bản dịch tại chỗ."""
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

from translate_vietnam import app, config, focus


class ClassifyTests(unittest.TestCase):
    def test_editable_box(self):
        self.assertEqual(focus.classify(focus.UIA_EditControlTypeId, True, False), focus.EDIT)  # ô gõ chữ
        self.assertEqual(focus.classify(50026, True, False), focus.EDIT)  # khung chat contenteditable (Group)
        self.assertEqual(focus.classify(focus.UIA_EditControlTypeId, None, None), focus.EDIT)

    def test_read_only_places(self):
        self.assertEqual(focus.classify(50030, False, None), focus.READ)  # trang web, PDF
        self.assertEqual(focus.classify(50030, True, True), focus.READ)  # tài liệu chỉ đọc
        self.assertEqual(focus.classify(focus.UIA_EditControlTypeId, True, True), focus.READ)  # ô chỉ đọc
        self.assertEqual(focus.classify(50007, False, None), focus.READ)  # một tin nhắn trong danh sách

    def test_chat_box_keeps_focus_while_a_message_is_selected(self):
        self.assertEqual(focus.classify(focus.UIA_EditControlTypeId, True, False, False), focus.READ)
        self.assertEqual(focus.classify(focus.UIA_EditControlTypeId, True, False, True), focus.EDIT)

    def test_selected_text_decides_first(self):
        group, document = 50026, 50030
        # Khung gõ tin nhắn Zalo: nhóm "rich-input", không có ValuePattern, nhưng chữ bôi đen sửa được
        self.assertEqual(focus.classify(group, False, None, True, False), focus.EDIT)
        # Tin nhắn đã gửi: trang (Document) có focus, chữ bôi đen chỉ đọc
        self.assertEqual(focus.classify(document, True, True, True, True), focus.READ)
        # Ô gõ chữ nhưng đoạn chữ báo chỉ đọc (ô bị khóa)
        self.assertEqual(focus.classify(focus.UIA_EditControlTypeId, True, False, True, True), focus.READ)
        # Không có chữ bôi đen thì thuộc tính đoạn chữ không có nghĩa
        self.assertEqual(focus.classify(group, False, None, False, False), focus.READ)

    def test_unknown(self):
        self.assertIsNone(focus.classify(None, None, None))

    def test_union_of_selection_lines(self):
        self.assertEqual(focus.union_rects([100, 200, 300, 20, 80, 222.4, 150, 20]), (80, 200, 400, 242))
        self.assertIsNone(focus.union_rects([0, 0, 0, 0]))
        self.assertIsNone(focus.union_rects([]))

    def test_probe_never_raises(self):
        kind, rect = focus.probe()
        self.assertIn(kind, (focus.EDIT, focus.READ))
        self.assertTrue(rect is None or len(rect) == 4)


class FakePopup:
    def __init__(self):
        self.calls = []

    def open(self, request, anchor, width_hint=None, loading=None):
        self.calls.append(("open", request, anchor, width_hint))

    def finish(self, request, message, title=""):
        self.calls.append(("finish", request, message, title))

    def dismiss(self, request):
        self.calls.append(("dismiss", request))


class InPlaceTests(unittest.TestCase):
    def setUp(self):
        self.popup = FakePopup()
        self.settings = config.Settings(os.path.join(tempfile.mkdtemp(), "config.json"))
        self.clipboard = []
        for p in (patch.object(app, "quick_popup", self.popup),
                  patch.object(app, "settings", self.settings),
                  patch.object(app, "ui_call", lambda fn: fn()),
                  patch.object(app, "refresh_icon", lambda *a, **k: None),
                  patch.object(app, "save_gemini_usage", lambda: None),
                  patch.object(app, "notify_translation_error", lambda: None),
                  patch.object(app, "clipboard_sequence", lambda: 7),
                  patch.object(app.selection, "cursor_pos", lambda: (500, 300)),
                  patch.object(app.pyperclip, "paste", lambda: "Replace the printhead."),
                  patch.object(app, "replace_clipboard", lambda result, seq, job: self.clipboard.append(result) or True)):
            p.start()
            self.addCleanup(p.stop)

    def run_translate(self, probe, result="Thay đầu in.", in_place=True):
        with patch.object(focus, "probe", probe), \
                patch.object(app, "translate", lambda text, target, **k: result):
            app.do_translate(app.AUTO, 7, False, threading.Event(), in_place)

    def test_read_only_selection_shows_translation_under_it(self):
        self.run_translate(lambda: (focus.READ, (100, 200, 400, 240)))
        self.assertEqual(self.clipboard, ["Thay đầu in."])  # Ctrl+V vẫn dán được bản dịch
        kinds = [c[0] for c in self.popup.calls]
        self.assertEqual(kinds, ["open", "finish"])
        self.assertEqual(self.popup.calls[0][2:], ((100, 200, 400, 240), 300))
        self.assertEqual(self.popup.calls[1][2:], ("Thay đầu in.", "Tiếng Việt"))

    def test_chat_input_only_fills_clipboard(self):
        self.run_translate(lambda: (focus.EDIT, (100, 200, 400, 240)))
        self.assertEqual(self.clipboard, ["Thay đầu in."])
        self.assertEqual(self.popup.calls, [])

    def test_unknown_place_falls_back_to_mouse_position(self):
        self.run_translate(lambda: (focus.READ, None))
        self.assertEqual(self.popup.calls[0][2:], ((500, 290, 500, 314), None))

    def test_probe_error_keeps_clipboard_behaviour(self):
        def broken():
            raise RuntimeError("UIA hỏng")
        with patch.object(app, "log", lambda msg: None):
            self.run_translate(broken)
        self.assertEqual(self.clipboard, ["Thay đầu in."])
        self.assertEqual(self.popup.calls, [])

    def test_f8_f9_and_single_copy_never_show_popup(self):
        self.run_translate(lambda: (focus.READ, (1, 2, 3, 4)), in_place=False)
        self.assertEqual(self.popup.calls, [])

    def test_failed_translation_shows_error_in_popup(self):
        def fail(text, target, **k):
            raise OSError("mất mạng")
        with patch.object(focus, "probe", lambda: (focus.READ, (1, 2, 300, 40))), \
                patch.object(app, "translate", fail), patch.object(app, "log", lambda msg: None):
            app.do_translate(app.AUTO, 7, False, threading.Event(), True)
        self.assertEqual([c[0] for c in self.popup.calls], ["open", "finish"])
        self.assertIn("Không dịch được", self.popup.calls[1][2])

    def test_cancelled_translation_closes_popup(self):
        with patch.object(focus, "probe", lambda: (focus.READ, (1, 2, 300, 40))), \
                patch.object(app, "translate", lambda text, target, **k: None):
            app.do_translate(app.AUTO, 7, False, threading.Event(), True)
        self.assertEqual([c[0] for c in self.popup.calls], ["open", "dismiss"])


if __name__ == "__main__":
    unittest.main()
