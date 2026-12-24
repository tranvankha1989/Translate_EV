"""Các tính năng kiểu Paint của cửa sổ vẽ: hình, cọ, viền / tô, chọn vùng, cắt, xoay, lật, đổi cỡ, đổ màu,
hút màu, kính lúp, hoàn tác / làm lại."""
import math
import tkinter as tk
import unittest

from PIL import Image, ImageDraw

from translate_vietnam import annotate
from translate_vietnam import shapes as geo
from translate_vietnam.annotate import Shape


def ev(x, y, state=0):
    return type("E", (), {"x": x, "y": y, "state": state, "x_root": 0, "y_root": 0})()


def drag(ed, a, b, state=0):
    ed._press(ev(*a))
    ed._drag(ev(*b, state))
    ed._release(ev(*b))


class GeometryTests(unittest.TestCase):
    def test_every_gallery_shape_fills_its_box(self):
        box = (10, 20, 110, 80)
        for kind in geo.BOX_KINDS:
            paths = geo.box_paths(kind, box)
            body, closed = paths[0]
            self.assertTrue(closed, kind)
            left, top, right, bottom = geo.bounds([p for pts, _ in paths for p in pts])
            self.assertAlmostEqual(left, 10, delta=1, msg=kind)
            self.assertAlmostEqual(right, 110, delta=1, msg=kind)
            self.assertAlmostEqual(top, 20, delta=1, msg=kind)
            self.assertAlmostEqual(bottom, 80, delta=1, msg=kind)
        self.assertEqual(len(geo.GALLERY), 24)

    def test_curve_bends_through_mouse(self):
        points = geo.bend([(0, 0), (90, 0)], (45, 30), 1)
        mid = geo.bezier(*[points[i] for i in (0, 2, 3, 1)], n=2)[1]
        self.assertAlmostEqual(mid[0], 45)
        self.assertAlmostEqual(mid[1], 30)
        again = geo.bend(points, (30, -20), 2)  # lần uốn 2: nửa gần chuột đi qua chỗ chuột
        third = geo.bezier(again[0], again[2], again[3], again[1], n=3)[1]
        self.assertAlmostEqual(third[0], 30)
        self.assertAlmostEqual(third[1], -20)

    def test_dashes_leave_gaps(self):
        segments = geo.dashes([(0, 0), (100, 0)], False, 10, 5)
        self.assertEqual(len(segments), 7)
        self.assertEqual(segments[0], [(0, 0), (10.0, 0.0)])
        self.assertEqual(segments[1][0], (15.0, 0.0))

    def test_shift_makes_shapes_square_and_polygon_edges_snap(self):
        self.assertEqual(annotate.constrain("star5", (0, 0), (30, 10)), (30, 30))
        x, y = annotate.constrain("polygon", (0, 0), (50, 3))
        self.assertAlmostEqual(y, 0)


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.white = Image.new("RGB", (200, 120), "white")

    def test_solid_and_soft_fill_use_colour_2(self):
        solid = annotate.render(self.white, [Shape("star5", "#000000", 2, [(20, 10), (120, 110)], fill="#ff0000")])
        self.assertEqual(solid.getpixel((70, 65)), (255, 0, 0))
        soft = annotate.render(self.white, [Shape("rect", "#000000", 2, [(20, 10), (120, 110)], fill="#ff0000",
                                                  fill_alpha=annotate.SOFT_ALPHA)])
        r, g, b = soft.getpixel((70, 60))
        self.assertEqual(r, 255)
        self.assertTrue(100 < g < 230)  # thấy ảnh phía sau
        no_outline = annotate.render(self.white, [Shape("rect", "#000000", 6, [(20, 10), (120, 110)], fill="#ff0000",
                                                        outline=False)])
        self.assertEqual(no_outline.getpixel((21, 60)), (255, 0, 0))
        self.assertEqual(no_outline.getpixel((14, 60)), (255, 255, 255))  # không viền

    def test_dashed_outline_has_gaps(self):
        out = annotate.render(self.white, [Shape("rect", "#000000", 3, [(20, 20), (180, 100)], dash=True)])
        row = [out.getpixel((x, 20))[0] for x in range(30, 170)]
        self.assertTrue(any(v < 60 for v in row))
        self.assertTrue(any(v > 240 for v in row))

    def test_marker_is_see_through_and_airbrush_is_stable(self):
        black = Image.new("RGB", (200, 120), "black")
        marker = Shape("marker", "#ffff00", 14, [(20, 60), (180, 60)])
        r, g, b = annotate.render(black, [marker]).getpixel((100, 60))
        self.assertTrue(60 < r < 200 and b < 20)  # vàng pha nền đen
        spray = Shape("airbrush", "#0000ff", 4, [(50, 50), (60, 55)], style={"seed": 3})
        first = annotate.render(self.white, [spray])
        self.assertEqual(first.tobytes(), annotate.render(self.white, [spray]).tobytes())
        self.assertNotEqual(first.getbbox(), None)

    def test_every_kind_renders(self):
        kinds = [k for k, _ in geo.GALLERY] + ["pen", "pencil", "marker", "calligraphy", "airbrush"]
        for kind in kinds:
            points = [(20, 20), (120, 90), (40, 100), (150, 30)] if kind in ("curve", "polygon") or kind in \
                annotate.BRUSH_KINDS else [(20, 20), (120, 90)]
            shape = Shape(kind, "#000000", 3, points, style={"closed": True, "seed": 1})
            out = annotate.render(self.white, [shape])
            self.assertLess(min(min(p) for p in out.getdata()), 200 if kind == "marker" else 100, kind)

    def test_flood_fill_stays_inside_lines(self):
        image = Image.new("RGB", (120, 80), "white")
        ImageDraw.Draw(image).line([(60, 0), (60, 79)], fill="black", width=3)
        region = annotate.flood_region(image, (20, 40))
        self.assertEqual(region.getpixel((20, 40)), 255)
        self.assertEqual(region.getpixel((100, 40)), 0)  # bên kia đường kẻ
        self.assertEqual(region.getpixel((0, 0)), 255)


