# -*- coding: utf-8 -*-
"""配置原子写（P2-7）：临时文件 + os.replace，失败抛给上层且不留半截 JSON。

覆盖需求：
a) 写入过程抛异常时，目标文件保持旧内容，临时文件被清理；
b) save_app_config / save_label_overrides / label_template.save_config
   不再静默吞异常，失败会向上抛；
c) App._persist_app_config 失败时弹“设置未保存”；
d) 单行模板保存失败时回滚内存，不假装已保存。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import app as label_app                                           # noqa: E402
import atomic_io                                                  # noqa: E402
import label_template as lt                                       # noqa: E402


def read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def tmp_files(folder):
    return [name for name in os.listdir(folder) if name.startswith(".tmp-")]


class AtomicWriteTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="atomic_json_")
        self.path = os.path.join(self.folder, "config.json")

    def test_failure_keeps_old_file_and_cleans_temp(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"old": True}, f)
        with mock.patch.object(atomic_io.json, "dump",
                               side_effect=OSError("磁盘已满")):
            with self.assertRaises(OSError):
                atomic_io.atomic_write_json(self.path, {"new": True})
        self.assertEqual(read(self.path), {"old": True})
        self.assertEqual(tmp_files(self.folder), [])

    def test_replace_failure_keeps_old_file(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"old": True}, f)
        with mock.patch.object(atomic_io.os, "replace",
                               side_effect=PermissionError("只读")):
            with self.assertRaises(PermissionError):
                atomic_io.atomic_write_json(self.path, {"new": True})
        self.assertEqual(read(self.path), {"old": True})
        self.assertEqual(tmp_files(self.folder), [])

    def test_success_writes_new_content_without_temp_leftovers(self):
        atomic_io.atomic_write_json(self.path, {"v": 2})
        self.assertEqual(read(self.path), {"v": 2})
        self.assertEqual(tmp_files(self.folder), [])


class ConfigSaversRaiseTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="config_save_")

    def test_save_app_config_does_not_swallow_errors(self):
        with mock.patch.object(label_app, "CONFIG_PATH",
                               os.path.join(self.folder, "config.json")), \
                mock.patch.object(label_app, "atomic_write_json",
                                  side_effect=OSError("只读")):
            with self.assertRaises(OSError):
                label_app.save_app_config({"a": 1})

    def test_save_app_config_writes_atomically(self):
        path = os.path.join(self.folder, "config.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"old": 1}, f)
        with mock.patch.object(label_app, "CONFIG_PATH", path), \
                mock.patch.object(label_app, "atomic_write_json",
                                  side_effect=OSError("写失败")):
            with self.assertRaises(OSError):
                label_app.save_app_config({"new": 2})
        self.assertEqual(read(path), {"old": 1})

    def test_save_label_overrides_does_not_swallow_errors(self):
        with mock.patch.object(label_app, "atomic_write_json",
                               side_effect=OSError("只读")):
            with self.assertRaises(OSError):
                label_app.save_label_overrides({"files": {}})

    def test_template_save_config_propagates_failure(self):
        path = os.path.join(self.folder, "label-templates.json")
        config = lt.load_config(path)[0]
        with mock.patch.object(lt, "atomic_write_json",
                               side_effect=OSError("只读")):
            with self.assertRaises(OSError):
                lt.save_config(path, config)
        self.assertFalse(os.path.exists(path))


class AppConfigWarningTest(unittest.TestCase):
    def _app(self):
        app = object.__new__(label_app.App)
        app.cfg = {"printer": "X"}
        app.status = mock.Mock()
        app.log = mock.Mock()
        return app

    def test_persist_failure_shows_warning_and_returns_false(self):
        app = self._app()
        with mock.patch.object(label_app, "save_app_config",
                               side_effect=OSError("只读")), \
                mock.patch.object(label_app.messagebox,
                                  "showwarning") as warning:
            self.assertFalse(app._persist_app_config("保存打印机"))
        warning.assert_called_once()
        self.assertIn("未能写入配置", warning.call_args.args[1])
        self.assertIn("未保存", app.status.call_args.args[0])
        self.assertTrue(app.log.called)

    def test_persist_success_no_warning(self):
        app = self._app()
        with mock.patch.object(label_app, "save_app_config") as save, \
                mock.patch.object(label_app.messagebox,
                                  "showwarning") as warning:
            self.assertTrue(app._persist_app_config("保存打印机"))
        save.assert_called_once_with(app.cfg)
        warning.assert_not_called()

    def test_label_override_failure_rolls_back_memory(self):
        app = self._app()
        app.label_override_cfg = {"files": {}}
        app.file_path = ""
        app.meta = {"sheet": "Sheet1"}
        app._current_template = lambda: lt.default_template("60x40")
        app._preview_cache = {}
        app._reset_layout_audit = mock.Mock()
        with mock.patch.object(label_app, "save_label_overrides",
                               side_effect=OSError("只读")), \
                mock.patch.object(label_app.messagebox,
                                  "showerror") as error:
            ok = app.save_label_override({"row": 5}, lt.default_template("60x40"))
        self.assertFalse(ok)
        self.assertEqual(app.label_override_cfg["files"].get(""), {})
        error.assert_called_once()
        app._reset_layout_audit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
