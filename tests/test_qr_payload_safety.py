# -*- coding: utf-8 -*-
"""二维码内容安全：字段自由配置 + 密度/隐私提示，载荷始终取 Excel 原值。

覆盖需求：
a) ``qr_payload_stats`` 正确统计字段数、字符数、UTF-8 字节数与密度等级；
b) 二维码字段可自由勾选/增加，高密度只警告，不自动删字段；
c) 二维码载荷使用 Excel 原始值，不采用标签上的人工内容；
d) 二维码内容页显示字段数/字符数/字节数/密度等级，并对明文隐私给出提示。
"""
from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import label_template as lt                                       # noqa: E402
import template_dialog as td                                      # noqa: E402
from label_renderer import LabelRenderer, qr_payload_stats        # noqa: E402


def sample_row(**extra) -> dict:
    row = {
        "row": 2,
        "dept": "信息科",
        "name": "打印机A",
        "model": "HP-1020",
        "date": "2025-11-19",
        "cz": "310101E00000000000000008",
        "zc": "06-00-0-0-00-0000-0001",
    }
    row.update(extra)
    return row


def custom_template(fields, primary_key="") -> dict:
    template = lt.default_template("60x40")
    template["qr"]["content_mode"] = "custom"
    template["qr"]["content_fields"] = list(fields)
    template["qr"]["primary_key_field"] = primary_key
    return template


class PayloadStatsTest(unittest.TestCase):
    def test_ascii_counts_characters_and_bytes_equally(self):
        stats = qr_payload_stats("A" * 220)
        self.assertEqual(stats["chars"], 220)
        self.assertEqual(stats["bytes"], 220)
        self.assertEqual(stats["fields"], 1)
        self.assertEqual(stats["level"], "normal")
        self.assertFalse(stats["warn"])
        self.assertFalse(stats["danger"])

    def test_chinese_counts_utf8_bytes(self):
        stats = qr_payload_stats("科室：信息科")
        self.assertEqual(stats["chars"], len("科室：信息科"))
        self.assertGreater(stats["bytes"], stats["chars"])
        self.assertEqual(stats["bytes"], len("科室：信息科".encode("utf-8")))

    def test_field_count_counts_non_empty_lines(self):
        stats = qr_payload_stats("科室：信息科\n\n名称：打印机A\n")
        self.assertEqual(stats["fields"], 2)

    def test_density_levels_follow_thresholds(self):
        warn = qr_payload_stats("A" * 221)
        self.assertEqual(warn["level"], "high")
        self.assertTrue(warn["warn"])
        self.assertFalse(warn["danger"])
        danger = qr_payload_stats("A" * 401)
        self.assertEqual(danger["level"], "too_high")
        self.assertTrue(danger["danger"])
        boundary = qr_payload_stats("A" * 400)
        self.assertEqual(boundary["level"], "high")
        self.assertFalse(boundary["danger"])

    def test_empty_payload_is_normal(self):
        stats = qr_payload_stats("")
        self.assertEqual((stats["chars"], stats["bytes"], stats["fields"]),
                         (0, 0, 0))
        self.assertEqual(stats["level"], "normal")


class PayloadContentTest(unittest.TestCase):
    def test_custom_fields_are_kept_in_order(self):
        template = custom_template(["dept", "name", "cz", "zc"])
        renderer = LabelRenderer(template=template)
        self.assertEqual(renderer.qr_field_keys(),
                         ["dept", "name", "cz", "zc"])

    def test_extra_excel_column_can_be_added(self):
        template = custom_template(["dept", "custom_note"])
        renderer = LabelRenderer(template=template)
        payload = renderer.qr_payload(sample_row(custom_note="备注XYZ"))
        self.assertIn("科室：信息科", payload)
        self.assertIn("custom_note：备注XYZ", payload)
        self.assertEqual(renderer.qr_field_keys(), ["dept", "custom_note"])

    def test_payload_uses_excel_value_not_manual_label_text(self):
        template = custom_template(["dept", "name"])
        for field in template["fields"]:
            if field["key"] == "dept":
                field["content_mode"] = "manual"
                field["content_text"] = "人工科室名称"
        renderer = LabelRenderer(template=template)
        # 标签正文会使用人工内容，但二维码仍取 Excel 原值。
        dept_field = next(f for f in renderer.template["fields"]
                          if f["key"] == "dept")
        self.assertEqual(renderer._field_value(sample_row(), dept_field),
                         "人工科室名称")
        payload = renderer.qr_payload(sample_row())
        self.assertIn("科室：信息科", payload)
        self.assertNotIn("人工科室名称", payload)

    def test_high_density_does_not_drop_fields(self):
        template = custom_template(["dept", "name", "model", "date", "cz", "zc"])
        renderer = LabelRenderer(template=template)
        row = sample_row(dept="信息科" * 80, name="打印机" * 60)
        payload = renderer.qr_payload(row)
        stats = qr_payload_stats(payload)
        self.assertEqual(stats["level"], "too_high")
        self.assertTrue(stats["danger"])
        # 密度过高只提示，不自动删字段。
        self.assertEqual(renderer.qr_field_keys(),
                         ["dept", "name", "model", "date", "cz", "zc"])
        self.assertEqual(len(payload.splitlines()), 6)


class _FakeLabel:
    def __init__(self):
        self.options = {}

    def configure(self, **kwargs):
        self.options.update(kwargs)


class _BareDialog:
    """不创建 Tk 窗口，只借用密度提示的纯文本拼装逻辑。"""

    @staticmethod
    def build(renderer, payload):
        dialog = object.__new__(td.LabelTemplateDialog)
        dialog.lbl_qr_payload_stats = _FakeLabel()
        dialog._refresh_qr_payload_stats(renderer, payload)
        return dialog.lbl_qr_payload_stats.options


class DensityHintTest(unittest.TestCase):
    def test_hint_shows_field_char_byte_and_level(self):
        template = custom_template(["dept", "name"])
        renderer = LabelRenderer(template=template)
        payload = renderer.qr_payload(sample_row())
        options = _BareDialog.build(renderer, payload)
        text = options["text"]
        self.assertIn("已选字段 2 个", text)
        self.assertIn("字符", text)
        self.assertIn("字节", text)
        self.assertIn("预计密度：正常", text)

    def test_danger_hint_is_prominent_and_does_not_remove_fields(self):
        template = custom_template(["dept", "name"])
        renderer = LabelRenderer(template=template)
        payload = renderer.qr_payload(sample_row(dept="信息科" * 100))
        options = _BareDialog.build(renderer, payload)
        self.assertIn("超过硬阈值", options["text"])
        self.assertEqual(options["foreground"], "#C00000")
        self.assertEqual(renderer.qr_field_keys(), ["dept", "name"])

    def test_privacy_hint_mentions_plaintext_and_sensitive_data(self):
        self.assertIn("明文", td.QR_CONTENT_PRIVACY_HINT)
        self.assertIn("敏感信息", td.QR_CONTENT_PRIVACY_HINT)
        self.assertIn("Excel 原始数据", td.QR_CONTENT_SOURCE_HINT)
        self.assertIn("人工修改", td.QR_CONTENT_SOURCE_HINT)


if __name__ == "__main__":
    unittest.main()
