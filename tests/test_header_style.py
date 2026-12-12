# -*- coding: utf-8 -*-
"""页眉两个元素（医院抬头 / 固定资产标识）的独立样式编辑。

覆盖：
a) 两个元素分别设置字体/字号/颜色/加粗后，真实像素与 element_boxes 都正确；
b) 选色器点确定后立即写模板、刷新预览、色块同步，并能保存；
c) 旧模板缺独立样式键时继续沿用共享字号/模板字体、黑色、不加粗；
d) 点击预览切换到基础页对应子页签；
e) 样式保存后重新读取保持一致；
f) 坐标与样式同时生效；
g) 其他字段样式与正文渲染不回归。

无图形环境时，UI 相关用例自动跳过。
"""
from __future__ import annotations

import copy
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import label_template as lt                                      # noqa: E402
from label_renderer import LabelRenderer                         # noqa: E402
import template_dialog as td                                     # noqa: E402

ROW = {
    "row": 2,
    "dept": "信息科（机房）",
    "name": "高清视讯终端",
    "model": "视联动力：Venus-MGO-HDU2",
    "date": "2025-11-19",
    "cz": "310101E00000000000000008",
    "zc": "06-00-0-0-00-0000-0001",
}

LEGACY_TEMPLATE = {
    "id": "legacy-60x40",
    "name": "旧模板",
    "preset": "60x40",
    "width_mm": 60.0,
    "height_mm": 40.0,
    "margin_mm": 2.0,
    "font_family": "宋体",
    "header": {
        "visible": True,
        "hospital_text": lt.ORG_DEFAULT,
        "asset_tag_text": "固定资产",
        "font_mm": 2.1,
        "y_mm": 1.5,
        "rule": True,
    },
    "fields": [],
    "qr": {"visible": True, "position": "bottom_right"},
    "code": {},
}


def _pixels(image):
    getter = getattr(image, "get_flattened_data", None)
    return list(getter() if getter else image.getdata())


def _count(image, predicate):
    return sum(1 for r, g, b in _pixels(image) if predicate(r, g, b))


def _count_red(image):
    return _count(image, lambda r, g, b: r > 170 and g < 90 and b < 90)


def _count_blue(image):
    return _count(image, lambda r, g, b: b > 170 and r < 90 and g < 90)


def _count_dark(image):
    return _count(image, lambda r, g, b: r < 128 and g < 128 and b < 128)


def _crop(image, box):
    return image.convert("RGB").crop(box)


def styled_template() -> dict:
    template = lt.default_template("60x40")
    template["header"].update({
        "hospital_text": "香山中医医院",
        "hospital_font_family": "宋体",
        "hospital_font_mm": 4.0,
        "hospital_color": "#E53935",
        "hospital_bold": True,
        "asset_tag_text": "固定资产标签",
        "asset_tag_font_family": "黑体",
        "asset_tag_font_mm": 2.0,
        "asset_tag_color": "#0000FF",
        "asset_tag_bold": False,
    })
    return lt.normalize_template(template)


