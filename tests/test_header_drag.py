# -*- coding: utf-8 -*-
"""页眉两个元素（医院抬头 / 固定资产标识）的独立拖动与方向键微调。"""
from __future__ import annotations

import copy
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import label_template as lt                                        # noqa: E402
from label_renderer import LabelRenderer                           # noqa: E402
from template_dialog import LabelTemplateDialog, NUDGE_MM          # noqa: E402

ROW = {
    "row": 2,
    "dept": "信息科（机房）",
    "name": "高清视讯终端",
    "model": "视联动力：Venus-MGO-HDU2",
    "date": "2025-11-19",
    "cz": "310101E00000000000000008",
    "zc": "06-00-0-0-00-0000-0001",
}

LEGACY_TEMPLATE = {
    "id": "legacy-60x40",
    "name": "旧模板",
    "preset": "60x40",
    "width_mm": 60.0,
    "height_mm": 40.0,
    "margin_mm": 2.0,
    "header": {
        "visible": True,
        "hospital_text": lt.ORG_DEFAULT,
        "asset_tag_text": "固定资产",
        "font_mm": 2.1,
        "y_mm": 1.5,
        "rule": True,
    },
    "fields": [],
    "qr": {"visible": True, "position": "bottom_right"},
    "code": {},
}


class FakeCanvas:
    def canvasx(self, value):
        return value

    def canvasy(self, value):
        return value

    def focus_set(self):
        pass


def make_dialog(template: dict,
                region: str = "hospital") -> LabelTemplateDialog:
    """构造只带拖动所需状态的对象级对话框，不创建真实 Tk 窗口。"""
    config = {
        "version": lt.TEMPLATE_VERSION,
        "active_template_id": template["id"],
        "templates": [copy.deepcopy(template)],
    }
    dialog = object.__new__(LabelTemplateDialog)
    dialog.config_data = config
    dialog.active_id = template["id"]
    dialog.sample_row = dict(ROW)
    dialog._active_region = region
    dialog._selected_components = set()
    dialog._marquee_state = None
    dialog._marquee_item = None
    dialog._preview_origin = (0, 0)
    dialog._preview_scale = 1.0
    dialog._preview_region_boxes = {
        "hospital": (0, 0, 120, 40),
        "asset_tag": (250, 0, 700, 40),
    }
    dialog.preview_canvas = FakeCanvas()
    dialog.nb = SimpleNamespace(select=mock.Mock())
    dialog.header_style_notebook = SimpleNamespace(select=mock.Mock())
    dialog._tab_scrolls = {}
    dialog.logo_tab = "logoTab"
    dialog._push_undo = mock.Mock()
    dialog._schedule_preview = mock.Mock()
    dialog._sync_current = mock.Mock()
    dialog._sync_multi_controls = mock.Mock()
    dialog._set_active_region = mock.Mock()
    return dialog


def dark_bbox(image, box):
    """返回指定区域内深色像素的包围盒，用来核对文字真实落点。"""
    strip = image.convert("L").crop(box)
    mask = strip.point(lambda value: 255 if value < 128 else 0)
    return mask.getbbox()


