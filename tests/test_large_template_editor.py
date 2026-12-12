# -*- coding: utf-8 -*-
"""大纸张模板应进入独立的大画布编辑模式。"""
from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import label_template as lt                                      # noqa: E402
from template_dialog import LabelTemplateDialog                  # noqa: E402


class TestLargeTemplateEditor(unittest.TestCase):
    def test_large_presets_use_large_editor(self):
        self.assertFalse(LabelTemplateDialog._is_large_template(
            lt.default_template("60x40")))
        self.assertFalse(LabelTemplateDialog._is_large_template(
            lt.default_template("80x50")))
        self.assertTrue(LabelTemplateDialog._is_large_template(
            lt.default_template("100x60")))
        self.assertTrue(LabelTemplateDialog._is_large_template(
            lt.default_template("a4_8")))

    def test_a4_landscape_recalculates_multicell_shape(self):
        rows, cols = LabelTemplateDialog._multicell_shape(
            70.0, 100.0, 297.0, 210.0, 3.0, 4.0)
        self.assertEqual((rows, cols), (2, 4))


if __name__ == "__main__":
    unittest.main()
