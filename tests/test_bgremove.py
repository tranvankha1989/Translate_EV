"""Kiểm thử tính năng tách nền ảnh chụp màn hình (bgremove + tích hợp RGBA trong annotate.Editor)."""
import io
import os
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from translate_vietnam import annotate, bgremove
from translate_vietnam.annotate import Shape


def ev(x, y, state=0):
    return type("E", (), {"x": x, "y": y, "state": state, "x_root": 0, "y_root": 0})()


def drag(ed, a, b, state=0):
    ed._press(ev(*a))
    ed._drag(ev(*b, state))
    ed._release(ev(*b))


class BgRemoveCoreTests(unittest.TestCase):
    def test_smart_mode_removes_outer_bg_and_enclosed_holes_while_keeping_metal_solid(self):
        # Mô phỏng lưỡi dao kim loại xám (kèm mép vát sáng) có rãnh trắng khép kín ở giữa
        img = Image.new("RGB", (200, 120), "white")
        draw = ImageDraw.Draw(img)
        draw.rectangle((20, 15, 180, 105), fill=(189, 190, 195))
        draw.rectangle((20, 15, 180, 20), fill=(205, 204, 202))  # mép vát kim loại sáng
        draw.rectangle((60, 45, 140, 75), fill="white")  # lỗ rãnh trắng khép kín bên trong
        out, bg = bgremove.remove_background(img, mode="smart", tolerance=36, flood_fn=annotate._gdi_flood)
        self.assertEqual(bg, (255, 255, 255))
        self.assertEqual(out.mode, "RGBA")
        self.assertEqual(out.getpixel((5, 5))[3], 0)  # nền ngoài trong suốt
        self.assertEqual(out.getpixel((100, 60))[3], 0)  # lỗ rãnh bên trong cũng tự xóa trong suốt
        self.assertEqual(out.getpixel((100, 30))[3], 255)  # thân kim loại đặc 100%
        self.assertEqual(out.getpixel((100, 18))[3], 255)  # mép vát sáng đặc 100%

    def test_smart_mode_preserves_thin_dark_text_on_dark_bg_and_cleans_floating_debris(self):
        # Cửa sổ sáng có chữ đen nằm trên nền tối có chữ rác trôi nổi xung quanh
        img = Image.new("RGB", (400, 260), (30, 30, 30))
        draw = ImageDraw.Draw(img)
        draw.rectangle((80, 30, 320, 230), fill=(240, 240, 240))
        draw.line([(110, 60), (260, 60)], fill=(15, 15, 15), width=2)  # nét chữ mảnh tối màu
        draw.rectangle((10, 15, 45, 25), fill=(200, 180, 120))  # mẩu chữ rác bên ngoài
        draw.rectangle((345, 100, 385, 112), fill=(100, 180, 255))  # mẩu link rác bên ngoài
        out, bg = bgremove.remove_background(img, mode="smart", tolerance=36, flood_fn=annotate._gdi_flood)
        self.assertEqual(bg, (30, 30, 30))
        self.assertEqual(out.getpixel((5, 5))[3], 0)
        self.assertEqual(out.getpixel((180, 60))[3], 255)  # nét chữ mảnh tối trong cửa sổ không bị đục
        self.assertEqual(out.getpixel((25, 20))[3], 0)  # mẩu rác rời bên ngoài bị dọn sạch
        self.assertEqual(out.getpixel((365, 106))[3], 0)

    def test_erase_brush_stroke_makes_dragged_path_transparent(self):
        img = Image.new("RGB", (120, 80), "#4488cc")
        out = bgremove.erase_brush_stroke(img, [(20, 40), (100, 40)], radius=8)
        self.assertEqual(out.mode, "RGBA")
        self.assertEqual(out.getpixel((60, 40))[3], 0)
        self.assertEqual(out.getpixel((60, 10))[3], 255)

    def test_edge_mode_removes_outer_bg_and_keeps_enclosed_white(self):
        img = Image.new("RGB", (140, 140), "white")
        draw = ImageDraw.Draw(img)
        draw.ellipse((20, 20, 120, 120), outline="#222222", fill="white", width=8)
        out, bg = bgremove.remove_background(img, mode="edge", tolerance=36, flood_fn=annotate._gdi_flood)
        self.assertEqual(bg, (255, 255, 255))
        self.assertEqual(out.mode, "RGBA")
        self.assertEqual(out.getpixel((5, 5))[3], 0)  # nền ngoài trong suốt
        self.assertEqual(out.getpixel((70, 70))[3], 255)  # ruột trắng bên trong được giữ nguyên
        self.assertEqual(out.getpixel((70, 24))[3], 255)  # nét viền đậm giữ nguyên

    def test_all_mode_removes_enclosed_background_color_too(self):
        img = Image.new("RGB", (140, 140), "white")
        draw = ImageDraw.Draw(img)
        draw.ellipse((20, 20, 120, 120), outline="#222222", fill="white", width=8)
        out, bg = bgremove.remove_background(img, mode="all", tolerance=36, flood_fn=annotate._gdi_flood)
        self.assertEqual(bg, (255, 255, 255))
        self.assertEqual(out.getpixel((5, 5))[3], 0)
        self.assertEqual(out.getpixel((70, 70))[3], 0)  # lỗ trắng bên trong cũng được xóa trong suốt
        self.assertEqual(out.getpixel((70, 24))[3], 255)  # nét vẽ giữ nguyên

    def test_dark_background_auto_detected_and_removed(self):
        img = Image.new("RGB", (120, 120), "#202124")
        ImageDraw.Draw(img).rectangle((30, 30, 90, 90), fill="#8ab4f8")
        out, bg = bgremove.remove_background(img, mode="edge", tolerance=36, flood_fn=annotate._gdi_flood)
        self.assertEqual(bg, (32, 33, 36))
        self.assertEqual(out.getpixel((5, 5))[3], 0)
        self.assertEqual(out.getpixel((60, 60)), (138, 180, 248, 255))

    def test_pastel_foreground_stays_opaque(self):
        img = Image.new("RGB", (120, 120), "white")
        ImageDraw.Draw(img).ellipse((25, 25, 95, 95), fill=(255, 230, 120))
        out, _ = bgremove.remove_background(img, mode="edge", tolerance=36, flood_fn=annotate._gdi_flood)
        self.assertEqual(out.getpixel((5, 5))[3], 0)
        self.assertEqual(out.getpixel((60, 60))[3], 255)

    def test_erase_color_at_removes_second_background_layer(self):
        # Ảnh có 2 nền: nền trắng ngoài + nền xám kim loại bên trong, chữ/logo đen ở giữa
        img = Image.new("RGB", (200, 120), "white")
        draw = ImageDraw.Draw(img)
        draw.rectangle((20, 15, 180, 105), fill=(170, 172, 178))  # nền thứ 2 (kim loại)
        draw.rectangle((70, 45, 130, 75), fill="white")  # lỗ trắng ở giữa
        draw.rectangle((40, 25, 160, 35), fill=(40, 40, 40))  # nét chữ/logo đen cần giữ
        s1, _ = bgremove.remove_background(img, mode="smart", tolerance=36, flood_fn=annotate._gdi_flood)
        self.assertEqual(s1.getpixel((5, 5))[3], 0)
        self.assertEqual(s1.getpixel((100, 60))[3], 0)
        self.assertEqual(s1.getpixel((100, 90))[3], 255)  # nền xám vẫn còn sau bước 1
        # Bước 2: bấm chọn nền xám để xóa nốt nền thứ 2
        s2, target = bgremove.erase_color_at(s1, (100, 90), tolerance=36)
        self.assertEqual(target, (170, 172, 178))
        self.assertEqual(s2.getpixel((100, 90))[3], 0)  # nền xám đã mất
        self.assertEqual(s2.getpixel((100, 30))[3], 255)  # nét chữ đen vẫn giữ nguyên

    def test_erase_region_at_removes_clicked_pocket_only(self):
        img = Image.new("RGB", (160, 100), "white")
        draw = ImageDraw.Draw(img)
        draw.rectangle((10, 10, 70, 90), outline="black", fill="white", width=4)
        draw.rectangle((90, 10, 150, 90), outline="black", fill="white", width=4)
        out, target = bgremove.erase_region_at(img, (40, 50), tolerance=36, flood_fn=annotate._gdi_flood)
        self.assertEqual(target, (255, 255, 255))
        self.assertEqual(out.getpixel((40, 50))[3], 0)  # ô bên trái bị xóa
        self.assertEqual(out.getpixel((120, 50))[3], 255)  # ô bên phải còn nguyên
        self.assertEqual(out.getpixel((2, 2))[3], 255)  # nền ngoài còn nguyên

    def test_trim_transparent_crops_to_subject(self):
        img = Image.new("RGBA", (200, 150), (0, 0, 0, 0))
        ImageDraw.Draw(img).rectangle((40, 30, 119, 89), fill=(20, 20, 20, 255))
        trimmed, offset = bgremove.trim_transparent(img)
        self.assertEqual(trimmed.size, (80, 60))
        self.assertEqual(offset, (40, 30))

    def test_checkerboard_and_opaque_rgb(self):
        chk = bgremove.checkerboard((50, 40), cell=8)
        self.assertEqual(chk.size, (50, 40))
        self.assertEqual(chk.mode, "RGB")
        self.assertNotEqual(chk.getpixel((0, 0)), chk.getpixel((8, 0)))

        rgba = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
        flat = bgremove.opaque_rgb(rgba)
        self.assertEqual(flat.mode, "RGB")
        self.assertEqual(flat.getpixel((0, 0)), (255, 255, 255))


class EditorBgRemoveTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        image = Image.new("RGB", (240, 160), "white")
        draw = ImageDraw.Draw(image)
        draw.ellipse((60, 30, 180, 130), outline="#333333", fill="white", width=6)
        self.ed = annotate.Editor(self.root, image, (100, 100, 340, 260),
                                  screen=(Image.new("RGB", (1600, 900), "gray"), (0, 0)))

    def test_toolbar_has_removebg_split_button_and_icons(self):
        keys = [item["key"] for item in self.ed.layout]
        self.assertIn(("removebg",), keys)
        self.assertIn(("menu", "removebg"), keys)
        for name in ("removebg", "bg_wand", "trim"):
            self.assertEqual(annotate.icon_image(name, "#ffffff", 24).size, (24, 24), name)

    def test_one_click_remove_bg_smart_default_and_edge_mode_and_undo(self):
        ed = self.ed
        ed.remove_bg()  # mặc định "smart": xóa cả nền ngoài lẫn lỗ trống trắng bên trong
        self.assertEqual(ed.image.mode, "RGBA")
        self.assertEqual(ed.image.getpixel((5, 5))[3], 0)
        self.assertEqual(ed.image.getpixel((120, 80))[3], 0)  # lỗ trắng bên trong tự xóa
        self.assertEqual(ed.image.getpixel((120, 33))[3], 255)  # nét viền vẫn còn

        ed.undo()
        self.assertEqual(ed.image.mode, "RGB")
        self.assertTrue(ed.copied)

        # Chế độ "edge": chỉ xóa nền ngoài, giữ nguyên ruột trắng; sau đó chuyển sang "smart" vẫn nhớ màu nền gốc
        ed.remove_bg("edge")
        self.assertEqual(ed.image.getpixel((5, 5))[3], 0)
        self.assertEqual(ed.image.getpixel((120, 80))[3], 255)
        ed.remove_bg("smart")
        self.assertEqual(ed.image.getpixel((120, 80))[3], 0)
        ed.undo()
        ed.undo()
        self.assertEqual(ed.image.mode, "RGB")
        self.assertTrue(ed.copied)

    def test_shortcut_b_triggers_remove_bg(self):
        ed = self.ed
        ed._shortcut(type("E", (), {"state": 0, "keysym": "b", "char": "b"})())
        self.assertEqual(ed.image.mode, "RGBA")
        self.assertEqual(ed.image.getpixel((5, 5))[3], 0)

    def test_remove_bg_opens_bg_row_and_allows_multi_background_clicks_and_esc(self):
        ed = self.ed
        # Vẽ thêm một nền xám thứ 2 có chữ đen bên trong trên ảnh trắng
        img = Image.new("RGB", (240, 160), "white")
        draw = ImageDraw.Draw(img)
        draw.rectangle((30, 20, 210, 140), fill=(170, 172, 178))
        draw.rectangle((80, 70, 160, 90), fill=(35, 35, 35))
        ed._set_image(img, [])

        self.assertFalse(ed.bg_row)
        ed.remove_bg()  # bấm Tách nền -> xóa nền trắng + tự mở thanh Tách nền ở chế độ Chọn nền xóa
        self.assertTrue(ed.bg_row)
        self.assertEqual(ed.tool, "bg_color")
        keys = [item["key"] for item in ed.layout]
        for k in (("bg_auto",), ("bg_tool", "bg_color"), ("bg_tool", "bg_wand"),
                  ("bg_tol_dec",), ("bg_tol",), ("bg_tol_inc",), ("bg_trim",)):
            self.assertIn(k, keys)
        self.assertEqual(ed.image.getpixel((5, 5))[3], 0)  # nền trắng đã xóa
        self.assertEqual(ed.image.getpixel((50, 40))[3], 255)  # nền xám vẫn còn

        # Bấm trực tiếp vào nền xám để xóa nền thứ 2
        ed._press(ev(50, 40))
        self.assertEqual(ed.image.getpixel((50, 40))[3], 0)  # nền xám cũng đã xóa
        self.assertEqual(ed.image.getpixel((120, 80))[3], 255)  # nét chữ đen vẫn giữ

        # Chỉnh độ nhạy bằng nút +/-
        tol0 = ed.bg_tolerance
        ed.step_bg_tolerance(bgremove.TOLERANCE_STEP)
        self.assertEqual(ed.bg_tolerance, tol0 + bgremove.TOLERANCE_STEP)
        ed.step_bg_tolerance(-bgremove.TOLERANCE_STEP)
        self.assertEqual(ed.bg_tolerance, tol0)

        # Kéo cọ Tẩy nền xóa thủ công một mảng nền sót và hoàn tác được
        ed.set_tool("bg_eraser")
        self.assertTrue(ed.bg_row)
        drag(ed, (80, 80), (160, 80))
        self.assertEqual(ed.image.getpixel((120, 80))[3], 0)
        ed.undo()
        self.assertEqual(ed.image.getpixel((120, 80))[3], 255)

        # Esc lần 1 chỉ đóng thanh Tách nền (không đóng cửa sổ ảnh)
        ed._escape()
        self.assertFalse(ed.bg_row)
        self.assertFalse(ed.closed)

    def test_wand_tool_erases_clicked_region_and_undo_restores(self):
        ed = self.ed
        ed.set_tool("bg_wand")
        ed._press(ev(120, 80))  # bấm vào lòng hình tròn
        self.assertEqual(ed.image.mode, "RGBA")
        self.assertEqual(ed.image.getpixel((120, 80))[3], 0)
        self.assertEqual(ed.image.getpixel((5, 5))[3], 255)  # nền ngoài chưa bị xóa
        ed.undo()
        self.assertEqual(ed.image.mode, "RGB")

    def test_trim_transparent_and_undo(self):
        ed = self.ed
        ed.remove_bg("edge")
        ed.trim_transparent()
        self.assertLess(ed.image.width, 240)
        self.assertLess(ed.image.height, 160)
        ed.undo()
        self.assertEqual(ed.image.size, (240, 160))

    def test_rgba_preserved_in_render_png_clipboard_and_safe_jpeg_save(self):
        ed = self.ed
        ed.remove_bg("edge")
        # Vẽ thêm một nét đỏ lên ảnh đã tách nền
        ed._add_shape(Shape("rect", "#ff0000", 4, [(10, 10), (40, 40)]))
        res = ed.result()
        self.assertEqual(res.mode, "RGBA")
        self.assertEqual(res.getpixel((2, 2))[3], 0)  # nền trong suốt vẫn giữ
        self.assertEqual(res.getpixel((10, 25))[3], 255)  # nét đỏ vẫn đục

        # PNG clipboard giữ nguyên RGBA alpha
        png_data = annotate.png_bytes(res)
        decoded = Image.open(io.BytesIO(png_data))
        self.assertEqual(decoded.mode, "RGBA")
        self.assertEqual(decoded.getpixel((2, 2))[3], 0)

        # CF_DIB fallback đặt nền trắng (không biến thành nền đen)
        dib = annotate.dib_bytes(res)
        self.assertEqual(int.from_bytes(dib[:4], "little"), 40)

        # Lưu JPEG không bị lỗi mode RGBA
        with tempfile.TemporaryDirectory() as tmp:
            jpg_path = os.path.join(tmp, "out.jpg")
            png_path = os.path.join(tmp, "out.png")
            with patch.object(annotate.filedialog, "asksaveasfilename", return_value=jpg_path):
                ed.save()
            with Image.open(jpg_path) as saved_jpg:
                self.assertEqual(saved_jpg.mode, "RGB")
            with patch.object(annotate.filedialog, "asksaveasfilename", return_value=png_path):
                ed.save()
            with Image.open(png_path) as saved_png:
                self.assertEqual(saved_png.mode, "RGBA")
                self.assertEqual(saved_png.getpixel((2, 2))[3], 0)

    def test_selection_delete_and_move_preserve_transparency(self):
        ed = self.ed
        ed.remove_bg("edge")
        ed.set_tool("select")
        drag(ed, (100, 60), (140, 100))
        ed.delete_selection()
        self.assertEqual(ed.image.mode, "RGBA")
        self.assertEqual(ed.image.getpixel((120, 80))[3], 0)  # xóa vùng chọn trên ảnh RGBA -> trong suốt


if __name__ == "__main__":
    unittest.main()
