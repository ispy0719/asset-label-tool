# -*- coding: utf-8 -*-
"""模板页签的自动隐藏滚动条：通用组件 + 六个页签的真实 GUI 检查。

运行：
    python -m unittest discover -s tests -v
无图形环境时自动跳过。
"""
from __future__ import annotations

import os
import sys
import time
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import tkinter as tk                                          # noqa: E402
from tkinter import ttk                                       # noqa: E402

import ui_theme                                               # noqa: E402
import ui_controls                                            # noqa: E402

TABS = ("尺寸与页眉", "字段与字号", "二维码与纸张", "二维码内容",
        "Logo", "默认绑定")
QR_TAB = "二维码与纸张"
QR_CONTENT_TAB = "二维码内容"
BIND_TAB = "默认绑定"
LOGO_TAB = "Logo"


def pump(widget, rounds=5, delay=0.006):
    """跑几轮事件循环，让 after_idle 里的尺寸重算真正执行。"""
    for _ in range(rounds):
        widget.update_idletasks()
        widget.update()
        time.sleep(delay)


def wheel_event(widget, delta=-120, shift=False):
    """构造滚轮事件，避免依赖真实鼠标。"""
    return types.SimpleNamespace(
        widget=widget, delta=delta, num=None,
        state=0x0001 if shift else 0)