class EditorCase(unittest.TestCase):
    size = (300, 200)

    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        image = Image.new("RGB", self.size, "white")
        ImageDraw.Draw(image).rectangle((0, 0, 99, 99), fill="#0000ff")
        self.ed = annotate.Editor(self.root, image, (100, 100, 100 + self.size[0], 100 + self.size[1]),
                                  screen=(Image.new("RGB", (1600, 900), "gray"), (0, 0)))
        self.assertEqual(self.ed.scale, 1.0)

    def kinds(self):
        return [s.kind for s in self.ed.shapes]


class DrawingTests(EditorCase):
    def test_gallery_shape_with_fill_and_outline_options(self):
        ed = self.ed
        ed.set_color2("#00ff00")
        ed.set_fill("solid")
        ed.set_outline("dash")
        ed.set_tool("heart")
        drag(ed, (150, 50), (250, 150))
        shape = ed.shapes[-1]
        self.assertEqual((shape.kind, shape.fill, shape.dash), ("heart", "#00ff00", True))
        self.assertEqual(ed.result().getpixel((200, 110)), (0, 255, 0))
        self.assertEqual(ed.extra_shape, "heart")  # hình chọn trong danh sách hiện lên thanh công cụ

    def test_brush_menu_kinds_and_eraser_on_sprite(self):
        ed = self.ed
        ed.set_tool("marker")
        drag(ed, (120, 150), (280, 150))
        self.assertEqual(ed.brush, "marker")
        self.assertEqual(self.kinds(), ["marker"])
        ed.set_tool("eraser")
        ed._erase_at(200, 120)  # cách xa nét: không trúng
        self.assertEqual(len(ed.shapes), 1)
        ed._erase_at(200, 150)
        self.assertEqual(ed.shapes, [])

    def test_curve_takes_line_then_two_bends(self):
        ed = self.ed
        ed.set_tool("curve")
        drag(ed, (120, 150), (280, 150))
        self.assertIsNotNone(ed.current)  # chờ uốn
        drag(ed, (200, 150), (200, 110))
        drag(ed, (240, 150), (250, 170))
        self.assertIsNone(ed.current)
        self.assertEqual(len(ed.shapes[0].points), 4)

    def test_polygon_by_clicks_and_double_click(self):
        ed = self.ed
        ed.set_tool("polygon")
        for p in ((120, 120), (250, 120), (250, 180)):
            ed._press(ev(*p))
            ed._release(ev(*p))
        ed._double(ev(140, 180))
        shape = ed.shapes[0]
        self.assertTrue(shape.style["closed"])
        self.assertEqual(len(shape.points), 3)

    def test_pending_curve_is_kept_when_switching_tool(self):
        ed = self.ed
        ed.set_tool("curve")
        drag(ed, (120, 150), (280, 150))
        ed.set_tool("rect")
        self.assertEqual(self.kinds(), ["curve"])

    def test_undo_redo(self):
        ed = self.ed
        drag(ed, (120, 120), (200, 180))
        ed._deactivate()  # chốt hình đầu (còn tay nắm thì kéo trong hình là dời nó)
        drag(ed, (130, 130), (210, 190))
        ed.undo()
        self.assertEqual(len(ed.shapes), 1)
        ed.redo()
        self.assertEqual(len(ed.shapes), 2)
        ed.undo()
        ed.undo()
        self.assertEqual(ed.shapes, [])
        self.assertTrue(ed.copied)  # về đúng ảnh gốc
        drag(ed, (120, 120), (200, 180))
        self.assertEqual(ed.redo_stack, [])  # vẽ mới thì không làm lại được nữa


