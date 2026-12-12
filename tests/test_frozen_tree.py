# -*- coding: utf-8 -*-
"""共享冻结表格组件测试：冻结切换、多列顺序、解冻恢复、列宽、纵向与选择同步。

纯逻辑用例不依赖图形环境；界面用例在无显示器时自动跳过。
表头冻结按钮是纯图形图标，用例断言图标状态与「不含任何文字」，
不再断言「冻结 / 解冻」文字。
"""
from __future__ import annotations

import os
import sys
import tkinter as tk
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import frozen_tree as ft      # noqa: E402


def icon_texts(chip) -> list:
    """图标里所有文字图元；冻结按钮必须始终为空。"""
    return [item for item in chip.find_all() if chip.type(item) == "text"]


def icon_outline(chip) -> str:
    """窗格外框颜色，用来区分未冻结（灰线）和已冻结（砖红线）。"""
    items = chip.find_withtag("pane")
    return chip.itemcget(items[0], "outline") if items else ""


def icon_fill(chip) -> str:
    """窗格底色：未冻结为空（透明），已冻结为砖红浅底。"""
    items = chip.find_withtag("pane")
    return chip.itemcget(items[0], "fill") if items else ""


class TestFreezeOrder(unittest.TestCase):
    """冻结后的列顺序：冻结列在前，各自保持原相对顺序。"""

    def test_single_frozen_column_moves_to_front(self):
        front, back = ft.freeze_order(["a", "b", "c", "d"], {"c"})
        self.assertEqual(front, ["c"])
        self.assertEqual(back, ["a", "b", "d"])

    def test_multiple_frozen_columns_keep_original_order(self):
        front, back = ft.freeze_order(["a", "b", "c", "d", "e"],
                                      {"d", "b", "a"})
        self.assertEqual(front, ["a", "b", "d"])
        self.assertEqual(back, ["c", "e"])

    def test_unfreeze_restores_original_order(self):
        ids = ["a", "b", "c", "d"]
        front, back = ft.freeze_order(ids, {"b", "d"})
        self.assertEqual(sorted(front + back), sorted(ids))
        self.assertEqual(front, ["b", "d"])
        front, back = ft.freeze_order(ids, set())
        self.assertEqual(front, [])
        self.assertEqual(back, ids)

    def test_empty_and_unknown_ids(self):
        self.assertEqual(ft.freeze_order([], {"a"}), ([], []))
        front, back = ft.freeze_order(["a"], {"zzz"})
        self.assertEqual((front, back), ([], ["a"]))


class TestClampWidth(unittest.TestCase):
    def test_minimum_wins(self):
        self.assertEqual(ft.clamp_width(10, 60), 60)

    def test_maximum_wins(self):
        self.assertEqual(ft.clamp_width(5000, 60), ft.MAX_COLUMN_WIDTH)

    def test_middle_value_kept(self):
        self.assertEqual(ft.clamp_width(180, 60), 180)


class TestColumnNormalize(unittest.TestCase):
    def test_accepts_tuples(self):
        cols = ft.normalize_columns([("a", "列A", 120),
                                     ("b", "列B", 90, "center", True)])
        self.assertEqual([c.id for c in cols], ["a", "b"])
        self.assertEqual(cols[1].anchor, "center")
        self.assertTrue(cols[1].stretch)

    def test_column_is_copied(self):
        source = ft.Column("a", "列A", 120)
        cols = ft.normalize_columns([source])
        cols[0].width = 300
        self.assertEqual(source.width, 120)


class TkCase(unittest.TestCase):
    """有图形环境才跑：组件需要真实 ttk.Treeview。"""

    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        try:
            cls.root = tk.Tk()
            # 测试窗口不弹到桌面：先隐藏、全透明，再放到屏幕外。
            cls.root.withdraw()
            cls.root.attributes("-alpha", 0.0)
            cls.root.geometry("900x360-3000-3000")
            cls.root.deiconify()
            cls.root.update_idletasks()
        except tk.TclError as exc:
            raise unittest.SkipTest(f"无图形环境: {exc}")
        import ui_theme
        ui_theme.apply_theme(cls.root)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def make(self, columns=None, rows=20, height=6):
        columns = columns or [ft.Column("no", "#", 56, "center"),
                              ft.Column("cz", "财政编号", 190),
                              ft.Column("zc", "资产编号", 164),
                              ft.Column("name", "资产名称", 180),
                              ft.Column("dept", "科室", 200)]
        tree = ft.FrozenTreeview(self.root, columns, height=height,
                                 selectmode="extended")
        tree.pack(fill="both", expand=True)
        for i in range(rows):
            tree.insert("", "end", iid=str(i),
                        values=(i + 1, f"CZ{i:03d}", f"ZC{i:03d}",
                                f"资产{i}", "信息科"))
        self.pump()
        self.addCleanup(tree.destroy)
        return tree

    def pump(self, times=4):
        for _ in range(times):
            self.root.update()


