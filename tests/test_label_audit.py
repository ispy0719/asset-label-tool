# -*- coding: utf-8 -*-
"""全量标签版式审核核心测试。"""
from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import label_template as lt                                      # noqa: E402
from label_audit import audit_rows, issue_region                  # noqa: E402
import zpl_printer                                                # noqa: E402

ROWS = [
    {
        "row": 5, "cz": "C001", "zc": "Z001", "dept": "信息科",
        "name": "打印机", "model": "HP", "date": "2025-01-01",
        "raw": {},
    },
    {
        "row": 8, "cz": "C002", "zc": "Z002",
        "dept": "这是一个特别长的科室名称用于触发标签版面溢出",
        "name": "超长名称资产设备用于测试换行溢出",
        "model": "超长型号" * 20, "date": "2025-01-02",
        "raw": {},
    },
]


class TestLabelAudit(unittest.TestCase):
    def test_audit_rows_collects_only_problem_labels(self):
        template = lt.default_template("60x40")
        progress = []
        results = audit_rows(
            ROWS, template,
            progress=lambda done, total, bad: progress.append(
                (done, total, bad)))
        self.assertEqual([item["row"]["row"] for item in results], [8])
        self.assertTrue(results[0]["problems"])
        self.assertEqual(progress[-1], (2, 2, len(results)))

    def test_issue_region_maps_text_and_qr(self):
        self.assertEqual(
            issue_region(("dept label 超出安全打印区",)), "label:dept")
        self.assertEqual(
            issue_region(("model 折行溢出", "x")), "model")
        self.assertEqual(
            issue_region(("二维码保护框超出安全打印区",)), "qr")
        self.assertEqual(issue_region(("编号区纵向超界",)), "code")

    def test_audit_rows_uses_per_label_template_override(self):
        base = lt.default_template("60x40")
        override = lt.default_template("60x40")
        next(f for f in override["fields"]
             if f["key"] == "model")["visible"] = False
        override = lt.normalize_template(override)
        results = audit_rows(
            ROWS, base,
            template_for_row=lambda row: (
                override if row["row"] == 8 else base))
        self.assertEqual(results, [])

    def test_printer_uses_renderer_for_each_item(self):
        rendered = []

        class FakeRenderer:
            def __init__(self, name):
                self.name = name

            def render(self, _item):
                rendered.append(self.name)
                return Image.new("L", (10, 10), 255)

        with mock.patch.object(zpl_printer, "send_raw", return_value=1), \
                mock.patch.object(zpl_printer, "to_zpl", return_value=b"x"):
            zpl_printer.print_labels(
                [ROWS[0], ROWS[1]], printer="test", guard=False, gap_s=0,
                renderer_for_item=lambda row: FakeRenderer(row["row"]))
        self.assertEqual(rendered, [5, 8])


if __name__ == "__main__":
    unittest.main()
