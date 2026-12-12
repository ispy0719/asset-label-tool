# -*- coding: utf-8 -*-
"""冻结表格组件手工冒烟：建窗、冻两列、滚动、拖宽，打印关键几何。"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import tkinter as tk                     # noqa: E402
from tkinter import ttk                  # noqa: E402

import frozen_tree as ft                 # noqa: E402
import ui_theme                          # noqa: E402


def pump(w, n=10, dt=0.03):
    for _ in range(n):
        w.update()
        time.sleep(dt)


root = tk.Tk()
root.geometry("900x420")
ui_theme.apply_theme(root)

frame = ttk.Frame(root, padding=8)
frame.pack(fill="both", expand=True)

cols = [ft.Column("no", "#", 52, "center"),
        ft.Column("cz", "财政编号", 190),
        ft.Column("zc", "资产编号", 164),
        ft.Column("name", "资产名称", 180, stretch=True),
        ft.Column("dept", "科室", 200),
        ft.Column("tip", "提示", 90)]
tree = ft.FrozenTreeview(frame, cols, height=8, selectmode="extended")
tree.pack(fill="both", expand=True)
tree.tag_configure("warn", foreground="#b00020")
for i in range(40):
    tree.insert("", "end", iid=str(i),
                values=(i + 1, f"CZ-{i:03d}", f"ZC-{i:03d}", f"资产 {i}",
                        "信息科", ""), tags=("warn",) if i % 7 == 0 else ())
pump(root, 15)
print("initial display widths", tree.display_widths())
print("left cols", tree._left.cget("columns"), "right cols",
      tree._right.cget("columns"))

tree.selection_set(["3", "4"])
pump(root, 3)
print("selection", tree.selection(), "left sel", tree._left.selection())
tree.toggle_freeze("cz")
tree.toggle_freeze("zc")
pump(root, 5)
print("frozen", tree.frozen_columns())
print("left cols", tree._left.cget("columns"), "right cols",
      tree._right.cget("columns"))
print("selection after freeze", tree.selection(),
      "left sel", tree._left.selection())
print("row0 left", tree._left.item("0", "values"), "right",
      tree._right.item("0", "values"))
print("left box width", tree._left_box.winfo_width(),
      "sum", sum(tree.display_widths()[c] for c in tree.frozen_columns()))

tree._right.yview_moveto(0.5)
pump(root, 3)
print("yview right", tree._right.yview(), "left", tree._left.yview())

tree._right.xview_moveto(1.0)
pump(root, 3)
print("xview right", tree._right.xview(), "hdr canvas", tree._hdr_canvas.xview())

before = tree.display_widths()["name"]
tree.begin_column_drag("name", before, 500)
tree.drag_column(620)
tree.end_column_drag(620)
pump(root, 3)
print("width name", before, "->", tree.display_widths()["name"])

tree.toggle_freeze("cz")
pump(root, 3)
print("after unfreeze frozen", tree.frozen_columns(),
      "left cols", tree._left.cget("columns"),
      "width kept", tree.display_widths()["name"])
print("chip frozen", tree.header_cell("zc").chip.frozen)
root.destroy()
