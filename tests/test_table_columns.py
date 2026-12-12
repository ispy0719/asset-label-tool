# -*- coding: utf-8 -*-
"""主数据表动态列（P2-1/P2-2）：table_visible 对标准字段生效，列 ID 稳定。

覆盖需求：
a) dept_raw / model / date 等标准字段勾选「在数据表显示该列」后必须成为动态列；
b) 动态列顺序按配置 order 稳定，不受筛选栏控件排序影响；
c) 固定列（cz/zc/name/dept/tip/no）不会被重复加成动态列；
d) 动态列 ID 是稳定字段 key（f_<key>），不是位置 x0..xN。
"""
from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import filter_config as fc                                        # noqa: E402


EXTRA_FIELDS = {
    "date": {"source": "入账日期", "key": "date", "label": "入账日期",
             "control": "date_range", "visible": True, "order": 80},
    "cz": {"source": "财政编号", "key": "cz", "label": "财政编号",
           "control": "input", "visible": True, "order": 90},
    "zc": {"source": "资产编号", "key": "zc", "label": "资产编号",
           "control": "input", "visible": True, "order": 91},
    "name": {"source": "资产名称", "key": "name", "label": "资产名称",
             "control": "input", "visible": True, "order": 92},
    "dept": {"source": "使用部门", "key": "dept", "label": "使用部门",
             "control": "input", "visible": True, "order": 93},
}


def config_with(**table_visible):
    """默认配置 + 指定字段的 table_visible=True（缺的字段按需补上）。"""
    cfg = fc.default_config()
    existing = {f["key"] for f in cfg["fields"]}
    for key in table_visible:
        if key not in existing and key in EXTRA_FIELDS:
            cfg["fields"].append(fc.normalize_field(EXTRA_FIELDS[key]))
    for field in cfg["fields"]:
        if field["key"] in table_visible:
            field["table_visible"] = bool(table_visible[field["key"]])
    return cfg


class TableVisibleFieldsTest(unittest.TestCase):
    def test_standard_fields_become_dynamic_columns(self):
        cfg = config_with(dept_raw=True, model=True, date=True)
        keys = [f["key"] for f in fc.table_visible_fields(cfg)]
        self.assertEqual(keys, ["dept_raw", "model", "date"])

    def test_default_config_has_no_dynamic_columns(self):
        self.assertEqual(fc.table_visible_fields(fc.default_config()), [])

    def test_order_follows_configured_order(self):
        cfg = config_with(model=True, date=True, dept_raw=True)
        order = {"dept_raw": 70, "model": 10, "date": 40}
        for field in cfg["fields"]:
            if field["key"] in order:
                field["order"] = order[field["key"]]
        keys = [f["key"] for f in fc.table_visible_fields(cfg)]
        self.assertEqual(keys, ["model", "date", "dept_raw"])

    def test_fixed_columns_are_never_duplicated(self):
        cfg = config_with(cz=True, zc=True, name=True, dept=True)
        self.assertEqual(fc.table_visible_fields(cfg), [])

    def test_unchecked_field_is_not_a_column(self):
        cfg = config_with(model=False)
        self.assertEqual(fc.table_visible_fields(cfg), [])

    def test_custom_field_becomes_column(self):
        cfg = fc.default_config()
        cfg["fields"].append(fc.normalize_field({
            "source": "供应商", "key": "supplier", "label": "供应商",
            "control": "input", "visible": True, "order": 15,
            "table_visible": True,
        }))
        keys = [f["key"] for f in fc.table_visible_fields(cfg)]
        self.assertEqual(keys, ["supplier"])

    def test_column_id_is_stable_key(self):
        self.assertEqual(fc.table_column_id("model"), "f_model")
        self.assertEqual(fc.table_column_id("dept_raw"), "f_dept_raw")
        # 同一个字段永远是同一个 ID；不同字段不会撞 ID。
        self.assertNotEqual(fc.table_column_id("model"),
                            fc.table_column_id("date"))

    def test_empty_config_is_safe(self):
        self.assertEqual(fc.table_visible_fields({}), [])


if __name__ == "__main__":
    unittest.main()