class ImageOpsTests(EditorCase):
    def test_crop_tool_keeps_shapes_editable(self):
        ed = self.ed
        drag(ed, (150, 120), (250, 180))
        ed.set_tool("crop")
        drag(ed, (100, 100), (300, 200))
        self.assertEqual(ed.image.size, (200, 100))
        self.assertEqual(ed.shapes[0].points[0], (50, 20))
        self.assertEqual(ed.tool, "rect")
        ed.undo()
        self.assertEqual(ed.image.size, (300, 200))
        self.assertEqual(ed.shapes[0].points[0], (150, 120))

    def test_rotate_flip_and_resize_whole_image(self):
        ed = self.ed
        ed.transform(Image.Transpose.ROTATE_270)  # xoay phải 90°
        self.assertEqual(ed.image.size, (200, 300))
        self.assertEqual(ed.image.getpixel((150, 50)), (0, 0, 255))  # góc xanh trên trái -> trên phải
        ed.transform(Image.Transpose.FLIP_LEFT_RIGHT)
        self.assertEqual(ed.image.getpixel((50, 50)), (0, 0, 255))
        ed.resize_image(100, 150)
        self.assertEqual(ed.image.size, (100, 150))
        for _ in range(3):
            ed.undo()
        self.assertEqual(ed.image.size, (300, 200))
        self.assertTrue(ed.copied)

    def test_select_move_and_undo(self):
        ed = self.ed
        ed.set_tool("select")
        drag(ed, (0, 0), (100, 100))
        self.assertEqual(ed.sel["box"], (0, 0, 100, 100))
        drag(ed, (50, 50), (200, 100))  # kéo vùng chọn sang phải
        ed._escape()  # bỏ chọn: đặt xuống
        self.assertIsNone(ed.sel)
        self.assertEqual(ed.image.getpixel((200, 100)), (0, 0, 255))
        self.assertEqual(ed.image.getpixel((20, 20)), (255, 255, 255))  # chỗ cũ tô Màu 2
        ed.undo()
        self.assertEqual(ed.image.getpixel((20, 20)), (0, 0, 255))

    def test_delete_crop_and_flip_selection(self):
        ed = self.ed
        ed.set_tool("select")
        drag(ed, (50, 50), (150, 150))
        ed.delete_selection()
        self.assertEqual(ed.image.getpixel((60, 60)), (255, 255, 255))
        self.assertEqual(ed.image.getpixel((40, 40)), (0, 0, 255))
        drag(ed, (0, 0), (100, 50))
        ed.crop()
        self.assertEqual(ed.image.size, (100, 50))
        ed.select_all()
        ed.transform(Image.Transpose.FLIP_LEFT_RIGHT)  # chỉ lật vùng chọn
        ed._drop_selection()
        self.assertEqual(ed.image.size, (100, 50))
        self.assertEqual(ed.image.getpixel((90, 10)), (0, 0, 255))

    def test_free_form_crop_fills_outside_with_colour_2(self):
        ed = self.ed
        ed.set_select_mode("free")
        ed._press(ev(10, 10))
        for p in ((90, 10), (90, 90)):
            ed._drag(ev(*p))
        ed._release(ev(90, 90))  # đường bao hình tam giác: nửa trên phải
        ed.set_color2("#ff0000")
        ed.crop()
        self.assertEqual(ed.image.size, (80, 80))
        self.assertEqual(ed.image.getpixel((5, 75)), (255, 0, 0))  # ngoài đường bao (tam giác dưới trái)
        self.assertEqual(ed.image.getpixel((75, 5)), (0, 0, 255))


