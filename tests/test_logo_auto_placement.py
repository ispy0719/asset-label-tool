# -*- coding: utf-8 -*-
"""Logo 插入自动找空白位置、最上层绘制、点击优先级与遮挡审核测试。"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import label_template as lt                                      # noqa: E402
from label_renderer import LabelRenderer                          # noqa: E402
from template_dialog import LabelTemplateDialog                   # noqa: E402

ROW = {
    "row": 2,
    "dept": "信息科（黄）",
    "name": "高清视讯终端",
    "model": "视联动力：Venus-MGO-HDU2",
    "date": "2025-11-19",
    "cz": "310101E00000000000000008",
    "zc": "06-00-0-0-00-0000-0001",
}

LOGO_COLOR = (192, 0, 0)


def make_logo(size=(240, 120)) -> str:
    """生成一张纯色 PNG 作为 Logo，避免依赖真实图片文件。"""
    folder = tempfile.mkdtemp(prefix="label_logo_auto_")
    path = os.path.join(folder, "logo.png")
    Image.new("RGB", size, LOGO_COLOR).save(path)
    return path


def logo_template(path: str, preset: str = "60x40", **logo) -> dict:
    template = lt.default_template(preset)
    template["logo"].update({
        "visible": True, "path": path,
        "width_mm": 15.0, "height_mm": 10.0,
    })
    template["logo"].update(logo)
    return lt.normalize_template(template, preset)


def rect_of(renderer: LabelRenderer):
    rect = renderer.logo_rect_mm()
    return (rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3])


class SimpleVar:
    """替身 Tk 变量：只保留 get / set。"""

    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class TestLogoAutoPlacement(unittest.TestCase):
    def test_auto_placement_avoids_text_qr_and_safe_margin(self):
        path = make_logo()
        for preset in lt.PRESET_ORDER:
            template = logo_template(path, preset)
            placement = LabelRenderer(
                template=template).auto_logo_placement(ROW)
            self.assertIsNotNone(placement, preset)
            template["logo"].update(placement)
            placed = LabelRenderer(
                template=lt.normalize_template(template, preset))
            box = rect_of(placed)
            margin = placed.margin
            self.assertGreaterEqual(box[0], margin - 1e-6, preset)
            self.assertGreaterEqual(box[1], margin - 1e-6, preset)
            self.assertLessEqual(box[2],
                                 placed.width_mm - margin + 1e-6, preset)
            self.assertLessEqual(box[3],
                                 placed.height_mm - margin + 1e-6, preset)
            for key, x1, y1, x2, y2 in placed.logo_obstacle_boxes_mm(ROW):
                self.assertFalse(
                    placed._rects_overlap(box, (x1, y1, x2, y2)),
                    f"{preset} Logo 压住了 {key}")
            problems = [item[0] for item in placed.layout_audit(ROW)]
            self.assertFalse(
                [text for text in problems if str(text).startswith("Logo")],
                f"{preset} {problems}")

    def test_auto_placement_shrinks_when_full_size_has_no_room(self):
        path = make_logo(size=(400, 300))
        template = logo_template(
            path, "60x40", width_mm=54.0, height_mm=34.0)
        placement = LabelRenderer(
            template=template).auto_logo_placement(ROW)

        self.assertIsNotNone(placement)
        self.assertLess(placement["width_mm"], 54.0)
        self.assertLess(placement["height_mm"], 34.0)
        self.assertAlmostEqual(placement["width_mm"] / placement["height_mm"],
                               54.0 / 34.0, places=2)
        template["logo"].update(placement)
        placed = LabelRenderer(template=lt.normalize_template(template))
        box = rect_of(placed)
        for key, x1, y1, x2, y2 in placed.logo_obstacle_boxes_mm(ROW):
            self.assertFalse(
                placed._rects_overlap(box, (x1, y1, x2, y2)),
                f"缩小后仍压住 {key}")

    def test_auto_placement_is_deterministic(self):
        path = make_logo()
        template = logo_template(path)
        first = LabelRenderer(template=template).auto_logo_placement(ROW)
        second = LabelRenderer(template=template).auto_logo_placement(ROW)
        third = LabelRenderer(
            template=lt.normalize_template(template)).auto_logo_placement(ROW)
        self.assertEqual(first, second)
        self.assertEqual(first, third)
        self.assertEqual(set(first), {"x_mm", "y_mm",
                                      "width_mm", "height_mm"})

    def test_logo_is_drawn_after_text_and_qr(self):
        path = make_logo(size=(300, 300))
        # 直接压在页眉文字上：Logo 在最上层，中心像素必须是 Logo 颜色。
        template = logo_template(path, "60x40", x_mm=2.0, y_mm=1.5,
                                 width_mm=20.0, height_mm=6.0)
        renderer = LabelRenderer(template=template)
        image = renderer.render(ROW)
        rect = renderer.logo_rect_mm()
        center = (int(round(renderer.mm(rect[0] + rect[2] / 2))),
                  int(round(renderer.mm(rect[1] + rect[3] / 2))))
        self.assertEqual(image.getpixel(center), LOGO_COLOR)

        # 压在二维码上：二维码先画、Logo 后画，像素同样被 Logo 覆盖。
        qr_box = renderer.element_boxes(ROW)["qr"]
        over_qr = logo_template(
            path, "60x40",
            x_mm=qr_box[0] / renderer.dpi * 25.4,
            y_mm=qr_box[1] / renderer.dpi * 25.4,
            width_mm=20.0, height_mm=20.0)
        qr_renderer = LabelRenderer(template=over_qr)
        qr_image = qr_renderer.render(ROW)
        qr_center = ((qr_box[0] + qr_box[2]) // 2, (qr_box[1] + qr_box[3]) // 2)
        self.assertEqual(qr_image.getpixel(qr_center), LOGO_COLOR)

    def test_audit_reports_logo_over_text(self):
        path = make_logo(size=(200, 100))
        template = logo_template(path, "60x40", x_mm=2.0, y_mm=1.5,
                                 width_mm=20.0, height_mm=8.0)
        labels = [item[0] for item in
                  LabelRenderer(template=template).layout_audit(ROW)]
        self.assertIn("Logo遮挡文字", labels)
        self.assertNotIn("Logo遮挡二维码保护区", labels)

    def test_audit_reports_logo_over_qr_protected_area(self):
        path = make_logo(size=(200, 200))
        template = logo_template(path, "60x40", x_mm=40.0, y_mm=20.0,
                                 width_mm=15.0, height_mm=15.0)
        labels = [item[0] for item in
                  LabelRenderer(template=template).layout_audit(ROW)]
        self.assertIn("Logo遮挡二维码保护区", labels)

    def test_auto_placed_logo_passes_full_audit_for_sample_label(self):
        path = make_logo()
        template = logo_template(path)
        placement = LabelRenderer(
            template=template).auto_logo_placement(ROW)
        template["logo"].update(placement)
        problems = LabelRenderer(
            template=lt.normalize_template(template)).layout_audit(ROW)
        self.assertEqual(problems, [])


class FakeCanvas:
    def __init__(self):
        self.focused = 0

    def canvasx(self, value):
        return value

    def canvasy(self, value):
        return value

    def focus_set(self):
        self.focused += 1


class TestLogoHitTest(unittest.TestCase):
    def _dialog(self, boxes):
        dialog = object.__new__(LabelTemplateDialog)
        dialog._preview_origin = (0, 0)
        dialog._preview_region_boxes = dict(boxes)
        dialog.preview_canvas = FakeCanvas()
        return dialog

    def test_logo_hit_beats_text_but_qr_protected_wins(self):
        dialog = self._dialog({
            "logo": (20, 20, 60, 40),
            "value:dept": (10, 10, 80, 60),
            "qr_protected": (55, 35, 90, 80),
        })

        self.assertEqual(
            dialog._hit_preview_region(SimpleNamespace(x=30, y=25)), "logo")
        self.assertEqual(
            dialog._hit_preview_region(SimpleNamespace(x=60, y=40)), "qr")

    def test_clicking_logo_selects_logo_tab(self):
        dialog = self._dialog({"logo": (10, 10, 50, 30)})
        dialog._active_region = "none"
        dialog._selected_components = set()
        dialog._current = lambda: {"fields": []}
        dialog.logo_tab = "logoTab"
        dialog.nb = SimpleNamespace(select=mock.Mock())
        dialog._sync_multi_controls = mock.Mock()
        dialog._schedule_preview = mock.Mock()

        dialog._on_preview_click(SimpleNamespace(x=20, y=20, state=0))

        dialog.nb.select.assert_called_once_with("logoTab")
        self.assertEqual(dialog._active_region, "logo")


class TestLogoEditing(unittest.TestCase):
    def _dialog(self, template):
        dialog = object.__new__(LabelTemplateDialog)
        dialog._active_region = "logo"
        dialog._sync_current = mock.Mock()
        dialog._push_undo = mock.Mock()
        dialog._current = lambda: template
        dialog._replace_current = mock.Mock()
        dialog._schedule_preview = mock.Mock()
        dialog.var_logo_x = SimpleVar("10.00")
        dialog.var_logo_y = SimpleVar("10.00")
        dialog.sample_row = dict(ROW)
        return dialog

    def test_logo_arrow_nudge_moves_0_2mm_per_press(self):
        path = make_logo()
        template = logo_template(path, x_mm=10.0, y_mm=10.0,
                                 width_mm=10.0, height_mm=5.0)
        dialog = self._dialog(template)

        self.assertEqual(
            dialog._nudge_active(SimpleNamespace(keysym="Right")), "break")
        self.assertAlmostEqual(template["logo"]["x_mm"], 10.2)
        dialog._nudge_active(SimpleNamespace(keysym="Down"))
        self.assertAlmostEqual(template["logo"]["y_mm"], 10.2)

    def test_logo_drag_moves_logo_by_mouse(self):
        path = make_logo()
        template = logo_template(path, x_mm=10.0, y_mm=10.0,
                                 width_mm=10.0, height_mm=5.0)
        dialog = self._dialog(template)
        dialog._preview_origin = (0, 0)
        dialog._preview_scale = 1.0
        dialog.preview_canvas = FakeCanvas()
        dialog._preview_region_boxes = {"logo": (0, 0, 200, 100)}
        dialog._selected_components = set()
        dialog._sync_multi_controls = mock.Mock()
        dialog._set_active_region = mock.Mock()
        dialog._marquee_state = None
        dialog._marquee_item = None
        dialog.logo_tab = "logoTab"
        dialog.nb = SimpleNamespace(select=mock.Mock())

        dialog._on_drag_start(SimpleNamespace(x=20, y=20, state=0))
        self.assertEqual(dialog._drag_state["kind"], "logo")
        dialog._on_drag_motion(SimpleNamespace(x=50, y=20, state=0))
        dialog._on_drag_end()

        self.assertGreater(template["logo"]["x_mm"], 10.0)
        self.assertAlmostEqual(template["logo"]["y_mm"], 10.0, places=1)

    def test_new_width_and_height_drive_auto_placement(self):
        path = make_logo()
        template = logo_template(path)
        dialog = self._dialog(template)
        dialog.var_logo_path = SimpleVar(path)
        dialog.var_logo_visible = SimpleVar(True)
        dialog.var_logo_width = SimpleVar("12")
        dialog.var_logo_height = SimpleVar("6")
        dialog.var_logo_keep_ratio = SimpleVar(True)

        self.assertTrue(dialog._place_logo_in_blank())

        self.assertEqual(dialog.var_logo_width.get(), "12.00")
        self.assertEqual(dialog.var_logo_height.get(), "6.00")
        self.assertGreaterEqual(float(dialog.var_logo_x.get()), 2.0)
        self.assertGreaterEqual(float(dialog.var_logo_y.get()), 2.0)


if __name__ == "__main__":
    unittest.main()
