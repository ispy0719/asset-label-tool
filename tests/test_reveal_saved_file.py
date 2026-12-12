# -*- coding: utf-8 -*-
"""保存完成后应定位到生成的文件。"""
from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import app as label_app                                           # noqa: E402


class TestRevealSavedFile(unittest.TestCase):
    def _app(self):
        app = object.__new__(label_app.App)
        app.log = mock.Mock()
        return app

    def test_windows_reveal_selects_file(self):
        app = self._app()
        path = os.path.abspath(os.path.join("tmp", "label.pdf"))
        with mock.patch.object(label_app.os.path, "exists",
                               return_value=True), \
                mock.patch.object(label_app.os, "name", "nt"), \
                mock.patch.object(label_app.subprocess, "Popen") as popen:
            app._reveal_saved_file(path)

        command = popen.call_args.args[0]
        self.assertEqual(command, ["explorer.exe", f"/select,{path}"])

    def test_missing_file_is_logged_without_opening(self):
        app = self._app()
        with mock.patch.object(label_app.os.path, "exists",
                               return_value=False), \
                mock.patch.object(label_app.subprocess, "Popen") as popen:
            app._reveal_saved_file("missing.pdf")

        popen.assert_not_called()
        app.log.assert_called_once()


if __name__ == "__main__":
    unittest.main()