class TestFreezeToggle(TkCase):
    def test_toggle_moves_column_to_frozen_region(self):
        tree = self.make()
        self.assertEqual(tree.frozen_columns(), ())
        self.assertTrue(tree.toggle_freeze("cz"))
        self.pump()
        self.assertEqual(tree.frozen_columns(), ("cz",))
        self.assertEqual(tuple(tree._left.cget("columns")), ("cz",))
        self.assertEqual(tuple(tree._right.cget("columns")),
                         ("no", "zc", "name", "dept"))

    def test_frozen_values_come_from_same_row(self):
        tree = self.make()
        tree.toggle_freeze("cz")
        self.pump()
        self.assertEqual(tuple(tree._left.item("3", "values")), ("CZ003",))
        self.assertEqual(tuple(tree._right.item("3", "values")),
                         ("4", "ZC003", "资产3", "信息科"))

    def test_multiple_frozen_columns_keep_field_order(self):
        tree = self.make()
        for cid in ("zc", "no", "cz"):
            tree.toggle_freeze(cid)
            self.pump()
        self.assertEqual(tree.frozen_columns(), ("no", "cz", "zc"))
        self.assertEqual(tuple(tree._left.cget("columns")),
                         ("no", "cz", "zc"))

    def test_unfreeze_restores_field_order(self):
        tree = self.make()
        original = tuple(tree._right.cget("columns"))
        for cid in ("cz", "name"):
            tree.toggle_freeze(cid)
            self.pump()
        for cid in ("cz", "name"):
            tree.toggle_freeze(cid)
            self.pump()
        self.assertEqual(tree.frozen_columns(), ())
        self.assertEqual(tuple(tree._right.cget("columns")), original)

    def test_freeze_keeps_selection_and_rows(self):
        tree = self.make()
        tree.selection_set(["2", "5"])
        self.pump()
        tree.toggle_freeze("cz")
        self.pump()
        self.assertEqual(set(tree.selection()), {"2", "5"})
        self.assertEqual(tree.get_children(), tuple(str(i) for i in range(20)))

    def test_freeze_keeps_cell_icon_state(self):
        tree = self.make()
        cell = tree.header_cell("cz")
        self.assertFalse(cell.chip.frozen)
        self.assertEqual(icon_texts(cell.chip), [])
        tree.toggle_freeze("cz")
        self.pump()
        cell = tree.header_cell("cz")
        self.assertTrue(cell.chip.frozen)
        self.assertEqual(icon_texts(cell.chip), [])
        tree.toggle_freeze("cz")
        self.pump()
        self.assertFalse(tree.header_cell("cz").chip.frozen)

    def test_every_header_icon_is_text_free_and_compact(self):
        tree = self.make()
        for column in tree._columns:
            chip = tree.header_cell(column.id).chip
            self.assertIsInstance(chip, tk.Canvas)
            self.assertEqual(int(chip.cget("width")), ft.CHIP_SIZE)
            self.assertEqual(int(chip.cget("height")), ft.CHIP_SIZE)
            self.assertEqual(icon_texts(chip), [])

    def test_icon_color_follows_freeze_state(self):
        import ui_theme
        tree = self.make()
        chip = tree.header_cell("cz").chip
        self.assertEqual(icon_outline(chip), ui_theme.INK_MUTED)
        self.assertEqual(icon_fill(chip), "")
        tree.toggle_freeze("cz")
        self.pump()
        chip = tree.header_cell("cz").chip
        self.assertEqual(icon_outline(chip), ui_theme.BRICK)
        self.assertEqual(icon_fill(chip), ui_theme.BRICK_TINT)

    def test_icon_tooltip_explains_both_states(self):
        tree = self.make()
        chip = tree.header_cell("cz").chip
        tip_free = chip._hover_tip.text
        self.assertIn("冻结", tip_free)
        self.assertIn("财政编号", tip_free)
        tree.toggle_freeze("cz")
        self.pump()
        tip_frozen = tree.header_cell("cz").chip._hover_tip.text
        self.assertIn("解冻", tip_frozen)
        self.assertIn("已冻结", tip_frozen)

    def test_icon_width_does_not_widen_columns(self):
        tree = self.make()
        width = tree.display_widths()["cz"]
        minimum = tree.min_width(tree._column("cz"))
        text = tree._font_head.measure("财政编号")
        self.assertEqual(minimum, text + ft.CELL_PAD_X + ft.CHIP_GAP
                         + ft.CHIP_SIZE + ft.CHIP_RIGHT_GAP + ft.GRIP_LINE)
        self.assertLessEqual(minimum, width)

    def test_header_icon_is_right_aligned_inside_column(self):
        """字段名保持左对齐；图标列内右对齐，与列宽手柄固定 6px。"""
        tree = self.make()
        for column in tree._columns:
            cell = tree.header_cell(column.id)
            width = tree.display_widths()[column.id]
            label_x = int(cell.label.place_info()["x"])
            label_w = int(cell.label.place_info()["width"])
            chip_x = int(cell.chip.place_info()["x"])
            chip_w = int(cell.chip.place_info()["width"])
            grip_x = int(cell.grip.place_info()["x"])
            self.assertEqual(label_x, ft.CELL_PAD_X)
            self.assertEqual(chip_w, ft.CHIP_SIZE)
            self.assertEqual(grip_x, width - 2)
            self.assertEqual(grip_x - (chip_x + chip_w), 6)
            # 图标不侵入右侧 7px 拖拽热区，字段名不压住图标
            self.assertLessEqual(chip_x + chip_w, width - ft.GRIP_PX)
            self.assertEqual(label_x + label_w, chip_x - ft.CHIP_GAP)
            self.assertGreaterEqual(label_w,
                                    tree._font_head.measure(column.heading))

    def test_frozen_column_icon_is_right_aligned(self):
        tree = self.make()
        tree.toggle_freeze("cz")
        self.pump()
        cell = tree.header_cell("cz")
        width = tree.display_widths()["cz"]
        chip_x = int(cell.chip.place_info()["x"])
        grip_x = int(cell.grip.place_info()["x"])
        self.assertEqual(grip_x - (chip_x + ft.CHIP_SIZE), 6)
        self.assertEqual(chip_x + ft.CHIP_SIZE, width - 8)
        self.assertEqual(int(cell.label.place_info()["x"]), ft.CELL_PAD_X)

    def test_icon_stays_right_aligned_after_resize(self):
        tree = self.make()
        tree.begin_column_drag("cz", tree.display_widths()["cz"], 400)
        tree.drag_column(470)
        tree.end_column_drag(470)
        self.pump()
        cell = tree.header_cell("cz")
        width = tree.display_widths()["cz"]
        chip_x = int(cell.chip.place_info()["x"])
        self.assertEqual(chip_x + ft.CHIP_SIZE,
                         width - ft.GRIP_LINE - ft.CHIP_RIGHT_GAP)

    def test_click_on_freeze_button_toggles(self):
        tree = self.make()
        cell = tree.header_cell("cz")
        cell.chip.event_generate("<ButtonPress-1>", x=4, y=4)
        cell.chip.event_generate("<ButtonRelease-1>", x=4, y=4)
        self.pump()
        self.assertEqual(tree.frozen_columns(), ("cz",))


