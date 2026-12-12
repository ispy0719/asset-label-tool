from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-app"))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))

import app as label_app  # noqa: E402


class TestTooltipImage(unittest.TestCase):
    def test_skip_rows_image_has_readable_table_rows(self):
        image = label_app._skip_rows_help_image()
        self.assertEqual(image.size, (650, 284))
        self.assertGreater(len(image.getcolors(maxcolors=20000)), 50)
        path = os.path.join(ROOT, "label-app", "help-images",
                            "skip_rows_real_excel.png")
        self.assertTrue(os.path.isfile(path))


if __name__ == "__main__":
    unittest.main()
