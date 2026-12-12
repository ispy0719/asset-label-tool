# -*- coding: utf-8 -*-
"""标签模板字体颜色：选色/输入后立即写入当前元素并刷新预览。

覆盖：单选选色、预览选择优先于列表选择、非法数字不吞颜色、
输入框完整值即时应用、多选一次应用、色块反馈。
无图形环境时跳过。

运行：
    python -m unittest tests.test_template_color_immediate -v
"""
from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import label_template as lt                                      # noqa: E402
from label_renderer import LabelRenderer                          # noqa: E402
import template_dialog as td                                      # noqa: E402


def _pixels(image):
    """兼容新旧 Pillow 的像素读取，避免弃用告警干扰结果。"""
    getter = getattr(image, "get_flattened_data", None)
    return list(getter() if getter else image.getdata())


def _count_red(image):
    return sum(1 for r, g, b in _pixels(image)
               if r > 180 and g < 90 and b < 90)


def _count_blue(image):
    return sum(1 for r, g, b in _pixels(image)
               if b > 180 and r < 90 and g < 90)


def _count_green(image):
    return sum(1 for r, g, b in _pixels(image)
               if g > 150 and r < 80 and b < 80)


def _quiesce(dialog):
    """跑完 idle 并撤销挂起的防抖回调，避免销毁后 Tk 报 bgerror。"""
    try:
        dialog.update_idletasks()
    except Exception:
        pass
    for name in ("_preview_after", "_field_update_after", "_editor_mode_after"):
        pending = getattr(dialog, name, None)
        if pending:
            try:
                dialog.after_cancel(pending)
            except Exception:
                pass
            setattr(dialog, name, None)


