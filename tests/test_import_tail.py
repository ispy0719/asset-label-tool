# -*- coding: utf-8 -*-
"""导入校验与问题行导出必须区分「数据区」和「表尾」（P2-11 / P2-6）。

覆盖需求：
a) 表尾/说明/合计行不参与必填校验，不误报问题行；
b) 识别不出编号列时保持旧口径（不强行排除可能是数据的行）；
c) 「标签未审核通过」副本只筛选数据区，表尾、页脚、合并单元格、格式保留；
d) 导入校验的问题数据导出同样保留表尾。
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import import_check as ic                                        # noqa: E402

HEADERS = ["资产名称", "财政编号", "资产编号", "使用部门"]
DATA = [
    ["打印机A", "C001", "Z001", "信息科"],      # 4
    ["显示器B", "C002", "Z002", "财务科"],      # 5
    ["交换机C", "C003", "Z003", ""],            # 6 使用部门为空（问题行）
    ["投影仪D", "C004", "Z004", "信息科"],      # 7
    ["服务器E", "C005", "Z005", "总务科"],      # 8
]


def build_with_footer(path: str) -> None:
    """表头在第 3 行；数据 4–8；表尾 9–10（含合并单元格和加粗样式）。"""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "资产台账"
    ws.append(["固定资产盘点表"])                # 1
    ws.append(["编制单位：测试单位"])              # 2
    ws.append(HEADERS)                           # 3
    for row in DATA:
        ws.append(row)                           # 4–8
    ws.append(["制表人：张三", None, None, None])  # 9
    ws.append(["备注：表尾说明文字", None, None, None])  # 10
    ws.merge_cells("A1:D1")
    ws.merge_cells("A9:D9")
    ws.merge_cells("A10:D10")
    ws["A1"].font = Font(bold=True, size=16)
    ws["A9"].font = Font(bold=True)
    ws["A9"].fill = PatternFill("solid", fgColor="FFF2CC")
    ws["A10"].fill = PatternFill("solid", fgColor="FCE4D6")
    ws.row_dimensions[9].height = 26
    ws.row_dimensions[10].height = 22
    ws.column_dimensions["A"].width = 28
    ws.auto_filter.ref = "A3:D8"
    wb.save(path)


def build_without_codes(path: str) -> None:
    """表头没有编号列：无法判断表尾，必须保持旧口径。"""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(["资产名称", "使用部门"])
    ws.append(["打印机", "信息科"])
    ws.append(["备注：这一行无法证明是表尾", None])
    wb.save(path)


class DataRegionTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="import_tail_")
        self.path = os.path.join(self.folder, "台账.xlsx")
        build_with_footer(self.path)
        self.ws = ic.open_sheets(self.path)[0]

    def test_data_region_ends_at_last_code_row(self):
        self.assertEqual(ic.data_region_end(self.ws, 3), 8)

    def test_validate_required_ignores_footer(self):
        columns = [c for c in ic.header_columns(self.ws, 3)
                   if c["label"] in ("资产名称", "使用部门")]
        res = ic.validate_required(self.ws, 3, 0, columns)
        self.assertEqual(res["data_rows"], 5)
        self.assertEqual(res["issue_rows"], 1)
        self.assertEqual([(i["row"], i["field"]) for i in res["issues"]],
                         [(6, "使用部门")])
        self.assertEqual(res["footer_rows"], 2)
        self.assertEqual(res["end_row"], 8)

    def test_validate_required_without_codes_keeps_old_scope(self):
        path = os.path.join(self.folder, "无编号.xlsx")
        build_without_codes(path)
        ws = ic.open_sheets(path)[0]
        self.assertEqual(ic.data_region_end(ws, 1), ws.max_row)
        dept = [c for c in ic.header_columns(ws, 1)
                if c["label"] == "使用部门"]
        res = ic.validate_required(ws, 1, 0, dept)
        self.assertEqual(res["footer_rows"], 0)
        # 识别不出数据区时保持旧口径：这一行也参与校验（不静默排除）。
        self.assertIn(3, [i["row"] for i in res["issues"]])

    def test_unapproved_copy_keeps_footer_and_merges(self):
        from openpyxl import load_workbook
        target = os.path.join(self.folder, "副本.xlsx")
        result = ic.export_unapproved_rows_workbook(
            target, self.path, "资产台账", 3,
            [{"row": 6, "cz": "C003", "zc": "Z003",
              "name": "交换机C", "issues": "使用部门为空"}])
        self.assertEqual(result["count"], 1)
        wb = load_workbook(target)
        try:
            ws = wb["资产台账"]
            values = [(r, ws.cell(row=r, column=1).value)
                      for r in range(1, ws.max_row + 1)]
            self.assertEqual(values, [
                (1, "固定资产盘点表"),
                (2, "编制单位：测试单位"),
                (3, HEADERS[0]),
                (4, "交换机C"),
                (5, "制表人：张三"),
                (6, "备注：表尾说明文字"),
            ])
            merged = {str(r) for r in ws.merged_cells.ranges}
            self.assertIn("A1:D1", merged)      # 表头以上原样
            self.assertIn("A5:D5", merged)      # 表尾合并跟随下移
            self.assertIn("A6:D6", merged)
            self.assertNotIn("A9:D9", merged)   # 旧位置的合并已清理
            # 表尾样式、行高跟随移动
            self.assertTrue(ws["A5"].font.bold)
            self.assertTrue(str(ws["A5"].fill.fgColor.rgb).endswith("FFF2CC"))
            self.assertTrue(str(ws["A6"].fill.fgColor.rgb).endswith("FCE4D6"))
            self.assertEqual(ws.row_dimensions[5].height, 26)
            self.assertEqual(ws.row_dimensions[6].height, 22)
            self.assertEqual(ws.column_dimensions["A"].width, 28)
            # 数据区只留问题行，其他数据行已删除
            self.assertEqual(ws.max_row, 6)
            names = [ws.cell(row=r, column=1).value for r in range(4, 5)]
            self.assertEqual(names, ["交换机C"])
        finally:
            wb.close()

    def test_issue_workbook_keeps_footer(self):
        from openpyxl import load_workbook
        columns = [c for c in ic.header_columns(self.ws, 3)
                   if c["label"] in ("资产名称", "使用部门")]
        summary = ic.validate_required(self.ws, 3, 0, columns)
        target = os.path.join(self.folder, "问题数据.xlsx")
        count = ic.export_issue_workbook(
            target, self.path, "资产台账", 3, summary["issues"], summary,
            [c["label"] for c in columns])
        self.assertEqual(count, 1)
        wb = load_workbook(target)
        try:
            ws = wb["资产台账"]
            rows = list(ws.iter_rows(values_only=True))
            # 表头 + 问题行 + 两行表尾
            self.assertEqual(len(rows), 6)
            self.assertEqual(rows[3][0], 6)                 # 原始行号列
            self.assertEqual(rows[3][1], "交换机C")
            # 插入行号列后表尾文字整体右移一列，内容不变。
            self.assertEqual(rows[4][1], "制表人：张三")
            self.assertEqual(rows[5][1], "备注：表尾说明文字")
            merged = {str(r) for r in ws.merged_cells.ranges}
            self.assertIn("B5:E5", merged)
            self.assertIn("B6:E6", merged)
        finally:
            wb.close()


if __name__ == "__main__":
    unittest.main()
