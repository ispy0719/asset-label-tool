# -*- coding: utf-8 -*-
"""主界面帮助入口、机构身份和快捷键说明测试。"""
from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import app  # noqa: E402


class TestHelpDialog(unittest.TestCase):
    def test_identity_contains_hospital_department_and_version(self):
        self.assertEqual(app.APP_HOSPITAL, "上海市黄浦区香山中医医院")
        self.assertEqual(app.APP_DEPARTMENT, "信息科")
        self.assertEqual(app.APP_VERSION, "1.0.3")
        self.assertIn(app.APP_HOSPITAL, app.APP_IDENTITY)
        self.assertIn(app.APP_DEPARTMENT, app.APP_IDENTITY)
        self.assertIn(f"v{app.APP_VERSION}", app.APP_IDENTITY)

    def test_help_lists_all_custom_shortcut_families(self):
        required = (
            "F1", "Esc", "Tab", "Enter", "Ctrl+A", "Ctrl+C",
            "Ctrl+Z", "Ctrl+Y", "Ctrl+单击", "Shift+单击",
            "Ctrl+方向键", "Ctrl+鼠标滚轮", "小键盘 Enter",
            "空格", "方向键",
        )
        for text in required:
            with self.subTest(text=text):
                self.assertIn(text, app.SHORTCUT_HELP)


if __name__ == "__main__":
    unittest.main()
