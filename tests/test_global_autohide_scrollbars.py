# -*- coding: utf-8 -*-
"""所有现有滚动条默认隐藏、鼠标进入目标区域才显示的全局回归。

分三层：
- ``AutoHideScrollbarBinder`` 组件：无 / 纵 / 横 / 双溢出、移出延迟、移到
  滚动条上不消失、全局唯一活动目标、隐藏后不占布局；
- 真实 GUI：模板设置、二维码内容页、冻结表格、导入校验、版式审核；
- 真实鼠标：用 ctypes 调 Windows ``SetCursorPos`` 逐步移动指针，再用
  ``winfo_pointerxy`` 复核，而不是只调用 ``notify_enter`` / ``notify_leave``。

无图形环境或非 Windows 时自动跳过鼠标相关用例。
"""
from __future__ import annotations

import ctypes
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-app"))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))

import tkinter as tk                                          # noqa: E402
from tkinter import ttk                                       # noqa: E402

import ui_theme                                               # noqa: E402
import ui_controls                                            # noqa: E402

DEMO = os.path.join(ROOT, "demo", "asset-label-demo.xlsx")


# --------------------------------------------------------------- 工具 ----
def pump(widget, rounds=8, delay=0.012):
    for _ in range(rounds):
        try:
            widget.update_idletasks()
            widget.update()
        except tk.TclError:
            return
        time.sleep(delay)


def _set_cursor(x, y) -> bool:
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.user32.SetCursorPos(int(x), int(y)))
    except (AttributeError, OSError):
        return False


def pointer_now(widget):
    try:
        return widget.winfo_pointerxy()
    except tk.TclError:
        return (-1, -1)


def glide_pointer(widget, x, y, steps=22, delay=0.008):
    """把真实鼠标逐步移到 (x, y)。

    Windows 的 ``SetCursorPos`` 不会单独产生 WM_MOUSEMOVE，Tk 也就不会生成
    Enter；分步移动才能让指针真正「穿过」窗口边界。
    """
    sx, sy = pointer_now(widget)
    for i in range(1, steps + 1):
        px = int(round(sx + (x - sx) * i / steps))
        py = int(round(sy + (y - sy) * i / steps))
        _set_cursor(px, py)
        try:
            widget.update()
        except tk.TclError:
            return False
        time.sleep(delay)
    _set_cursor(x, y)
    pump(widget, 4, 0.01)
    return True


def park_pointer(widget):
    """把指针停到屏幕右下角，远离所有窗口。"""
    try:
        width = widget.winfo_screenwidth()
        height = widget.winfo_screenheight()
    except tk.TclError:
        return
    glide_pointer(widget, width - 4, height - 4, steps=18, delay=0.006)
    pump(widget, 8, 0.02)


def hover(widget, dx=0.5, dy=0.5):
    """把真实指针移到控件内相对位置，并复核确实到位。"""
    try:
        # 完整测试套件中可能刚关闭过其他窗口，先抬升当前窗口，
        # 避免真实鼠标坐标被尚未退出的顶层窗口遮住。
        top = widget.winfo_toplevel()
        top.attributes("-topmost", True)
        top.lift()
        top.focus_force()
        widget.update_idletasks()
        x = widget.winfo_rootx() + max(2, int(widget.winfo_width() * dx))
        y = widget.winfo_rooty() + max(2, int(widget.winfo_height() * dy))
    except tk.TclError:
        return False
    glide_pointer(widget, x, y)
    pump(widget, 4, 0.015)
    px, py = pointer_now(widget)
    return abs(px - x) <= 4 and abs(py - y) <= 4


def bar_shown(binder):
    try:
        return bool(binder.visible and binder.bar.winfo_ismapped())
    except tk.TclError:
        return False


