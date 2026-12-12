# -*- coding: utf-8 -*-
"""页眉横线的独立样式、拖动和方向键微调。"""
from __future__ import annotations

import copy
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import label_template as lt                                      # noqa: E402
from label_renderer import LabelRenderer                         # noqa: E402
from template_dialog import LabelTemplateDialog, NUDGE_MM        # noqa: E402

ROW = {
    "row": 2,
    "dept": "信息科（机房）",
    "name": "高清视讯终端",
    "model": "视联动力：Venus-MGO-HDU2",
    "date": "2025-11-19",
    "cz": "310101E00000000000000008",
    "zc": "06-00-0-0-00-0000-0001",
}


class FakeCanvas:
    def canvasx(self, value):
        return value

    def canvasy(self, value):
        return value

    def focus_set(self):
        pass


def make_dialog(region: str = "rule") -> LabelTemplateDialog:
    template = lt.default_template("60x40")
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
    dialog._preview_image_size = (1000, 1000)
    dialog._preview_region_boxes = {region: (0, 0, 700, 300)}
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


class TestHeaderRuleEdit(unittest.TestCase):
    def test_legacy_default_rule_has_auto_geometry(self):
        template = lt.normalize_template(
            {
                "id": "legacy",
                "name": "旧模板",
                "preset": "60x40",
                "header": {"visible": True, "rule": True},
                "fields": [],
                "qr": {"visible": True, "position": "bottom_right"},
                "code": {},
            },
            "60x40",
        )
        header = template["header"]
        self.assertIsNone(header["rule_x_mm"])
        self.assertIsNone(header["rule_y_mm"])
        self.assertIsNone(header["rule_width_mm"])
        self.assertAlmostEqual(header["rule_thickness_mm"], 0.18)
        renderer = LabelRenderer(template=template)
        self.assertEqual(renderer.header_rule_box_mm()[:3],
                         (2.0, renderer.header_rule_y_mm(), 56.0))

    def test_custom_rule_renders_with_configured_style(self):
        template = lt.default_template("60x40")
        template["header"].update({
            "rule_x_mm": 10.0,
            "rule_y_mm": 6.0,
            "rule_width_mm": 30.0,
            "rule_thickness_mm": 0.5,
            "rule_color": "#E53935",
        })
        template = lt.normalize_template(template)
        renderer = LabelRenderer(template=template)
        image = renderer.render(dict(ROW))
        x = int(round(renderer.mm(30.0)))
        y = int(round(renderer.mm(6.2)))
        self.assertEqual(image.getpixel((x, y)), (229, 57, 53))
        box = renderer.element_boxes(dict(ROW))["rule"]
        self.assertLess(box[0], x)
        self.assertGreater(box[2], x)

    def test_dragging_rule_updates_only_rule_coordinates(self):
        dialog = make_dialog()
        template = dialog._current()
        template["header"]["rule_width_mm"] = 30.0
        dialog._replace_current(template)
        dialog._on_drag_start(SimpleNamespace(x=20, y=15, state=0))
        self.assertEqual(dialog._drag_state["kind"], "rule")
        dialog._on_drag_motion(SimpleNamespace(x=50, y=45, state=0))
        dialog._on_drag_end()

        header = dialog._current()["header"]
        px_per_mm = dialog._current()["dpi"] / 25.4
        self.assertGreater(header["rule_x_mm"], 2.0 + 20 / px_per_mm)
        self.assertGreater(header["rule_y_mm"], 4.0)
        self.assertIsNone(header["hospital_x_mm"])
        self.assertIsNone(header["asset_tag_x_mm"])

    def test_arrow_keys_nudge_rule(self):
        dialog = make_dialog()
        template = dialog._current()
        template["header"]["rule_width_mm"] = 30.0
        dialog._replace_current(template)
        dialog._nudge_active(SimpleNamespace(keysym="Right"))
        header = dialog._current()["header"]
        self.assertAlmostEqual(header["rule_x_mm"], 2.0 + NUDGE_MM)
        self.assertIsNotNone(header["rule_y_mm"])
        dialog._nudge_active(SimpleNamespace(keysym="Down"))
        self.assertGreater(dialog._current()["header"]["rule_y_mm"],
                           header["rule_y_mm"])

    def test_vertical_rule_renders_with_configured_style(self):
        template = lt.default_template("60x40")
        template["header"].update({
            "vrule": True,
            "vrule_x_mm": 50.0,
            "vrule_y_mm": 8.0,
            "vrule_length_mm": 20.0,
            "vrule_thickness_mm": 0.5,
            "vrule_color": "#1E88E5",
        })
        template = lt.normalize_template(template)
        renderer = LabelRenderer(template=template)
        image = renderer.render(dict(ROW))
        x = int(round(renderer.mm(50.2)))
        y = int(round(renderer.mm(15.0)))
        self.assertEqual(image.getpixel((x, y)), (30, 136, 229))
        box = renderer.element_boxes(dict(ROW))["vrule"]
        self.assertLess(box[0], x)
        self.assertGreater(box[3], y)

    def test_vertical_rule_can_drag_and_nudge(self):
        dialog = make_dialog("vrule")
        template = dialog._current()
        template["header"].update({
            "vrule": True,
            "vrule_x_mm": 20.0,
            "vrule_y_mm": 8.0,
            "vrule_length_mm": 20.0,
        })
        dialog._replace_current(template)
        dialog._on_drag_start(SimpleNamespace(x=500, y=150, state=0))
        self.assertEqual(dialog._drag_state["kind"], "vrule")
        dialog._on_drag_motion(SimpleNamespace(x=530, y=180, state=0))
        dialog._on_drag_end()
        header = dialog._current()["header"]
        self.assertGreater(header["vrule_x_mm"], 20.0)
        self.assertGreater(header["vrule_y_mm"], 8.0)
        before_x = header["vrule_x_mm"]
        dialog._nudge_active(SimpleNamespace(keysym="Left"))
        self.assertAlmostEqual(
            dialog._current()["header"]["vrule_x_mm"],
            before_x - NUDGE_MM, places=3)


if __name__ == "__main__":
    unittest.main()