class TestHeaderDefaultPosition(unittest.TestCase):
    def test_legacy_template_keeps_original_default_positions(self):
        template = lt.normalize_template(copy.deepcopy(LEGACY_TEMPLATE),
                                         "60x40")
        header = template["header"]
        # 旧模板没有独立坐标：保持 None，渲染时回落到边距对齐 + y_mm。
        for key in ("hospital_x_mm", "hospital_y_mm",
                    "asset_tag_x_mm", "asset_tag_y_mm"):
            self.assertIsNone(header[key])

        renderer = LabelRenderer(template=template)
        self.assertEqual(renderer.header_anchors_mm(),
                         (2.0, 1.5, 58.0, 1.5))
        # 正文起点、横线位置与改造前公式一致。
        body_parts, _cursor, _overflow = renderer._body_layout(dict(ROW))
        self.assertAlmostEqual(body_parts[0]["y"], 1.5 + 2.1 * 1.25 + 0.9,
                               places=6)
        rule = [box for box in renderer.logo_obstacle_boxes_mm(dict(ROW))
                if box[0] == "header" and box[4] - box[2] < 1.0]
        self.assertTrue(rule)
        self.assertAlmostEqual(rule[0][2], 1.5 + 2.1 * 1.2, places=6)

    def test_normalize_saves_independent_header_coordinates(self):
        template = lt.default_template("60x40")
        template["header"].update({
            "hospital_x_mm": 7.5,
            "hospital_y_mm": 3.0,
            "asset_tag_x_mm": 52.25,
            "asset_tag_y_mm": 4.5,
        })
        saved = lt.normalize_template(template)
        header = saved["header"]
        self.assertAlmostEqual(header["hospital_x_mm"], 7.5)
        self.assertAlmostEqual(header["hospital_y_mm"], 3.0)
        self.assertAlmostEqual(header["asset_tag_x_mm"], 52.25)
        self.assertAlmostEqual(header["asset_tag_y_mm"], 4.5)

    def test_normalize_clamps_header_coordinates_into_label(self):
        template = lt.default_template("60x40")
        template["header"].update({
            "hospital_x_mm": 9999,
            "hospital_y_mm": -5,
            "asset_tag_x_mm": -3,
            "asset_tag_y_mm": 9999,
        })
        header = lt.normalize_template(template)["header"]
        self.assertAlmostEqual(header["hospital_x_mm"], 60.0)
        self.assertAlmostEqual(header["hospital_y_mm"], 0.0)
        self.assertAlmostEqual(header["asset_tag_x_mm"], 0.0)
        self.assertAlmostEqual(header["asset_tag_y_mm"], 40.0)


class TestHeaderDrag(unittest.TestCase):
    def test_dragging_hospital_moves_only_hospital(self):
        template = lt.default_template("60x40")
        dialog = make_dialog(template, "hospital")

        dialog._on_drag_start(SimpleNamespace(x=10, y=15, state=0))
        self.assertEqual(dialog._drag_state["kind"], "header")
        self.assertEqual(dialog._drag_state["region"], "hospital")
        dialog._on_drag_motion(SimpleNamespace(x=40, y=15, state=0))
        dialog._on_drag_end()
        header = dialog._current()["header"]

        px_per_mm = 1.0 * template["dpi"] / 25.4
        expected = 2.0 + 30 / px_per_mm
        self.assertAlmostEqual(header["hospital_x_mm"], expected, places=2)
        self.assertIsNone(header["asset_tag_x_mm"])
        self.assertIsNone(header["asset_tag_y_mm"])
        dialog._schedule_preview.assert_called()

    def test_dragging_asset_tag_moves_only_asset_tag(self):
        template = lt.default_template("60x40")
        dialog = make_dialog(template, "asset_tag")

        dialog._on_drag_start(SimpleNamespace(x=300, y=15, state=0))
        self.assertEqual(dialog._drag_state["region"], "asset_tag")
        dialog._on_drag_motion(SimpleNamespace(x=270, y=15, state=0))
        dialog._on_drag_end()
        header = dialog._current()["header"]

        px_per_mm = 1.0 * template["dpi"] / 25.4
        expected = 58.0 - 30 / px_per_mm
        self.assertAlmostEqual(header["asset_tag_x_mm"], expected, places=2)
        self.assertIsNone(header["hospital_x_mm"])
        self.assertIsNone(header["hospital_y_mm"])

    def test_click_without_movement_keeps_coordinates(self):
        template = lt.default_template("60x40")
        dialog = make_dialog(template, "hospital")

        dialog._on_drag_start(SimpleNamespace(x=10, y=15, state=0))
        dialog._on_drag_motion(SimpleNamespace(x=11, y=16, state=0))
        dialog._on_drag_end()

        header = dialog._current()["header"]
        self.assertIsNone(header["hospital_x_mm"])
        self.assertIsNone(header["hospital_y_mm"])

    def test_drag_start_selects_matching_header_style_tab(self):
        for region, index, event_x in (("hospital", 0, 10),
                                       ("asset_tag", 1, 300)):
            with self.subTest(region=region):
                dialog = make_dialog(lt.default_template("60x40"), region)
                dialog._on_drag_start(
                    SimpleNamespace(x=event_x, y=15, state=0))
                dialog.nb.select.assert_called_with(0)
                dialog.header_style_notebook.select.assert_called_with(index)

    def test_dragging_keeps_independent_header_style(self):
        template = lt.default_template("60x40")
        template["header"].update({
            "hospital_font_family": "宋体",
            "hospital_font_mm": 3.2,
            "hospital_color": "#E53935",
            "hospital_bold": True,
        })
        dialog = make_dialog(template, "hospital")

        dialog._on_drag_start(SimpleNamespace(x=10, y=15, state=0))
        dialog._on_drag_motion(SimpleNamespace(x=40, y=15, state=0))
        dialog._on_drag_end()

        header = dialog._current()["header"]
        self.assertEqual(header["hospital_font_family"], "宋体")
        self.assertAlmostEqual(header["hospital_font_mm"], 3.2)
        self.assertEqual(header["hospital_color"], "#E53935")
        self.assertTrue(header["hospital_bold"])
        self.assertIsNotNone(header["hospital_x_mm"])