def assert_bar_inside(test, binder):
    """滚动条必须覆盖在目标右 / 下边缘，且不出界。"""
    bar = binder.bar
    anchor = binder.anchor
    test.assertTrue(bar.winfo_ismapped(), "滚动条应已显示")
    test.assertGreaterEqual(bar.winfo_rootx(), anchor.winfo_rootx() - 1)
    test.assertLessEqual(
        bar.winfo_rootx() + bar.winfo_width(),
        anchor.winfo_rootx() + anchor.winfo_width() + 1)
    test.assertGreaterEqual(bar.winfo_rooty(), anchor.winfo_rooty() - 1)
    test.assertLessEqual(
        bar.winfo_rooty() + bar.winfo_height(),
        anchor.winfo_rooty() + anchor.winfo_height() + 1)


# ------------------------------------------------- 组件级：binder 行为 ----
class TestAutoHideScrollbarBinder(unittest.TestCase):
    """不依赖真实鼠标的确定性用例：覆盖各种溢出与显隐组合。"""

    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
            cls.root.geometry("420x300+80+80")
            cls.root.tk.call("tk", "scaling", 1.0)
        except tk.TclError as exc:
            raise unittest.SkipTest(f"无图形环境: {exc}")
        ui_theme.apply_theme(cls.root)
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except tk.TclError:
            pass

    def setUp(self):
        self.host = tk.Frame(self.root, width=360, height=240,
                             background=ui_theme.SURFACE)
        self.host.pack()
        self.host.pack_propagate(False)
        self.canvas = tk.Canvas(self.host, background=ui_theme.SUNKEN,
                                highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.bars = []
        self.binders = []
        self.root.update()

    def tearDown(self):
        for binder in self.binders:
            binder._on_destroy()
        for bar in self.bars:
            try:
                bar.destroy()
            except tk.TclError:
                pass
        try:
            self.host.destroy()
        except tk.TclError:
            pass
        pump(self.root, 2)

    def _bind(self, orient, hide_delay=0):
        bar = ttk.Scrollbar(self.host, orient=orient)
        # 先按老写法 pack 进布局，binder 必须把它摘掉且不占空间。
        bar.pack(side="right", fill="y")
        command = self.canvas.yview if orient == "vertical" else self.canvas.xview
        bar.configure(command=command)
        if orient == "vertical":
            self.canvas.configure(yscrollcommand=bar.set)
        else:
            self.canvas.configure(xscrollcommand=bar.set)
        self.bars.append(bar)
        binder = ui_controls.AutoHideScrollbarBinder(
            self.canvas, bar, hide_delay=hide_delay)
        self.binders.append(binder)
        return bar, binder

    def _region(self, width, height):
        self.canvas.configure(scrollregion=(0, 0, width, height))
        pump(self.root, 3)
        for binder in self.binders:
            binder.refresh()
        pump(self.root, 2)

    # 1) 无溢出：不显示、不能滚、滚动位置归零 --
    def test_no_overflow_hides_and_cannot_scroll(self):
        bar, binder = self._bind("vertical")
        self._region(120, 80)
        self.assertFalse(binder.needs_scroll)
        binder.pointer_probe = lambda: True
        binder.notify_enter()
        pump(self.root, 3)
        self.assertFalse(bar_shown(binder))
        self.assertFalse(bar.winfo_manager(), "滚动条不能留在 pack 布局里")
        self.canvas.yview_scroll(3, "units")
        self.assertEqual(self.canvas.yview(), (0.0, 1.0))

    # 2) 纵向溢出：进入显示、离开隐藏 --
    def test_vertical_overflow_hover_show_leave_hide(self):
        bar, binder = self._bind("vertical")
        self._region(120, 900)
        self.assertTrue(binder.needs_scroll)
        self.assertFalse(bar_shown(binder), "默认必须隐藏")

        binder.pointer_probe = lambda: True
        binder.notify_enter()
        pump(self.root, 4)
        self.assertTrue(bar_shown(binder))
        assert_bar_inside(self, binder)
        self.canvas.yview_moveto(1.0)
        self.assertGreaterEqual(self.canvas.yview()[1], 0.999)

        binder.pointer_probe = lambda: False
        binder.notify_leave()
        pump(self.root, 10, 0.02)
        self.assertFalse(bar_shown(binder))

    # 3) 横向溢出：只出现横条，xview 可用 --
    def test_horizontal_overflow_only_shows_horizontal(self):
        vbar, vbinder = self._bind("vertical")
        hbar, hbinder = self._bind("horizontal")
        self._region(1200, 80)
        self.assertFalse(vbinder.needs_scroll)
        self.assertTrue(hbinder.needs_scroll)

        hbinder.pointer_probe = lambda: True
        hbinder.notify_enter()
        pump(self.root, 4)
        self.assertTrue(bar_shown(hbinder))
        self.assertFalse(bar_shown(vbinder))
        self.canvas.xview_moveto(1.0)
        self.assertGreaterEqual(self.canvas.xview()[1], 0.999)

    # 4) 双溢出：两个方向同时显示，且不互相压住角落 --
    def test_both_directions_show_and_do_not_overlap_corner(self):
        vbar, vbinder = self._bind("vertical")
        hbar, hbinder = self._bind("horizontal")
        self._region(1200, 900)
        self.assertTrue(vbinder.needs_scroll)
        self.assertTrue(hbinder.needs_scroll)

        vbinder.pointer_probe = lambda: True
        hbinder.pointer_probe = lambda: True
        vbinder.notify_enter()
        hbinder.notify_enter()
        pump(self.root, 4)
        self.assertTrue(bar_shown(vbinder) and bar_shown(hbinder))
        assert_bar_inside(self, vbinder)
        assert_bar_inside(self, hbinder)
        self.assertEqual(ui_controls.active_bar_targets(), [self.canvas],
                         "同一目标的横竖条只算一个活动目标")
        self.assertLessEqual(
            vbar.winfo_rooty() + vbar.winfo_height(),
            hbar.winfo_rooty() + 1,
            "竖条底边不应压到横条")
        self.assertLessEqual(
            hbar.winfo_rootx() + hbar.winfo_width(),
            vbar.winfo_rootx() + 1,
            "横条右边不应压到竖条")

    # 5) 移出延迟约 100~200ms，期间仍可操作 --
    def test_leave_delay_keeps_bar_visible_briefly(self):
        _bar, binder = self._bind("vertical", hide_delay=160)
        self._region(120, 900)
        self.assertEqual(binder.hide_delay, 160)
        binder.pointer_probe = lambda: True
        binder.notify_enter()
        pump(self.root, 3)
        self.assertTrue(bar_shown(binder))

        binder.pointer_probe = lambda: False
        binder.notify_leave()
        pump(self.root, 3, 0.02)          # 约 60ms
        self.assertTrue(bar_shown(binder), "延迟未到前不能立刻消失")
        pump(self.root, 12, 0.02)         # 再等 240ms
        self.assertFalse(bar_shown(binder))

    # 6) 指针移到滚动条上：不消失 --
    def test_pointer_on_bar_keeps_it_visible(self):
        _bar, binder = self._bind("vertical", hide_delay=0)
        self._region(200, 600)
        binder.pointer_probe = lambda: True
        binder.notify_enter()
        pump(self.root, 3)
        self.assertTrue(bar_shown(binder))
        binder.notify_leave()
        pump(self.root, 12, 0.02)
        self.assertTrue(bar_shown(binder), "指针在滚动条上时不允许隐藏")

    # 6b) 没有 Leave 的合成 Enter：延迟复核真实指针，不能一直挂着 --
    def test_visible_bar_rechecks_pointer_without_leave(self):
        _bar, binder = self._bind("vertical", hide_delay=120)
        self._region(200, 600)
        binder.pointer_probe = lambda: True
        binder.notify_enter()
        pump(self.root, 3)
        self.assertTrue(bar_shown(binder))

        # 模拟「布局变化合成的 Enter」：没有发出 Leave，但指针其实已不在目标上。
        binder.pointer_probe = lambda: False
        pump(self.root, 12, 0.02)
        self.assertFalse(bar_shown(binder),
                         "指针不在目标上时必须在延迟后自动收起")

    # 7) 全局只允许一个目标显示；同一目标的横竖条可同时显示 --
    def test_only_one_target_active(self):
        other_host = tk.Frame(self.root, width=360, height=240,
                              background=ui_theme.SURFACE)
        other_host.pack()
        other_host.pack_propagate(False)
        other_canvas = tk.Canvas(other_host, background=ui_theme.SUNKEN,
                                 highlightthickness=0)
        other_canvas.pack(fill="both", expand=True)
        other_bar = ttk.Scrollbar(other_host, orient="vertical")
        other_bar.configure(command=other_canvas.yview)
        other_canvas.configure(yscrollcommand=other_bar.set)
        other_canvas.configure(scrollregion=(0, 0, 100, 900))
        other = ui_controls.AutoHideScrollbarBinder(
            other_canvas, other_bar, hide_delay=0)
        pump(self.root, 4)
        other.refresh()
        try:
            _bar, first = self._bind("vertical")
            self._region(100, 900)
            first.pointer_probe = lambda: True
            other.pointer_probe = lambda: True
            first.notify_enter()
            pump(self.root, 3)
            self.assertTrue(bar_shown(first))

            other.notify_enter()
            pump(self.root, 4)
            self.assertTrue(bar_shown(other))
            self.assertFalse(bar_shown(first),
                             "后激活的目标必须收起前一个目标的滚动条")
            self.assertEqual(ui_controls.active_bar_targets(), [other_canvas])
        finally:
            other._on_destroy()
            other_host.destroy()
            pump(self.root, 2)

    # 8) 内容缩小后回收滚动条并把位置归零 --
    def test_overflow_removed_resets_scroll_and_hides(self):
        bar, binder = self._bind("vertical", hide_delay=0)
        self._region(120, 900)
        binder.pointer_probe = lambda: True
        binder.notify_enter()
        self.canvas.yview_moveto(1.0)
        pump(self.root, 3)
        self.assertTrue(bar_shown(binder))

        self._region(120, 60)
        pump(self.root, 4)
        self.assertFalse(binder.needs_scroll)
        self.assertFalse(bar_shown(binder))
        self.assertEqual(self.canvas.yview()[0], 0.0)
        self.assertFalse(bar.winfo_ismapped(), "旧滚动条不能留在界面上")

    # 9) 原 command / yscrollcommand 不被替换 --
    def test_original_scroll_commands_are_preserved(self):
        bar, binder = self._bind("vertical")
        self._region(120, 900)
        command = str(bar.cget("command"))
        self.assertIn("yview", command)
        # 直接执行滚动条原来的 command（等价于拖到最底），画布必须真的滚动。
        bar.tk.call(command, "moveto", "1.0")
        pump(self.root, 3)
        self.assertGreaterEqual(self.canvas.yview()[1], 0.999)

        # 反向：画布滚动后仍通过原 yscrollcommand 回填滚动条位置。
        self.canvas.yview_moveto(0.0)
        pump(self.root, 3)
        first, last = bar.get()
        self.assertLess(first, 0.01)
        self.assertGreater(last, 0.05, "yscrollcommand 没有回填滚动条")
        binder.refresh()


# ------------------------------------- 真实鼠标：模板设置 / 二维码页 ----
class _MouseCase(unittest.TestCase):
    """公共的鼠标能力检查与清理。"""

    @classmethod
    def setUpClass(cls):
        if sys.platform != "win32":
            raise unittest.SkipTest("真实鼠标用例只在 Windows 运行")
        # 不同 GUI 测试类会依次创建/销毁 Tk 根窗口；先清掉上组残留的
        # 全局滚动条登记，避免悬停归属被已销毁窗口影响。
        ui_controls.reset_autohide_state()
        cls._saved_pointer = None

    def setUp(self):
        try:
            self._saved_pointer = pointer_now(self.root)
        except AttributeError:
            pass

    def tearDown(self):
        if self._saved_pointer and self._saved_pointer[0] > 0:
            _set_cursor(*self._saved_pointer)

    def require_mouse(self):
        if not _set_cursor(pointer_now(self.root)[0], pointer_now(self.root)[1]):
            self.skipTest("当前环境无法移动真实鼠标")


class TestTemplateDialogBars(_MouseCase):
    """模板设置 1080x760：预览、字段列表、二维码列表全部默认隐藏。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        try:
            cls.root = tk.Tk()
            cls.root.geometry("260x140+0+0")
            cls.root.tk.call("tk", "scaling", 1.0)
        except tk.TclError as exc:
            raise unittest.SkipTest(f"无图形环境: {exc}")
        ui_theme.apply_theme(cls.root)
        import label_template as lt
        from template_dialog import LabelTemplateDialog
        cfg = lt.default_config()
        cls.dialog = LabelTemplateDialog(
            cls.root, cfg, cfg["active_template_id"])
        cls.dialog.geometry("1080x760+80+60")
        cls.dialog.lift()
        cls.dialog.attributes("-topmost", True)
        pump(cls.dialog, 24, 0.02)

    @classmethod
    def tearDownClass(cls):
        try:
            if cls.dialog.winfo_exists():
                cls.dialog.destroy()
        finally:
            try:
                cls.root.destroy()
            except tk.TclError:
                pass

    def setUp(self):
        super().setUp()
        self.require_mouse()

    def test_preview_and_field_list_bar_visibility_follow_mouse(self):
        dialog = self.dialog
        dialog.nb.select(1)                  # 字段与字号：预览 + 字段列表
        pump(dialog, 12, 0.02)
        for _ in range(4):                   # 放大到 300%，确保双向都溢出
            dialog._change_preview_zoom(1)
        pump(dialog, 14, 0.02)
        for binder in dialog._preview_scrollbars:
            binder.refresh()
        preview_v, preview_h = dialog._preview_scrollbars
        self.assertTrue(preview_v.needs_scroll, "300% 时预览应纵向溢出")
        self.assertTrue(preview_h.needs_scroll, "300% 时预览应横向溢出")

        # 字段列表补足行数，制造真实的纵向溢出
        for i in range(40):
            dialog.field_list.insert("end", f"扩展字段 {i}")
        dialog._field_list_scrollbar.refresh()
        pump(dialog, 4)
        self.assertTrue(dialog._field_list_scrollbar.needs_scroll)

        park_pointer(dialog)
        self.assertFalse(preview_v.visible)
        self.assertFalse(preview_h.visible)
        self.assertFalse(dialog._field_list_scrollbar.visible)
        self.assertFalse(dialog._qr_content_scrollbar.visible)

        # 指针进入预览：只出现预览需要的方向
        self.assertTrue(hover(dialog.preview_canvas, 0.5, 0.5),
                        "真实鼠标未能进入预览画布")
        pump(dialog, 6, 0.02)
        self.assertTrue(bar_shown(preview_v), "进入预览后应显示竖条")
        self.assertTrue(bar_shown(preview_h), "进入预览后应显示横条")
        self.assertFalse(bar_shown(dialog._field_list_scrollbar),
                         "指针在预览上时字段列表条不能同时显示")

        # 指针移到字段列表：预览条收起，只留字段列表条
        self.assertTrue(hover(dialog.field_list, 0.5, 0.4),
                        "真实鼠标未能进入字段列表")
        pump(dialog, 16, 0.02)
        self.assertTrue(bar_shown(dialog._field_list_scrollbar))
        self.assertFalse(preview_v.visible, "离开预览后竖条应隐藏")
        self.assertFalse(preview_h.visible, "离开预览后横条应隐藏")

        # 再移出窗口：全部隐藏
        park_pointer(dialog)
        pump(dialog, 8, 0.02)
        self.assertFalse(preview_v.visible)
        self.assertFalse(preview_h.visible)
        self.assertFalse(dialog._field_list_scrollbar.visible)

    def test_qr_page_outer_and_preview_bars_are_mutually_exclusive(self):
        dialog = self.dialog
        dialog.nb.select(3)                  # 二维码内容
        pump(dialog, 14, 0.02)
        scroll = dialog._tab_scrolls["二维码内容"]
        scroll.hide_delay = 120
        scroll.refresh()
        self.assertTrue(scroll.needs_horizontal,
                        "二维码内容页在 1080 宽下应横向溢出")
        for _ in range(4):
            dialog._change_preview_zoom(1)
        pump(dialog, 12, 0.02)
        preview_v, preview_h = dialog._preview_scrollbars
        preview_v.refresh()
        preview_h.refresh()

        park_pointer(dialog)
        self.assertFalse(scroll.bars_visible)
        self.assertFalse(dialog._qr_content_scrollbar.visible)
        self.assertFalse(dialog._qr_scan_scrollbar.visible)

        # 指针在页签正文（左上空白处）：只允许外层页签滚动条
        tab = dialog.nb.nametowidget(dialog.nb.tabs()[3])
        self.assertTrue(hover(tab, 0.06, 0.10), "真实鼠标未能进入二维码页")
        pump(dialog, 16, 0.02)
        self.assertTrue(scroll.bars_visible, "页签正文应显示外层滚动条")
        self.assertFalse(preview_v.visible)
        self.assertFalse(preview_h.visible)
        self.assertFalse(dialog._qr_content_scrollbar.visible,
                         "二维码列表无溢出时不能因为鼠标在页内就显示")
        self.assertFalse(dialog._qr_scan_scrollbar.visible,
                         "扫码结果无溢出时不能因为鼠标在页内就显示")

        # 指针移到右侧预览：外层收起，只留预览条
        self.assertTrue(hover(dialog.preview_canvas, 0.5, 0.5),
                        "真实鼠标未能进入预览画布")
        pump(dialog, 16, 0.02)
        self.assertTrue(bar_shown(preview_v))
        self.assertTrue(bar_shown(preview_h))
        self.assertFalse(scroll.bars_visible,
                         "指针在预览上时外层页签滚动条不能同时显示")
        self.assertFalse(dialog._qr_content_scrollbar.visible)
        self.assertFalse(dialog._qr_scan_scrollbar.visible)

        park_pointer(dialog)
        pump(dialog, 8, 0.02)
        self.assertFalse(scroll.bars_visible)
        self.assertFalse(preview_v.visible)
        self.assertFalse(preview_h.visible)


# ------------------------------------------- 真实鼠标：冻结表格 ----
class TestFrozenTreeBars(_MouseCase):
    """FrozenTreeview 的横竖条：双向溢出显示并可滚，无溢出不显示。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        try:
            cls.root = tk.Tk()
            cls.root.geometry("900x420+120+100")
            cls.root.tk.call("tk", "scaling", 1.0)
        except tk.TclError as exc:
            raise unittest.SkipTest(f"无图形环境: {exc}")
        ui_theme.apply_theme(cls.root)
        import frozen_tree as ft
        cls.ft = ft

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except tk.TclError:
            pass

    def setUp(self):
        super().setUp()
        self.require_mouse()
        self.trees = []

    def tearDown(self):
        for tree in self.trees:
            try:
                tree.destroy()
            except tk.TclError:
                pass
        pump(self.root, 2)
        super().tearDown()

    def _tree(self, rows=60, cols=7, height=6):
        columns = [self.ft.Column(f"c{i}", f"列{i}", 170)
                   for i in range(cols)]
        tree = self.ft.FrozenTreeview(self.root, columns, height=height)
        tree.pack(fill="both", expand=True)
        self.trees.append(tree)
        for i in range(rows):
            tree.insert("", "end", values=[f"{i}-{j}" for j in range(cols)])
        pump(self.root, 10)
        tree.refresh_scrollbars()
        pump(self.root, 4)
        return tree

    def test_both_bars_hidden_until_hover_then_scroll(self):
        tree = self._tree()
        tree.toggle_freeze("c0")           # 冻结区要有列，左半边才可见
        pump(self.root, 6)
        self.assertTrue(tree._vsb_binder.needs_scroll, "多行应纵向溢出")
        self.assertTrue(tree._hsb_binder.needs_scroll, "多列应横向溢出")

        park_pointer(self.root)
        pump(self.root, 6, 0.02)
        self.assertFalse(bar_shown(tree._vsb_binder))
        self.assertFalse(bar_shown(tree._hsb_binder))

        # 鼠标在冻结区（左半边）也必须能唤出滚动条
        self.assertTrue(hover(tree._left, 0.5, 0.5),
                        "真实鼠标未能进入冻结区")
        pump(self.root, 6, 0.02)
        self.assertTrue(bar_shown(tree._vsb_binder))
        self.assertTrue(bar_shown(tree._hsb_binder))

        self.assertTrue(hover(tree._right, 0.5, 0.5),
                        "真实鼠标未能进入冻结表格")
        pump(self.root, 6, 0.02)
        self.assertTrue(bar_shown(tree._vsb_binder), "进入后应显示竖条")
        self.assertTrue(bar_shown(tree._hsb_binder), "进入后应显示横条")

        # 冻结列同步：右侧滚动时左侧必须同步，且横条仍可 xview。
        self.assertEqual(tree.frozen_columns(), ("c0",))
        before = tree.yview()[0]
        tree.yview_scroll(3, "units")
        pump(self.root, 5)
        self.assertGreater(tree.yview()[0], before)
        self.assertAlmostEqual(tree._left.yview()[0], tree.yview()[0],
                               places=3,
                               msg="冻结区必须跟着右侧同步滚动")

        tree.xview_moveto(0.6)
        pump(self.root, 4)
        self.assertGreater(tree.xview()[0], 0.0, "横条应能横向滚动")

        park_pointer(self.root)
        pump(self.root, 8, 0.02)
        self.assertFalse(bar_shown(tree._vsb_binder))
        self.assertFalse(bar_shown(tree._hsb_binder))

    def test_no_overflow_has_no_bars_and_no_scroll(self):
        tree = self._tree(rows=3, cols=2, height=8)
        self.assertFalse(tree._vsb_binder.needs_scroll)
        self.assertFalse(tree._hsb_binder.needs_scroll)
        self.assertTrue(hover(tree._right, 0.5, 0.5),
                        "真实鼠标未能进入冻结表格")
        pump(self.root, 6, 0.02)
        self.assertFalse(bar_shown(tree._vsb_binder))
        self.assertFalse(bar_shown(tree._hsb_binder))
        tree.yview_scroll(3, "units")
        tree.xview("scroll", 3, "units")
        self.assertEqual(tree.yview()[0], 0.0)
        self.assertEqual(tree.xview()[0], 0.0)

    def test_freeze_and_column_width_survive_binder(self):
        tree = self._tree(rows=40, cols=7)
        tree.toggle_freeze("c0")
        pump(self.root, 6)
        self.assertEqual(tree.frozen_columns(), ("c0",))
        base = tree.display_widths()["c1"]
        tree.begin_column_drag("c1", base, 400)
        tree.drag_column(460)
        tree.end_column_drag(460)
        pump(self.root, 4)
        self.assertGreater(tree.display_widths()["c1"], base)
        self.assertTrue(tree._vsb_binder.needs_scroll)
        self.assertTrue(tree._hsb_binder.needs_scroll)


# ------------------------------- 真实鼠标：导入校验 / 版式审核 ----
class TestImportCheckDialogBar(_MouseCase):
    """导入校验窗口：必填字段画布的滚动条默认隐藏、悬停显示。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        try:
            cls.root = tk.Tk()
            cls.root.geometry("260x140+0+0")
            cls.root.tk.call("tk", "scaling", 1.0)
        except tk.TclError as exc:
            raise unittest.SkipTest(f"无图形环境: {exc}")
        ui_theme.apply_theme(cls.root)
        if not os.path.exists(DEMO):
            cls.root.destroy()
            raise unittest.SkipTest(f"缺少演示表: {DEMO}")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except tk.TclError:
            pass

    def setUp(self):
        super().setUp()
        self.require_mouse()
        import import_check as ic
        from import_dialog import ImportCheckDialog
        self.sheets = ic.open_sheets(DEMO)
        self.dialog = ImportCheckDialog(self.root, DEMO, self.sheets, {})
        self.dialog.geometry("1160x680+120+80")
        self.dialog.lift()
        self.dialog.attributes("-topmost", True)
        pump(self.dialog, 18, 0.02)
        # 多塞几行字段，制造必填字段区的纵向溢出
        for i in range(30):
            ttk.Label(self.dialog._fields_inner, text=f"扩展字段{i}").grid(
                row=200 + i, column=0, sticky="w", pady=2)
        self.dialog._cv.configure(height=80)
        pump(self.dialog, 8)
        self.dialog._fields_scrollbar.refresh()
        pump(self.dialog, 3)

    def tearDown(self):
        try:
            if self.dialog.winfo_exists():
                self.dialog.destroy()
        except tk.TclError:
            pass
        super().tearDown()

    def test_fields_canvas_bar_hidden_until_hover(self):
        binder = self.dialog._fields_scrollbar
        self.assertTrue(binder.needs_scroll, "补足字段后应纵向溢出")
        park_pointer(self.dialog)
        pump(self.dialog, 6, 0.02)
        self.assertFalse(bar_shown(binder))

        self.assertTrue(hover(self.dialog._cv, 0.5, 0.5),
                        "真实鼠标未能进入必填字段区")
        pump(self.dialog, 6, 0.02)
        self.assertTrue(bar_shown(binder))

        park_pointer(self.dialog)
        pump(self.dialog, 8, 0.02)
        self.assertFalse(bar_shown(binder))


class TestLayoutAuditDialogBar(_MouseCase):
    """版式审核窗口：问题详情 Text 的滚动条同样默认隐藏。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        try:
            cls.root = tk.Tk()
            cls.root.geometry("260x140+0+0")
            cls.root.tk.call("tk", "scaling", 1.0)
        except tk.TclError as exc:
            raise unittest.SkipTest(f"无图形环境: {exc}")
        ui_theme.apply_theme(cls.root)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except tk.TclError:
            pass

    def setUp(self):
        super().setUp()
        self.require_mouse()
        import label_template as lt
        from layout_audit_dialog import LayoutAuditDialog
        cfg = lt.default_config()
        template = next(t for t in cfg["templates"]
                        if t["id"] == cfg["active_template_id"])
        self.dialog = LayoutAuditDialog(self.root, template, [], 0)
        self.dialog.geometry("1120x760+140+80")
        self.dialog.lift()
        self.dialog.attributes("-topmost", True)
        pump(self.dialog, 18, 0.02)
        self.dialog.detail.configure(state="normal")
        self.dialog.detail.insert(
            "1.0", "\n".join(
                f"第 {i} 条：字段「资产名称」超出安全边距，需要换行或缩小字号。"
                for i in range(120)))
        self.dialog.detail.configure(state="disabled")
        pump(self.dialog, 6)
        self.dialog._detail_scrollbar.refresh()
        pump(self.dialog, 3)

    def tearDown(self):
        try:
            if self.dialog.winfo_exists():
                self.dialog.destroy()
        except tk.TclError:
            pass
        super().tearDown()

    def test_detail_bar_hidden_until_hover(self):
        binder = self.dialog._detail_scrollbar
        self.assertTrue(binder.needs_scroll, "长文本应纵向溢出")
        park_pointer(self.dialog)
        pump(self.dialog, 6, 0.02)
        self.assertFalse(bar_shown(binder))

        self.assertTrue(hover(self.dialog.detail, 0.5, 0.5),
                        "真实鼠标未能进入问题详情")
        pump(self.dialog, 6, 0.02)
        self.assertTrue(bar_shown(binder))

        park_pointer(self.dialog)
        pump(self.dialog, 8, 0.02)
        self.assertFalse(bar_shown(binder))


if __name__ == "__main__":
    unittest.main()