class TestTemplateColorImmediate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tkinter as tk

        try:
            cls.root = tk.Tk()
            cls.root.withdraw()
        except Exception as exc:                    # 无显示器 / 无 Tk
            raise unittest.SkipTest(f"无图形环境: {exc}")
        try:
            import ui_theme
            ui_theme.apply_theme(cls.root)
            cfg = lt.default_config()
            probe = td.LabelTemplateDialog(
                cls.root, cfg, cfg["active_template_id"])
            probe.update()
            _quiesce(probe)
            probe.destroy()
        except Exception as exc:
            cls.root.destroy()
            raise unittest.SkipTest(f"模板窗口不可用: {exc}")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def setUp(self):
        cfg = lt.default_config()
        self.dialog = td.LabelTemplateDialog(
            self.root, cfg, cfg["active_template_id"])
        self.dialog.update()

    def tearDown(self):
        try:
            if self.dialog.winfo_exists():
                _quiesce(self.dialog)
                self.dialog.destroy()
        except Exception:
            pass

    # ------------------------------------------------------------ 工具
    def _select(self, key: str, role: str):
        """按预览单击后的状态选中某个字段的表头或内容。"""
        fields = self.dialog._current()["fields"]
        index = next(i for i, f in enumerate(fields) if f["key"] == key)
        self.dialog._field_index = index
        self.dialog._load_field(index)
        self.dialog._active_region = f"{role}:{key}"
        self.dialog._selected_components = {f"{role}:{key}"}
        return index

    def _field(self, key: str) -> dict:
        return next(f for f in self.dialog._current()["fields"]
                    if f["key"] == key)

    def _stored_field(self, key: str) -> dict:
        """从 config_data 里取真正的当前模板字段。"""
        active = next(t for t in self.dialog.config_data["templates"]
                      if t["id"] == self.dialog.active_id)
        return next(f for f in active["fields"] if f["key"] == key)

    def _render(self):
        return LabelRenderer(
            template=self.dialog._current()).render(self.dialog.sample_row)

    def _patch_picker(self, color):
        """让应用内选色器返回指定颜色（模拟用户点确定）。"""
        fake = mock.Mock()
        fake.show.return_value = color
        patcher = mock.patch.object(
            td, "ColorPickerDialog", return_value=fake)
        patcher.start()
        self.addCleanup(patcher.stop)
        return fake

    # ------------------------------------------------------------ (a)
    def test_preview_value_pick_red_writes_box_and_renders(self):
        index = self._select("name", "value")
        self._patch_picker("#FF0000")
        self.dialog._pick_color("value")

        field = self._current_field(index)
        self.assertEqual(field["key"], "name")
        self.assertEqual(field["value_box"]["color"], "#FF0000")
        # 预览用的当前模板（config_data）已经更新，而不是只改了变量。
        self.assertEqual(
            self._stored_field("name")["value_box"]["color"], "#FF0000")
        self.assertIsNone(self.dialog._preview_after,
                          "选色后必须立即刷新，不能等待防抖")
        self.assertIsNotNone(self.dialog._preview_photo)
        image = self._render()
        self.assertGreater(_count_red(image), 0,
                           "重建 renderer 后应出现红色像素")

        # 撤回后恢复原来的黑色，说明新路径仍接入现有历史记录。
        self.dialog._undo()
        self.assertEqual(
            self._stored_field("name")["value_box"]["color"], "#000000")

    # ------------------------------------------------------------ (b)
    def test_invalid_numeric_does_not_swallow_blue(self):
        self._select("name", "value")
        # 无关数字输入非法，不能影响颜色写入。
        self.dialog.var_field_lines.set("不是数字")
        self.dialog._field_style_vars["label"]["x"].set("??")
        self._patch_picker("#0000FF")
        self.dialog._pick_color("value")

        self.assertEqual(
            self._stored_field("name")["value_box"]["color"], "#0000FF")
        self.assertGreater(_count_blue(self._render()), 0,
                           "重建 renderer 后应出现蓝色像素")

        # 即使旧整表提交随后运行，也不能把颜色吞回黑色。
        self.dialog._apply_live_field()
        self.assertEqual(
            self._stored_field("name")["value_box"]["color"], "#0000FF")

    # ------------------------------------------------------------ (c)
    def test_typed_color_applies_immediately_partial_is_safe(self):
        index = self._select("name", "value")
        self.dialog._field_style_vars["value"]["color"].set("#00CC00")
        field = self._current_field(index)
        self.assertEqual(field["value_box"]["color"], "#00CC00")
        self.assertIsNone(self.dialog._preview_after)
        self.assertGreater(_count_green(self._render()), 0)

        before = self._stored_field("name")["value_box"]["color"]
        for partial in ("#00C", "#GGGGGG", "#"):
            with self.subTest(value=partial):
                # 不完整/非法输入不应抛异常，也不覆盖旧颜色。
                self.dialog._field_style_vars["value"]["color"].set(partial)
                self.assertEqual(
                    self._stored_field("name")["value_box"]["color"], before)

    # ------------------------------------------------------------ (d)
    def test_multi_pick_applies_to_all_selected_boxes(self):
        self._select("name", "value")
        self.dialog._selected_components = {"label:dept", "value:name"}
        self.dialog._active_region = "value:name"
        self.dialog._sync_multi_controls()
        self._patch_picker("#FF0000")
        self.dialog._pick_multi_color()

        self.assertEqual(
            self._stored_field("dept")["label_box"]["color"], "#FF0000")
        self.assertEqual(
            self._stored_field("name")["value_box"]["color"], "#FF0000")
        self.assertIsNone(self.dialog._preview_after)
        self.assertGreater(_count_red(self._render()), 0)

    # ------------------------------------------------------------ (e)
    def test_color_button_swatch_matches_current_color(self):
        self._select("name", "value")
        self._patch_picker("#FF8800")
        self.dialog._pick_color("value")
        self.assertEqual(
            str(self.dialog._field_color_buttons["value"]
                .cget("background")).upper(), "#FF8800")
        # 输入不完整时保留上一块有效颜色。
        self.dialog._field_style_vars["value"]["color"].set("#FF8")
        self.assertEqual(
            str(self.dialog._field_color_buttons["value"]
                .cget("background")).upper(), "#FF8800")

    # ------------------------------------------------------------ 附加
    def test_preview_selection_wins_over_previous_list_field(self):
        """列表还停在 dept 时，预览高亮的 name 内容才是颜色目标。"""
        self.dialog._field_index = 0
        self.dialog._load_field(0)
        self.dialog._active_region = "value:name"
        self.dialog._selected_components = {"value:name"}
        self._patch_picker("#FF0000")
        self.dialog._pick_color("value")

        self.assertEqual(
            self._stored_field("name")["value_box"]["color"], "#FF0000")
        self.assertEqual(
            self._stored_field("dept")["value_box"]["color"], "#000000")

    def _current_field(self, index: int) -> dict:
        return self.dialog._current()["fields"][index]


if __name__ == "__main__":
    unittest.main()