class TestColumnWidth(TkCase):
    def test_drag_changes_width(self):
        tree = self.make()
        before = tree.display_widths()["cz"]
        tree.begin_column_drag("cz", before, 400)
        tree.drag_column(455)
        tree.end_column_drag(455)
        self.pump()
        self.assertEqual(tree.display_widths()["cz"], before + 55)

    def test_width_survives_reload(self):
        tree = self.make()
        tree.begin_column_drag("cz", tree.display_widths()["cz"], 400)
        tree.drag_column(480)
        tree.end_column_drag(480)
        self.pump()
        wide = tree.display_widths()["cz"]
        tree.delete(*tree.get_children())
        for i in range(5):
            tree.insert("", "end", iid=str(i),
                        values=(i, "CZ", "ZC", "资产", "科室"))
        self.pump()
        self.assertEqual(tree.display_widths()["cz"], wide)

    def test_width_survives_set_columns(self):
        tree = self.make()
        tree.begin_column_drag("cz", tree.display_widths()["cz"], 400)
        tree.drag_column(470)
        tree.end_column_drag(470)
        self.pump()
        wide = tree.display_widths()["cz"]
        same = [ft.Column(c.id, c.heading, c.width) for c in tree._columns]
        tree.set_columns(same)
        self.pump()
        self.assertEqual(tree.display_widths()["cz"], wide)

    def test_frozen_column_can_be_resized(self):
        tree = self.make()
        tree.toggle_freeze("cz")
        self.pump()
        before = tree.display_widths()["cz"]
        tree.begin_column_drag("cz", before, 300)
        tree.drag_column(360)
        tree.end_column_drag(360)
        self.pump()
        self.assertEqual(tree.display_widths()["cz"], before + 60)

    def test_width_never_below_header_minimum(self):
        tree = self.make()
        minimum = tree.min_width(tree._column("cz"))
        tree.begin_column_drag("cz", tree.display_widths()["cz"], 400)
        tree.drag_column(-400)
        tree.end_column_drag(-400)
        self.pump()
        self.assertGreaterEqual(tree.display_widths()["cz"], minimum)
        self.assertGreaterEqual(minimum,
                                tree._font_head.measure("财政编号"))

    # ---- 稳定字段 key（P2-2）：宽度/冻结跟随字段，不跟随位置 ----
    def test_width_follows_field_key_after_reorder(self):
        columns = [ft.Column("f_model", "规格型号", 300),
                   ft.Column("f_loc", "存放地点", 80)]
        tree = self.make(columns=columns, rows=3)
        tree.begin_column_drag("f_model",
                               tree.display_widths()["f_model"], 400)
        tree.drag_column(tree.display_widths()["f_model"] + 60)
        tree.end_column_drag(tree.display_widths()["f_model"] + 60)
        self.pump()
        model_width = tree.display_widths()["f_model"]
        loc_width = tree.display_widths()["f_loc"]
        # 字段顺序调换：宽度仍属于原字段，不会套到新位置上的另一列。
        tree.set_columns([ft.Column("f_loc", "存放地点", 80),
                          ft.Column("f_model", "规格型号", 300)])
        self.pump()
        self.assertEqual(tree.display_widths()["f_loc"], loc_width)
        self.assertEqual(tree.display_widths()["f_model"], model_width)

    def test_hidden_column_keeps_width_and_freeze(self):
        columns = [ft.Column("f_model", "规格型号", 300),
                   ft.Column("f_loc", "存放地点", 80)]
        tree = self.make(columns=columns, rows=3)
        tree.toggle_freeze("f_model")
        self.pump()
        tree.begin_column_drag("f_model",
                               tree.display_widths()["f_model"], 400)
        tree.drag_column(tree.display_widths()["f_model"] + 40)
        tree.end_column_drag(tree.display_widths()["f_model"] + 40)
        self.pump()
        wide = tree.display_widths()["f_model"]

        # 取消勾选 → 列消失；重新勾选 → 宽度和冻结状态恢复。
        tree.set_columns([ft.Column("f_loc", "存放地点", 80)])
        self.pump()
        self.assertIsNone(tree._column("f_model"))
        tree.set_columns([ft.Column("f_loc", "存放地点", 80),
                          ft.Column("f_model", "规格型号", 300)])
        self.pump()
        self.assertEqual(tree.display_widths()["f_model"], wide)
        self.assertTrue(tree.is_frozen("f_model"))


