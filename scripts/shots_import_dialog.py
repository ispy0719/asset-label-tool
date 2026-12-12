# -*- coding: utf-8 -*-
"""导入校验窗口布局截图 + 实测高度（1160x680 / 980x620）。

用法：D:\\Tools\\Python311\\python.exe scripts\\shots_import_dialog.py
产物：docs/import-dialog-shots/*.png
说明：只读取界面与 demo 表格，不修改 Excel、配置或打印队列。
"""
import ctypes
import os
import sys
import time

# 与项目其它截图脚本一致：启用 DPI 感知，保证 ImageGrab 坐标准确。
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-app"))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))

from PIL import ImageGrab                                  # noqa: E402
import tkinter as tk                                       # noqa: E402

import import_check as ic                                 # noqa: E402
from import_dialog import ImportCheckDialog                # noqa: E402

OUT = os.path.join(ROOT, "docs", "import-dialog-shots")
DEMO = os.path.join(ROOT, "demo", "asset-label-demo.xlsx")


def pump(widget, rounds=16, delay=0.03):
    for _ in range(rounds):
        widget.update()
        time.sleep(delay)


def park_cursor():
    """把鼠标挪到左上角，避免悬停说明挡住截图里的控件。"""
    try:
        ctypes.windll.user32.SetCursorPos(4, 4)
    except Exception:
        pass
    time.sleep(0.6)


def shot(widget, name):
    widget.update_idletasks()
    pump(widget, 6)
    park_cursor()
    pump(widget, 6)
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    w, h = widget.winfo_width(), widget.winfo_height()
    img = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    path = os.path.join(OUT, name)
    img.save(path)
    print(f"  {name}  {img.size}  -> {path}")


def report(dlg, label):
    print(f"  [{label}] window={dlg.winfo_width()}x{dlg.winfo_height()} "
          f"预览={dlg.pf.winfo_height()} 预览树={dlg.tree.winfo_height()} "
          f"必填字段={dlg.rf.winfo_height()} 结果={dlg.res.winfo_height()} "
          f"结果树={dlg.result_tree.winfo_height()} "
          f"按钮={dlg.btn_check.winfo_height()}")


def wait_check(dlg, timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        dlg.update()
        if not dlg._busy:
            return True
        time.sleep(0.03)
    return False


def main():
    os.makedirs(OUT, exist_ok=True)
    sheets = ic.open_sheets(DEMO)
    root = tk.Tk()
    # 与主程序一致：固定 96dpi 文字缩放，截图才和真实窗口布局相符。
    root.tk.call("tk", "scaling", 1.0)
    root.geometry("240x140+20+20")

    dlg = ImportCheckDialog(root, DEMO, sheets, {})
    dlg.geometry("1160x680+60+40")
    pump(dlg)
    print("1) 1160x680 未校验")
    report(dlg, "before")
    print("   统计文字:", dlg.lbl_stats.cget("text"))
    shot(dlg, "import-dialog-1160x680-unvalidated.png")

    dlg._field_vars["财政编号"].set(True)
    dlg._start_check()
    if not wait_check(dlg):
        print("   校验超时")
    else:
        rows = len(dlg.result_tree.get_children())
        print(f"   问题条数={len(dlg._result_issues)} 结果行={rows}")
        print("   统计文字:", dlg.lbl_stats.cget("text"))
        bbox = (dlg.result_tree.inner_trees()[1]
                .bbox(dlg.result_tree.get_children()[0]) if rows else None)
        print("   第一行位置:", bbox)
    report(dlg, "after")
    shot(dlg, "import-dialog-1160x680-result.png")

    # 验证字段搜索弹出框仍然可用（不改变布局）
    dlg.var_field_search.set("zcbh")
    pump(dlg, 8)
    popup = dlg._search_popup
    print("   字段搜索弹出框:", "可见" if popup is not None
          and popup.winfo_ismapped() else "不可见")
    dlg.var_field_search.set("")
    pump(dlg, 4)

    dlg.geometry("980x620+60+40")
    pump(dlg)
    print("2) 980x620 校验后")
    report(dlg, "min")
    shot(dlg, "import-dialog-980x620-result.png")

    dlg.destroy()
    root.destroy()


if __name__ == "__main__":
    main()
