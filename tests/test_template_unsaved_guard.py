# -*- coding: utf-8 -*-
"""模板关闭前必须识别未保存修改。"""
from __future__ import annotations

import json
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

from template_dialog import LabelTemplateDialog                  # noqa: E402


class TestTemplateUnsavedGuard(unittest.TestCase):
    def test_unsaved_changes_are_detected(self):
        dialog = object.__new__(LabelTemplateDialog)
        dialog.config_data = {"version": 1, "name": "before"}
        dialog._saved_snapshot = json.dumps(
            dialog.config_data, ensure_ascii=False, sort_keys=True)
        dialog._flush_pending_field_edit = mock.Mock()

        self.assertFalse(dialog._has_unsaved_changes())
        dialog.config_data["name"] = "after"
        self.assertTrue(dialog._has_unsaved_changes())

    def test_close_can_stay_open_or_save_or_discard(self):
        dialog = object.__new__(LabelTemplateDialog)
        dialog._has_unsaved_changes = mock.Mock(return_value=True)
        dialog._save = mock.Mock()
        dialog.destroy = mock.Mock()

        with mock.patch(
                "template_dialog.messagebox.askyesnocancel",
                return_value=None):
            dialog._cancel()
        dialog.destroy.assert_not_called()
        dialog._save.assert_not_called()

        with mock.patch(
                "template_dialog.messagebox.askyesnocancel",
                return_value=True):
            dialog._cancel()
        dialog._save.assert_called_once()
        dialog.destroy.assert_not_called()

        with mock.patch(
                "template_dialog.messagebox.askyesnocancel",
                return_value=False):
            dialog._cancel()
        self.assertEqual(dialog.result_config, None)
        dialog.destroy.assert_called_once()


if __name__ == "__main__":
    unittest.main()
