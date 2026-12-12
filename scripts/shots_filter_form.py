# -*- coding: utf-8 -*-
"""筛选表单统一改造的截图与布局自检。

用法：D:\\Tools\\Python311\\python.exe scripts/shots_filter_form.py
产物：docs/theme-shots/filter_01_main_1440x900.png 等 4 张
说明：只读取界面；不写 Excel、筛选配置、标签模板/覆盖或打印队列。
"""
import ctypes
import os
import sys
import time

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "label-app"))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))

import tkinter as tk                                     # noqa: E402

from PIL import ImageGrab                                # noqa: E402

import app as appmod                                     # noqa: E402
import filter_layout as fl                               # noqa: E402
import ui_theme                                          # noqa: E402
import ui_controls                                       # noqa: E402
from shots_theme import check_1100                       # noqa: E402

OUT = os.path.join(ROOT, "docs", "theme-shots")
os.makedirs(OUT, exist_ok=True)

# 1260×800 下验收基线要求的字段位置（行, 列）
EXPECTED_1260 = [
    ("备注", 0, 0), ("待报", 0, 1), ("卡片编号", 0, 2), ("发票日期", 0, 3),
    ("原值（单价）", 1, 0), ("估值（单价）", 1, 1), ("数量", 1, 2),
    ("资产分类", 1, 3),
    ("价值类型", 2, 0), ("计量单位", 2, 1), ("使用年限（月）", 2, 2),
    ("归属", 2, 3),
    ("管理部门", 3, 0), ("使用部门", 3, 1), ("存放地点", 3, 2),
    ("使用状况", 3, 3),
    ("规格型号", 4, 0), ("资产分类代码", 4, 1),
]


def pump(widget, n=24, dt=0.03):
    for _ in range(n):
        widget.update()
        time.sleep(dt)


def shot(widget, name):
    widget.update_idletasks()
    pump(widget, 14)
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    w, h = widget.winfo_width(), widget.winfo_height()
    img = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    path = os.path.join(OUT, name)
    img.save(path)
    print(f"  {name}  {img.size}  -> {path}")


def grid_snapshot(app):
    snapshot = []
    for field in appmod.sorted_fields(app.filter_cfg, visible_only=True):
        info = app.controls[field["key"]]["frame"].grid_info()
        snapshot.append((field["label"], int(info.get("row")),
                         int(info.get("column"))))
    return snapshot


def assert_grid(app, columns, expected=None):
    actual_columns = app._filter_columns
    if actual_columns != columns:
        raise AssertionError(f"期望 {columns} 列，实际 {actual_columns} 列")
    widths = {app.controls[k]["frame"].winfo_width()
              for k in app.controls}
    heights = {app.controls[k]["control_wrap"].winfo_height()
               for k in app.controls}
    if len(widths) != 1:
        raise AssertionError(f"筛选项宽度不一致: {sorted(widths)}")
    if heights != {fl.CONTROL_HEIGHT_PX}:
        raise AssertionError(f"控件高度不是 {fl.CONTROL_HEIGHT_PX}px: "
                             f"{sorted(heights)}")
    if expected is not None:
        snapshot = grid_snapshot(app)
        if snapshot != expected:
            raise AssertionError(f"字段顺序/位置不符:\n{snapshot}")
    print(f"  列数={actual_columns} 单元宽={sorted(widths)} "
          f"控件高={sorted(heights)}")


def main_window(size, name, columns, expected=None, check_layout=False):
    a = appmod.App()
    a.geometry(size)
    a.attributes("-topmost", True)
    pump(a, 30)
    print(f"主界面 {size}")
    assert_grid(a, columns, expected)
    if check_layout:
        issues = check_1100(a)
        if issues:
            raise AssertionError("1100×700 布局问题: " + "; ".join(issues))
        print("  1100x700 无裁切 / 无重叠 / 无遮挡")
    shot(a, name)
    a.destroy()


