# -*- coding: utf-8 -*-
"""导入字段改动检测：保存前提醒不要随意改源列名/类型/默认值。

运行：
    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import copy
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import filter_config as fc                                       # noqa: E402


HEADER_META = [
    {"source": "归属", "raw_key": "归属", "key": "owner", "index": 2,
     "standard": True},
    {"source": "使用部门", "raw_key": "使用部门", "key": "dept", "index": 8,
     "standard": True},
    {"source": "供应商", "raw_key": "供应商", "key": None, "index": 13,
     "standard": False, "dtype": "text", "unique": 2, "samples": ["甲供应商"]},
]


def make_fields() -> list:
    """默认 7 个字段 + 一个从导入文件新增的「供应商」字段。"""
    cfg = fc.default_config()
    cfg["fields"].append(fc.normalize_field({
        "source": "供应商", "raw_source": "供应商", "key": "供应商",
        "label": "供应商", "control": "multi_select", "visible": True,
        "order": 80, "default": [], "option_mode": "all", "custom_options": [],
    }, fallback_order=80))
    return copy.deepcopy(cfg["fields"])


def change(fields: list, key: str, **attrs) -> list:
    """返回改过某个字段属性的字段列表副本。"""
    out = copy.deepcopy(fields)
    target = next(f for f in out if f["key"] == key)
    target.update(attrs)
    return out


class TestImportedFieldChanges(unittest.TestCase):
    def test_imported_field_untouched_no_warning(self):
        fields = make_fields()
        self.assertEqual(fc.imported_field_changes(fields, fields, HEADER_META), [])

    def test_display_name_change_detected(self):
        fields = make_fields()
        changed = change(fields, "owner", label="资产归属")
        result = fc.imported_field_changes(fields, changed, HEADER_META)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["key"], "owner")
        self.assertIn("显示名", result[0]["changed"])

    def test_control_change_detected(self):
        fields = make_fields()
        changed = change(fields, "dept_raw", control="select")
        result = fc.imported_field_changes(fields, changed, HEADER_META)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["key"], "dept_raw")
        # 改控件会把默认值一起归一（[] -> ""），两项都提示是预期行为
        self.assertIn("控件类型", result[0]["changed"])

    def test_source_change_detected(self):
        fields = make_fields()
        changed = change(fields, "供应商", source="供应商名称")
        result = fc.imported_field_changes(fields, changed, HEADER_META)
        self.assertEqual([(c["key"], c["changed"]) for c in result],
                         [("供应商", ["源列名"])])

    def test_default_and_options_change_detected(self):
        fields = make_fields()
        changed = change(fields, "供应商", default=["甲供应商"],
                         option_mode="custom", custom_options=["甲供应商"])
        result = fc.imported_field_changes(fields, changed, HEADER_META)
        self.assertEqual(len(result), 1)
        self.assertEqual(set(result[0]["changed"]),
                         {"默认值", "选项模式", "自定义选项"})

    def test_non_imported_field_change_ignored(self):
        fields = make_fields()
        fields.append(fc.normalize_field({
            "source": "备注", "raw_source": "备注", "key": "remark",
            "label": "备注", "control": "input", "order": 90,
        }, fallback_order=90))
        changed = change(fields, "remark", label="备注说明", control="select")
        self.assertEqual(fc.imported_field_changes(fields, changed, HEADER_META), [])

    def test_multiple_fields_listed(self):
        fields = make_fields()
        changed = change(fields, "owner", label="资产归属")
        changed = change(changed, "供应商", default=["甲供应商"])
        result = fc.imported_field_changes(fields, changed, HEADER_META)
        labels = [c["label"] for c in result]
        self.assertEqual(labels, ["资产归属", "供应商"])
        self.assertIn("显示名", result[0]["changed"])
        self.assertIn("默认值", result[1]["changed"])

    def test_alias_header_default_field_detected(self):
        """表头写别名（资产归属/使用科室）时，标准列仍算来自导入文件。"""
        meta = [
            {"source": "资产归属", "raw_key": "资产归属", "key": "owner",
             "index": 2, "standard": True},
            {"source": "使用科室", "raw_key": "使用科室", "key": "dept",
             "index": 8, "standard": True},
        ]
        fields = make_fields()
        changed = change(fields, "owner", label="归属部门")
        changed = change(changed, "dept_raw", control="select")
        result = fc.imported_field_changes(fields, changed, meta)
        self.assertEqual([c["key"] for c in result], ["owner", "dept_raw"])

    def test_no_imported_file_no_warning(self):
        fields = make_fields()
        changed = change(fields, "owner", label="资产归属")
        self.assertEqual(fc.imported_field_changes(fields, changed, []), [])

    def test_duplicate_header_raw_key_matches(self):
        """重名列「供应商#2」：source 是展示名，raw_source 才是真实读取键。"""
        meta = HEADER_META + [
            {"source": "供应商", "raw_key": "供应商#2", "index": 14,
             "standard": False, "dtype": "text", "unique": 2, "samples": []},
        ]
        fields = make_fields()
        fields.append(fc.normalize_field({
            "source": "供应商", "raw_source": "供应商#2", "key": "供应商#2",
            "label": "供应商#2", "control": "input", "order": 100,
        }, fallback_order=100))
        changed = change(fields, "供应商#2", control="select")
        result = fc.imported_field_changes(fields, changed, meta)
        self.assertEqual([c["key"] for c in result], ["供应商#2"])

    def test_legacy_field_without_raw_source_falls_back_to_source(self):
        """旧配置没有 raw_source，用 source 判断是否来自导入文件。"""
        fields = make_fields()
        legacy = [{"source": "供应商", "key": "供应商", "label": "供应商",
                   "control": "input", "visible": True, "order": 80,
                   "default": "", "option_mode": "all", "custom_options": []}]
        changed = copy.deepcopy(legacy)
        changed[0]["label"] = "厂商"
        self.assertEqual(fc.imported_field_changes(legacy, changed, HEADER_META)[0]["key"],
                         "供应商")


