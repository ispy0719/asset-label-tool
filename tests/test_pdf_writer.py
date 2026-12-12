from __future__ import annotations

import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

from PIL import Image, ImageDraw  # noqa: E402

from pdf_writer import write_label_pdf  # noqa: E402
import app as label_app  # noqa: E402


def sample_image(value):
    image = Image.new("L", (180, 120), 255)
    ImageDraw.Draw(image).text((10, 10), str(value), fill=0)
    return image


class TestPdfWriter(unittest.TestCase):
    def test_multipage_pdf_is_nonempty_and_valid_header(self):
        out = os.path.join(tempfile.mkdtemp(prefix="label_pdf_"), "labels.pdf")
        pages = write_label_pdf(
            (sample_image(i) for i in range(2)), out, dpi=300)
        self.assertEqual(pages, 2)
        self.assertGreater(os.path.getsize(out), 100)
        with open(out, "rb") as f:
            data = f.read()
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        self.assertIn(b"/Count 2", data)
        self.assertTrue(data.rstrip().endswith(b"%%EOF"))

    def test_pdf_virtual_printer_detection(self):
        self.assertTrue(label_app._is_pdf_printer("Microsoft Print to PDF"))
        self.assertFalse(label_app._is_pdf_printer("DASCOM DL-210Z"))

    def test_rgb_colored_label_is_written_as_device_rgb(self):
        out = os.path.join(tempfile.mkdtemp(prefix="label_pdf_rgb_"),
                           "color.pdf")
        image = Image.new("RGB", (180, 120), "white")
        ImageDraw.Draw(image).text((10, 10), "RED", fill="#C00000")
        pages = write_label_pdf([image], out, dpi=300)
        self.assertEqual(pages, 1)
        with open(out, "rb") as f:
            data = f.read()
        self.assertIn(b"/ColorSpace /DeviceRGB", data)
        self.assertNotIn(b"/ColorSpace /DeviceGray", data)

    def test_pdf_name_uses_required_field_values(self):
        row = {
            "cz": "310001", "zc": "Z-001", "name": "打印机",
            "raw": {"资产编号": "Z-001", "供应商": "甲供应商"},
        }
        fields = [
            {"source": "资产编号", "label": "资产编号", "key": "zc"},
            {"source": "供应商", "label": "供应商", "key": None},
        ]
        self.assertEqual(
            label_app._pdf_initial_filename([row], fields),
            "Z-001_甲供应商.pdf")
        self.assertEqual(
            label_app._pdf_initial_filename([row, row], fields),
            "Z-001_甲供应商_等2张.pdf")


if __name__ == "__main__":
    unittest.main()
