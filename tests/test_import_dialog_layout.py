# -*- coding: utf-8 -*-
"""导入校验窗口的布局回归：三块内容共享窗口高度，结果表不能被挤没。

运行：
    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-app"))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))

from import_dialog import (allocate_body_heights, field_columns_for_width,  # noqa: E402
                           field_matches, initial_window_size)

DEMO = os.path.join(ROOT, "demo", "asset-label-demo.xlsx")


class TestImportDialogLayout(unittest.TestCase):
    def test_uses_available_width_instead_of_fixed_four(self):
        widths = [100] * 12
        self.assertGreater(field_columns_for_width(widths, 1000), 4)

    def test_wide_control_reduces_columns(self):
        narrow = field_columns_for_width([80] * 10, 1000)
        wide = field_columns_for_width([200] * 10, 1000)
        self.assertGreater(narrow, wide)

    def test_never_returns_zero_columns(self):
        self.assertEqual(field_columns_for_width([], 0), 1)
        self.assertEqual(field_columns_for_width([200], 10), 1)

    def test_field_search_uses_chinese_and_pinyin_prefix(self):
        self.assertTrue(field_matches("资产编号", "zcbh"))
        self.assertTrue(field_matches("资产编号", "资产"))
        self.assertTrue(field_matches("财政编号", "czbh"))
        self.assertTrue(field_matches("使用部门", ""))
        self.assertFalse(field_matches("资产编号", "glbm"))


class TestWindowSize(unittest.TestCase):
    def test_default_size_when_screen_is_large(self):
        self.assertEqual(initial_window_size(2194, 1463), (1160, 680))

    def test_height_follows_short_screen(self):
        width, height = initial_window_size(1920, 768)
        self.assertEqual(width, 1160)
        self.assertLess(height, 680)
        self.assertGreaterEqual(height, 620)

    def test_never_below_minimum(self):
        self.assertEqual(initial_window_size(800, 600), (980, 620))


class TestAllocateBodyHeights(unittest.TestCase):
    """纯逻辑：结果表先拿到保底高度，必填字段可压缩，预览拿剩下的。"""

    def test_result_keeps_floor_even_when_tight(self):
        preview, fields, result = allocate_body_heights(
            520, fields_need=143, preview_need=279,
            result_floor=247, preview_floor=159, fields_floor=113)
        self.assertEqual(result, 247)
        self.assertGreaterEqual(fields, 113)
        self.assertGreater(preview, 0)
        self.assertEqual(preview + fields + result, 520)

    def test_fields_shrink_before_result(self):
        _, fields, result = allocate_body_heights(
            460, fields_need=175, preview_need=279,
            result_floor=217, preview_floor=159, fields_floor=113)
        self.assertEqual(fields, 113)
        self.assertEqual(result, 217)

    def test_tall_window_returns_natural_heights(self):
        preview, fields, result = allocate_body_heights(
            900, fields_need=143, preview_need=279,
            result_floor=247, preview_floor=159, fields_floor=113)
        self.assertEqual(preview, 279)
        self.assertEqual(fields, 143)
        self.assertEqual(result, 478)

    def test_fields_never_eat_result_floor(self):
        """回归：空间连结果保底都不够时，必填字段区也不能把结果表挤成 0。"""
        for total in (0, 60, 200, 309, 329):
            preview, fields, result = allocate_body_heights(
                total, fields_need=334, preview_need=356,
                result_floor=329, preview_floor=236, fields_floor=190)
            self.assertGreaterEqual(min(fields, 1), 0)
            self.assertGreaterEqual(result, min(329, total),
                                    f"total={total} 结果被挤没：{result}")
            self.assertEqual(preview, 0)

    def test_allocation_is_non_negative_and_complete(self):
        cases = [(0, 0, 0, 0, 0, 0), (100, 500, 500, 300, 200, 150),
                 (521, 143, 279, 247, 159, 113), (900, 143, 279, 247, 159, 113),
                 (1500, 143, 279, 247, 159, 113)]
        for total, f_need, p_need, r_floor, p_floor, f_floor in cases:
            preview, fields, result = allocate_body_heights(
                total, f_need, p_need, r_floor, p_floor, f_floor)
            self.assertTrue(min(preview, fields, result) >= 0, (total, preview))
            self.assertEqual(preview + fields + result, max(0, total))
            self.assertGreaterEqual(result, min(r_floor, max(0, total)))


def _settle(widget, rounds=24, delay=0.02):
    for _ in range(rounds):
        widget.update()
        time.sleep(delay)


def _wait_until(widget, predicate, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        widget.update()
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


class TestImportCheckDialogWindow(unittest.TestCase):
    """真实窗口回归：1160x680 与 980x620 下结果表都能显示数据行。"""

    def setUp(self):
        try:
            import tkinter as tk
            from tkinter import ttk
            import import_check as ic
            from import_dialog import ImportCheckDialog
        except Exception as e:                     # 无显示环境（CI）直接跳过
            self.skipTest(f"Tk/界面模块不可用：{e}")
        if not os.path.exists(DEMO):
            self.skipTest(f"缺少 demo 表格：{DEMO}")
        self.tk = tk
        self.ttk = ttk
        self.ic = ic
        self.dialog_class = ImportCheckDialog
        try:
            self.root = tk.Tk()
        except Exception as e:                     # 无显示环境（CI）直接跳过
            self.skipTest(f"无法创建 Tk 根窗口：{e}")
        self.root.geometry("240x140+20+20")
        self.sheets = ic.open_sheets(DEMO)
        self.dialogs = []

    def tearDown(self):
        for dlg in self.dialogs:
            try:
                if dlg.winfo_exists():
                    dlg.destroy()
            except Exception:
                pass
        try:
            self.root.destroy()
        except Exception:
            pass

    # -- 辅助 --
    def _open(self, size):
        dlg = self.dialog_class(self.root, DEMO, self.sheets, {})
        self.dialogs.append(dlg)
        dlg.geometry(f"{size}+60+40")
        _wait_until(dlg, lambda: dlg.winfo_ismapped()
                    and dlg.winfo_height() > 300)
        _settle(dlg)
        return dlg

    def _row_height(self, dlg):
        value = self.ttk.Style(dlg).lookup("Treeview", "rowheight") or 30
        return int(float(value))

    def _assert_rows_visible(self, tree, boxes, rows, label):
        """行必须真的有可见高度：bbox 存在，且整行落在树控件可视区内。"""
        height = tree.winfo_height()
        self.assertGreaterEqual(
            height, rows * self._row_height(tree) + 34,
            f"{label}高度不足 {rows} 行：{height}px")
        for box in boxes:
            self.assertTrue(box, f"{label}没有任何可见数据行")
            self.assertGreaterEqual(box[1], 0, f"{label}行位置异常：{box}")
            self.assertLessEqual(box[1] + box[3], height,
                                 f"{label}行超出可视区：{box}，控件高 {height}px")

    def _result_row_boxes(self, dlg, count):
        """往结果表插 count 行占位数据，返回每行在滚动区的实际位置。"""
        tree = dlg.result_tree
        tree.delete(*tree.get_children())
        ids = [tree.insert("", "end", values=(str(i + 2), "字段", "（空）",
                                              "必填字段为空"))
               for i in range(count)]
        dlg.update_idletasks()
        dlg.update()
        right = tree.inner_trees()[1]
        return [right.bbox(iid) for iid in ids]

    def _preview_row_boxes(self, dlg, count):
        tree = dlg.tree
        right = tree.inner_trees()[1]
        ids = list(tree.get_children())[:count]
        return [right.bbox(iid) for iid in ids]

    # -- a) 默认尺寸 --
    def test_default_size_shows_three_result_rows(self):
        dlg = self._open("1160x680")
        row_h = self._row_height(dlg)

        boxes = self._result_row_boxes(dlg, 3)
        self.assertEqual(len(boxes), 3)
        self._assert_rows_visible(dlg.result_tree, boxes, 3, "结果表")
        self.assertGreaterEqual(dlg.result_tree.winfo_height(), 3 * row_h,
                                "结果表高度不足 3 行")

        preview_boxes = self._preview_row_boxes(dlg, 1)
        self._assert_rows_visible(dlg.tree, preview_boxes, 1, "原始数据预览")
        self.assertGreater(dlg.pf.winfo_height(), 0)

    # -- b) 最小尺寸 --
    def test_min_size_shows_two_result_rows_and_buttons(self):
        dlg = self._open("980x620")
        row_h = self._row_height(dlg)

        boxes = self._result_row_boxes(dlg, 2)
        self.assertEqual(len(boxes), 2)
        self._assert_rows_visible(dlg.result_tree, boxes, 2, "结果表")
        self.assertGreaterEqual(dlg.result_tree.winfo_height(), 2 * row_h)

        height = dlg.winfo_height()
        for name in ("btn_check", "btn_ok", "btn_valid", "btn_cancel"):
            button = getattr(dlg, name)
            self.assertTrue(button.winfo_ismapped(), f"{name} 未显示")
            self.assertGreater(button.winfo_height(), 0, f"{name} 高度为 0")
            self.assertLessEqual(button.winfo_rooty() - dlg.winfo_rooty()
                                 + button.winfo_height(), height,
                                 f"{name} 被挤出窗口")

    # -- b2) 缩放后仍然稳定 --
    def test_resize_back_restores_three_result_rows(self):
        dlg = self._open("1160x680")
        dlg.geometry("980x620+60+40")
        _settle(dlg)
        dlg.geometry("1160x680+60+40")
        _settle(dlg)
        boxes = self._result_row_boxes(dlg, 3)
        self._assert_rows_visible(dlg.result_tree, boxes, 3, "缩放后的结果表")

    # -- c) 实际校验后问题行可见 --
    def test_validation_shows_issue_rows(self):
        dlg = self._open("1160x680")
        self.assertIn("财政编号", dlg._field_vars,
                      "demo 表头应包含财政编号列")
        dlg._field_vars["财政编号"].set(True)
        dlg._start_check()
        self.assertTrue(_wait_until(dlg, lambda: not dlg._busy),
                        "校验超时未完成")

        self.assertGreater(len(dlg._result_issues), 0, "demo 表应能校验出空值")
        rows = dlg.result_tree.get_children()
        self.assertEqual(len(rows), len(dlg._result_issues))
        right = dlg.result_tree.inner_trees()[1]
        self.assertTrue(right.bbox(rows[0]), "问题行不可见")
        self.assertIn("数据行数", dlg.lbl_stats.cget("text"))
        self.assertIn("问题条数", dlg.lbl_stats.cget("text"))

    # -- d) 未校验提示 --
    def test_unvalidated_hint_is_explicit(self):
        dlg = self._open("1160x680")
        self.assertIsNone(dlg._result)
        self.assertFalse(dlg._busy)
        text = dlg.lbl_stats.cget("text")
        self.assertIn("尚未校验", text)
        self.assertIn("开始校验", text)


if __name__ == "__main__":
    unittest.main()