class TestScrollAndSelectionSync(TkCase):
    def test_vertical_scroll_syncs_both_regions(self):
        tree = self.make(rows=60)
        tree.toggle_freeze("cz")
        self.pump()
        tree._right.yview_moveto(0.5)
        self.pump()
        self.assertAlmostEqual(tree._left.yview()[0],
                               tree._right.yview()[0], places=3)
        tree._left.yview_moveto(0.2)
        self.pump()
        self.assertAlmostEqual(tree._right.yview()[0],
                               tree._left.yview()[0], places=3)

    def test_selection_in_scrolling_region_reaches_frozen_region(self):
        tree = self.make()
        tree.toggle_freeze("cz")
        self.pump()
        tree._right.selection_set(["4"])
        self.pump()
        self.assertEqual(tuple(tree._left.selection()), ("4",))
        self.assertEqual(set(tree.selection()), {"4"})

    def test_selection_in_frozen_region_reaches_scrolling_region(self):
        tree = self.make()
        tree.toggle_freeze("cz")
        self.pump()
        tree._left.selection_set(["7"])
        self.pump()
        self.assertEqual(tuple(tree._right.selection()), ("7",))

    def test_select_event_fires_once(self):
        tree = self.make()
        tree.toggle_freeze("cz")
        self.pump()
        seen = []
        tree.bind("<<TreeviewSelect>>", lambda _e: seen.append(1))
        tree._right.selection_set(["9"])
        self.pump()
        self.assertEqual(len(seen), 1)

    def test_frozen_region_stays_put_when_scrolling_sideways(self):
        tree = self.make(columns=[ft.Column("a", "甲", 200),
                                  ft.Column("b", "乙", 200),
                                  ft.Column("c", "丙", 200),
                                  ft.Column("d", "丁", 200)])
        self.root.geometry("460x300")
        self.pump(6)
        tree.toggle_freeze("a")
        self.pump(6)
        cell_a = tree.header_cell("a")
        before = cell_a.place_info().get("x")
        tree._right.xview_moveto(1.0)
        self.pump(6)
        self.assertEqual(cell_a.place_info().get("x"), before)
        self.assertGreaterEqual(tree._left_box.winfo_width(), 200)
        self.root.geometry("900x360")


if __name__ == "__main__":
    unittest.main()
