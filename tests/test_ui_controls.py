# -*- coding: utf-8 -*-
"""C3 表单控件与模切按钮的界面级测试（无图形环境时自动跳过）。"""
from __future__ import annotations

import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import tkinter as tk          # noqa: E402
from tkinter import font as tkfont  # noqa: E402
from tkinter import ttk       # noqa: E402

import filter_layout as fl    # noqa: E402
import ui_controls as uc      # noqa: E402
import ui_theme               # noqa: E402


class TestReadabilityBaseline(unittest.TestCase):
    """可读性基线：字号、控件高度和标签行高必须同步提高。"""

    def test_theme_font_sizes(self):
        self.assertEqual(ui_theme.FONT_FAMILY, "微软雅黑")
        self.assertEqual(ui_theme.FONT_SMALL, ("微软雅黑", 10))
        self.assertEqual(ui_theme.FONT_BODY, ("微软雅黑", 11))
        self.assertEqual(ui_theme.FONT_HEADING, ("微软雅黑", 11, "bold"))
        self.assertEqual(ui_theme.FONT_TITLE, ("微软雅黑", 14, "bold"))
        self.assertEqual(ui_theme.FONT_BUTTON, ("微软雅黑", 11, "bold"))

    def test_control_and_button_height(self):
        self.assertEqual(uc.CONTROL_HEIGHT, 34)
        self.assertEqual(fl.CONTROL_HEIGHT_PX, uc.CONTROL_HEIGHT)
        self.assertEqual(uc.BUTTON_HEIGHT, 34)
        self.assertEqual(uc.FIELD_FONT, ("微软雅黑", 11))
        self.assertEqual(uc.BUTTON_FONT, ("微软雅黑", 11, "bold"))

    def test_cell_height_covers_label_and_control(self):
        self.assertGreaterEqual(fl.LABEL_HEIGHT_PX, 23)
        self.assertEqual(
            fl.CELL_HEIGHT_PX,
            fl.LABEL_HEIGHT_PX + fl.LABEL_CONTROL_GAP_PX
            + fl.CONTROL_HEIGHT_PX)
        self.assertGreaterEqual(fl.CELL_ROW_GAP_PX, 3)


class TestC3Controls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
            cls.root.geometry("1000x320+40+40")
        except tk.TclError as exc:                    # 无显示器 / 无 Tk
            raise unittest.SkipTest(f"无图形环境: {exc}")
        ui_theme.apply_theme(cls.root)
        cls.frame = tk.Frame(cls.root, background=ui_theme.PAPER)
        cls.frame.pack(fill="x")
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except tk.TclError:
            pass

    def _sample_fields(self):
        from app import FilterBox
        holder = tk.Frame(self.frame, background=ui_theme.PAPER)
        holder.pack(fill="x", padx=4, pady=4)
        fields = [
            uc.InputField(holder, textvariable=tk.StringVar(value="资产编号"),
                          width=180),
            uc.SelectField(holder, values=["全部", "在用"],
                           textvariable=tk.StringVar(value="全部"), width=180),
            FilterBox(holder, "", "全部", 1, lambda: None,
                      types.SimpleNamespace(_panels=[])),
            uc.DateRangeField(
                holder, vars=(tk.StringVar(value="2025-01-01"),
                              tk.StringVar(value="2025-12-31")), width=180),
        ]
        for widget in fields:
            widget.configure(width=180)
            widget.pack(side="left", padx=(0, fl.CELL_COL_GAP_PX))
        self.root.update()
        return fields

    def test_four_control_types_share_height(self):
        fields = self._sample_fields()
        heights = {widget.winfo_height() for widget in fields}
        self.assertEqual(heights, {fl.CONTROL_HEIGHT_PX})
        for widget in fields:
            widget.destroy()

    def test_four_control_types_share_width(self):
        fields = self._sample_fields()
        widths = {widget.winfo_width() for widget in fields}
        self.assertEqual(len(widths), 1, widths)
        for widget in fields:
            widget.destroy()

    def test_controls_render_text_at_11pt(self):
        fields = self._sample_fields()
        for widget in fields[:2]:
            size = tkfont.Font(root=self.root,
                               font=widget.entry.cget("font")).actual("size")
            self.assertEqual(size, 11)
        date_field = fields[3]
        size = tkfont.Font(root=self.root,
                           font=date_field.entry_from.cget("font")).actual("size")
        self.assertEqual(size, 11)
        for widget in fields:
            widget.destroy()

    def test_filter_label_row_height_fits_text(self):
        # 筛选标签按需求使用辅助字号 10pt，而不是正文 11pt。
        label = ttk.Label(self.frame, text="资产分类代码 *",
                          style="Hint.TLabel", font=ui_theme.FONT_SMALL)
        label.pack()
        self.root.update_idletasks()
        self.assertLessEqual(label.winfo_reqheight(), fl.LABEL_HEIGHT_PX)
        self.assertGreaterEqual(fl.LABEL_HEIGHT_PX,
                                tkfont.Font(root=self.root,
                                            font=ui_theme.FONT_SMALL
                                            ).metrics("linespace"))
        label.destroy()

    def test_select_keeps_combobox_event_contract(self):
        sel = uc.SelectField(self.frame, values=["全部", "在用"],
                             textvariable=tk.StringVar(value="全部"),
                             width=180)
        sel.pack()
        self.root.update()
        hits = []
        sel.bind("<<ComboboxSelected>>", lambda _e: hits.append(sel.var.get()))
        sel.configure(values=["全部", "在用", "暂存"])
        sel._choose("在用")
        self.root.update()
        self.assertEqual(sel.var.get(), "在用")
        self.assertEqual(hits, ["在用"])
        sel.destroy()

    def test_die_cut_button_invoke_and_disabled(self):
        calls = []
        button = uc.DieCutButton(self.frame, "打印全部结果",
                                 lambda: calls.append("clicked"),
                                 kind="primary")
        button.pack()
        self.root.update_idletasks()
        self.assertEqual(button.winfo_height(), uc.BUTTON_HEIGHT)
        button.invoke()
        self.assertEqual(calls, ["clicked"])
        button.configure(state="disabled")
        self.assertEqual(button.cget("state"), "disabled")
        button.invoke()
        self.assertEqual(calls, ["clicked"])
        button.destroy()

    def test_die_cut_button_grows_for_longer_text(self):
        button = uc.DieCutButton(self.frame, "审核")
        button.pack()
        self.root.update_idletasks()
        before = int(button.cget("width"))
        button.configure(text="标签样式审核（问题 12）")
        after = int(button.cget("width"))
        self.assertGreater(after, before)
        button.destroy()

    def test_select_values_configure_accepts_list(self):
        sel = uc.SelectField(self.frame, values=[], width=120)
        sel.pack()
        sel.configure(values=["全部", "信息科"])
        self.root.update_idletasks()
        self.assertEqual(sel._values, ["全部", "信息科"])
        sel.destroy()


if __name__ == "__main__":
    unittest.main()