class FillPickZoomTests(EditorCase):
    def test_fill_bucket_is_an_erasable_layer(self):
        ed = self.ed
        ed.set_color("#ff0000")
        ed.set_tool("fill")
        ed._press(ev(200, 150))
        self.assertEqual(self.kinds(), ["fill"])
        out = ed.result()
        self.assertEqual(out.getpixel((200, 150)), (255, 0, 0))
        self.assertEqual(out.getpixel((50, 50)), (0, 0, 255))  # vùng khác màu không bị tô
        ed.set_tool("eraser")
        ed._erase_at(200, 150)
        self.assertEqual(ed.shapes, [])

    def test_picker_sets_colour_and_returns_to_drawing(self):
        ed = self.ed
        ed.set_tool("picker")
        ed._press(ev(50, 50))
        self.assertEqual(ed.color, "#0000ff")
        self.assertEqual(ed.tool, "rect")
        ed.set_slot(2)
        ed.set_tool("picker")
        ed._press(ev(250, 150))
        self.assertEqual((ed.color, ed.color2), ("#0000ff", "#ffffff"))

    def test_zoom_in_out_and_drawing_stays_in_image_pixels(self):
        ed = self.ed
        drag(ed, (100, 100), (200, 150))
        ed._deactivate()
        ed.zoom_in()
        self.assertEqual(ed.scale, 1.5)
        ed.zoom_in()
        self.assertEqual(ed.scale, 2.0)
        self.assertEqual(ed.display_size, (600, 400))
        ed.canvas.xview_moveto(0)
        ed.canvas.yview_moveto(0)
        drag(ed, (400, 300), (500, 360))  # ở mức 2x: điểm ảnh gốc (200, 150)
        self.assertEqual(ed.shapes[-1].points[0], (200, 150))
        ed.zoom_fit()
        self.assertEqual(ed.scale, 1.0)
        ed.zoom_out()
        self.assertEqual(ed.scale, 1.0)  # không nhỏ hơn vừa khung

    def test_palette_right_click_sets_colour_2_and_swap(self):
        ed = self.ed
        item = next(i for i in ed.layout if i["key"] == ("color", annotate.COLORS[3]))
        ed._bar_right(type("E", (), {"x": (item["x0"] + item["x1"]) / 2, "y": (item["y0"] + item["y1"]) / 2})())
        self.assertEqual(ed.color2, annotate.COLORS[3])
        ed.swap_colors()
        self.assertEqual((ed.color, ed.color2), (annotate.COLORS[3], annotate.COLORS[0]))

    def test_copy_settles_pending_selection(self):
        ed = self.ed
        ed.set_tool("select")
        drag(ed, (0, 0), (100, 100))
        drag(ed, (50, 50), (250, 150))
        from unittest.mock import patch
        with patch.object(annotate, "copy_image", return_value=True) as copied:
            ed.copy()
        out = copied.call_args[0][0]
        self.assertEqual(out.getpixel((250, 150)), (0, 0, 255))
        self.assertTrue(ed.closed)

    def test_toolbar_has_paint_groups(self):
        keys = [item["key"] for item in self.ed.layout]
        for key in (("tool", "select"), ("crop",), ("resize",), ("menu", "rotate"), ("menu", "flip"),
                    ("tool", "pencil"), ("tool", "fill"), ("tool", "text"), ("tool", "eraser"), ("tool", "picker"),
                    ("tool", "zoom"), ("tool", "pen"), ("menu", "brush"), ("menu", "shapes"), ("menu", "outline"),
                    ("menu", "fill"), ("menu", "size"), ("slot", 1), ("slot", 2), ("undo",), ("redo",), ("copy",)):
            self.assertIn(key, keys)
        for item in self.ed.layout:
            self.assertLessEqual(item["y1"], annotate.RIB * self.ed.u)
        for name in ["select", "fill", "flip", "move", "text", "arrow", "size", "outline:dash", "fill:soft",
                     "size:4"] + [k for k, _ in geo.GALLERY] + list(annotate.BRUSH_NAMES):
            self.assertEqual(annotate.icon_image(name, "#ffffff", 20).size, (20, 20), name)


