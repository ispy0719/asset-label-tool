# -*- coding: utf-8 -*-
"""Logo 遮挡的文字/二维码必须走真实 UI 链路被审核出来。

覆盖：
1. ``audit_rows`` 逐行检查 Logo 遮挡文字（含单标签覆盖模板）。
2. ``audit_rows`` 逐行检查 Logo 遮挡二维码保护区。
3. 保存/换图后旧全量审核结果失效，不允许复用缓存。
4. 真实 Tk 模板对话框：拖动 Logo 压文字/二维码后，Logo 页签红字与
   预览下方警告立即出现。
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from unittest import mock

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import label_template as lt                                      # noqa: E402
from label_audit import audit_rows, problem_text                  # noqa: E402
from label_renderer import LabelRenderer                          # noqa: E402

ROW = {
    "row": 2,
    "dept": "信息科（黄）",
    "name": "高清视讯终端",
    "model": "视联动力：Venus-MGO-HDU2",
    "date": "2025-11-19",
    "cz": "310101E00000000000000008",
    "zc": "06-00-0-0-00-0000-0001",
}
SECOND_ROW = dict(ROW, row=9, zc="06-00-0-0-00-0000-0002")


def make_logo(size=(240, 120)) -> str:
    folder = tempfile.mkdtemp(prefix="label_logo_ui_")
    path = os.path.join(folder, "logo.png")
    Image.new("RGB", size, (192, 0, 0)).save(path)
    return path


def logo_template(path: str, **logo) -> dict:
    template = lt.default_template("60x40")
    template["logo"].update({
        "visible": True, "path": path,
        "width_mm": 20.0, "height_mm": 8.0,
    })
    template["logo"].update(logo)
    return lt.normalize_template(template, "60x40")


class TestAuditRowsLogoOverlap(unittest.TestCase):
    def test_rows_report_logo_over_text_with_field_names(self):
        template = logo_template(make_logo(), x_mm=2.0, y_mm=5.2)
        results = audit_rows([ROW], template)
        self.assertEqual(len(results), 1)
        problems = [item[0] for item in results[0]["problems"]]
        self.assertIn("Logo遮挡文字", problems)
        self.assertIn("科室", results[0]["text"])
        self.assertNotIn("Logo遮挡二维码保护区", results[0]["text"])

    def test_rows_report_logo_over_qr_protected_area(self):
        template = logo_template(
            make_logo(size=(200, 200)), x_mm=40.0, y_mm=20.0,
            width_mm=15.0, height_mm=15.0)
        results = audit_rows([ROW], template)
        self.assertEqual(len(results), 1)
        self.assertIn("Logo遮挡二维码保护区", results[0]["text"])

    def test_per_label_override_still_checks_logo(self):
        base = lt.default_template("60x40")
        override = logo_template(make_logo(), x_mm=2.0, y_mm=5.2)
        results = audit_rows(
            [ROW, SECOND_ROW], base,
            template_for_row=lambda row: (
                override if row["row"] == ROW["row"] else base))
        self.assertEqual([item["row"]["row"] for item in results], [2])
        self.assertIn("Logo遮挡文字", results[0]["text"])
        self.assertIn("科室", results[0]["text"])

    def test_problem_text_names_logo_obstacles(self):
        self.assertEqual(
            problem_text(("Logo遮挡文字", "value:dept、value:model"),
                         lt.default_template("60x40")),
            "Logo遮挡文字：科室、型号")
        self.assertEqual(
            problem_text(("Logo遮挡二维码保护区", 40.0, 20.0)),
            "Logo遮挡二维码保护区")


class TestLayoutAuditCacheInvalidation(unittest.TestCase):
    def _app(self, template):
        import app as label_app
        application = object.__new__(label_app.App)
        application.rows = [dict(ROW)]
        application.file_path = ""
        application.meta = {"sheet": "Sheet1"}
        application.label_override_cfg = {"files": {}}
        application._current_template = lambda: template
        application._layout_audit_results = []
        application._layout_audit_total = 0
        application._layout_audit_template_sig = None
        application._layout_audit_completed_sig = None
        application._layout_audit_seq = 0
        application._layout_audit_thread = None
        application._primary_key_audit_sig = None
        application.btn_layout_audit = mock.Mock()
        return application

    def test_reset_invalidates_completed_audit(self):
        app = self._app(lt.default_template("60x40"))
        app._layout_audit_completed_sig = app._audit_signature()
        self.assertTrue(app._has_current_layout_audit())
        app._reset_layout_audit()
        self.assertFalse(app._has_current_layout_audit())
        self.assertEqual(app._layout_audit_results, [])

    def test_replacing_logo_image_invalidates_signature(self):
        path = make_logo()
        template = logo_template(path, x_mm=2.0, y_mm=5.2)
        app = self._app(template)
        app._layout_audit_completed_sig = app._audit_signature()
        self.assertTrue(app._has_current_layout_audit())
        before = app._layout_template_signature()
        # 同尺寸换图：内容变了，旧审核必须失效
        Image.new("RGB", (240, 120), (0, 0, 200)).save(path)
        after = app._layout_template_signature()
        self.assertNotEqual(before, after)
        self.assertFalse(app._has_current_layout_audit())

    def test_stale_results_are_not_reused(self):
        app = self._app(lt.default_template("60x40"))
        app._layout_audit_results = [{"row": dict(ROW), "problems": []}]
        app._layout_audit_template_sig = app._layout_template_signature()
        app._layout_audit_completed_sig = "old-template"
        app.start_layout_audit = mock.Mock()
        app._open_layout_audit_dialog = mock.Mock()

        app.open_layout_audit_results()

        app._open_layout_audit_dialog.assert_not_called()
        app.start_layout_audit.assert_called_once_with(auto_open=True)

    def test_logo_conflict_is_skipped_even_with_saved_override(self):
        template = logo_template(make_logo(), x_mm=2.0, y_mm=5.2)
        app = self._app(template)
        result = audit_rows([ROW], template)[0]
        app._layout_audit_completed_sig = app._layout_template_signature()
        app._layout_audit_results = [result]
        app._has_saved_label_override = lambda _row: True

        printable, skipped, confirmed = app._printable_audit_items([dict(ROW)])

        self.assertEqual(printable, [])
        self.assertEqual(len(skipped), 1)
        self.assertEqual(confirmed, 0)
        self.assertIn("Logo遮挡", str(result["problems"]))

    def test_print_worker_skips_logo_conflict_even_with_override(self):
        import queue
        import threading
        import app as label_app
        application = object.__new__(label_app.App)
        application._stop_flag = threading.Event()
        application._ui_q = queue.Queue()
        template = logo_template(make_logo(), x_mm=2.0, y_mm=5.2)
        application._current_template = lambda: template
        application._template_for_row = lambda _row: template
        application._has_saved_label_override = lambda _row: True

        class FakeRenderer:
            def render(self, _row):
                return Image.new("L", (10, 10), 255)

            def qr_payload(self, _row):
                return "payload"

            def layout_audit(self, _row):
                return [("Logo遮挡文字", "value:dept")]

        application._make_renderer = lambda *_a: FakeRenderer()
        application._renderer_for_row = lambda *_a: FakeRenderer()

        with mock.patch.object(
                label_app, "verify", return_value={"ok": True}), \
                mock.patch.object(
                    label_app, "print_labels",
                    return_value=[1]) as print_labels:
            application._print_worker([dict(ROW)], "test-printer", guard=True)

        print_labels.assert_not_called()
        messages = []
        while not application._ui_q.empty():
            messages.append(application._ui_q.get())
        errors = [payload for kind, payload in messages if kind == "error"]
        self.assertTrue(errors)
        self.assertIn("都不合格", errors[0])
        self.assertIn("Logo遮挡", errors[0])


class TestTemplateDialogLogoWarning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        try:
            cls.root = tk.Tk()
            # 预览画布要真实映射才有尺寸；窗口保持最小，避免挡住桌面。
            cls.root.geometry("160x80+0+0")
            cls.root.update()
        except Exception as exc:                    # 无显示器 / 无 Tk
            raise unittest.SkipTest(f"无图形环境: {exc}")
        import ui_theme
        ui_theme.apply_theme(cls.root)
        from template_dialog import LabelTemplateDialog
        cls.dialog_class = LabelTemplateDialog

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        config = lt.default_config()
        self.dialog = self.dialog_class(
            self.root, config, config["active_template_id"])
        self.dialog.geometry("1080x900+40+30")
        self.pump()

    def tearDown(self):
        try:
            if self.dialog.winfo_exists():
                self.dialog.destroy()
        except Exception:
            pass

    def pump(self, rounds=25, delay=0.02):
        for _ in range(rounds):
            self.dialog.update()
            time.sleep(delay)

    def _drag_logo_to(self, box):
        origin = self.dialog._preview_origin
        logo_box = self.dialog._preview_region_boxes.get("logo")
        self.assertIsNotNone(logo_box, "预览里没有 Logo 命中区")
        start = (origin[0] + (logo_box[0] + logo_box[2]) // 2,
                 origin[1] + (logo_box[1] + logo_box[3]) // 2)
        target = (origin[0] + (box[0] + box[2]) // 2,
                  origin[1] + (box[1] + box[3]) // 2)
        canvas = self.dialog.preview_canvas
        canvas.event_generate("<ButtonPress-1>", x=int(start[0]),
                              y=int(start[1]))
        self.pump(rounds=3)
        steps = 8
        for index in range(1, steps + 1):
            x = int(start[0] + (target[0] - start[0]) * index / steps)
            y = int(start[1] + (target[1] - start[1]) * index / steps)
            canvas.event_generate("<B1-Motion>", x=x, y=y, state=0x0100)
            self.pump(rounds=2)
        canvas.event_generate("<ButtonRelease-1>", x=int(target[0]),
                              y=int(target[1]))
        self.pump()

    def _choose_logo(self):
        from template_dialog import filedialog
        path = make_logo()
        with mock.patch.object(filedialog, "askopenfilename",
                               return_value=path):
            self.dialog._choose_logo()
        self.pump()

    def test_dragging_logo_over_header_warns_in_tab_and_preview(self):
        self._choose_logo()
        header = self.dialog._preview_region_boxes.get("header")
        self.assertIsNotNone(header)
        self.assertEqual(self.dialog.lbl_logo_warning.cget("text"), "")

        self._drag_logo_to(header)

        tab_text = self.dialog.lbl_logo_warning.cget("text")
        preview_text = self.dialog.lbl_layout_warning.cget("text")
        self.assertIn("Logo遮挡文字", tab_text)
        self.assertIn("页眉", tab_text)
        self.assertIn("Logo遮挡文字", preview_text)
        self.assertNotIn("当前内容放不下", preview_text)
        self.assertEqual(
            str(self.dialog.lbl_logo_warning.cget("foreground")).lower(),
            "#c00000")

    def test_dragging_logo_over_qr_warns_in_tab_and_preview(self):
        self._choose_logo()
        qr_box = self.dialog._preview_region_boxes.get("qr_protected")
        self.assertIsNotNone(qr_box)

        self._drag_logo_to(qr_box)

        tab_text = self.dialog.lbl_logo_warning.cget("text")
        preview_text = self.dialog.lbl_layout_warning.cget("text")
        self.assertIn("Logo遮挡二维码保护区", tab_text)
        self.assertIn("Logo遮挡二维码保护区", preview_text)

    def test_moving_logo_back_to_blank_clears_warning(self):
        self._choose_logo()
        header = self.dialog._preview_region_boxes.get("header")
        self._drag_logo_to(header)
        self.assertIn("Logo遮挡文字",
                      self.dialog.lbl_logo_warning.cget("text"))

        self.dialog._set_active_region("logo")
        self.dialog._place_logo_in_blank()
        self.dialog._sync_current()
        self.dialog._refresh_preview()
        self.pump()

        self.assertEqual(self.dialog.lbl_logo_warning.cget("text"), "")


if __name__ == "__main__":
    unittest.main()
