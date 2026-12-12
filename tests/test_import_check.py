# -*- coding: utf-8 -*-
"""导入预览与必填校验：纯逻辑测试，不依赖 tkinter。

覆盖：表头识别/列名提取、预览行号、跳过行、同行多空字段、未选必填、
两编号都为空的行仍可见、问题分页与导出、xlsx 与 csv。

运行：
    python -m unittest discover -s tests -v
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
from label_renderer import read_any_sheet                         # noqa: E402

HEADERS = ["资产名称", "财政编号", "资产编号", "使用部门"]

# 表头第 3 行，第 4 行是按配置跳过的「小计」行；第 9 行整行空白。
DATA = [
    ["小计行说明", "", "", ""],             # Excel 第 4 行
    ["打印机A", "C001", "Z001", "信息科"],   # 5
    ["", "C002", "Z002", "财务科"],          # 6 资产名称为空
    ["显示器C", "C003", "Z003", ""],         # 7 使用部门为空
    ["", "C004", "Z004", ""],                # 8 两个必填都为空
    ["", "", "", ""],                        # 9 整行空白
    ["交换机E", "", "", "信息科"],           # 10 两编号都为空
    ["", "C005", "Z005", "总务科"],          # 11 资产名称为空
]


def build_xlsx(path: str) -> None:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "资产台账"
    ws.append(["固定资产盘点表（说明行）"])
    ws.append([])
    ws.append(HEADERS)
    for r in DATA:
        ws.append(r)
    wb.save(path)


def build_csv(path: str) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        f.write("资产名称,资产编号\n")
        f.write("打印机C,Z101\n")
        f.write(",Z102\n")
        f.write("显示器D,Z103\n")


class ImportCheckXlsxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="import_check_")
        cls.path = os.path.join(cls.tmp, "台账.xlsx")
        build_xlsx(cls.path)
        cls.sheets = ic.open_sheets(cls.path)
        cls.ws = cls.sheets[0]

    def columns(self, names):
        return [c for c in ic.header_columns(self.ws, 3) if c["label"] in names]

    def test_sheet_list_and_find(self):
        self.assertEqual(ic.sheet_names(self.sheets), ["资产台账"])
        self.assertIs(ic.find_sheet(self.sheets, "资产台账"), self.ws)
        self.assertIs(ic.find_sheet(self.sheets, "旧名字"), self.ws)

    def test_guess_header_row(self):
        self.assertEqual(ic.guess_header_row(self.ws), 3)
        self.assertTrue(ic.has_code_column(self.ws, 3))
        self.assertFalse(ic.has_code_column(self.ws, 2))

    def test_configured_data_row_falls_back_to_real_header(self):
        # 配置把第 4 行数据误设为表头，程序应回退到第 3 行真实表头。
        row, fell_back = ic.resolve_initial_header_row(self.ws, 4, 15)
        self.assertEqual(row, 3)
        self.assertTrue(fell_back)

    def test_header_columns_keep_excel_column_index(self):
        cols = ic.header_columns(self.ws, 3)
        self.assertEqual([c["label"] for c in cols], HEADERS)
        self.assertEqual([c["index"] for c in cols], [1, 2, 3, 4])
        by_label = {c["label"]: c for c in cols}
        self.assertEqual(by_label["财政编号"]["key"], "cz")
        self.assertEqual(by_label["资产编号"]["key"], "zc")

    def test_header_error_is_explicit(self):
        with self.assertRaises(ValueError):
            ic.header_columns(self.ws, 2)          # 空白行，没有列名
        with self.assertRaises(ValueError):
            ic.header_columns(self.ws, 99)         # 超出工作表

    def test_preview_uses_excel_row_numbers(self):
        grid = ic.preview_grid(self.ws, limit=5)
        self.assertEqual([r for r, _ in grid["rows"]], [1, 2, 3, 4, 5])
        self.assertEqual(grid["rows"][2][1], HEADERS)
        self.assertEqual(grid["max_column"], 4)

    def test_preview_pages_and_all_rows(self):
        first = ic.preview_page(self.ws, 1, 4)
        self.assertEqual((first["page"], first["pages"]), (1, 3))
        self.assertEqual([r for r, _ in first["rows"]], [1, 2, 3, 4])
        third = ic.preview_page(self.ws, 3, 4)
        self.assertEqual([r for r, _ in third["rows"]], [9, 10, 11])
        all_rows = ic.preview_page(self.ws, 1, None)
        self.assertEqual(len(all_rows["rows"]), self.ws.max_row)
        self.assertEqual((all_rows["pages"], all_rows["page"]), (1, 1))

    def test_required_empty_cells_reported_per_cell(self):
        res = ic.validate_required(self.ws, 3, 1,
                                   self.columns(["资产名称", "使用部门"]))
        got = [(i["row"], i["field"]) for i in res["issues"]]
        self.assertEqual(got, [(6, "资产名称"), (7, "使用部门"),
                               (8, "资产名称"), (8, "使用部门"),
                               (11, "资产名称")])
        self.assertEqual(res["data_rows"], 6)
        self.assertEqual(res["issue_rows"], 4)
        self.assertEqual(res["issue_count"], 5)
        self.assertTrue(all(i["reason"] == ic.REASON_EMPTY
                            and i["value"] == "" for i in res["issues"]))

    def test_skip_rows_excluded_from_check(self):
        cols = self.columns(["财政编号"])
        skipped = ic.validate_required(self.ws, 3, 1, cols)
        self.assertNotIn(4, [i["row"] for i in skipped["issues"]])
        noskip = ic.validate_required(self.ws, 3, 0, cols)
        self.assertIn(4, [i["row"] for i in noskip["issues"]])
        self.assertEqual(noskip["data_rows"], 7)

    def test_no_required_fields_no_issue(self):
        res = ic.validate_required(self.ws, 3, 1, [])
        self.assertEqual((res["issue_count"], res["issue_rows"]), (0, 0))
        self.assertEqual(res["data_rows"], 6)

    def test_filter_valid_rows_excludes_all_issue_rows(self):
        rows = [{"row": 4}, {"row": 5}, {"row": 6}, {"row": 8}]
        issues = [{"row": 5}, {"row": 6}, {"row": 6}]
        kept, excluded = ic.filter_valid_rows(rows, issues)
        self.assertEqual([r["row"] for r in kept], [4, 8])
        self.assertEqual(excluded, {5, 6})

    def test_both_codes_empty_row_still_visible(self):
        # 主读取会跳过第 10 行；校验阶段勾选财政编号时仍要列出它的行号
        rows, _meta = read_any_sheet(self.path)
        self.assertNotIn(10, [r["row"] for r in rows])
        res = ic.validate_required(self.ws, 3, 1, self.columns(["财政编号"]))
        self.assertEqual([i["row"] for i in res["issues"]], [10])


class ImportCheckCsvTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="import_check_csv_")
        self.path = os.path.join(self.tmp, "盘点.csv")
        build_csv(self.path)
        self.ws = ic.open_sheets(self.path)[0]

    def test_csv_preview_header_and_validation(self):
        self.assertEqual(self.ws.title, "盘点")
        self.assertEqual(ic.guess_header_row(self.ws), 1)
        self.assertEqual([c["label"] for c in ic.header_columns(self.ws, 1)],
                         ["资产名称", "资产编号"])
        res = ic.validate_required(self.ws, 1, 0,
                                   ic.header_columns(self.ws, 1)[:1])
        self.assertEqual([i["row"] for i in res["issues"]], [3])
        self.assertEqual(res["data_rows"], 3)

    def test_gbk_csv(self):
        path = os.path.join(self.tmp, "gbk.csv")
        with open(path, "w", encoding="gbk", newline="") as f:
            f.write("资产名称,资产编号\n打印机E,Z201\n")
        ws = ic.open_sheets(path)[0]
        self.assertEqual(ic.header_columns(ws, 1)[0]["label"], "资产名称")
        self.assertEqual(ic.validate_required(ws, 1, 0, [])["data_rows"], 1)

    def test_export_csv_as_issue_workbook(self):
        from openpyxl import load_workbook
        out = os.path.join(self.tmp, "CSV问题数据.xlsx")
        summary = ic.validate_required(
            self.ws, 1, 0, ic.header_columns(self.ws, 1)[:1])
        count = ic.export_issue_workbook(
            out, self.path, self.ws.title, 1, summary["issues"], summary,
            ["资产名称"])
        self.assertEqual(count, 1)
        wb = load_workbook(out, read_only=True)
        try:
            self.assertEqual(wb.sheetnames, ["问题数据说明", "盘点"])
            rows = list(wb["盘点"].iter_rows(values_only=True))
        finally:
            wb.close()
        self.assertEqual(rows[0][:3],
                         ("原始 Excel 行号", "资产名称", "资产编号"))
        self.assertEqual(rows[1][0], 3)
        self.assertEqual(rows[1][1], None)


class DuplicateHeaderTest(unittest.TestCase):
    def test_duplicate_labels_get_suffix(self):
        from openpyxl import Workbook
        path = os.path.join(tempfile.mkdtemp(prefix="import_check_dup_"),
                            "dup.xlsx")
        wb = Workbook()
        ws = wb.active
        ws.append(["备注", "备注", "资产编号"])
        ws.append(["甲", "", "Z1"])
        wb.save(path)
        sheets = ic.open_sheets(path)
        labels = [c["label"] for c in ic.header_columns(sheets[0], 1)]
        self.assertEqual(labels, ["备注", "备注#2", "资产编号"])


class WideSheetTest(unittest.TestCase):
    """表尾散落单元格把 max_column 撑大时，预览限宽、校验只读表头列。"""

    def test_preview_capped_and_validation_ignores_far_columns(self):
        from openpyxl import Workbook
        path = os.path.join(tempfile.mkdtemp(prefix="import_check_wide_"),
                            "wide.xlsx")
        wb = Workbook()
        ws = wb.active
        ws.append(["资产名称", "资产编号"])
        ws.cell(row=1, column=300, value="表尾杂项")
        for i in range(1, 201):
            ws.append([f"设备{i}", f"Z{i:03d}"])
        ws.cell(row=2, column=300, value="孤立备注")
        wb.save(path)

        sheet = ic.open_sheets(path)[0]
        grid = ic.preview_grid(sheet)
        self.assertTrue(grid["clipped"])
        self.assertEqual(grid["max_column"], ic.MAX_PREVIEW_COLUMNS)
        res = ic.validate_required(sheet, 1, 0, ic.header_columns(sheet, 1))
        self.assertEqual(res["data_rows"], 200)
        self.assertEqual(res["issue_count"], 0)


class IssuePagingExportTest(unittest.TestCase):
    """问题数据分页和导出都要保留原 Excel 行号。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="import_issue_export_")
        self.issues = [
            {"row": 15, "field": "资产编号", "value": "",
             "reason": ic.REASON_EMPTY},
            {"row": 28, "field": "财政编号", "value": "",
             "reason": ic.REASON_EMPTY},
            {"row": 42, "field": "使用部门", "value": "",
             "reason": ic.REASON_EMPTY},
        ]

    def test_paginate_issues_boundaries_and_all(self):
        first = ic.paginate_issues(self.issues, 1, 2)
        self.assertEqual([it["row"] for it in first["items"]], [15, 28])
        self.assertEqual((first["page"], first["pages"]), (1, 2))
        second = ic.paginate_issues(self.issues, 99, 2)
        self.assertEqual([it["row"] for it in second["items"]], [42])
        self.assertEqual((second["page"], second["pages"]), (2, 2))
        all_items = ic.paginate_issues(self.issues, 8, "全部")
        self.assertEqual([it["row"] for it in all_items["items"]], [15, 28, 42])
        self.assertEqual((all_items["page"], all_items["pages"]), (1, 1))
        self.assertEqual(ic.paginate_issues([], 1, 100)["items"], [])

    def test_issue_page_sizes_match_preview(self):
        self.assertEqual(ic.ISSUE_PAGE_SIZES, ic.PREVIEW_PAGE_SIZES)

    def test_export_workbook_keeps_original_columns_and_row_numbers(self):
        from openpyxl import load_workbook
        source = os.path.join(self.tmp, "原表.xlsx")
        build_xlsx(source)
        sheets = ic.open_sheets(source)
        ws = sheets[0]
        checked = [c for c in ic.header_columns(ws, 3)
                   if c["label"] in ("资产名称", "使用部门")]
        summary = ic.validate_required(ws, 3, 1, checked)
        path = os.path.join(self.tmp, "问题数据.xlsx")
        count = ic.export_issue_workbook(
            path, source, "资产台账", 3, summary["issues"], summary,
            [c["label"] for c in checked])
        self.assertEqual(count, 4)
        self.assertTrue(os.path.isfile(path))
        wb = load_workbook(path)
        try:
            self.assertEqual(wb.sheetnames,
                             ["问题数据说明", "资产台账"])
            desc = list(wb["问题数据说明"].iter_rows(values_only=True))
            self.assertIn("问题数据导出说明", desc[0])
            self.assertTrue(any(row[0] == "原始文件" for row in desc))
            self.assertTrue(any(row[0] == "异常标记" for row in desc))
            ws = wb["资产台账"]
            rows = list(ws.iter_rows(values_only=True))
            highlighted = {
                cell.coordinate: cell.fill.fgColor.rgb
                for row in ws.iter_rows(min_row=4)
                for cell in row
                if cell.fill.fill_type == "solid"
            }
        finally:
            wb.close()
        self.assertEqual(rows[2][:5], (
            "原始 Excel 行号", "资产名称", "财政编号", "资产编号", "使用部门"))
        self.assertEqual([row[0] for row in rows[3:]], [6, 7, 8, 11])
        self.assertEqual(rows[3][2], "C002")
        self.assertNotIn("打印机A", [row[1] for row in rows[3:]])
        self.assertEqual(
            set(highlighted),
            {"B4", "E5", "B6", "E6", "B7"})
        self.assertTrue(all(str(color).endswith(ic.ISSUE_FILL_COLOR)
                            for color in highlighted.values()))

    def test_export_workbook_rejects_non_xlsx(self):
        with self.assertRaises(ValueError):
            ic.export_issue_workbook(
                os.path.join(self.tmp, "问题数据.csv"),
                os.path.join(self.tmp, "原表.xlsx"), "资产台账", 3,
                self.issues)


if __name__ == "__main__":
    unittest.main()