if __name__ == "__main__":
    unittest.main()


class ResizeHandleTests(EditorCase):
    """Vẽ xong hình còn tay nắm như Paint: kéo góc / cạnh đổi cỡ, kéo trong hình để dời, đổi màu / nét áp luôn."""

    def test_new_box_shape_gets_eight_grips_and_line_two(self):
        ed = self.ed
        drag(ed, (100, 100), (200, 160))
        self.assertIs(ed.active, ed.entries[-1])
        self.assertEqual(len(ed.canvas.find_withtag("grip")), 8 + 2)  # 8 tay nắm + khung nét đứt (2 lớp)
        ed.set_tool("arrow")
        self.assertIsNone(ed.active)
        self.assertEqual(ed.canvas.find_withtag("grip"), ())
        drag(ed, (50, 50), (150, 50))
        self.assertEqual(sorted(ed._grip_points(ed.active[0])), ["p0", "p1"])

    def test_drag_corner_and_edge_resizes(self):
        ed = self.ed
        drag(ed, (100, 100), (200, 160))
        x, y = ed._grip_points(ed.active[0])["se"]
        self.assertGreater(x, 200)  # tay nắm nằm trên khung nét đứt, ngoài nét vẽ
        self.assertEqual(ed.grip_at(x, y), "se")
        self.assertEqual(ed.grip_at(200, 160), "se")  # bấm lệch chút vẫn trúng
        drag(ed, (x, y), (x + 50, y + 30))
        self.assertEqual(ed.shapes[-1].points, [(100, 100), (250, 190)])
        x, y = ed._grip_points(ed.active[0])["n"]
        drag(ed, (x, y), (x, y - 20))  # cạnh trên: chỉ đổi chiều cao
        self.assertEqual(ed.shapes[-1].points, [(100, 80), (250, 190)])
        self.assertEqual(len(ed.shapes), 1)
        self.assertIs(ed.active, ed.entries[-1])

    def test_shift_corner_keeps_ratio(self):
        ed = self.ed
        drag(ed, (100, 100), (200, 150))
        drag(ed, (200, 150), (260, 160), state=annotate.SHIFT_MASK)
        (x0, y0), (x1, y1) = ed.shapes[-1].points
        self.assertAlmostEqual((x1 - x0) / (y1 - y0), 2.0)
        self.assertEqual((x0, y0), (100, 100))

    def test_drag_inside_moves_and_stays_in_image(self):
        ed = self.ed
        drag(ed, (100, 100), (200, 160))
        self.assertEqual(ed.grip_at(150, 130), "body")
        drag(ed, (150, 130), (170, 140))
        self.assertEqual(ed.shapes[-1].points, [(120, 110), (220, 170)])
        drag(ed, (150, 130), (1000, 1000))  # kéo lố: dừng ở mép ảnh
        (x0, y0), (x1, y1) = ed.shapes[-1].points
        self.assertEqual((x1, y1), ed.image.size)

    def test_line_endpoint_moves(self):
        ed = self.ed
        ed.set_tool("line")
        drag(ed, (50, 50), (150, 50))
        drag(ed, (150, 50), (150, 120))
        self.assertEqual(ed.shapes[-1].points[-1], (150, 120))
        self.assertEqual(ed.shapes[-1].points[0], (50, 50))

    def test_click_outside_commits_and_draws_new(self):
        ed = self.ed
        drag(ed, (100, 100), (150, 150))
        drag(ed, (200, 30), (260, 80))
        self.assertEqual(len(ed.shapes), 2)
        self.assertIs(ed.active, ed.entries[-1])

    def test_resize_undoes_in_one_step_and_history_is_untouched(self):
        ed = self.ed
        drag(ed, (100, 100), (200, 160))
        drawn = ed.shapes[-1]
        drag(ed, (200, 160), (260, 190))
        self.assertIsNot(ed.shapes[-1], drawn)
        self.assertEqual(drawn.points, [(100, 100), (200, 160)])  # hình trong lịch sử không bị sửa
        ed.undo()
        self.assertEqual(ed.shapes[-1].points, [(100, 100), (200, 160)])
        ed.redo()
        self.assertEqual(ed.shapes[-1].points, [(100, 100), (260, 190)])

    def test_colour_width_fill_apply_to_active_shape(self):
        ed = self.ed
        drag(ed, (100, 100), (200, 160))
        ed.set_color("#00ff00")
        ed.set_width(8)
        ed.set_fill("solid")
        shape = ed.shapes[-1]
        self.assertEqual((shape.color, shape.width, shape.fill), ("#00ff00", 8 * ed.u, ed.color2))
        ed.undo()
        self.assertEqual(ed.shapes[-1].fill, "")
        ed._deactivate()
        ed.set_color("#0000ff")  # đã chốt: không đổi hình cũ nữa
        self.assertNotEqual(ed.shapes[-1].color, "#0000ff")

    def test_delete_key_and_escape(self):
        ed = self.ed
        drag(ed, (100, 100), (200, 160))
        ed._shortcut(type("K", (), {"state": 0, "keysym": "Delete", "char": ""})())
        self.assertEqual(ed.shapes, [])
        self.assertIsNone(ed.active)
        drag(ed, (100, 100), (200, 160))
        ed._escape()  # Esc lần đầu: chốt hình, không đóng cửa sổ
        self.assertIsNone(ed.active)
        self.assertFalse(ed.closed)
        self.assertEqual(len(ed.shapes), 1)

    def test_copied_image_has_no_grips(self):
        ed = self.ed
        drag(ed, (100, 100), (200, 160))
        ed._settle()
        self.assertIsNone(ed.active)
        self.assertEqual(ed.canvas.find_withtag("grip"), ())