class TestAutoHideScrollFrame(unittest.TestCase):
    """组件级：溢出才可滚，滚条悬停才出现，离开延迟隐藏。"""

    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
            cls.root.geometry("380x240+40+40")
            cls.root.tk.call("tk", "scaling", 1.0)
        except tk.TclError as exc:
            raise unittest.SkipTest(f"无图形环境: {exc}")
        ui_theme.apply_theme(cls.root)
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.scroll = None

    def tearDown(self):
        if self.scroll is not None:
            self.scroll.destroy()
            pump(self.root, 2)

    def _build(self, width, height, hide_delay=0):
        """在 380x240 的视口里放一块固定尺寸内容。"""
        self.scroll = ui_controls.AutoHideScrollFrame(
            self.root, hide_delay=hide_delay)
        self.scroll.pack(fill="both", expand=True)
        box = tk.Frame(self.scroll.content, width=width, height=height,
                       background=ui_theme.SURFACE)
        box.pack()
        pump(self.root, 4)
        self.scroll.refresh()
        pump(self.root, 2)
        return self.scroll, box

    # -- 无溢出：不显示、不能滚 --
    def test_no_overflow_has_no_bars_and_no_scroll(self):
        scroll, _box = self._build(120, 80)
        self.assertFalse(scroll.needs_vertical)
        self.assertFalse(scroll.needs_horizontal)
        self.assertFalse(scroll.vbar_visible)
        self.assertFalse(scroll.hbar_visible)
        scroll.pointer_probe = lambda: True
        scroll.notify_enter()
        pump(self.root, 2)
        self.assertFalse(scroll.bars_visible,
                         "内容放得下时不允许出现滚动条")
        scroll.canvas.yview_scroll(2, "units")
        scroll.canvas.xview_scroll(2, "units")
        self.assertEqual(scroll.canvas.yview()[0], 0.0)
        self.assertEqual(scroll.canvas.xview()[0], 0.0)
        self.assertEqual(scroll.canvas.yview()[1], 1.0)

    # -- 纵向溢出 --
    def test_vertical_overflow_hover_show_scroll_hide(self):
        scroll, _box = self._build(200, 900)
        self.assertTrue(scroll.needs_vertical)
        self.assertFalse(scroll.needs_horizontal)
        self.assertFalse(scroll.vbar_visible, "滚动条默认必须隐藏")

        scroll.pointer_probe = lambda: True
        scroll.notify_enter()
        pump(self.root, 2)
        self.assertTrue(scroll.vbar_visible)
        self.assertFalse(scroll.hbar_visible)

        scroll.canvas.yview_moveto(1.0)
        pump(self.root, 2)
        self.assertGreaterEqual(scroll.canvas.yview()[1], 0.999)

        scroll.pointer_probe = lambda: False
        scroll.notify_leave()
        pump(self.root, 3)
        self.assertFalse(scroll.vbar_visible, "鼠标离开后应自动隐藏")

    def test_wheel_scrolls_vertical_only(self):
        scroll, _box = self._build(200, 900)
        before = scroll.canvas.yview()[0]
        result = scroll._on_mousewheel(wheel_event(scroll.canvas, -120))
        self.assertEqual(result, "break")
        self.assertGreater(scroll.canvas.yview()[0], before)

        # 没有横向溢出时，Shift+滚轮不能凭空产生横向位置
        scroll._on_mousewheel(wheel_event(scroll.canvas, -120, shift=True))
        self.assertEqual(scroll.canvas.xview()[0], 0.0)

    # -- 横向溢出 --
    def test_horizontal_overflow_shift_wheel_and_xview(self):
        scroll, _box = self._build(1200, 80)
        self.assertFalse(scroll.needs_vertical)
        self.assertTrue(scroll.needs_horizontal)
        self.assertFalse(scroll.hbar_visible)

        scroll.pointer_probe = lambda: True
        scroll.notify_enter()
        pump(self.root, 2)
        self.assertTrue(scroll.hbar_visible)
        self.assertFalse(scroll.vbar_visible)

        self.assertEqual(
            scroll._on_mousewheel(wheel_event(scroll.canvas, -120, shift=True)),
            "break")
        self.assertGreater(scroll.canvas.xview()[0], 0.0)

        scroll.canvas.xview_moveto(1.0)
        self.assertGreaterEqual(scroll.canvas.xview()[1], 0.999)

        scroll.pointer_probe = lambda: False
        scroll.notify_leave()
        pump(self.root, 3)
        self.assertFalse(scroll.hbar_visible)

    # -- 指针移向滚动条时不消失 --
    def test_bars_stay_while_pointer_on_scrollbar(self):
        scroll, _box = self._build(200, 900, hide_delay=0)
        scroll.pointer_probe = lambda: True
        scroll.notify_enter()
        pump(self.root, 2)
        self.assertTrue(scroll.vbar_visible)

        # 指针从内容移到滚动条上：仍在容器内，不能被隐藏。
        # 这里跑足 220ms，确保 80ms 的复查定时器至少触发两次。
        scroll.notify_leave()
        pump(self.root, 11, delay=0.02)
        self.assertTrue(scroll.vbar_visible,
                        "指针在滚动条上时不允许自动隐藏")

        scroll.pointer_probe = lambda: False
        scroll.notify_leave()
        pump(self.root, 11, delay=0.02)
        self.assertFalse(scroll.vbar_visible)

    # -- 内容缩小后回收滚动能力 --
    def test_content_shrink_resets_scroll_state(self):
        scroll, box = self._build(200, 900)
        scroll.pointer_probe = lambda: True
        scroll.notify_enter()
        scroll.canvas.yview_moveto(1.0)
        pump(self.root, 3)
        self.assertTrue(scroll.vbar_visible)

        box.configure(width=100, height=60)
        pump(self.root, 6)
        scroll.refresh()
        pump(self.root, 2)
        self.assertFalse(scroll.needs_vertical)
        self.assertFalse(scroll.bars_visible)
        self.assertEqual(scroll.canvas.yview()[0], 0.0,
                         "内容缩小后不能留下虚假滚动位置")

    # -- 溢出消失后已显示的滚动条要立即收起 --
    def test_visible_bar_removed_when_overflow_gone(self):
        scroll, box = self._build(200, 900)
        scroll.pointer_probe = lambda: True
        scroll.notify_enter()
        pump(self.root, 3)
        self.assertTrue(scroll.vbar.winfo_ismapped(),
                        "溢出时应真正把滚动条贴到界面上")

        box.configure(width=100, height=60)
        pump(self.root, 6)
        scroll.refresh()
        pump(self.root, 3)
        self.assertFalse(scroll.needs_vertical)
        self.assertFalse(scroll.vbar_visible)
        self.assertFalse(scroll.vbar.winfo_ismapped(),
                         "溢出消失后旧的滚动条不能留在界面上")

    # -- 全局唯一活动实例 --
    def test_only_one_active_scroll_frame(self):
        scroll, _box = self._build(200, 900)
        other = ui_controls.AutoHideScrollFrame(self.root, hide_delay=0)
        other.pack(fill="both", expand=True)
        tk.Frame(other.content, width=200, height=900).pack()
        pump(self.root, 4)
        other.refresh()
        try:
            scroll.pointer_probe = lambda: True
            other.pointer_probe = lambda: True
            scroll.notify_enter()
            pump(self.root, 2)
            self.assertTrue(scroll.vbar_visible)
            other.notify_enter()
            pump(self.root, 2)
            self.assertTrue(other.vbar_visible)
            self.assertFalse(scroll.vbar_visible,
                             "后显示的容器要收起前一个的滚动条")
            self.assertIs(ui_controls.AutoHideScrollFrame._active, other)
        finally:
            other.destroy()
            pump(self.root, 2)


