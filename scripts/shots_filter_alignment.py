# -*- coding: utf-8 -*-
"""搜索行顶部控件与筛选网格对齐、3 行视口与滚动条的截图与实测。

用法：D:\\Tools\\Python311\\python.exe scripts/shots_filter_alignment.py
产物：docs/filter-alignment-shots/filter-align-1440x900.png 等三张
说明：只读取界面，不写 Excel、筛选配置、标签模板/覆盖或打印队列。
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

from PIL import ImageGrab                                # noqa: E402

import app as appmod                                     # noqa: E402
import filter_layout as fl                               # noqa: E402

OUT = os.path.join(ROOT, "docs", "filter-alignment-shots")
os.makedirs(OUT, exist_ok=True)
TOL = 1


def pump(widget, n=40, dt=0.03):
    for _ in range(n):
        widget.update()
        time.sleep(dt)


def right(widget):
    return widget.winfo_rootx() + widget.winfo_width()


def control_of(a, label):
    for field in appmod.sorted_fields(a.filter_cfg, visible_only=True):
        if field["label"] == label:
            return a.controls[field["key"]]["control_wrap"]
    raise KeyError(label)


def column_control(a, column):
    for entry in a.controls.values():
        try:
            if int(entry["frame"].grid_info().get("column", -1)) == column:
                return entry["control_wrap"]
        except (TypeError, ValueError):
            continue
    raise KeyError(column)


def measure(a, size):
    entry = a.ent_search
    columns = a._filter_columns
    last = column_control(a, columns - 1)
    prev = column_control(a, columns - 2)
    rows = fl.row_count(len(a.controls), columns)
    visible = fl.visible_rows(rows)
    row_span = a._filter_row_span()
    expect_height = visible * row_span
    widths = sorted({e["control_wrap"].winfo_width()
                     for e in a.controls.values()})
    heights = sorted({e["control_wrap"].winfo_height()
                      for e in a.controls.values()})
    print(f"  {size}  列数={columns}  总行数={rows}  可见行数={visible}"
          f"  换行={a._search_wrapped}")
    print(f"    筛选视口高度={a.filter_view.winfo_height()}px"
          f"（{visible} 行 × {row_span}px = {expect_height}px）"
          f"  滚动条可见={a._filter_scroll_visible}")
    print(f"    控件宽度集合={widths}  控件高度集合={heights}")
    print(f"    搜索框     x={entry.winfo_rootx()} w={entry.winfo_width()}"
          f" 右={right(entry)}")
    print(f"    倒数第二列 x={prev.winfo_rootx()} w={prev.winfo_width()}"
          f" 右={right(prev)}")
    print(f"    最后一列   x={last.winfo_rootx()} w={last.winfo_width()}"
          f" 右={right(last)}")
    print(f"    收起筛选   x={a.btn_collapse.winfo_rootx()}"
          f" w={a.btn_collapse.winfo_width()}"
          f" 右={right(a.btn_collapse)}")
    print(f"    筛选配置   x={a.btn_filter_config.winfo_rootx()}"
          f" w={a.btn_filter_config.winfo_width()}"
          f" 右={right(a.btn_filter_config)}")
    gap = (a.btn_filter_config.winfo_rootx() - right(a.btn_collapse))
    print(f"    按钮间距={gap}px  按钮等宽="
          f"{abs(a.btn_collapse.winfo_width() - a.btn_filter_config.winfo_width()) <= TOL}")
    assert abs(right(entry) - right(prev)) <= TOL, "搜索框未对齐倒数第二列"
    assert abs(a.btn_collapse.winfo_rootx()
               - last.winfo_rootx()) <= TOL, "收起筛选未对齐最后一列"
    assert abs(right(a.btn_filter_config) - right(last)) <= TOL, \
        "筛选配置未对齐最后一列"
    assert abs(a.btn_collapse.winfo_width()
               - a.btn_filter_config.winfo_width()) <= TOL, "两个按钮不等宽"
    assert gap <= 10, f"按钮间距过大：{gap}px"
    assert len(widths) == 1 and len(heights) == 1, "筛选控件尺寸不统一"
    assert a._filter_scroll_visible == fl.needs_scroll(rows), "滚动条状态错误"
    assert abs(a.filter_view.winfo_height() - expect_height) <= TOL, \
        "筛选视口高度错误"
    print("    对齐/等宽/统一尺寸/视口检查：全部通过")


def shot(a, name):
    a.update_idletasks()
    pump(a, 12)
    x, y = a.winfo_rootx(), a.winfo_rooty()
    w, h = a.winfo_width(), a.winfo_height()
    img = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    path = os.path.join(OUT, name)
    img.save(path)
    print(f"  截图 {name}  {img.size} -> {path}")


def main():
    print("搜索行对齐 · 3 行视口 · 截图与实测")
    a = appmod.App()
    a.attributes("-topmost", True)
    for size, name in (
            ("1440x900", "filter-align-1440x900.png"),
            ("1260x800", "filter-align-1260x800.png"),
            ("1100x700", "filter-align-1100x700.png")):
        a.geometry(size)
        pump(a)
        measure(a, size)
        shot(a, name)
    # 往返一次，确认缩放后不会漂移
    a.geometry("1440x900")
    pump(a)
    measure(a, "1440x900(往返)")
    # 滚到筛选区域底部再截图，确认滚动条与 3 行视口可用
    a.filter_canvas.yview_moveto(1.0)
    pump(a, 10)
    shot(a, "filter-align-1440x900-scrolled.png")
    print(f"  滚动到底后 yview={a.filter_canvas.yview()}")
    a.destroy()
    print("完成；截图目录:", OUT)


if __name__ == "__main__":
    main()