class LayerTests(EditorCase):
    """Mỗi hình là một lớp: vẽ hình khác rồi vẫn bấm chọn lại hình cũ để đổi cỡ, dời, đổi màu, xếp lớp."""

    def click(self, x, y, state=0):
        self.ed._press(ev(x, y, state))
        self.ed._release(ev(x, y))

    def test_click_old_shape_selects_it_and_resizes(self):
        ed = self.ed
        drag(ed, (100, 100), (200, 160))
        first = ed.entries[0]
        drag(ed, (220, 30), (280, 80))
        self.assertIs(ed.active, ed.entries[1])
        self.click(200, 130)  # bấm trúng cạnh phải của hình đầu
        self.assertIs(ed.active, first)
        self.assertEqual(len(ed.shapes), 2)  # không vẽ thêm hình
        x, y = ed._grip_points(first[0])["se"]
        drag(ed, (x, y), (x + 40, y + 20))
        self.assertEqual(ed.shapes[0].points, [(100, 100), (240, 180)])
        self.assertEqual(ed.shapes[1].points, [(220, 30), (280, 80)])  # hình kia giữ nguyên
        ed.undo()
        self.assertEqual(ed.shapes[0].points, [(100, 100), (200, 160)])

    def test_drag_from_old_shape_still_draws_new(self):
        ed = self.ed
        drag(ed, (100, 100), (200, 160))
        ed._deactivate()
        drag(ed, (200, 160), (260, 190))  # bắt đầu ngay góc hình cũ
        self.assertEqual(len(ed.shapes), 2)
        self.assertEqual(ed.shapes[0].points, [(100, 100), (200, 160)])

    def test_ctrl_click_on_old_shape_does_not_select(self):
        ed = self.ed
        drag(ed, (100, 100), (200, 160))
        ed._deactivate()
        self.click(200, 130, annotate.CONTROL_MASK)
        self.assertIsNone(ed.active)

    def test_brush_stroke_can_be_selected_and_scaled(self):
        ed = self.ed
        ed.set_tool("marker")
        ed._press(ev(100, 100))
        for x in (120, 140, 160, 180, 200):
            ed._drag(ev(x, 100 + (x - 100) // 2))
        ed._release(ev(200, 150))
        self.assertIsNone(ed.active)  # cọ vẽ xong không hiện tay nắm
        ed.set_tool("rect")
        self.click(160, 130)
        self.assertEqual(ed.active[0].kind, "marker")
        left, top, right, bottom = annotate._box(ed.active[0].points)
        x, y = ed._grip_points(ed.active[0])["e"]
        drag(ed, (x, y), (x + 50, y))  # kéo cạnh phải: nét dài gấp rưỡi
        new = annotate._box(ed.shapes[0].points)
        self.assertAlmostEqual(new[2] - new[0], 1.5 * (right - left))
        self.assertEqual((new[1], new[3]), (top, bottom))

    def test_move_tool_picks_and_drags_at_once(self):
        ed = self.ed
        drag(ed, (100, 100), (200, 160))
        ed.set_tool("move")
        self.assertIsNone(ed.active)
        where = ed.rect
        drag(ed, (200, 130), (220, 140))
        self.assertEqual(ed.shapes[0].points, [(120, 110), (220, 170)])
        self.assertEqual(ed.rect, where)  # cửa sổ không bị dời
        ed.set_color("#00ff00")  # đổi màu cho hình đang chọn, vẫn giữ công cụ Di chuyển
        self.assertEqual((ed.shapes[0].color, ed.tool), ("#00ff00", "move"))

    def test_bring_to_front_and_back(self):
        ed = self.ed
        drag(ed, (100, 100), (200, 160))
        drag(ed, (250, 120), (150, 180))  # bắt đầu ngoài hình đang chọn: vẽ hình thứ hai đè lên
        first, second = ed.shapes
        self.click(100, 130)
        ed.reorder_active(True)
        self.assertEqual(ed.shapes, [second, first])
        ed.reorder_active(False)
        self.assertEqual(ed.shapes, [first, second])
        ed.reorder_active(True)
        ed.undo()
        self.assertEqual(ed.shapes, [first, second])

    def test_fit_points(self):
        self.assertEqual(annotate.fit_points([(0, 0), (10, 5)], (0, 0, 10, 5), (0, 0, 20, 10)),
                         [(0, 0), (20, 10)])
        self.assertEqual(annotate.fit_points([(5, 0), (5, 10)], (5, 0, 5, 10), (10, 0, 10, 10)),
                         [(10, 0), (10, 10)])  # nét thẳng đứng: chỉ dời ngang
