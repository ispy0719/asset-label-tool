# -*- coding: utf-8 -*-
"""停止语义统一（P2-4）：审核/打印/PDF/PNG 都响应停止，UI 显示“已停止”。

覆盖需求：
a) 打印预校验阶段停止 → stopped(0/N)，不是 done；
b) 打印发送中途停止 → stopped(已发送/计划)，不导出副本、不显示完成；
c) PDF 预校验停止 / 生成阶段停止 → stopped，无 error、无半截 PDF；
d) PNG 导出停止 → stopped，已保存文件保留；
e) UI 停止分支文案含“已停止”，不弹 showerror；
f) 审核线程在跑时点停止 → 审核序号递增、旧结果作废、状态为“已停止”。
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
    W = 20
    H = 10

    def __init__(self, marker="A"):
        self.marker = marker

    def render(self, _row):
        return Image.new("L", (self.W, self.H), 255)

    def qr_payload(self, _row):
        return "payload"

    def layout_audit(self, _row):
        return []

    def sheet_geometry(self):
        return {"enabled": False, "page_w": self.W, "page_h": self.H,
                "left": 0, "top": 0, "gap_x": 0, "gap_y": 0,
                "cols": 1, "rows": 1}


def rows(count=3):
    return [{"row": 2 + i, "cz": f"C{i}", "zc": f"Z{i}",
             "name": f"资产{i}", "dept": "信息科"} for i in range(count)]


def make_app(items=None):
    """object.__new__：不创建 Tk 窗口。"""
    app = object.__new__(label_app.App)
    app._stop_flag = threading.Event()
    app._ui_q = queue.Queue()
    app._layout_audit_seq = 0
    app._layout_audit_thread = None
    app._layout_audit_results = []
    app._layout_audit_completed_sig = "sig"
    app.file_path = ""
    app.meta = {"sheet": "Sheet1", "header_row": 0}
    app.rows = list(items or [])
    app.label_override_cfg = {"files": {}}
    app._current_template = lambda: lt.default_template("60x40")
    app._make_renderer = lambda *_a, **_k: FakeRenderer()
    app._renderer_for_row = lambda *_a, **_k: FakeRenderer()
    return app


def snapshot(app, items, dpi=203):
    return app._build_task_snapshot(items, dpi=dpi)


def drain(app):
    out = []
    while not app._ui_q.empty():
        out.append(app._ui_q.get())
    return out


def kinds(messages):
    return [kind for kind, _ in messages]


class PrintStopTest(unittest.TestCase):
    def test_stop_during_precheck_reports_stopped_not_done(self):
        app = make_app(rows())
        snap = snapshot(app, app.rows)
        app._stop_flag.set()
        with mock.patch.object(label_app, "verify",
                               return_value={"ok": True}), \
                mock.patch.object(label_app, "print_labels") as printer:
            app._print_worker(snap, "test-printer", guard=True)
        printer.assert_not_called()
        messages = drain(app)
        self.assertIn("stopped", kinds(messages))
        self.assertNotIn("done", kinds(messages))
        self.assertNotIn("error", kinds(messages))
        payload = [p for k, p in messages if k == "stopped"][0]
        self.assertEqual(payload["stage"], "打印预校验")
        self.assertEqual((payload["done"], payload["total"]), (0, 3))

    def test_stop_during_send_reports_partial_and_keeps_export_skipped(self):
        app = make_app(rows())
        snap = snapshot(app, app.rows)
        planned = []

        def fake_print(items, **_kwargs):
            planned.extend(items)
            app._stop_flag.set()
            return [1, 2]

        app._export_unapproved_after_success = mock.Mock()
        with mock.patch.object(label_app, "verify",
                               return_value={"ok": True}), \
                mock.patch.object(label_app, "print_labels",
                                  side_effect=fake_print):
            app._print_worker(snap, "test-printer", guard=True)
        app._export_unapproved_after_success.assert_not_called()
        messages = drain(app)
        payload = [p for k, p in messages if k == "stopped"][0]
        self.assertEqual(payload["stage"], "发送标签")
        self.assertEqual((payload["done"], payload["total"]), (2, 3))
        self.assertNotIn("done", kinds(messages))
        self.assertNotIn("error", kinds(messages))


class PdfStopTest(unittest.TestCase):
    def test_stop_during_precheck_reports_stopped(self):
        app = make_app(rows())
        snap = snapshot(app, app.rows)
        app._stop_flag.set()
        with mock.patch.object(label_app, "write_label_pdf") as writer:
            app._pdf_worker(snap, os.path.join(tempfile.mkdtemp(), "x.pdf"),
                            True)
        writer.assert_not_called()
        messages = drain(app)
        self.assertIn("stopped", kinds(messages))
        self.assertNotIn("error", kinds(messages))
        self.assertNotIn("done", kinds(messages))
        payload = [p for k, p in messages if k == "stopped"][0]
        self.assertEqual(payload["stage"], "生成 PDF（预校验）")

    def test_stop_during_page_writing_is_not_an_error(self):
        app = make_app(rows())
        snap = snapshot(app, app.rows)
        out = os.path.join(tempfile.mkdtemp(prefix="pdf_stop_"), "x.pdf")

        def fake_write(images, path, dpi=300):
            iterator = iter(images)
            next(iterator)                    # 第一页生成完成
            app._stop_flag.set()
            for _ in iterator:                # 第二页开始前触发停止
                pass
            return 1

        with mock.patch.object(label_app, "verify",
                               return_value={"ok": True}), \
                mock.patch.object(label_app, "write_label_pdf",
                                  side_effect=fake_write):
            app._pdf_worker(snap, out, True)

        messages = drain(app)
        self.assertIn("stopped", kinds(messages))
        self.assertNotIn("error", kinds(messages))
        self.assertNotIn("pdf_done", kinds(messages))
        self.assertFalse(os.path.exists(out))
        payload = [p for k, p in messages if k == "stopped"][0]
        self.assertEqual(payload["stage"], "生成 PDF")


class PngStopTest(unittest.TestCase):
    def test_stop_before_export_reports_stopped_and_writes_nothing(self):
        app = make_app(rows())
        snap = snapshot(app, app.rows)
        app._stop_flag.set()
        directory = tempfile.mkdtemp(prefix="png_stop_")
        with mock.patch.object(label_app, "verify",
                               return_value={"ok": True}):
            app._png_export_worker(snap, directory)
        self.assertEqual(os.listdir(directory), [])
        messages = drain(app)
        payload = [p for k, p in messages if k == "stopped"][0]
        self.assertEqual(payload["stage"], "导出 PNG（校验）")
        self.assertEqual((payload["done"], payload["total"]), (0, 3))
        self.assertNotIn("png_done", kinds(messages))
        self.assertNotIn("png_error", kinds(messages))


class StopUiTest(unittest.TestCase):
    def _ui_app(self):
        app = object.__new__(label_app.App)
        app._ui_q = queue.Queue()
        app.pb = mock.Mock()
        app._task_progress = None
        app.after = lambda *_a, **_k: None
        app._set_busy = mock.Mock()
        app._close_task_progress = mock.Mock()
        app.status = mock.Mock()
        app.log = mock.Mock()
        return app

    def test_stopped_message_shows_stopped_not_done(self):
        app = self._ui_app()
        app._ui_q.put(("stopped", label_app._stopped_payload(
            "发送标签", 2, 5, "不再导出副本")))
        with mock.patch.object(label_app.messagebox, "showinfo") as info, \
                mock.patch.object(label_app.messagebox, "showerror") as error:
            app._poll_ui()
        error.assert_not_called()
        info.assert_called_once()
        title, body = info.call_args.args[0], info.call_args.args[1]
        self.assertEqual(title, "已停止")
        self.assertIn("已停止", body)
        self.assertIn("2/5", body)
        self.assertIn("未处理 3", body)
        self.assertNotIn("完成", app.status.call_args.args[0])
        self.assertNotIn("完成", body)
        app._set_busy.assert_called_once_with(False)

    def test_done_message_still_reports_completion(self):
        app = self._ui_app()
        app._ui_q.put(("done", (5, 5)))
        app._poll_ui()
        self.assertIn("完成", app.status.call_args.args[0])


class AuditStopTest(unittest.TestCase):
    def test_stop_during_audit_invalidates_results(self):
        app = make_app(rows())
        app._layout_audit_thread = mock.Mock()
        app._layout_audit_thread.is_alive.return_value = True
        app._layout_audit_completed_sig = "old"
        app._layout_audit_results = [{"row": {"row": 2}}]
        seq_before = app._layout_audit_seq
        app._close_task_progress = mock.Mock()
        app._set_busy = mock.Mock()
        app.status = mock.Mock()
        app.log = mock.Mock()
        app.btn_layout_audit = mock.Mock()

        app.stop_print()
        self.assertTrue(app._stop_flag.is_set())
        self.assertGreater(app._layout_audit_seq, seq_before)
        self.assertIsNone(app._layout_audit_completed_sig)
        self.assertEqual(app._layout_audit_results, [])
        self.assertIn("已停止", app.status.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