class TestHeaderNudge(unittest.TestCase):
    def _dialog(self, region):
        return make_dialog(lt.default_template("60x40"), region)

    def test_plain_arrow_moves_hospital_0_2mm(self):
        dialog = self._dialog("hospital")
        self.assertEqual(
            dialog._nudge_preview_selection(SimpleNamespace(keysym="Right")),
            "break")
        header = dialog._current()["header"]
        self.assertAlmostEqual(header["hospital_x_mm"], 2.0 + NUDGE_MM)
        self.assertIsNone(header["asset_tag_x_mm"])

    def test_ctrl_arrow_moves_hospital_0_2mm(self):
        dialog = self._dialog("hospital")
        self.assertEqual(
            dialog._nudge_active(SimpleNamespace(keysym="Down")), "break")
        header = dialog._current()["header"]
        self.assertAlmostEqual(header["hospital_y_mm"], 1.5 + NUDGE_MM)
        self.assertIsNone(header["asset_tag_y_mm"])

    def test_plain_arrow_moves_asset_tag_0_2mm(self):
        dialog = self._dialog("asset_tag")
        self.assertEqual(
            dialog._nudge_preview_selection(SimpleNamespace(keysym="Left")),
            "break")
        header = dialog._current()["header"]
        self.assertAlmostEqual(header["asset_tag_x_mm"], 58.0 - NUDGE_MM)
        self.assertIsNone(header["hospital_x_mm"])

    def test_ctrl_arrow_moves_asset_tag_0_2mm(self):
        dialog = self._dialog("asset_tag")
        self.assertEqual(
            dialog._nudge_active(SimpleNamespace(keysym="Down")), "break")
        header = dialog._current()["header"]
        self.assertAlmostEqual(header["asset_tag_y_mm"], 1.5 + NUDGE_MM)

    def test_nudge_keeps_independent_style(self):
        template = lt.default_template("60x40")
        template["header"].update({
            "asset_tag_font_mm": 1.8,
            "asset_tag_color": "#0000FF",
        })
        dialog = make_dialog(template, "asset_tag")
        dialog._nudge_active(SimpleNamespace(keysym="Left"))
        header = dialog._current()["header"]
        self.assertAlmostEqual(header["asset_tag_font_mm"], 1.8)
        self.assertEqual(header["asset_tag_color"], "#0000FF")

    def test_nudge_cannot_leave_safe_margin(self):
        hospital = self._dialog("hospital")
        for _ in range(40):
            hospital._nudge_active(SimpleNamespace(keysym="Left"))
            hospital._nudge_active(SimpleNamespace(keysym="Up"))
        header = hospital._current()["header"]
        self.assertAlmostEqual(header["hospital_x_mm"], 2.0)
        self.assertAlmostEqual(header["hospital_y_mm"], 1.5)

        asset = self._dialog("asset_tag")
        for _ in range(40):
            asset._nudge_active(SimpleNamespace(keysym="Right"))
            asset._nudge_active(SimpleNamespace(keysym="Down"))
        header = asset._current()["header"]
        self.assertAlmostEqual(header["asset_tag_x_mm"], 58.0)
        self.assertLessEqual(header["asset_tag_y_mm"],
                             40.0 - 2.0 - 2.1 * 1.25 + 1e-6)


