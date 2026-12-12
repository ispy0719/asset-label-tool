# -*- coding: utf-8 -*-
"""自动化测试：字段元数据、配置合并、四类控件、必填/模糊/拼音、空编号、分页。

运行：
    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

from label_renderer import read_any_sheet, primary_code          # noqa: E402
import filter_config as fc                                       # noqa: E402
import filter_engine as fe                                       # noqa: E402


HEADERS = ["备注", "归属", "资产名称", "财政编号", "使用状况", "规格型号",
           "资产编号", "使用部门", "存放地点", "入账日期", "管理部门",
           "资产分类代码", "供应商", "使用人"]


def build_workbook(path: str, header_row: int = 3, skip_rows: int = 1):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "资产台账"
    ws.append(["固定资产盘点表（说明行）"])
    ws.append([])
    ws.append(HEADERS)
    # 表头后第一行是「小计」，按配置跳过
    ws.append(["", "", "小计", "", "", "", "", "", "", "", "", "", "", ""])
    rows = [
        ["备注A", "信息", "打印机A", "C001", "在用", "HP pro6300", "Z001",
         "信息科", "机房", "2025-11-19", "信息科", "*[711105]打印机",
         "甲供应商", "张三"],
        ["", "后勤", "打印机B", "C002", "闲置", "得实 DS320", "Z002",
         "财务科", "财务仓库", "2024-06-01", "财务科", "[711105]打印机",
         "乙供应商", "李四"],
        # 只有资产编号：仍要保留，打印前警告
        ["", "信息", "交换机C", "", "待报", "华为 S5720", "Z003",
         "信息科", "二机房", "2023-03-08", "信息科", "[713002]交换机",
         "甲供应商", "王五"],
        # 只有财政编号：仍要保留
        ["", "后勤", "显示器D", "C004", "在用", "DELL P2419H", "",
         "总务科", "总务仓库", "2022-01-05", "总务科", "[712001]显示器",
         "", "赵六"],
        # 两个编号都空：跳过
        ["", "信息", "显示器E", "", "在用", "DELL P2419H", "",
         "信息科", "机房", "2022-01-05", "信息科", "[712001]显示器",
         "", ""],
        # 整行空白：单独计数
        ["", "", "", "", "", "", "", "", "", "", "", "", "", ""],
    ]
    for r in rows:
        ws.append(r)
    wb.save(path)
    return len(rows)


def demo_rows():
    return [
        {"row": 1, "cz": "C001", "zc": "Z001", "name": "打印机A",
         "dept": "信息科（机房）", "dept_raw": "信息科", "loc_raw": "机房",
         "owner": "信息", "mgmt": "信息科", "status": "在用",
         "cat": "*[711105]打印机", "model": "HP pro6300",
         "date": "2025-11-19", "raw": {"供应商": "甲供应商"}},
        {"row": 2, "cz": "C002", "zc": "Z002", "name": "打印机B",
         "dept": "财务科（财务仓库）", "dept_raw": "财务科",
         "loc_raw": "财务仓库", "owner": "后勤", "mgmt": "财务科",
         "status": "闲置", "cat": "[711105]打印机", "model": "得实 DS320",
         "date": "2024-06-01", "raw": {"供应商": "乙供应商"}},
        {"row": 3, "cz": "", "zc": "Z003", "name": "交换机C",
         "dept": "信息科（二机房）", "dept_raw": "信息科", "loc_raw": "二机房",
         "owner": "信息", "mgmt": "信息科", "status": "待报",
         "cat": "[713002]交换机", "model": "华为 S5720",
         "date": "2023-03-08", "raw": {"供应商": "甲供应商"}},
        {"row": 4, "cz": "C004", "zc": "", "name": "显示器D",
         "dept": "总务科（总务仓库）", "dept_raw": "总务科",
         "loc_raw": "总务仓库", "owner": "后勤", "mgmt": "总务科",
         "status": "在用", "cat": "[712001]显示器", "model": "DELL P2419H",
         "date": "2022-01-05", "raw": {"供应商": ""}},
    ]


def cfg_with_field(key: str, **patch):
    cfg = fc.default_config()
    for f in cfg["fields"]:
        if f["key"] == key:
            f.update(patch)
            return cfg
    raise KeyError(key)


class TestColumnMetadata(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="label_meta_")
        self.xlsx = os.path.join(self.tmp, "meta.xlsx")
        self.nrows = build_workbook(self.xlsx)

    def test_auto_header_scan_and_skip_rows(self):
        rows, meta = read_any_sheet(self.xlsx, header_row=3, skip_rows=1,
                                    header_scan=15)
        self.assertEqual(meta["header_row"], 3)
        self.assertEqual(meta["count"], 4)
        self.assertEqual(meta["skipped"], 1)          # 两编号全空
        self.assertEqual(meta["skipped_blank"], 1)    # 整行空白
        self.assertEqual(meta["skipped_manual"], 1)   # 小计行
        self.assertEqual(meta["skipped_reasons"],
                         {"both_codes_empty": 1, "blank_row": 1, "manual_skip": 1})
        self.assertEqual(meta["no_cz"], 1)
        self.assertEqual(meta["no_zc"], 1)

    def test_all_headers_kept_and_candidates(self):
        _, meta = read_any_sheet(self.xlsx, header_row=3, skip_rows=1)
        sources = [m["source"] for m in meta["column_meta"]]
        self.assertEqual(sources, HEADERS)
        self.assertIn("供应商", sources)
        self.assertIn("使用人", sources)
        self.assertEqual([c["source"] for c in meta["candidates"]],
                         ["备注", "供应商", "使用人"])
        by_src = {m["source"]: m for m in meta["column_meta"]}
        self.assertEqual(by_src["财政编号"]["key"], "cz")
        self.assertTrue(by_src["财政编号"]["labelable"])
        self.assertFalse(by_src["供应商"]["labelable"])
        self.assertEqual(by_src["入账日期"]["dtype"], "date")
        self.assertEqual(by_src["供应商"]["unique"], 2)
        self.assertIn("甲供应商", by_src["供应商"]["values"])

    def test_raw_mapping_supports_arbitrary_header(self):
        rows, _ = read_any_sheet(self.xlsx, header_row=3, skip_rows=1)
        r = rows[0]
        self.assertEqual(r["raw"]["供应商"], "甲供应商")
        self.assertEqual(r["raw"]["备注"], "备注A")
        self.assertEqual(r["raw_by_index"]["13"], "甲供应商")

    def test_one_missing_code_kept(self):
        rows, _ = read_any_sheet(self.xlsx, header_row=3, skip_rows=1)
        only_zc = [r for r in rows if not r["cz"]]
        only_cz = [r for r in rows if not r["zc"]]
        self.assertEqual(len(only_zc), 1)
        self.assertEqual(len(only_cz), 1)
        self.assertEqual(primary_code(only_zc[0])[1], "资产编号")
        self.assertFalse(primary_code(only_zc[0])[2])


class TestConfigModel(unittest.TestCase):
    def test_default_keeps_seven_legacy_filters(self):
        cfg = fc.default_config()
        keys = [f["key"] for f in cfg["fields"]]
        self.assertEqual(keys, ["owner", "mgmt", "dept_raw", "loc_raw",
                                "status", "cat", "model"])
        self.assertTrue(all(f["control"] == "multi_select" for f in cfg["fields"]))
        self.assertEqual(cfg["version"], fc.CONFIG_VERSION)

    def test_global_filter_order_groups_controls_by_type(self):
        cfg = {"fields": [
            {"source": "多选A", "key": "multi_a", "label": "多选A",
             "control": "multi_select", "visible": True, "order": 10},
            {"source": "单选A", "key": "select_a", "label": "单选A",
             "control": "select", "visible": True, "order": 20},
            {"source": "日期A", "key": "date_a", "label": "日期A",
             "control": "date_range", "visible": True, "order": 30},
            {"source": "输入A", "key": "input_a", "label": "输入A",
             "control": "input", "visible": True, "order": 40},
            {"source": "输入B", "key": "input_b", "label": "输入B",
             "control": "input", "visible": True, "order": 5},
        ]}
        ordered = fc.sorted_fields(cfg, visible_only=True)
        self.assertEqual(
            [field["key"] for field in ordered],
            ["input_b", "input_a", "date_a", "select_a", "multi_a"])
        positions = fc.visible_positions(ordered)
        self.assertEqual(positions["input_b"], "1-1")
        self.assertEqual(positions["multi_a"], "2-1")

    def test_global_filter_order_uses_header_length_after_control_type(self):
        cfg = {"fields": [
            {"source": "长", "key": "long", "label": "输入字段名称",
             "control": "input", "visible": True, "order": 10},
            {"source": "短", "key": "short", "label": "短",
             "control": "input", "visible": True, "order": 90},
            {"source": "中", "key": "medium", "label": "中等",
             "control": "input", "visible": True, "order": 50},
            {"source": "日期", "key": "date", "label": "日期",
             "control": "date_range", "visible": True, "order": 1},
        ]}
        ordered = fc.sorted_fields(cfg, visible_only=True)
        self.assertEqual(
            [field["key"] for field in ordered],
            ["short", "medium", "long", "date"])

    def test_merge_keeps_user_edits_and_adds_missing_defaults(self):
        user = {
            "version": 1,
            "pinyin_enabled": False,
            "page_size": 200,
            "search_fields": ["name"],
            "excel": {"header_row": 3, "skip_rows": 1},
            "fields": [
                {"source": "归属", "key": "owner", "label": "资产归属",
                 "control": "select", "visible": False, "order": 5,
                 "default": "信息", "required": True, "fuzzy": False,
                 "pinyin": False, "option_mode": "custom",
                 "custom_options": ["信息", "后勤"], "parent": None},
                {"source": "供应商", "key": "供应商", "label": "供应商",
                 "control": "select", "visible": True, "order": 80,
                 "default": "", "required": False, "fuzzy": False,
                 "pinyin": False, "option_mode": "all",
                 "custom_options": [], "parent": None},
            ],
        }
        cfg = fc.merge_config(user)
        self.assertFalse(cfg["pinyin_enabled"])
        self.assertEqual(cfg["page_size"], 200)
        self.assertEqual(cfg["excel"]["header_row"], 3)
        self.assertEqual(len(cfg["fields"]), 8)       # 2 用户 + 6 补默认
        owner = fc.find_field(cfg, "owner")
        self.assertEqual(owner["label"], "资产归属")
        self.assertEqual(owner["control"], "select")
        self.assertEqual(owner["default"], "信息")
        self.assertTrue(owner["required"])
        self.assertEqual(owner["custom_options"], ["信息", "后勤"])
        self.assertIsNotNone(fc.find_field(cfg, "model"))

    def test_page_size_and_excel_values_are_clamped(self):
        cfg = fc.merge_config({"page_size": 99999, "excel": {
            "header_row": -5, "header_scan": 0, "skip_rows": -2}})
        self.assertEqual(cfg["page_size"], 1000)
        self.assertEqual(cfg["excel"]["header_row"], 0)
        self.assertEqual(cfg["excel"]["header_scan"], 15)
        self.assertEqual(cfg["excel"]["skip_rows"], 0)

    def test_save_load_and_schema_file(self):
        tmp = tempfile.mkdtemp(prefix="label_cfg_")
        path = os.path.join(tmp, "filter-config.json")
        cfg = fc.default_config()
        cfg["page_size"] = 50
        saved = fc.save_config(path, cfg)
        self.assertTrue(os.path.isfile(path))
        schema = os.path.join(tmp, "filter-config.schema.json")
        self.assertTrue(os.path.isfile(schema))
        with open(schema, encoding="utf-8") as f:
            sch = json.load(f)
        self.assertEqual(sch["properties"]["fields"]["items"]["properties"]
                         ["control"]["enum"], list(fc.CONTROL_TYPES))
        loaded, warn = fc.load_config(path)
        self.assertEqual(warn, "")
        self.assertEqual(loaded["page_size"], 50)
        self.assertEqual(len(loaded["fields"]), 7)

    def test_corrupt_config_falls_back(self):
        tmp = tempfile.mkdtemp(prefix="label_cfg_bad_")
        path = os.path.join(tmp, "filter-config.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write("{not-json")
        cfg, warn = fc.load_config(path)
        self.assertTrue(warn)
        self.assertEqual(len(cfg["fields"]), 7)

    def test_validate_field_parent_and_custom_options(self):
        errs = fc.validate_field({"source": "X", "key": "x", "label": "X",
                                  "parent": "missing", "option_mode": "custom",
                                  "custom_options": []}, {"x"})
        self.assertTrue(any("上级" in e for e in errs))
        self.assertTrue(any("候选值" in e for e in errs))

    def test_candidate_hidden_by_default(self):
        meta = [{"source": "供应商", "index": 13, "dtype": "text",
                 "unique": 4, "samples": ["甲"], "values": ["甲", "乙"],
                 "standard": False}]
        c = fc.candidate_fields(meta, fc.default_config())[0]
        self.assertFalse(c["visible"])
        self.assertEqual(c["control"], "select")
        self.assertEqual(c["key"], "供应商")


class TestFilterControls(unittest.TestCase):
    def setUp(self):
        self.rows = demo_rows()
        self.fields = fc.sorted_fields(fc.default_config())
        self.state = fc.default_state(self.fields)

    def run_filter(self, fields=None, **cond):
        st = dict(self.state)
        st.update(cond)
        out, diag = fe.filter_rows(self.rows, fields or self.fields, st,
                                   "", [f["key"] for f in fields or self.fields], True)
        return out, diag

    def test_input_fuzzy_and_exact(self):
        fields = fc.normalized_fields([
            {"source": "规格型号", "key": "model", "label": "型号",
             "control": "input", "fuzzy": True, "pinyin": True, "visible": True},
        ])
        st = {"model": "hp"}
        out, _ = fe.filter_rows(self.rows, fields, st)
        self.assertEqual([r["cz"] for r in out], ["C001"])
        st = {"model": "hp pro"}
        self.assertEqual(len(fe.filter_rows(self.rows, fields, st)[0]), 1)
        st = {"model": "HP"}                       # 非模糊：必须完整相等
        fields[0]["fuzzy"] = False
        fields[0]["pinyin"] = False                # 同时关掉拼音，验证纯精确匹配
        self.assertEqual(fe.filter_rows(self.rows, fields, st)[0], [])

    def test_select(self):
        cfg = cfg_with_field("status", control="select")
        fields = fc.sorted_fields(cfg)
        st = fc.default_state(fields)
        st["status"] = "在用"
        out, _ = fe.filter_rows(self.rows, fields, st)
        self.assertEqual([r["cz"] for r in out], ["C001", "C004"])

    def test_multi_select(self):
        st = dict(self.state)
        st["loc_raw"] = ["机房", "财务仓库"]
        out, _ = fe.filter_rows(self.rows, self.fields, st)
        self.assertEqual([r["cz"] for r in out], ["C001", "C002"])

    def test_date_range(self):
        cfg = fc.default_config()
        cfg["fields"].append(fc.normalize_field({
            "source": "入账日期", "key": "date", "label": "入账日期",
            "control": "date_range", "visible": True, "order": 80,
        }))
        fields = fc.sorted_fields(cfg)
        state = fc.default_state(fields)
        state["date"] = {"from": "2024-01-01", "to": "2024-12-31"}
        out, _ = fe.filter_rows(self.rows, fields, state)
        self.assertEqual([r["cz"] for r in out], ["C002"])
        state["date"] = {"from": "2023-01-01", "to": ""}
        out, _ = fe.filter_rows(self.rows, fields, state)
        self.assertEqual([r["zc"] for r in out], ["Z001", "Z002", "Z003"])

    def test_required_blocks_result(self):
        cfg = cfg_with_field("status", required=True)
        fields = fc.sorted_fields(cfg)
        st = fc.default_state(fields)
        out, diag = fe.filter_rows(self.rows, fields, st)
        self.assertEqual(out, [])
        self.assertEqual(diag["required_missing"], ["使用状况"])
        st["status"] = ["在用"]
        out, diag = fe.filter_rows(self.rows, fields, st)
        self.assertTrue(out)
        self.assertEqual(diag["required_missing"], [])

    def test_pinyin_toggle(self):
        out, _ = fe.filter_rows(self.rows, self.fields, self.state,
                                "xxk", ["dept_raw"], True)
        self.assertEqual([r["zc"] for r in out], ["Z001", "Z003"])
        out, _ = fe.filter_rows(self.rows, self.fields, self.state,
                                "xxk", ["dept_raw"], False)
        self.assertEqual(out, [])

    def test_custom_options(self):
        cfg = cfg_with_field("status", option_mode="custom",
                             custom_options=["在用"])
        fields = fc.sorted_fields(cfg)
        state = fc.default_state(fields)
        table = fe.options_for(self.rows, fields, state, "status")
        self.assertEqual(table, {"在用": 2})

    def test_parent_linkage_options(self):
        state = dict(self.state)
        state["owner"] = ["信息"]
        table = fe.options_for(self.rows, self.fields, state, "mgmt")
        self.assertEqual(set(table), {"信息科"})
        table_status = fe.options_for(self.rows, self.fields, state, "status")
        self.assertEqual(table_status.get("在用"), 1)
        self.assertEqual(table_status.get("待报"), 1)
        self.assertEqual(table_status.get("闲置"), 0)   # always_all 保留全量选项
        self.assertIn("mgmt", fe.descendants(self.fields, "owner"))

    def test_dynamic_new_column_filter(self):
        cfg = fc.default_config()
        meta = [{"source": "供应商", "index": 13, "dtype": "text",
                 "unique": 2, "samples": ["甲供应商"], "values": ["甲供应商"],
                 "standard": False}]
        cand = fc.candidate_fields(meta, cfg)[0]
        cand["visible"] = True
        cfg["fields"].append(cand)
        fields = fc.sorted_fields(cfg)
        st = fc.default_state(fields)
        st["供应商"] = "甲供应商"
        out, _ = fe.filter_rows(self.rows, fields, st)
        self.assertEqual([r["zc"] for r in out], ["Z001", "Z003"])


class TestDuplicateColumns(unittest.TestCase):
    """同一张表两列同名时，动态字段必须读取 raw_key 对应的那一列。"""

    HEADERS = ["财政编号", "资产编号", "供应商", "供应商"]

    def setUp(self):
        from openpyxl import Workbook
        self.tmp = tempfile.mkdtemp(prefix="label_dup_")
        self.xlsx = os.path.join(self.tmp, "dup.xlsx")
        wb = Workbook()
        ws = wb.active
        ws.append(self.HEADERS)
        ws.append(["C001", "Z001", "甲供应商", "乙供应商"])
        ws.append(["C002", "Z002", "丙供应商", "丁供应商"])
        wb.save(self.xlsx)

    def test_second_duplicate_column_reads_second_value(self):
        rows, meta = read_any_sheet(self.xlsx)
        metas = [m for m in meta["column_meta"] if m["source"] == "供应商"]
        self.assertEqual([m["raw_key"] for m in metas], ["供应商", "供应商#2"])
        self.assertEqual(rows[0]["raw"]["供应商"], "甲供应商")
        self.assertEqual(rows[0]["raw"]["供应商#2"], "乙供应商")

        cfg = fc.default_config()
        cands = fc.candidate_fields(meta["column_meta"], cfg)
        self.assertEqual([c["raw_source"] for c in cands], ["供应商", "供应商#2"])
        second = next(c for c in cands if c["raw_source"] == "供应商#2")
        second["visible"] = True
        cfg["fields"].append(second)
        fields = fc.sorted_fields(cfg)
        st = fc.default_state(fields)
        st[second["key"]] = "乙供应商"
        out, _ = fe.filter_rows(rows, fields, st)
        self.assertEqual([r["zc"] for r in out], ["Z001"])

    def test_duplicate_candidate_key_is_unique_and_label_disambiguated(self):
        _, meta = read_any_sheet(self.xlsx)
        cfg = fc.default_config()
        cands = fc.candidate_fields(meta["column_meta"], cfg)
        first, second = cands
        self.assertEqual(first["key"], "供应商")
        self.assertEqual(second["key"], "供应商#2")
        self.assertEqual(second["label"], "供应商#2")

    def test_raw_source_survives_config_roundtrip(self):
        tmp = tempfile.mkdtemp(prefix="label_dup_cfg_")
        path = os.path.join(tmp, "filter-config.json")
        cfg = fc.default_config()
        cfg["fields"].append(fc.normalize_field({
            "source": "供应商", "raw_source": "供应商#2", "key": "供应商#2",
            "label": "供应商#2", "control": "input", "visible": True,
            "order": 80,
        }))
        fc.save_config(path, cfg)
        loaded, warn = fc.load_config(path)
        self.assertEqual(warn, "")
        f = fc.find_field(loaded, "供应商#2")
        self.assertEqual(f["raw_source"], "供应商#2")
        with open(os.path.join(tmp, "filter-config.schema.json"), encoding="utf-8") as fp:
            sch = json.load(fp)
        self.assertIn("raw_source",
                      sch["properties"]["fields"]["items"]["properties"])

    def test_header_containing_hash_suffix_keeps_unique_keys(self):
        from openpyxl import Workbook
        path = os.path.join(self.tmp, "hash.xlsx")
        wb = Workbook()
        ws = wb.active
        ws.append(["财政编号", "资产编号", "A", "A#2", "A"])
        ws.append(["C001", "Z001", "v1", "v2", "v3"])
        wb.save(path)
        rows, meta = read_any_sheet(path)
        keys = [m["raw_key"] for m in meta["column_meta"]]
        self.assertEqual(keys, ["财政编号", "资产编号", "A", "A#2", "A#3"])
        self.assertEqual([rows[0]["raw"][k] for k in ("A", "A#2", "A#3")],
                         ["v1", "v2", "v3"])

    def test_legacy_field_without_raw_source_still_reads_source(self):
        rows = [{"raw": {"供应商": "甲"}}]
        field = fc.normalize_field({"source": "供应商", "key": "供应商",
                                    "label": "供应商", "control": "input"})
        self.assertEqual(fe.field_value(rows[0], field), "甲")
        legacy = dict(field)
        legacy.pop("raw_source", None)
        self.assertEqual(fe.field_value(rows[0], legacy), "甲")


class TestSelectionSemantics(unittest.TestCase):
    """全选/反选作用于全部筛选结果，而不是当前页。"""

    def test_select_all_covers_full_result(self):
        self.assertEqual(fe.select_all_indices(250), set(range(250)))
        self.assertEqual(fe.select_all_indices(0), set())

    def test_invert_selection_across_pages(self):
        total = 250
        sel = {0, 120, 249}
        inv = fe.invert_selection(sel, total)
        self.assertEqual(len(inv), total - len(sel))
        self.assertNotIn(0, inv)
        self.assertIn(1, inv)
        self.assertIn(121, inv)
        self.assertEqual(fe.invert_selection(inv, total), sel)

    def test_invert_ignores_out_of_range_indices(self):
        self.assertEqual(fe.invert_selection({1, 999}, 3), {0, 2})

    def test_selection_maps_to_filtered_view_not_raw_rows(self):
        rows = demo_rows()
        fields = fc.sorted_fields(fc.default_config())
        state = fc.default_state(fields)
        state["owner"] = ["信息"]
        view, _ = fe.filter_rows(rows, fields, state)
        self.assertEqual(len(view), 2)
        sel = fe.select_all_indices(len(view))
        self.assertEqual(len(sel), 2)
        self.assertEqual([view[i]["zc"] for i in sorted(sel)], ["Z001", "Z003"])


class TestSavedDefaults(unittest.TestCase):
    """保存配置后：旧默认值切到新默认值，自定义筛选值保留。"""

    def setUp(self):
        self.old_fields = fc.sorted_fields(fc.default_config())
        self.old_state = fc.default_state(self.old_fields)

    def _new_fields(self, **patches):
        cfg = fc.default_config()
        for key, patch in patches.items():
            for f in cfg["fields"]:
                if f["key"] == key:
                    f.update(patch)
        return fc.sorted_fields(cfg)

    def test_old_default_moves_to_new_default(self):
        new_fields = self._new_fields(owner={"default": ["信息"]})
        new_state = fc.apply_saved_defaults(new_fields, self.old_state, self.old_fields)
        self.assertEqual(new_state["owner"], ["信息"])

    def test_user_value_is_kept(self):
        state = dict(self.old_state)
        state["owner"] = ["后勤"]
        new_fields = self._new_fields(owner={"default": ["信息"]})
        new_state = fc.apply_saved_defaults(new_fields, state, self.old_fields)
        self.assertEqual(new_state["owner"], ["后勤"])

    def test_new_field_takes_new_default(self):
        cfg = fc.default_config()
        cfg["fields"].append(fc.normalize_field({
            "source": "供应商", "key": "供应商", "label": "供应商",
            "control": "select", "visible": True, "order": 80,
            "default": "甲供应商",
        }))
        new_fields = fc.sorted_fields(cfg)
        new_state = fc.apply_saved_defaults(new_fields, self.old_state, self.old_fields)
        self.assertEqual(new_state["供应商"], "甲供应商")

    def test_multi_select_default_order_does_not_count_as_custom(self):
        old_cfg = fc.default_config()
        for f in old_cfg["fields"]:
            if f["key"] == "owner":
                f["default"] = ["信息", "后勤"]
        old_fields = fc.sorted_fields(old_cfg)
        old_state = fc.default_state(old_fields)
        state = dict(old_state)
        state["owner"] = ["后勤", "信息"]      # 控件回写顺序不同，仍是旧默认
        new_cfg = fc.default_config()
        for f in new_cfg["fields"]:
            if f["key"] == "owner":
                f["default"] = ["信息", "财务"]
        new_fields = fc.sorted_fields(new_cfg)
        new_state = fc.apply_saved_defaults(new_fields, state, old_fields)
        self.assertEqual(new_state["owner"], ["信息", "财务"])

    def test_control_type_change_falls_back_to_new_default(self):
        state = dict(self.old_state)
        state["status"] = ["在用"]
        new_fields = self._new_fields(status={"control": "select",
                                              "default": "闲置"})
        new_state = fc.apply_saved_defaults(new_fields, state, self.old_fields)
        self.assertEqual(new_state["status"], "闲置")

    def test_date_range_default_change(self):
        old_fields = fc.sorted_fields(fc.default_config())
        old_fields.append(fc.normalize_field({
            "source": "入账日期", "key": "date", "label": "入账日期",
            "control": "date_range", "visible": True, "order": 80,
        }))
        old_state = fc.default_state(old_fields)
        cfg = fc.default_config()
        cfg["fields"].append(fc.normalize_field({
            "source": "入账日期", "key": "date", "label": "入账日期",
            "control": "date_range", "visible": True, "order": 80,
            "default": {"from": "2024-01-01", "to": "2024-12-31"},
        }))
        new_fields = fc.sorted_fields(cfg)
        new_state = fc.apply_saved_defaults(new_fields, old_state, old_fields)
        self.assertEqual(new_state["date"],
                         {"from": "2024-01-01", "to": "2024-12-31"})


class TestPagination(unittest.TestCase):
    def test_1254_rows(self):
        rows = [{"cz": str(i)} for i in range(1254)]
        p1 = fe.paginate(rows, 1, 100)
        self.assertEqual((p1["page"], p1["pages"], len(p1["items"])), (1, 13, 100))
        p13 = fe.paginate(rows, 13, 100)
        self.assertEqual((p13["page"], len(p13["items"]), p13["start"]), (13, 54, 1200))
        p99 = fe.paginate(rows, 99, 100)
        self.assertEqual(p99["page"], 13)
        empty = fe.paginate([], 1, 100)
        self.assertEqual((empty["pages"], empty["items"]), (1, []))

    def test_filtered_pagination_keeps_total(self):
        rows = demo_rows()
        fields = fc.sorted_fields(fc.default_config())
        state = fc.default_state(fields)
        state["owner"] = ["信息"]
        out, _ = fe.filter_rows(rows, fields, state)
        self.assertEqual(len(out), 2)
        p = fe.paginate(out, 1, 1)
        self.assertEqual((p["pages"], len(p["items"])), (2, 1))


class TestPositionLabels(unittest.TestCase):
    """位置「行-列」标签 ↔ 排序数字：只做纯逻辑，不碰界面。"""

    def test_label_grid_first_rows(self):
        labels = [fc.position_label(i) for i in range(9)]
        self.assertEqual(labels, ["1-1", "1-2", "1-3", "1-4",
                                  "2-1", "2-2", "2-3", "2-4", "3-1"])

    def test_parse_position(self):
        self.assertEqual(fc.parse_position("1-1"), 0)
        self.assertEqual(fc.parse_position("2-2"), 5)
        self.assertEqual(fc.parse_position(" 1-4 "), 3)
        self.assertEqual(fc.parse_position("3－1"), 8)   # 全角横线也认

    def test_parse_rejects_bad_input(self):
        for bad in ("", "2", "2-5", "0-1", "a-b", "1-"):
            with self.assertRaises(ValueError):
                fc.parse_position(bad)

    def test_label_and_order_roundtrip(self):
        for i in range(12):
            label = fc.position_label(i)
            self.assertEqual(fc.parse_position(label), i)
            order = fc.position_to_order(i)
            self.assertEqual(order, (i + 1) * 10)
            self.assertEqual(fc.order_to_position(order), label)

    def test_visible_positions_skip_hidden_fields(self):
        fields = [
            {"key": "a", "label": "A", "visible": True, "order": 10},
            {"key": "b", "label": "B", "visible": False, "order": 20},
            {"key": "c", "label": "C", "visible": True, "order": 30},
            {"key": "d", "label": "D", "visible": True, "order": 40},
            {"key": "e", "label": "E", "visible": True, "order": 50},
            {"key": "f", "label": "F", "visible": True, "order": 60},
        ]
        self.assertEqual(fc.visible_positions(fields),
                         {"a": "1-1", "c": "1-2", "d": "1-3",
                          "e": "1-4", "f": "2-1"})


class TestUiLabels(unittest.TestCase):
    """界面显示中文说明，配置文件里仍然只写内部值。"""

    def test_control_labels_are_chinese_and_complete(self):
        self.assertEqual([fc.CONTROL_LABELS[t] for t in fc.CONTROL_TYPES],
                         ["文本输入", "下拉单选", "下拉多选", "日期区间"])
        for label in fc.CONTROL_LABELS.values():
            self.assertIsNone(re.search(r"[A-Za-z_]", label))

    def test_option_mode_labels_are_chinese_and_complete(self):
        self.assertEqual([fc.OPTION_MODE_LABELS[m] for m in fc.OPTION_MODES],
                         ["自动使用数据中的全部值", "只使用我填写的自定义值"])
        for label in fc.OPTION_MODE_LABELS.values():
            self.assertIsNone(re.search(r"[A-Za-z_]", label))

    def test_control_value_roundtrip(self):
        for value in fc.CONTROL_TYPES:
            self.assertEqual(fc.control_value(fc.control_label(value)), value)
            self.assertEqual(fc.control_value(value), value)      # 内部值也认

    def test_option_mode_value_roundtrip(self):
        for value in fc.OPTION_MODES:
            self.assertEqual(fc.option_mode_value(fc.option_mode_label(value)), value)
            self.assertEqual(fc.option_mode_value(value), value)

    def test_unknown_text_falls_back(self):
        self.assertEqual(fc.control_value("随便写的"), "input")
        self.assertEqual(fc.control_value(""), "input")
        self.assertEqual(fc.option_mode_value("随便写的"), "all")
        self.assertEqual(fc.option_mode_value(None), "all")
        self.assertEqual(fc.control_label(""), "")
        self.assertEqual(fc.control_label("input"), "文本输入")

    def test_form_value_survives_normalize(self):
        for value in fc.CONTROL_TYPES:
            picked = fc.control_value(fc.control_label(value))
            f = fc.normalize_field({"source": "列", "key": "列", "label": "列",
                                    "control": picked})
            self.assertEqual(f["control"], value)
        f = fc.normalize_field({"source": "列", "key": "列", "label": "列",
                                "option_mode": fc.option_mode_value(
                                    fc.option_mode_label("custom"))})
        self.assertEqual(f["option_mode"], "custom")

    def test_tree_row_shows_chinese_control(self):
        try:
            import app as app_mod
        except ImportError as e:      # 没装界面依赖（tkinter/PIL）时跳过
            self.skipTest(f"界面依赖不可用：{e}")
        row = app_mod.FilterConfigDialog._row_values(
            {"visible": True, "label": "归属", "control": "multi_select",
             "key": "owner", "required": False, "source": "归属"},
            {"owner": "1-1"})
        self.assertEqual(row[2], "下拉多选")


if __name__ == "__main__":
    unittest.main()
