# -*- coding: utf-8 -*-
"""预览缩放档位测试。"""
from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

from template_dialog import LabelTemplateDialog                  # noqa: E402


class TestPreviewZoom(unittest.TestCase):
    def test_zoom_buttons_step_through_limits(self):
        target = LabelTemplateDialog._preview_zoom_target
        self.assertEqual(target(1.0, 1), 1.25)
        self.assertEqual(target(1.0, -1), 0.75)
        self.assertEqual(target(0.5, -1), 0.5)
        self.assertEqual(target(4.0, 1), 4.0)

    def test_zoom_focus_uses_selected_region_union(self):
        dialog = object.__new__(LabelTemplateDialog)
        dialog._preview_region_boxes = {
            "label:model": (10, 20, 40, 30),
            "value:model": (45, 20, 120, 30),
            "value:name": (10, 5, 80, 15),
        }
        dialog._selected_components = {
            "label:model", "value:model"}
        dialog._active_region = "value:name"

        self.assertEqual(
            dialog._preview_focus_box(), (10, 20, 120, 30))

    def test_zoom_entry_accepts_numeric_percent(self):
        parse = LabelTemplateDialog._parse_preview_zoom
        self.assertEqual(parse("150"), 1.5)
        self.assertEqual(parse(" 125% "), 1.25)
        self.assertEqual(LabelTemplateDialog._format_preview_zoom(1.5), "150")
        self.assertIsNone(parse("49"))
        self.assertIsNone(parse("401"))
        self.assertIsNone(parse("abc"))


if __name__ == "__main__":
    unittest.main()
