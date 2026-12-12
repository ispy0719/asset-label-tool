# -*- coding: utf-8 -*-
"""PNG 导出安全门禁（P2-9）：逐张二维码校验、同名不覆盖、快照渲染、停止。

覆盖需求：
a) 单张二维码解不出来 → 只跳过该张，其余合格标签照常导出；
   全部解不出来 → 不导出任何文件；
b) 同一目录重复导出同名文件 → 自动加序号，不覆盖历史文件；
c) worker 只用任务快照里的渲染器（不读运行中模板）；
d) 停止 → stopped 事件，已保存文件保留，不报 png_done。
"""
from __future__ import annotations

import os
import queue
import sys
import tempfile
import threading
import unittest
from unittest import mock

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import app as label_app                                           # noqa: E402
import label_template as lt                                       # noqa: E402


class FakeRenderer:
    dpi = 203
    W = 24
    H = 12

    def __init__(self, color=255):
        self.color = color

    def render(self, _row):
        return Image.new("L", (self.W, self.H), self.color)

    def qr_payload(self, row):
        return f"row:{row.get('row')}"

    def layout_audit(self, _row):
        return []

    def sheet_geometry(self):
        return {"enabled": False, "page_w": self.W, "page_h": self.H,
                "left": 0, "top": 0, "gap_x": 0, "gap_y": 0,
                "cols": 1, "rows": 1}


def rows(count=2):
    # 编号与 Excel 行号同步（第 2 行 -> C1/Z1），与导出文件名断言一致。
    return [{"row": 2 + i, "cz": f"C{i + 1}", "zc": f"Z{i + 1}",
             "name": f"资产{i}", "dept": "信息科"} for i in range(count)]


def make_app():
    app = object.__new__(label_app.App)
    app._stop_flag = threading.Event()
    app._ui_q = queue.Queue()
    app.file_path = ""
    app.meta = {"sheet": "Sheet1", "header_row": 0}
    app.label_override_cfg = {"files": {}}
    app._layout_audit_seq = 0
    app._current_template = lambda: lt.default_template("60x40")
    app._make_renderer = lambda *_a, **_k: FakeRenderer()
    app._renderer_for_row = lambda *_a, **_k: FakeRenderer()
    return app


def drain(app):
    out = []
    while not app._ui_q.empty():
        out.append(app._ui_q.get())
    return out


class PngSafetyTest(unittest.TestCase):
    def test_single_bad_qr_is_skipped_and_others_exported(self):
        app = make_app()
        items = rows(2)
        app.rows = items
        snap = app._build_task_snapshot(items)
        directory = tempfile.mkdtemp(prefix="png_badqr_")

        def fake_verify(_image, payload):
            row = int(str(payload).split(":")[1])
            return {"ok": row != 2, "required_fields": 3}

        with mock.patch.object(label_app, "verify",
                               side_effect=fake_verify):
            app._png_export_worker(snap, directory)
        files = os.listdir(directory)
        self.assertEqual(len(files), 1)
        self.assertIn("Z2", files[0])           # 只导出第 3 行（C2_Z2）
        messages = drain(app)
        kinds = [kind for kind, _ in messages]
        self.assertIn("png_done", kinds)
        self.assertNotIn("png_error", kinds)
        logs = [payload for kind, payload in messages if kind == "log"]
        self.assertTrue(any("[二维码] 跳过第 2 行" in line for line in logs))
        done = [p for k, p in messages if k == "png_done"][0]
        self.assertTrue(any("二维码无法完整解码" in e for e in done[3]))

    def test_all_bad_qr_exports_nothing(self):
        app = make_app()
        items = rows(2)
        app.rows = items
        snap = app._build_task_snapshot(items)
        directory = tempfile.mkdtemp(prefix="png_allbad_")
        with mock.patch.object(label_app, "verify",
                               return_value={"ok": False,
                                             "required_fields": 3}):
            app._png_export_worker(snap, directory)
        self.assertEqual(os.listdir(directory), [])
        messages = drain(app)
        kinds = [kind for kind, _ in messages]
        self.assertIn("png_error", kinds)
        self.assertNotIn("png_done", kinds)
        error = [p for k, p in messages if k == "png_error"][0]
        self.assertIn("未导出任何文件", error)
        self.assertIn("二维码", error)

    def test_verify_is_called_for_every_label(self):
        app = make_app()
        items = rows(3)
        app.rows = items
        snap = app._build_task_snapshot(items)
        directory = tempfile.mkdtemp(prefix="png_verify_")
        with mock.patch.object(label_app, "verify",
                               return_value={"ok": True}) as verify:
            app._png_export_worker(snap, directory)
        self.assertEqual(verify.call_count, 3)
        self.assertEqual(len(os.listdir(directory)), 3)

    def test_same_name_is_not_overwritten(self):
        app = make_app()
        items = rows(2)
        app.rows = items
        snap = app._build_task_snapshot(items)
        directory = tempfile.mkdtemp(prefix="png_dup_")
        with mock.patch.object(label_app, "verify",
                               return_value={"ok": True}):
            app._png_export_worker(snap, directory)
            first = sorted(os.listdir(directory))
            app._png_export_worker(snap, directory)
            second = sorted(os.listdir(directory))
        self.assertEqual(len(first), 2)
        self.assertEqual(len(second), 4)
        # 第一次导出的两个文件原样保留；第二次全部落到“(2)”新文件名。
        self.assertEqual(set(second) - set(first),
                         {name.replace(".png", "(2).png") for name in first})
        self.assertTrue(all(name.endswith(".png") for name in second))

    def test_stop_after_partial_export_keeps_saved_files(self):
        app = make_app()
        items = rows(2)
        app.rows = items
        snap = app._build_task_snapshot(items)
        directory = tempfile.mkdtemp(prefix="png_stop_partial_")
        real_save = Image.Image.save

        def save_then_stop(self_image, path, *args, **kwargs):
            real_save(self_image, path, *args, **kwargs)
            app._stop_flag.set()

        with mock.patch.object(label_app, "verify",
                               return_value={"ok": True}), \
                mock.patch.object(Image.Image, "save", save_then_stop):
            app._png_export_worker(snap, directory)
        messages = drain(app)
        kinds = [kind for kind, _ in messages]
        self.assertIn("stopped", kinds)
        self.assertNotIn("png_done", kinds)
        self.assertNotIn("png_error", kinds)
        payload = [p for k, p in messages if k == "stopped"][0]
        self.assertEqual(payload["stage"], "导出 PNG")
        self.assertEqual(payload["done"], 1)
        self.assertEqual(payload["total"], 2)
        self.assertEqual(len(os.listdir(directory)), 1)

    def test_unique_output_path_unit(self):
        folder = tempfile.mkdtemp(prefix="png_unique_")
        path = os.path.join(folder, "甲.png")
        self.assertEqual(label_app._unique_output_path(path), path)
        open(path, "wb").close()
        second = label_app._unique_output_path(path)
        self.assertEqual(os.path.basename(second), "甲(2).png")
        open(second, "wb").close()
        third = label_app._unique_output_path(path)
        self.assertEqual(os.path.basename(third), "甲(3).png")


if __name__ == "__main__":
    unittest.main()