def specimen():
    """四类控件并排细节：输入、单选、多选、日期区间 + 三种按钮。"""
    root = tk.Tk()
    root.title("控件细节 · CONTROL SPECIMEN")
    root.configure(background=ui_theme.PAPER)
    root.geometry("980x230")
    ui_theme.apply_theme(root)

    head = tk.Frame(root, background=ui_theme.PAPER)
    head.pack(fill="x", padx=14, pady=(12, 4))
    tk.Label(head, text="控件细节 / CONTROL SPECIMEN",
             background=ui_theme.PAPER, foreground=ui_theme.INK,
             font=ui_theme.FONT_TITLE).pack(side="left")
    tk.Label(head, text="C3 表单控件优化版 · 输入 / 单选 / 多选 / 日期区间",
             background=ui_theme.PAPER, foreground=ui_theme.INK_MUTED,
             font=ui_theme.FONT_SMALL).pack(side="right")

    grid = tk.Frame(root, background=ui_theme.PAPER)
    grid.pack(fill="x", padx=14, pady=(6, 8))
    for col in range(4):
        grid.columnconfigure(col, weight=1, uniform="spec")

    def cell(col, label, builder):
        wrap = tk.Frame(grid, background=ui_theme.PAPER)
        wrap.grid(row=0, column=col, sticky="nsew", padx=(0, 12))
        tk.Label(wrap, text=label, anchor="w", background=ui_theme.PAPER,
                 foreground=ui_theme.INK_MUTED,
                 font=ui_theme.FONT_SMALL).pack(
                     fill="x", pady=(0, fl.LABEL_CONTROL_GAP_PX))
        holder = tk.Frame(wrap, background=ui_theme.PAPER,
                          height=fl.CONTROL_HEIGHT_PX)
        holder.pack(fill="x")
        holder.pack_propagate(False)
        widget = builder(holder)
        widget.pack(fill="both", expand=True)
        return widget

    cell(0, "输入框 · TEXT", lambda m: ui_controls.InputField(
        m, textvariable=tk.StringVar(value="06-00-0-0-00-0000-0001")))
    cell(1, "下拉单选 · SELECT", lambda m: ui_controls.SelectField(
        m, values=["全部", "在用", "暂存"], textvariable=tk.StringVar(
            value="全部")))
    cell(2, "下拉多选 · MULTI", lambda m: ui_controls.SelectField(
        m, values=["全部", "信息科 等3项"], textvariable=tk.StringVar(
            value="信息科 等3项")))
    cell(3, "日期区间 · DATE RANGE", lambda m: ui_controls.DateRangeField(
        m, vars=(tk.StringVar(value="2025-01-01"),
                 tk.StringVar(value="2025-12-31"))))

    # 第二行补充焦点 / 禁用 / 悬停外的可辨识状态
    state_row = tk.Frame(grid, background=ui_theme.PAPER)
    state_row.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(10, 0))
    focus_field = ui_controls.InputField(
        state_row, textvariable=tk.StringVar(value="聚焦：砖红描边 + 纸面内阴影"),
        width=280)
    focus_field.pack(side="left")
    disabled_field = ui_controls.InputField(
        state_row, textvariable=tk.StringVar(value="禁用：下沉纸面"),
        state="disabled", width=170)
    disabled_field.pack(side="left", padx=(12, 0))
    tk.Label(state_row, text="（聚焦 / 禁用状态）",
             background=ui_theme.PAPER, foreground=ui_theme.INK_MUTED,
             font=ui_theme.FONT_SMALL).pack(side="left", padx=10)

    buttons = tk.Frame(root, background=ui_theme.PAPER)
    buttons.pack(fill="x", padx=14, pady=(4, 10))
    ui_controls.DieCutButton(buttons, "普通按钮", kind="normal").pack(
        side="left")
    ui_controls.DieCutButton(buttons, "打印全部结果", kind="primary").pack(
        side="left", padx=(10, 0))
    ui_controls.DieCutButton(buttons, "停止", kind="danger").pack(
        side="left", padx=(10, 0))
    ui_controls.DieCutButton(buttons, "禁用按钮", kind="normal",
                             state="disabled").pack(side="left", padx=(10, 0))

    root.update_idletasks()
    focus_field.entry.focus_set()
    pump(root, 20)
    shot(root, "filter_04_controls_detail.png")
    root.destroy()


def main():
    print("筛选表单统一 · 截图与布局自检")
    print("主题色:", ui_theme.PAPER, ui_theme.BRICK, ui_theme.DANGER)

    main_window("1440x900", "filter_01_main_1440x900.png", 4,
                expected=None)
    main_window("1260x800", "filter_02_main_1260x800.png", 4,
                expected=EXPECTED_1260)
    main_window("1100x700", "filter_03_main_1100x700.png", 3,
                check_layout=True)

    print("四类控件并排细节")
    specimen()
    print("完成；截图目录:", OUT)


if __name__ == "__main__":
    main()