class TestHeaderStyleRender(unittest.TestCase):
    """不依赖 Tk 的渲染与模板兼容测试。"""

    # ------------------------------------------------------------ (a)
    def test_two_elements_render_their_own_style(self):
        template = styled_template()
        renderer = LabelRenderer(template=template)
        header = template["header"]
        self.assertEqual(header["hospital_font_mm"], 4.0)
        self.assertEqual(header["asset_tag_font_mm"], 2.0)
        self.assertEqual(header["hospital_font_family"], "宋体")
        self.assertEqual(header["asset_tag_font_family"], "黑体")
        self.assertTrue(header["hospital_bold"])
        self.assertFalse(header["asset_tag_bold"])

        image = renderer.render(dict(ROW))
        top = int(round(renderer.mm(1.5)))
        tall_bottom = int(round(renderer.mm(1.5 + 4.0 * 1.25)))
        middle = renderer.W // 2
        self.assertGreater(
            _count_red(image.crop((0, top, middle, tall_bottom))), 0,
            "医院抬头应使用自己的红色")
        self.assertGreater(
            _count_blue(image.crop((middle, top, renderer.W, tall_bottom))),
            0, "固定资产标识应使用自己的蓝色")
        self.assertEqual(
            _count_blue(image.crop((0, top, middle, tall_bottom))), 0,
            "固定资产标识的蓝色不能出现在医院抬头区域")
        self.assertEqual(
            _count_red(image.crop((middle, top, renderer.W, tall_bottom))),
            0, "医院抬头的红色不能出现在固定资产标识区域")

    def test_element_boxes_use_each_font_size_and_family(self):
        template = styled_template()
        renderer = LabelRenderer(template=template)
        boxes = renderer.element_boxes(dict(ROW))
        hospital = boxes["hospital"]
        asset = boxes["asset_tag"]

        hospital_h = hospital[3] - hospital[1]
        asset_h = asset[3] - asset[1]
        self.assertGreater(hospital_h, asset_h + renderer.mm(1.0))

        expected_w = renderer.wmm(renderer.org, 4.0, "宋体")
        self.assertLessEqual(
            abs((hospital[2] - hospital[0]) - renderer.mm(expected_w)), 6)

        # 字号变大后页眉横线随较高的元素下移。
        self.assertAlmostEqual(
            renderer.header_rule_y_mm(), 1.5 + 4.0 * 1.2, places=3)
        rule = [box for box in renderer.logo_obstacle_boxes_mm(dict(ROW))
                if box[0] == "header" and box[4] - box[2] < 1.0]
        self.assertAlmostEqual(rule[0][2], 1.5 + 4.0 * 1.2, places=3)

    def test_bold_increases_ink_for_same_text_size(self):
        plain = lt.default_template("60x40")
        plain["header"]["hospital_text"] = "香山中医医院"
        bold = copy.deepcopy(plain)
        bold["header"]["hospital_bold"] = True
        plain, bold = lt.normalize_template(plain), lt.normalize_template(bold)

        renderer = LabelRenderer(template=plain)
        normal_px = _count_dark(renderer.render(dict(ROW)).crop(
            (0, 0, renderer.W // 2, int(round(renderer.mm(4.0))))))
        renderer_bold = LabelRenderer(template=bold)
        bold_px = _count_dark(renderer_bold.render(dict(ROW)).crop(
            (0, 0, renderer_bold.W // 2,
             int(round(renderer_bold.mm(4.0))))))
        self.assertGreater(bold_px, normal_px)

    # ------------------------------------------------------------ (c)
    def test_legacy_template_falls_back_to_shared_settings(self):
        template = lt.normalize_template(copy.deepcopy(LEGACY_TEMPLATE),
                                         "60x40")
        header = template["header"]
        for region in ("hospital", "asset_tag"):
            self.assertEqual(header[f"{region}_font_mm"], 2.1)
            self.assertEqual(header[f"{region}_font_family"], "宋体")
            self.assertEqual(header[f"{region}_color"], "#000000")
            self.assertFalse(header[f"{region}_bold"])
        # 旧模板的独立坐标仍为空，渲染位置保持原样。
        self.assertIsNone(header["hospital_x_mm"])
        self.assertIsNone(header["asset_tag_x_mm"])

        renderer = LabelRenderer(template=template)
        self.assertEqual(renderer.header_anchors_mm(), (2.0, 1.5, 58.0, 1.5))
        self.assertAlmostEqual(renderer.header_body_top_mm(),
                               1.5 + 2.1 * 1.25 + 0.9, places=6)

    def test_legacy_rendering_matches_before_style_keys(self):
        """旧模板补全新键后，渲染像素必须与不写新键时完全一致。"""
        raw = copy.deepcopy(LEGACY_TEMPLATE)
        raw.setdefault("fields", [])
        normalized = lt.normalize_template(copy.deepcopy(raw), "60x40")
        naive = copy.deepcopy(normalized)
        for key in ("hospital_font_family", "hospital_font_mm",
                    "hospital_color", "hospital_bold",
                    "asset_tag_font_family", "asset_tag_font_mm",
                    "asset_tag_color", "asset_tag_bold"):
            naive["header"].pop(key, None)
        self.assertEqual(
            LabelRenderer(template=naive).render(dict(ROW)).tobytes(),
            LabelRenderer(template=normalized).render(dict(ROW)).tobytes())

    # ------------------------------------------------------------ (e)
    def test_style_survives_save_and_reload(self):
        folder = tempfile.mkdtemp(prefix="label_header_style_")
        path = os.path.join(folder, "label-templates.json")
        config = lt.default_config()
        header = config["templates"][0]["header"]
        header.update({
            "hospital_font_family": "宋体",
            "hospital_font_mm": 3.4,
            "hospital_color": "#43A047",
            "hospital_bold": True,
            "asset_tag_font_family": "黑体",
            "asset_tag_font_mm": 1.8,
            "asset_tag_color": "#8E24AA",
            "asset_tag_bold": False,
        })
        lt.save_config(path, config)
        loaded, warning = lt.load_config(path)
        self.assertEqual(warning, "")
        saved = loaded["templates"][0]["header"]
        self.assertEqual(saved["hospital_font_family"], "宋体")
        self.assertAlmostEqual(saved["hospital_font_mm"], 3.4)
        self.assertEqual(saved["hospital_color"], "#43A047")
        self.assertTrue(saved["hospital_bold"])
        self.assertEqual(saved["asset_tag_font_family"], "黑体")
        self.assertAlmostEqual(saved["asset_tag_font_mm"], 1.8)
        self.assertEqual(saved["asset_tag_color"], "#8E24AA")
        self.assertFalse(saved["asset_tag_bold"])

    def test_invalid_style_values_are_normalized(self):
        template = lt.default_template("60x40")
        template["header"].update({
            "hospital_font_family": "不存在的字体",
            "hospital_font_mm": 999,
            "hospital_color": "#12",
            "asset_tag_font_mm": "abc",
        })
        header = lt.normalize_template(template)["header"]
        self.assertEqual(header["hospital_font_family"], "黑体")
        self.assertEqual(header["hospital_font_mm"], 10.0)
        self.assertEqual(header["hospital_color"], "#000000")
        self.assertEqual(header["asset_tag_font_mm"], 2.1)

    # ------------------------------------------------------------ (f)
    def test_coordinates_and_style_work_together(self):
        template = styled_template()
        template["header"].update({
            "hospital_x_mm": 8.0, "hospital_y_mm": 5.0,
            "asset_tag_x_mm": 52.0, "asset_tag_y_mm": 9.0,
        })
        template = lt.normalize_template(template)
        renderer = LabelRenderer(template=template)
        image = renderer.render(dict(ROW))
        boxes = renderer.element_boxes(dict(ROW))

        left_px = int(round(renderer.mm(8.0)))
        top_px = int(round(renderer.mm(5.0)))
        self.assertGreater(_count_red(image.crop(
            (left_px - 2, top_px - 2, left_px + 200,
             top_px + int(round(renderer.mm(4.6)))))), 0)
        self.assertLessEqual(abs(boxes["hospital"][0] - (left_px - 2)), 2)
        self.assertLessEqual(abs(boxes["hospital"][1] - (top_px - 2)), 2)

        right_px = int(round(renderer.mm(52.0)))
        asset_top = int(round(renderer.mm(9.0)))
        self.assertGreater(_count_blue(image.crop(
            (right_px - 200, asset_top - 2, right_px + 2,
             asset_top + int(round(renderer.mm(2.6)))))), 0)
        self.assertLessEqual(abs(boxes["asset_tag"][2] - (right_px + 2)), 2)
        self.assertLessEqual(abs(boxes["asset_tag"][1] - (asset_top - 2)), 2)
        # 正文按两个元素中较低的一个继续排。
        self.assertAlmostEqual(renderer.header_body_top_mm(),
                               9.0 + 2.0 * 1.25 + 0.9, places=6)

    # ------------------------------------------------------------ (g)
    def test_other_field_styles_do_not_regress(self):
        template = lt.default_template("60x40")
        field = next(f for f in template["fields"] if f["key"] == "name")
        field["label_box"]["color"] = "#E53935"
        field["value_box"]["color"] = "#1E88E5"
        template["header"].update({
            "hospital_color": "#43A047",
            "asset_tag_color": "#8E24AA",
        })
        template = lt.normalize_template(template)
        renderer = LabelRenderer(template=template)
        image = renderer.render(dict(ROW))

        self.assertGreater(_count(image, lambda r, g, b: g > 130
                                  and r < 90 and b < 90), 0,
                           "页眉绿色应出现")
        parts, _cursor, _overflow = renderer._body_layout(dict(ROW))
        name_part = next(p for p in parts if p["field"]["key"] == "name")
        self.assertEqual(name_part["label_color"], "#E53935")
        self.assertEqual(name_part["value_color"], "#1E88E5")

        # 正文区域（去掉页眉）和其他元素颜色不受页眉样式影响。
        baseline = lt.default_template("60x40")
        baseline["fields"] = copy.deepcopy(template["fields"])
        body_top = int(round(renderer.mm(renderer.header_body_top_mm())))
        self.assertEqual(
            _crop(image, (0, body_top, renderer.W, renderer.H)).tobytes(),
            _crop(LabelRenderer(template=baseline).render(dict(ROW)),
                  (0, body_top, renderer.W, renderer.H)).tobytes())


def _quiesce(dialog):
    try:
        dialog.update_idletasks()
    except Exception:
        pass
    for name in ("_preview_after", "_field_update_after",
                 "_header_update_after", "_editor_mode_after"):
        pending = getattr(dialog, name, None)
        if pending:
            try:
                dialog.after_cancel(pending)
            except Exception:
                pass
            setattr(dialog, name, None)


class TestHeaderStyleDialog(unittest.TestCase):
    """UI 用例：独立控件、即时颜色、点击定位、旧模板不写显式坐标。"""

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
        self.dialog._refresh_preview()

    def tearDown(self):
        try:
            if self.dialog.winfo_exists():
                _quiesce(self.dialog)
                self.dialog.destroy()
        except Exception:
            pass

    def _patch_picker(self, color):
        fake = mock.Mock()
        fake.show.return_value = color
        patcher = mock.patch.object(
            td, "ColorPickerDialog", return_value=fake)
        patcher.start()
        self.addCleanup(patcher.stop)
        return fake

    def _stored_header(self):
        active = next(t for t in self.dialog.config_data["templates"]
                      if t["id"] == self.dialog.active_id)
        return active["header"]

    def _click_box(self, key):
        box = self.dialog._preview_region_boxes[key]
        ox, oy = self.dialog._preview_origin
        event = SimpleNamespace(
            x=ox + (box[0] + box[2]) // 2,
            y=oy + (box[1] + box[3]) // 2, state=0)
        self.dialog._on_preview_click(event)

    def _ctrl_click_box(self, key):
        box = self.dialog._preview_region_boxes[key]
        ox, oy = self.dialog._preview_origin
        event = SimpleNamespace(
            x=ox + (box[0] + box[2]) // 2,
            y=oy + (box[1] + box[3]) // 2, state=0x0004)
        self.dialog._on_preview_click(event)

    # ------------------------------------------------------------ 控件
    def test_basic_tab_exposes_independent_style_controls(self):
        for region in ("hospital", "asset_tag"):
            vars_ = self.dialog._header_style_vars[region]
            for name in ("text", "family", "font", "color", "bold",
                         "x", "y"):
                self.assertIn(name, vars_)
            self.assertIn(region, self.dialog._header_color_buttons)
        self.assertIn("rule", self.dialog._header_style_vars)
        self.assertIn("vrule", self.dialog._header_style_vars)
        self.assertEqual(self.dialog.header_style_notebook.index("end"), 4)
        self.assertEqual(
            self.dialog.header_style_notebook.tab(0, "text"), "医院抬头样式")
        self.assertEqual(
            self.dialog.header_style_notebook.tab(1, "text"),
            "固定资产标识样式")
        self.assertEqual(
            self.dialog.header_style_notebook.tab(2, "text"), "页眉横线样式")
        self.assertEqual(
            self.dialog.header_style_notebook.tab(3, "text"), "页面竖线样式")

    # ------------------------------------------------------------ (b)(d)
    def test_color_pick_writes_template_and_refreshes_preview(self):
        self._click_box("hospital")
        self._patch_picker("#E53935")
        self.dialog._pick_header_color("hospital")

        header = self._stored_header()
        self.assertEqual(header["hospital_color"], "#E53935")
        self.assertEqual(header["asset_tag_color"], "#000000")
        self.assertIsNone(self.dialog._preview_after,
                          "选色后必须立即刷新，不能等待防抖")
        self.assertIsNotNone(self.dialog._preview_photo)
        self.assertEqual(
            str(self.dialog._header_color_buttons["hospital"]
                .cget("background")).upper(), "#E53935")
        image = LabelRenderer(
            template=self.dialog._current()).render(self.dialog.sample_row)
        self.assertGreater(_count_red(image), 0)

    def test_typed_color_applies_immediately(self):
        self.dialog._header_style_vars["asset_tag"]["color"].set("#0000FF")
        self.assertEqual(self._stored_header()["asset_tag_color"], "#0000FF")
        self.assertEqual(self._stored_header()["hospital_color"], "#000000")
        self.assertIsNone(self.dialog._preview_after)
        image = LabelRenderer(
            template=self.dialog._current()).render(self.dialog.sample_row)
        self.assertGreater(_count_blue(image), 0)

        # 不完整输入不覆盖已有颜色。
        self.dialog._header_style_vars["asset_tag"]["color"].set("#0000F")
        self.assertEqual(self._stored_header()["asset_tag_color"], "#0000FF")

    def test_style_edits_apply_and_persist_through_save(self):
        vars_ = self.dialog._header_style_vars
        vars_["hospital"]["font"].set("3.6")
        vars_["hospital"]["family"].set("宋体")
        vars_["hospital"]["bold"].set(True)
        vars_["asset_tag"]["font"].set("1.7")
        vars_["asset_tag"]["family"].set("黑体")
        self.dialog._apply_header_style()

        header = self._stored_header()
        self.assertAlmostEqual(header["hospital_font_mm"], 3.6)
        self.assertEqual(header["hospital_font_family"], "宋体")
        self.assertTrue(header["hospital_bold"])
        self.assertAlmostEqual(header["asset_tag_font_mm"], 1.7)
        self.assertFalse(header["asset_tag_bold"])

        self.dialog._save()
        self.assertIsNotNone(self.dialog.result_config)
        saved = self.dialog.result_config["templates"][0]["header"]
        self.assertAlmostEqual(saved["hospital_font_mm"], 3.6)
        self.assertEqual(saved["hospital_font_family"], "宋体")
        self.assertAlmostEqual(saved["asset_tag_font_mm"], 1.7)

    def test_preview_click_switches_to_matching_style_tab(self):
        self._click_box("asset_tag")
        self.assertEqual(self.dialog.nb.index("current"), 0)
        self.assertEqual(
            self.dialog.header_style_notebook.index("current"), 1)
        self.assertEqual(self.dialog._active_region, "asset_tag")

        self.dialog._refresh_preview()
        self._click_box("hospital")
        self.assertEqual(self.dialog.nb.index("current"), 0)
        self.assertEqual(
            self.dialog.header_style_notebook.index("current"), 0)
        self.assertEqual(self.dialog._active_region, "hospital")

    def test_header_and_field_can_be_multiselected_and_styled(self):
        self._click_box("hospital")
        self._ctrl_click_box("label:dept")
        self.assertEqual(
            self.dialog._selected_components, {"hospital", "label:dept"})
        self.assertNotEqual(
            str(self.dialog.cb_multi_family.cget("state")), "disabled")

        self.dialog.var_multi_family.set("宋体")
        self.dialog.var_multi_size.set("3.0")
        self.dialog.var_multi_color.set("#E53935")
        self.dialog.var_multi_bold.set(True)
        self.dialog._apply_multi_style()
        self.dialog.update_idletasks()

        template = self.dialog._current()
        header = template["header"]
        self.assertEqual(header["hospital_font_family"], "宋体")
        self.assertAlmostEqual(header["hospital_font_mm"], 3.0)
        self.assertEqual(header["hospital_color"], "#E53935")
        self.assertTrue(header["hospital_bold"])
        field = next(f for f in template["fields"] if f["key"] == "dept")
        self.assertEqual(field["label_box"]["font_family"], "宋体")
        self.assertAlmostEqual(field["label_box"]["font_mm"], 3.0)
        self.assertEqual(field["label_box"]["color"], "#E53935")
        self.assertTrue(field["label_box"]["bold"])

    def test_multiselected_header_and_field_move_together(self):
        self._click_box("hospital")
        self._ctrl_click_box("label:dept")
        self.dialog._sync_current()
        self.dialog._materialize_free_layout()
        template = self.dialog._current()
        field = next(f for f in template["fields"] if f["key"] == "dept")
        field_x = float(field["label_box"]["x_mm"])
        renderer = LabelRenderer(template=template)
        header_x = renderer.header_anchors_mm()[0]

        self.dialog._nudge_active(SimpleNamespace(keysym="Right"))
        template = self.dialog._current()
        field = next(f for f in template["fields"] if f["key"] == "dept")
        self.assertAlmostEqual(
            float(field["label_box"]["x_mm"]),
            field_x + td.NUDGE_MM, places=2)
        self.assertAlmostEqual(
            float(template["header"]["hospital_x_mm"]),
            header_x + td.NUDGE_MM, places=2)

    def test_dragging_multiselected_header_moves_field_too(self):
        self._click_box("hospital")
        self._ctrl_click_box("label:dept")
        self.dialog._sync_current()
        self.dialog._materialize_free_layout()
        self.dialog._refresh_preview()
        before = self.dialog._current()
        field = next(f for f in before["fields"] if f["key"] == "dept")
        field_x = float(field["label_box"]["x_mm"])
        header_x = LabelRenderer(
            template=before).header_anchors_mm()[0]

        box = self.dialog._preview_region_boxes["hospital"]
        ox, oy = self.dialog._preview_origin
        start_x = ox + (box[0] + box[2]) // 2
        start_y = oy + (box[1] + box[3]) // 2
        self.dialog._on_drag_start(
            SimpleNamespace(x=start_x, y=start_y, state=0))
        self.dialog._on_drag_motion(
            SimpleNamespace(x=start_x + 30, y=start_y, state=0))
        self.dialog._on_drag_end()

        after = self.dialog._current()
        field = next(f for f in after["fields"] if f["key"] == "dept")
        self.assertGreater(float(field["label_box"]["x_mm"]), field_x)
        self.assertGreater(after["header"]["hospital_x_mm"], header_x)

    def test_marquee_tool_selects_all_intersected_text(self):
        dialog = self.dialog
        dialog.var_marquee_tool.set(True)
        dialog._toggle_marquee_tool()
        self.assertEqual(str(dialog.preview_canvas.cget("cursor")),
                         "crosshair")
        dialog._preview_origin = (0, 0)
        dialog._preview_image_size = (1200, 800)
        dialog._preview_region_boxes = {
            "hospital": (10, 10, 100, 50),
            "asset_tag": (300, 10, 430, 50),
            "label:dept": (20, 90, 120, 120),
            "value:dept": (140, 90, 300, 120),
            "qr": (800, 500, 1000, 700),
        }
        dialog._on_drag_start(SimpleNamespace(x=50, y=30, state=0))
        dialog._on_drag_motion(SimpleNamespace(x=360, y=130, state=0))
        dialog._on_drag_end()

        self.assertEqual(
            dialog._selected_components,
            {"hospital", "asset_tag", "label:dept", "value:dept"})
        self.assertNotIn("qr", dialog._selected_components)
        self.assertTrue(dialog.var_marquee_tool.get())

    def test_legacy_template_is_not_given_explicit_coordinates(self):
        cfg = lt.default_config()
        cfg["templates"] = [lt.normalize_template(
            copy.deepcopy(LEGACY_TEMPLATE), "60x40")]
        cfg["active_template_id"] = cfg["templates"][0]["id"]
        dialog = td.LabelTemplateDialog(
            self.root, cfg, cfg["active_template_id"])
        try:
            dialog.update()
            _quiesce(dialog)
            header = dialog._current()["header"]
            self.assertIsNone(header["hospital_x_mm"])
            self.assertIsNone(header["asset_tag_x_mm"])
            self.assertEqual(dialog._header_style_vars["hospital"]["font"]
                             .get(), "2.1")
            self.assertEqual(dialog._header_style_vars["hospital"]["family"]
                             .get(), "宋体")
        finally:
            try:
                _quiesce(dialog)
                dialog.destroy()
            except Exception:
                pass

    def test_typing_x_coordinate_writes_explicit_position(self):
        self._click_box("hospital")
        self.dialog._header_style_vars["hospital"]["x"].set("9.5")
        self.dialog._apply_header_style()
        self.assertAlmostEqual(
            self._stored_header()["hospital_x_mm"], 9.5)
        self.assertIsNone(self._stored_header()["asset_tag_x_mm"])

    def test_typed_out_of_range_coordinate_clamps_and_echoes(self):
        vars_ = self.dialog._header_style_vars["hospital"]
        vars_["x"].set("600")
        self.dialog._apply_header_style()
        header = self._stored_header()
        self.assertLessEqual(header["hospital_x_mm"], 60.0 - 2.0)
        self.assertGreaterEqual(header["hospital_x_mm"], 2.0)
        # 输入框回写实际生效值，避免显示 600 而保存成别的数字。
        self.assertAlmostEqual(
            float(vars_["x"].get()), header["hospital_x_mm"], places=2)

    def test_header_union_does_not_block_preview_hit_test(self):
        dialog = self.dialog
        dialog._preview_origin = (0, 0)
        dialog._preview_region_boxes = {
            "label": (0, 0, 500, 500),
            "header": (0, 0, 500, 400),
            "hospital": (10, 10, 100, 40),
            "asset_tag": (400, 10, 490, 40),
        }
        # 并集覆盖的空白处不再返回 header，框选和方向键才有机会生效。
        self.assertIsNone(dialog._hit_preview_region(
            SimpleNamespace(x=250, y=200)))
        self.assertEqual(
            dialog._hit_preview_region(SimpleNamespace(x=50, y=20)),
            "hospital")
        self.assertEqual(
            dialog._hit_preview_region(SimpleNamespace(x=450, y=20)),
            "asset_tag")

    def test_drag_keeps_style_and_updates_coordinate_boxes(self):
        self.dialog._header_style_vars["hospital"]["font"].set("3.0")
        self.dialog._header_style_vars["hospital"]["color"].set("#E53935")
        self.dialog._apply_header_style()

        dialog = self.dialog
        dialog._header_style_vars["hospital"]["text"].set("香山医院")
        dialog._apply_header_style()
        dialog._preview_region_boxes = {
            "hospital": (20, 16, 240, 60),
            "asset_tag": (900, 16, 1100, 60),
        }
        dialog._preview_origin = (0, 0)
        dialog._on_drag_start(SimpleNamespace(x=30, y=20, state=0))
        dialog._on_drag_motion(SimpleNamespace(x=60, y=40, state=0))
        dialog._on_drag_end()

        header = self._stored_header()
        self.assertAlmostEqual(header["hospital_font_mm"], 3.0)
        self.assertEqual(header["hospital_color"], "#E53935")
        self.assertIsNotNone(header["hospital_x_mm"])
        self.assertGreater(header["hospital_x_mm"], 2.0)
        self.assertAlmostEqual(
            float(dialog._header_style_vars["hospital"]["x"].get()),
            header["hospital_x_mm"], places=2)


if __name__ == "__main__":
    unittest.main()
