# -*- coding: utf-8 -*-
"""应用内选色器 + 模板颜色联动：色块/HEX/RGB 同步、确定/取消、即时渲染。

覆盖：
a) 真实 ColorPickerDialog 点红色块后色块/大色块/HEX/RGB 同步，确定返回
   #E53935，取消返回 None。
b) 合法 HEX 确定返回规范化大写；非法 HEX 提示、保留上次有效颜色、不返回黑色。
c) 真实 LabelTemplateDialog 选中“资产编号”字段内容，选色器返回蓝色后
   config_data、预览、渲染像素和色块按钮全部同步。
d) 多选表头与字段内容，选色器返回红色后两个 box 都更新且图像有红色像素。
e) 不再调用 colorchooser.askcolor。
f) 选色器打开期间切换字段也不丢失打开前的选中目标。

无图形环境时跳过。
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
    getter = getattr(image, "get_flattened_data", None)
    return list(getter() if getter else image.getdata())


def _count_red(image):
    return sum(1 for r, g, b in _pixels(image)
               if r > 180 and g < 90 and b < 90)


def _count_blue(image):
    return sum(1 for r, g, b in _pixels(image)
               if b > 180 and r < 90 and g < 90)


def _destroy(widget):
    try:
        if widget.winfo_exists():
            widget.destroy()
    except Exception:
        pass


def _quiesce(dialog):
    """跑完 idle 事件并撤销挂起的防抖回调，避免销毁后 Tk 报 bgerror。"""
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


class TestColorPickerDialog(unittest.TestCase):
    """真实实例化应用内选色器，不依赖任何 mock 返回值。"""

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
        except Exception as exc:
            cls.root.destroy()
            raise unittest.SkipTest(f"主题不可用: {exc}")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def _make(self, initial="#000000"):
        dlg = td.ColorPickerDialog(self.root, initial=initial)
        dlg.update()
        self.addCleanup(_destroy, dlg)
        return dlg

    # ------------------------------------------------------------ (a)
    def test_click_red_swatch_syncs_and_confirm(self):
        dlg = self._make("#000000")
        dlg.swatch_buttons["#E53935"].invoke()

        self.assertEqual(dlg.var_hex.get(), "#E53935")
        self.assertEqual(dlg._valid_color, "#E53935")
        self.assertEqual(str(dlg.preview.cget("background")).upper(),
                         "#E53935")
        self.assertEqual(dlg.lbl_rgb.cget("text"), "RGB(229, 57, 53)")
        self.assertEqual(int(dlg.swatch_buttons["#E53935"]
                             .cget("highlightthickness")), 3)

        dlg._confirm()
        self.assertEqual(dlg.result, "#E53935")

    def test_cancel_returns_none(self):
        dlg = self._make("#E53935")
        dlg._cancel()
        self.assertIsNone(dlg.result)

    # ------------------------------------------------------------ (b)
    def test_typed_valid_hex_returns_uppercase(self):
        dlg = self._make("#000000")
        dlg.var_hex.set("#1e88e5")

        self.assertEqual(dlg._valid_color, "#1E88E5")
        self.assertEqual(str(dlg.preview.cget("background")).upper(),
                         "#1E88E5")
        self.assertEqual(dlg.lbl_rgb.cget("text"), "RGB(30, 136, 229)")

        dlg._confirm()
        self.assertEqual(dlg.result, "#1E88E5")

    def test_invalid_hex_prompts_and_keeps_last_valid(self):
        dlg = self._make("#123456")
        dlg.var_hex.set("#GGGGGG")
        dlg.update()

        self.assertTrue(dlg.var_warning.get(), "非法 HEX 必须有提示")
        self.assertEqual(dlg._valid_color, "#123456")
        self.assertEqual(str(dlg.preview.cget("background")).upper(),
                         "#123456")
        # 不能静默变黑，也不能接受非法值。
        dlg._confirm()
        self.assertIsNone(dlg.result)
        self.assertEqual(dlg._valid_color, "#123456")
        self.assertNotEqual(dlg.result, "#000000")

    def test_incomplete_hex_is_rejected(self):
        dlg = self._make("#000000")
        for partial in ("#12", "#1234567", ""):
            with self.subTest(value=partial):
                dlg.var_hex.set(partial)
                self.assertFalse(
                    td.normalize_hex_color(dlg.var_hex.get()))


class TestTemplatePickerIntegration(unittest.TestCase):
    """真实 LabelTemplateDialog 走新选色器写颜色并重绘预览。"""

    @classmethod
    def setUpClass(cls):
        import tkinter as tk

        try:
            cls.root = tk.Tk()
            cls.root.withdraw()
        except Exception as exc:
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
        # 先跑完 idle 并撤掉挂起的防抖回调，避免窗口销毁后 Tk 报 bgerror。
        _quiesce(self.dialog)
        _destroy(self.dialog)

    # ------------------------------------------------------------ 工具
    def _select(self, key: str, role: str):
        fields = self.dialog._current()["fields"]
        index = next(i for i, f in enumerate(fields) if f["key"] == key)
        self.dialog._field_index = index
        self.dialog._load_field(index)
        self.dialog._active_region = f"{role}:{key}"
        self.dialog._selected_components = {f"{role}:{key}"}
        return index

    def _stored_field(self, key: str) -> dict:
        active = next(t for t in self.dialog.config_data["templates"]
                      if t["id"] == self.dialog.active_id)
        return next(f for f in active["fields"] if f["key"] == key)

    def _render(self):
        return LabelRenderer(
            template=self.dialog._current()).render(self.dialog.sample_row)

    def _patch_picker(self, color, side_effect=None):
        fake = mock.Mock()
        fake.show.return_value = color
        if side_effect is not None:
            fake.show.side_effect = side_effect
        patcher = mock.patch.object(
            td, "ColorPickerDialog", return_value=fake)
        patcher.start()
        self.addCleanup(patcher.stop)
        return fake

    # ------------------------------------------------------------ (c)
    def test_asset_number_value_blue_updates_everywhere(self):
        self._select("zc", "value")
        fake = self._patch_picker("#0000FF")
        self.dialog._pick_color("value")

        fake.show.assert_called_once()
        self.assertEqual(
            self._stored_field("zc")["value_box"]["color"], "#0000FF")
        # 立即刷新，不等防抖。
        self.assertIsNone(self.dialog._preview_after)
        self.assertIsNotNone(self.dialog._preview_photo)
        self.assertGreater(self.dialog._preview_photo.width(), 0)
        # 色块按钮同步蓝色。
        self.assertEqual(
            str(self.dialog._field_color_buttons["value"]
                .cget("background")).upper(), "#0000FF")
        # 重建 renderer 后图像真的出现蓝色像素。
        image = self._render()
        self.assertGreater(_count_blue(image), 0,
                           "重建 renderer 后应出现蓝色像素")

    # ------------------------------------------------------------ (d)
    def test_multi_header_and_value_red(self):
        self._select("name", "value")
        self.dialog._selected_components = {"label:dept", "value:name"}
        self.dialog._active_region = "value:name"
        self.dialog._sync_multi_controls()
        self._patch_picker("#E53935")
        self.dialog._pick_multi_color()

        self.assertEqual(
            self._stored_field("dept")["label_box"]["color"], "#E53935")
        self.assertEqual(
            self._stored_field("name")["value_box"]["color"], "#E53935")
        self.assertIsNone(self.dialog._preview_after)
        self.assertGreater(_count_red(self._render()), 0,
                           "重建 renderer 后应出现红色像素")

    # ------------------------------------------------------------ 取消
    def test_cancel_does_not_change_template(self):
        self._select("zc", "value")
        before = self._stored_field("zc")["value_box"]["color"]
        self._patch_picker(None)
        self.dialog._pick_color("value")
        self.assertEqual(
            self._stored_field("zc")["value_box"]["color"], before)

    # ------------------------------------------------------------ (e)
    def test_native_colorchooser_never_used(self):
        self._select("zc", "value")
        self._patch_picker("#0000FF")
        with mock.patch("tkinter.colorchooser.askcolor") as native:
            self.dialog._pick_color("value")
        native.assert_not_called()
        self.assertFalse(hasattr(td, "colorchooser"),
                         "template_dialog 不应再导入原生 colorchooser")

    # ------------------------------------------------------------ (f)
    def test_dialog_open_keeps_original_selection_target(self):
        """选色器打开期间列表切到别的字段，关闭后仍写回打开前的 zc 内容。"""
        self._select("zc", "value")

        def switch_while_open():
            self.dialog._field_index = 0
            self.dialog._load_field(0)      # 列表切到第一个字段（dept）
            return "#0000FF"

        self._patch_picker(None, side_effect=switch_while_open)
        self.dialog._pick_color("value")
        self.assertEqual(
            self._stored_field("zc")["value_box"]["color"], "#0000FF")
        self.assertEqual(
            self._stored_field("dept")["value_box"]["color"], "#000000")


if __name__ == "__main__":
    unittest.main()
