# -*- coding: utf-8 -*-
"""模板预览工具栏：自动排版完整文字 + 前进/撤回紧凑图标（无文字）。

运行：
    python -m unittest discover -s tests -v
无图形环境时自动跳过。
"""
from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import label_template as lt                                      # noqa: E402


class TestToolbarLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        from tkinter import font as tkfont

        try:
            cls.root = tk.Tk()
            cls.root.withdraw()
        except Exception as exc:                    # 无显示器 / 无 Tk
            raise unittest.SkipTest(f"无图形环境: {exc}")
        cls.tk = tk
        cls.tkfont = tkfont
        import ui_theme
        ui_theme.apply_theme(cls.root)
        from template_dialog import LabelTemplateDialog
        cfg = lt.default_config()
        try:
            cls.dialog = LabelTemplateDialog(
                cls.root, cfg, cfg["active_template_id"])
        except Exception as exc:
            cls.root.destroy()
            raise unittest.SkipTest(f"模板窗口不可用: {exc}")
        cls.dialog.update()

    @classmethod
    def tearDownClass(cls):
        try:
            if cls.dialog.winfo_exists():
                cls.dialog.destroy()
        finally:
            cls.root.destroy()

    # -- 自动排版：完整中文，不截断 --
    def test_auto_layout_button_keeps_full_text(self):
        button = self.dialog.btn_auto_layout
        self.assertEqual(button.cget("text"), "自动排版")
        font = self.tkfont.Font(root=self.root, font=button._font)
        need = font.measure("自动排版")
        self.assertGreaterEqual(int(button.cget("width")), need + 8,
                                "按钮宽度不足以容纳「自动排版」全文")
        # 网格固定列宽同样不能小于文字宽度
        column = self.dialog.btn_auto_layout.master.grid_columnconfigure(0)
        self.assertGreaterEqual(int(column["minsize"]), need + 8)

    def test_auto_layout_button_shows_full_text_pixels(self):
        """实际布局宽度必须放得下四个汉字（防被右侧按钮挤压）。"""
        button = self.dialog.btn_auto_layout
        self.dialog.update_idletasks()
        self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
        font = self.tkfont.Font(root=self.root, font=button._font)
        self.assertGreaterEqual(button.winfo_width(), font.measure("自动排版"))

    # -- 前进 / 撤回：纯图标，无文字 --
    def test_undo_redo_are_text_free_icons(self):
        for name, glyph in (("btn_undo", "undo"), ("btn_redo", "redo")):
            button = getattr(self.dialog, name)
            self.assertEqual(button.cget("text"), "")
            self.assertEqual(button._glyph, glyph)
            texts = [item for item in button.find_all()
                     if button.type(item) == "text"]
            self.assertEqual(texts, [], f"{name} 不应绘制文字")

    def test_icon_buttons_are_compact_30px(self):
        for name in ("btn_undo", "btn_redo"):
            button = getattr(self.dialog, name)
            self.assertEqual(int(button.cget("width")), 30)
            self.assertEqual(int(button.cget("height")), 30)
            self.assertEqual(button.winfo_reqwidth(), 30)
            self.assertEqual(button.winfo_reqheight(), 30)

    def test_icon_buttons_do_not_overlap_auto_layout(self):
        self.dialog.update_idletasks()
        auto = self.dialog.btn_auto_layout
        auto_right = auto.winfo_x() + auto.winfo_width()
        for name in ("btn_redo", "btn_undo"):
            button = getattr(self.dialog, name)
            self.assertGreaterEqual(button.winfo_x(), auto_right,
                                    f"{name} 压到了自动排版按钮")
            self.assertLessEqual(
                button.winfo_x() + button.winfo_width(),
                auto.master.winfo_reqwidth())

    # -- 行为不变 --
    def test_undo_redo_commands_and_disabled_state(self):
        dialog = self.dialog
        dialog._undo_stack.clear()
        dialog._redo_stack.clear()
        dialog._update_history_buttons()
        self.assertEqual(dialog.btn_undo.cget("state"), "disabled")
        self.assertEqual(dialog.btn_redo.cget("state"), "disabled")

        dialog._undo_stack.append(dialog._history_snapshot())
        dialog._redo_stack.append(dialog._history_snapshot())
        dialog._update_history_buttons()
        self.assertEqual(dialog.btn_undo.cget("state"), "normal")
        self.assertEqual(dialog.btn_redo.cget("state"), "normal")

        calls = []
        undo_cmd = dialog.btn_undo.cget("command")
        redo_cmd = dialog.btn_redo.cget("command")
        dialog.btn_undo.configure(command=lambda: calls.append("undo"))
        dialog.btn_redo.configure(command=lambda: calls.append("redo"))
        try:
            dialog.btn_undo.invoke()
            dialog.btn_redo.invoke()
        finally:
            dialog.btn_undo.configure(command=undo_cmd)
            dialog.btn_redo.configure(command=redo_cmd)
        self.assertEqual(calls, ["undo", "redo"])

    def test_tooltips_name_keyboard_shortcuts(self):
        self.assertEqual(self.dialog.btn_undo._hover_tip.text,
                         "撤回上一步（Ctrl+Z）")
        self.assertEqual(self.dialog.btn_redo._hover_tip.text,
                         "恢复下一步（Ctrl+Y）")

    def test_zoom_row_still_has_four_controls(self):
        texts = []

        def walk(widget):
            for child in widget.winfo_children():
                try:
                    value = str(child.cget("text"))
                except Exception:
                    value = ""
                if value:
                    texts.append(value)
                walk(child)

        walk(self.dialog.preview_frame)
        for expected in ("−", "+", "恢复", "自动排版"):
            self.assertIn(expected, texts)


if __name__ == "__main__":
    unittest.main()