class TestImportWarningDialog(unittest.TestCase):
    """Tkinter 冒烟：确认分支被走到；取消时不写配置。"""

    def _make_dialog(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        import app as app_mod
        root.filter_cfg = fc.default_config()
        root.meta = {"column_meta": HEADER_META}
        return root, app_mod, app_mod.FilterConfigDialog(root)

    def test_save_enters_confirm_and_cancel_keeps_config(self):
        try:
            root, app_mod, dlg = self._make_dialog()
        except Exception as e:                     # 无显示环境（CI）直接跳过
            self.skipTest(f"Tk/界面模块不可用：{e}")
        try:
            dlg._select_key("owner")
            dlg.v["label"].set("资产归属")

            calls = []

            def _cancel(changes):
                calls.append(changes)
                return False

            dlg._confirm_imported_changes = _cancel
            dlg._save()
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][0]["key"], "owner")
            self.assertFalse(dlg.saved)
            self.assertTrue(dlg.winfo_exists())

            written = {}
            original = app_mod.save_config

            def _fake_save(path, cfg):
                written["path"] = path
                written["cfg"] = cfg
                return cfg

            app_mod.save_config = _fake_save
            try:
                dlg._confirm_imported_changes = lambda changes: True
                dlg._save()
            finally:
                app_mod.save_config = original
            self.assertTrue(dlg.saved)
            self.assertIn("filter-config.json", written["path"])
            saved_label = next(f["label"] for f in written["cfg"]["fields"]
                               if f["key"] == "owner")
            self.assertEqual(saved_label, "资产归属")
        finally:
            try:
                if dlg.winfo_exists():
                    dlg.destroy()
            finally:
                root.destroy()

    def test_real_confirm_dialog_cancel_button(self):
        """真实确认框：点「取消返回」→ 返回 False，不继续保存。"""
        try:
            root, _app_mod, dlg = self._make_dialog()
        except Exception as e:
            self.skipTest(f"Tk/界面模块不可用：{e}")
        try:
            import tkinter as tk
            from tkinter import ttk
            dlg._select_key("owner")
            dlg.v["label"].set("资产归属")
            changes = fc.imported_field_changes(
                dlg._initial_fields, dlg.fields, HEADER_META)

            def _click_cancel():
                for w in dlg.winfo_children():
                    if isinstance(w, tk.Toplevel):
                        btn = _find_button(w, "取消返回", ttk)
                        if btn is not None:
                            btn.invoke()

            dlg.after(150, _click_cancel)
            self.assertFalse(dlg._confirm_imported_changes(changes))
            self.assertTrue(dlg.winfo_exists())
            # 确认框销毁后，配置窗口要重新拿回模态 grab
            self.assertIs(dlg.grab_current(), dlg)
        finally:
            try:
                if dlg.winfo_exists():
                    dlg.destroy()
            finally:
                root.destroy()


def _find_button(widget, text, ttk):
    """在控件树里按文字找按钮（确认框是动态创建的，没有保存引用）。"""
    for child in widget.winfo_children():
        if isinstance(child, ttk.Button) and child.cget("text") == text:
            return child
        found = _find_button(child, text, ttk)
        if found is not None:
            return found
    return None


if __name__ == "__main__":
    unittest.main()