class TestTemplateTabsScroll(unittest.TestCase):
    """模板窗口六个页签都套用自动隐藏滚动条。"""

    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
            cls.root.geometry("240x140+0+0")
            cls.root.tk.call("tk", "scaling", 1.0)
        except tk.TclError as exc:
            raise unittest.SkipTest(f"无图形环境: {exc}")
        ui_theme.apply_theme(cls.root)
        import label_template as lt
        from template_dialog import LabelTemplateDialog
        cfg = lt.default_config()
        cls.lt = lt
        try:
            cls.dialog = LabelTemplateDialog(
                cls.root, cfg, cfg["active_template_id"])
        except Exception as exc:               # 无 Tk 主题 / 无字体
            cls.root.destroy()
            raise unittest.SkipTest(f"模板窗口不可用: {exc}")
        cls.dialog.geometry("1080x760+40+20")
        pump(cls.dialog, 12)

    @classmethod
    def tearDownClass(cls):
        try:
            if cls.dialog.winfo_exists():
                cls.dialog.destroy()
        finally:
            cls.root.destroy()

    # -- 工具 --
    def _select(self, index):
        """切到指定页签并把悬停状态复位到「鼠标不在窗口内」。"""
        name = TABS[index]
        self.dialog.nb.select(index)
        pump(self.dialog, 6)
        scroll = self.dialog._tab_scrolls[name]
        scroll.hide_delay = 0
        scroll.pointer_probe = lambda: False
        scroll.hide_scrollbars()
        scroll.refresh()
        pump(self.dialog, 3)
        return name, scroll

    def _walk(self, widget):
        yield widget
        for child in widget.winfo_children():
            yield from self._walk(child)

    def _labels(self, root, texts):
        found = {}
        for widget in self._walk(root):
            try:
                text = str(widget.cget("text"))
            except Exception:
                continue
            if text in texts:
                found[text] = widget
        return found

    # a) 六个页签都有可滚动容器 --
    def test_all_tabs_have_auto_hide_scroll_frame(self):
        tabs = self.dialog.nb.tabs()
        self.assertEqual(len(tabs), len(TABS))
        for index, name in enumerate(TABS):
            tab = self.dialog.nb.nametowidget(tabs[index])
            self.assertEqual(self.dialog.nb.tab(index, "text"), name)
            scroll = self.dialog._tab_scrolls.get(name)
            self.assertIsNotNone(scroll, f"{name} 缺少滚动容器")
            self.assertIsInstance(scroll, ui_controls.AutoHideScrollFrame)
            self.assertIn(scroll, tab.winfo_children(),
                          f"{name} 的整页没有放进滚动容器")
            # 内容区必须覆盖整个页面，而不是只包一段
            self.assertTrue(scroll.content.winfo_children())

    # b) 二维码与纸张：滚动到底可见纸张与多联布局 --
    def test_qr_tab_scrolls_to_sheet_layout(self):
        name, scroll = self._select(2)
        self.assertEqual(name, QR_TAB)
        content_w, content_h = scroll.content_size()
        view_w, view_h = scroll.viewport_size()
        self.assertGreater(content_h, view_h,
                           "二维码与纸张页在 1080x760 下应高于视口")
        self.assertFalse(scroll.vbar_visible, "滚动条初始必须隐藏")

        scroll.pointer_probe = lambda: True
        scroll.notify_enter()
        pump(self.dialog, 2)
        self.assertTrue(scroll.vbar_visible)
        self.assertFalse(scroll.hbar_visible)

        scroll.canvas.yview_moveto(1.0)
        pump(self.dialog, 3)
        self.assertGreaterEqual(scroll.canvas.yview()[1], 0.999)

        labels = self._labels(
            scroll.content, {"纸张宽", "纸张高", "行数", "列数",
                             "横向间隙", "纵向间隙"})
        self.assertEqual(len(labels), 6, f"缺少纸张字段: {labels.keys()}")
        top = scroll.canvas.winfo_rooty()
        bottom = top + scroll.canvas.winfo_height()
        for text, widget in labels.items():
            self.assertTrue(widget.winfo_ismapped(), f"{text} 未显示")
            y = widget.winfo_rooty()
            self.assertGreaterEqual(y, top - 1, f"{text} 被顶部裁掉")
            self.assertLessEqual(y + widget.winfo_height(), bottom + 1,
                                 f"{text} 被底部裁掉")

        scroll.pointer_probe = lambda: False
        scroll.notify_leave()
        pump(self.dialog, 4)
        self.assertFalse(scroll.vbar_visible)

    # c) 无溢出的页签不显示任何滚动条 --
    def test_tab_without_overflow_shows_no_bars(self):
        _name, scroll = self._select(5)      # 默认绑定：内容很矮
        view = scroll.viewport_size()
        content = scroll.content_size()
        self.assertLessEqual(content[1], view[1])
        self.assertLessEqual(content[0], view[0])
        self.assertFalse(scroll.needs_vertical)
        self.assertFalse(scroll.needs_horizontal)
        scroll.pointer_probe = lambda: True
        scroll.notify_enter()
        pump(self.dialog, 2)
        self.assertFalse(scroll.bars_visible)
        scroll.canvas.yview_scroll(2, "units")
        self.assertEqual(scroll.canvas.yview()[0], 0.0)

    # d) 窗口缩窄后出现横向滚动条并可 xview --
    def test_narrow_window_shows_horizontal_bar(self):
        self.dialog.geometry("620x760+40+20")
        try:
            pump(self.dialog, 10)
            _name, scroll = self._select(4)   # Logo 页较宽
            self.assertTrue(scroll.needs_horizontal,
                            "缩窄窗口后 Logo 页应横向溢出")
            self.assertFalse(scroll.hbar_visible)
            scroll.pointer_probe = lambda: True
            scroll.notify_enter()
            pump(self.dialog, 2)
            self.assertTrue(scroll.hbar_visible)
            scroll.canvas.xview_moveto(1.0)
            pump(self.dialog, 2)
            self.assertGreaterEqual(scroll.canvas.xview()[1], 0.999)
            scroll.pointer_probe = lambda: False
            scroll.notify_leave()
            pump(self.dialog, 4)
            self.assertFalse(scroll.hbar_visible)
        finally:
            self.dialog.geometry("1080x760+40+20")
            pump(self.dialog, 10)
            for name in TABS:
                self.dialog._tab_scrolls[name].refresh()
            pump(self.dialog, 3)

    # e) 逐页签检查：溢出才显示、才可滚 --
    def test_every_tab_matches_its_overflow_state(self):
        report = []
        for index, name in enumerate(TABS):
            _name, scroll = self._select(index)
            scroll.pointer_probe = lambda: True
            scroll.notify_enter()
            pump(self.dialog, 2)
            content = scroll.content_size()
            view = scroll.viewport_size()
            self.assertEqual(
                scroll.vbar_visible, scroll.needs_vertical,
                f"{name} 竖向滚动条显隐与溢出方向不一致")
            self.assertEqual(
                scroll.hbar_visible, scroll.needs_horizontal,
                f"{name} 横向滚动条显隐与溢出方向不一致")
            if scroll.needs_vertical:
                scroll.canvas.yview_moveto(0.0)
                scroll.canvas.yview_scroll(1, "units")
                self.assertGreater(scroll.canvas.yview()[0], 0.0,
                                   f"{name} 声明可竖向滚动却滚不动")
            else:
                scroll.canvas.yview_scroll(1, "units")
                self.assertEqual(scroll.canvas.yview()[0], 0.0,
                                 f"{name} 没有竖向溢出却产生了滚动位置")
            if scroll.needs_horizontal:
                scroll.canvas.xview_moveto(0.0)
                scroll.canvas.xview_scroll(1, "units")
                self.assertGreater(scroll.canvas.xview()[0], 0.0,
                                   f"{name} 声明可横向滚动却滚不动")
            else:
                scroll.canvas.xview_scroll(1, "units")
                self.assertEqual(scroll.canvas.xview()[0], 0.0,
                                 f"{name} 没有横向溢出却产生了滚动位置")
            report.append((name, content, view, scroll.needs_vertical,
                           scroll.needs_horizontal))
            scroll.pointer_probe = lambda: False
            scroll.notify_leave()
            pump(self.dialog, 3)
            self.assertFalse(scroll.bars_visible, f"{name} 离开后未隐藏")
        print("\n页签尺寸/溢出报告：")
        for name, content, view, need_y, need_x in report:
            print(f"  {name}: 内容 {content} 视口 {view} "
                  f"竖向={'是' if need_y else '否'} "
                  f"横向={'是' if need_x else '否'}")

    # 内层滚动区与右侧预览互不干扰 --
    def test_nested_scroll_areas_keep_their_own_wheel(self):
        _name, scroll = self._select(3)      # 二维码内容
        canvas = self.dialog.qr_content_canvas
        text = self.dialog.qr_scan_text
        before = scroll.canvas.yview()[0]
        self.assertIsNone(
            scroll._on_mousewheel(wheel_event(canvas, -120)),
            "指针在内层二维码列表上时外层不能抢滚轮")
        self.assertIsNone(
            scroll._on_mousewheel(wheel_event(text, -120)),
            "指针在扫码预览文本上时外层不能抢滚轮")
        self.assertEqual(scroll.canvas.yview()[0], before)

        # 内层列表自己能滚：给它足够多的行再滚一格
        added = []
        for i in range(40):
            added.append(ttk.Checkbutton(
                self.dialog.qr_content_inner, text=f"字段{i}"))
            added[-1].grid(row=200 + i, column=0, sticky="w")
        pump(self.dialog, 6)
        scroll.refresh()
        scroll.refresh_wheel_sinks()
        canvas.yview_moveto(0.0)
        outer_before = scroll.canvas.yview()[0]
        added[0].event_generate("<MouseWheel>", delta=-120)
        pump(self.dialog, 4, delay=0.02)
        self.assertGreater(canvas.yview()[0], 0.0,
                           "内层列表应能自己滚动（滚轮落在勾选框上）")
        self.assertAlmostEqual(scroll.canvas.yview()[0], outer_before,
                               msg="内层滚动时外层页签不能跟着滚")
        for widget in added:
            widget.destroy()
        pump(self.dialog, 4)
        scroll.refresh()

        # 字段与字号页的内层样式画布同样是独立的滚动区
        _name, fields_scroll = self._select(1)
        style_canvas = self.dialog._field_style_canvases["label"]
        self.assertIsNone(
            fields_scroll._on_mousewheel(wheel_event(style_canvas, -120)),
            "样式画布上的滚轮不能被外层页签抢走")

        # 二维码内容列表重建后，新勾选框仍要把滚轮交给内层列表
        self.dialog._refresh_qr_content_checks()
        pump(self.dialog, 4)
        rows = self.dialog.qr_content_inner.winfo_children()
        self.assertTrue(rows, "二维码内容列表应有勾选框")
        self.assertTrue(rows[0].bind("<MouseWheel>"),
                        "重建后的勾选框没有滚轮处理")
        self.assertIsNone(
            scroll._on_mousewheel(wheel_event(rows[0], -120)),
            "重建后的行上滚轮不能被外层抢走")

        # 右侧预览画布不属于任何页签滚动容器，缩放滚轮不受影响
        self.assertNotIn(self.dialog.preview_canvas,
                         fields_scroll._wheel_bound)
        self.assertFalse(fields_scroll._is_wheel_sink(
            self.dialog.preview_canvas))
        self.assertTrue(self.dialog.preview_canvas.bind("<MouseWheel>"),
                        "预览画布必须保留自己的缩放着滚轮绑定")

    # f) 从内容移向滚动条不掉链子（页签级） --
    def test_pointer_to_scrollbar_keeps_bar_on_qr_tab(self):
        _name, scroll = self._select(2)
        scroll.hide_delay = 0
        scroll.pointer_probe = lambda: True
        scroll.notify_enter()
        pump(self.dialog, 2)
        self.assertTrue(scroll.vbar_visible)
        scroll.notify_leave()
        pump(self.dialog, 4)
        self.assertTrue(scroll.vbar_visible)
        scroll.pointer_probe = lambda: False
        scroll.notify_leave()
        pump(self.dialog, 4)
        self.assertFalse(scroll.vbar_visible)


if __name__ == "__main__":
    unittest.main()
