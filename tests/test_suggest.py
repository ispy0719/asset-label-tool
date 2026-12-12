# -*- coding: utf-8 -*-
"""模糊输入框的候选联想：纯逻辑测试，不依赖 tkinter。

运行：
    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import filter_engine as fe                                       # noqa: E402


def make_field(**patch) -> dict:
    base = {"key": "name", "source": "资产名称", "raw_source": "资产名称",
            "label": "资产名称", "control": "input", "fuzzy": True,
            "pinyin": True, "empty_label": ""}
    base.update(patch)
    return base


ROWS = [
    {"name": "激光打印机"},
    {"name": "打印机"},
    {"name": "针式打印机"},
    {"name": "显示器"},
    {"name": ""},                 # 空值不进候选
    {"name": "激光打印机"},       # 重复值只保留一个
]


class TestSuggestValues(unittest.TestCase):
    def test_chinese_contains(self):
        out = fe.suggest_values(ROWS, make_field(), "打印")
        self.assertEqual(set(out), {"激光打印机", "打印机", "针式打印机"})
        self.assertEqual(out[0], "打印机")        # 前缀命中排在包含命中前
        self.assertNotIn("显示器", out)

    def test_pinyin_first_letters(self):
        out = fe.suggest_values(ROWS, make_field(), "dyj")
        self.assertEqual(out[0], "打印机")
        self.assertIn("打印机", out)

    def test_pinyin_disabled_by_global_switch(self):
        out = fe.suggest_values(ROWS, make_field(), "dyj", pinyin_enabled=False)
        self.assertEqual(out, [])

    def test_pinyin_disabled_by_field_switch(self):
        out = fe.suggest_values(ROWS, make_field(pinyin=False), "dyj")
        self.assertEqual(out, [])

    def test_not_fuzzy_returns_nothing(self):
        out = fe.suggest_values(ROWS, make_field(fuzzy=False), "打印")
        self.assertEqual(out, [])

    def test_only_input_control(self):
        out = fe.suggest_values(ROWS, make_field(control="select"), "打印")
        self.assertEqual(out, [])
        out = fe.suggest_values(ROWS, make_field(control="multi_select"), "打印")
        self.assertEqual(out, [])

    def test_empty_keyword_returns_nothing(self):
        self.assertEqual(fe.suggest_values(ROWS, make_field(), "  "), [])

    def test_dedup_and_limit(self):
        out = fe.suggest_values(ROWS, make_field(), "打印")
        self.assertEqual(out.count("激光打印机"), 1)
        rows = [{"name": f"打印{i:02d}"} for i in range(12)]
        out = fe.suggest_values(rows, make_field(), "打印", limit=5)
        self.assertEqual(len(out), 5)

    def test_empty_placeholder_not_suggested(self):
        rows = [{"name": ""}, {"name": "打印机"}]
        field = make_field(empty_label="未填")
        self.assertEqual(fe.suggest_values(rows, field, "未"), [])


if __name__ == "__main__":
    unittest.main()