class TestHeaderLayoutConsistency(unittest.TestCase):
    def test_body_starts_below_moved_header_elements(self):
        template = lt.default_template("60x40")
        template["header"].update({
            "hospital_y_mm": 8.0, "asset_tag_y_mm": 4.0,
        })
        template = lt.normalize_template(template)
        renderer = LabelRenderer(template=template)
        header = template["header"]
        _body, cursor, _overflow = renderer._body_layout(dict(ROW))
        self.assertGreaterEqual(
            cursor, max(8.0, 4.0) + header["font_mm"] * 1.25)
        rule = [box for box in renderer.logo_obstacle_boxes_mm(dict(ROW))
                if box[0] == "header" and box[4] - box[2] < 1.0]
        self.assertAlmostEqual(rule[0][2], 8.0 + header["font_mm"] * 1.2,
                               places=6)

    def test_element_boxes_follow_rendered_header_text(self):
        template = lt.default_template("60x40")
        template["header"].update({
            "hospital_x_mm": 10.0, "hospital_y_mm": 5.0,
            "asset_tag_x_mm": 50.0, "asset_tag_y_mm": 5.0,
        })
        template = lt.normalize_template(template)
        renderer = LabelRenderer(template=template)
        image = renderer.render(dict(ROW))
        boxes = renderer.element_boxes(dict(ROW))

        top = int(round(renderer.mm(5.0)))
        bottom = int(round(renderer.mm(5.0 + 2.1)))
        middle = renderer.W // 2
        left = dark_bbox(image, (0, top, middle, bottom))
        right = dark_bbox(image, (middle, top, renderer.W, bottom))

        self.assertLessEqual(abs(left[0] - round(renderer.mm(10.0))), 3)
        self.assertLessEqual(abs(boxes["hospital"][0]
                                 - (round(renderer.mm(10.0)) - 2)), 1)
        self.assertLessEqual(
            abs(right[2] + middle - round(renderer.mm(50.0))), 3)
        self.assertLessEqual(abs(boxes["asset_tag"][2]
                                 - (round(renderer.mm(50.0)) + 2)), 1)

    def test_logo_obstacles_use_moved_header_position(self):
        base = lt.default_template("60x40")
        moved = lt.default_template("60x40")
        moved["header"].update({
            "hospital_x_mm": 6.0, "hospital_y_mm": 7.0,
            "asset_tag_x_mm": 52.0, "asset_tag_y_mm": 7.0,
        })
        moved = lt.normalize_template(moved)

        base_boxes = LabelRenderer(template=base).logo_obstacle_boxes_mm(
            dict(ROW))
        moved_boxes = LabelRenderer(template=moved).logo_obstacle_boxes_mm(
            dict(ROW))

        def header_tops(boxes):
            return sorted(round(box[2], 3) for box in boxes
                          if box[0] == "header"
                          and 1.5 < box[4] - box[2] < 3.5)

        self.assertEqual(header_tops(base_boxes), [1.5, 1.5])
        self.assertEqual(header_tops(moved_boxes), [7.0, 7.0])

    def test_save_and_reload_keeps_header_coordinates(self):
        folder = tempfile.mkdtemp(prefix="label_header_")
        path = os.path.join(folder, "label-templates.json")
        config = lt.default_config()
        config["templates"][0]["header"].update({
            "hospital_x_mm": 6.5, "hospital_y_mm": 3.25,
            "asset_tag_x_mm": 51.0, "asset_tag_y_mm": 3.25,
        })
        lt.save_config(path, config)
        loaded, warning = lt.load_config(path)
        self.assertEqual(warning, "")
        header = loaded["templates"][0]["header"]
        self.assertAlmostEqual(header["hospital_x_mm"], 6.5)
        self.assertAlmostEqual(header["hospital_y_mm"], 3.25)
        self.assertAlmostEqual(header["asset_tag_x_mm"], 51.0)
        self.assertAlmostEqual(header["asset_tag_y_mm"], 3.25)


if __name__ == "__main__":
    unittest.main()
