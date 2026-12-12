# -*- coding: utf-8 -*-
"""全局自动隐藏滚动条的实测截图与状态报告。

用法：D:\\Tools\\Python311\\python.exe scripts\\shots_global_scrollbars.py
产物：docs/global-scrollbar-shots/*.png

只打开窗口抓图；不保存模板，不读写真实 Excel、筛选配置、标签覆盖或打印
队列。鼠标用 Windows ``SetCursorPos`` 真实移动，再用 ``winfo_pointerxy``
复核。
"""
from __future__ import annotations

import ctypes
import os
import sys
import time

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:                                   # 非 Windows 或已设置
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-app"))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))

import tkinter as tk                                 # noqa: E402

from PIL import ImageGrab                            # noqa: E402

import ui_theme                                      # noqa: E402
import ui_controls                                   # noqa: E402

OUT = os.path.join(ROOT, "docs", "global-scrollbar-shots")
os.makedirs(OUT, exist_ok=True)


def pump(widget, rounds=14, delay=0.02):
    for _ in range(rounds):
        try:
            widget.update()
        except tk.TclError:
            return
        time.sleep(delay)


def set_cursor(x, y):
    try:
        return bool(ctypes.windll.user32.SetCursorPos(int(x), int(y)))
    except (AttributeError, OSError):
        return False


def glide(widget, x, y, steps=24, delay=0.008):
    sx, sy = widget.winfo_pointerxy()
    for i in range(1, steps + 1):
        set_cursor(int(round(sx + (x - sx) * i / steps)),
                   int(round(sy + (y - sy) * i / steps)))
        widget.update()
        time.sleep(delay)
    set_cursor(x, y)
    pump(widget, 4, 0.01)


def park(widget):
    glide(widget, widget.winfo_screenwidth() - 4,
          widget.winfo_screenheight() - 4)
    pump(widget, 10, 0.02)


def hover(widget, dx=0.5, dy=0.5):
    x = widget.winfo_rootx() + int(widget.winfo_width() * dx)
    y = widget.winfo_rooty() + int(widget.winfo_height() * dy)
    glide(widget, x, y)
    pump(widget, 5, 0.02)
    px, py = widget.winfo_pointerxy()
    print(f"    指针 ({px},{py}) 目标 ({x},{y})")
    return abs(px - x) <= 4 and abs(py - y) <= 4


def grab(widget, name):
    widget.update_idletasks()
    pump(widget, 6)
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    w, h = widget.winfo_width(), widget.winfo_height()
    image = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    path = os.path.join(OUT, name)
    image.save(path)
    print(f"  截图 {name}  {image.size}")


def shown(binder):
    try:
        return bool(binder.visible and binder.bar.winfo_ismapped())
    except tk.TclError:
        return False


def state_line(name, binder):
    print(f"    {name:<18} 溢出={'是' if binder.needs_scroll else '否'}"
          f"  显示={'是' if shown(binder) else '否'}")


def template_shots():
    print("1) 模板设置 1080x760（预览 300%，双向溢出）")
    import label_template as lt
    from template_dialog import LabelTemplateDialog

    host = tk.Tk()
    try:
        host.tk.call("tk", "scaling", 1.0)
    except tk.TclError:
        pass
    host.geometry("240x120+0+0")
    host.title("scroll-shot-host")
    ui_theme.apply_theme(host)
    cfg = lt.default_config()
    dialog = LabelTemplateDialog(host, cfg, cfg["active_template_id"])
    dialog.geometry("1080x760+80+60")
    dialog.lift()
    dialog.attributes("-topmost", True)
    pump(dialog, 24, 0.02)
    dialog.nb.select(1)
    pump(dialog, 12)
    for _ in range(4):
        dialog._change_preview_zoom(1)
    pump(dialog, 16, 0.02)
    for binder in dialog._preview_scrollbars:
        binder.refresh()
    for i in range(40):
        dialog.field_list.insert("end", f"扩展字段 {i}")
    dialog._field_list_scrollbar.refresh()
    pump(dialog, 6)

    pv, ph = dialog._preview_scrollbars
    park(dialog)
    print("  鼠标移出后：")
    state_line("preview_vsb", pv)
    state_line("preview_hsb", ph)
    state_line("field_list", dialog._field_list_scrollbar)
    state_line("qr_content", dialog._qr_content_scrollbar)
    state_line("qr_scan_text", dialog._qr_scan_scrollbar)
    grab(dialog, "template_outside_no_bars.png")

    print("  鼠标进入预览后：")
    if not hover(dialog.preview_canvas):
        print("    警告：真实鼠标未进入预览")
    pump(dialog, 8, 0.02)
    state_line("preview_vsb", pv)
    state_line("preview_hsb", ph)
    state_line("field_list", dialog._field_list_scrollbar)
    grab(dialog, "template_hover_preview_bars.png")

    park(dialog)
    print("  再次移出后：")
    state_line("preview_vsb", pv)
    state_line("preview_hsb", ph)
    dialog.attributes("-topmost", False)
    dialog.destroy()
    host.destroy()


def frozen_shots():
    print("2) 冻结表格（60 行 × 6 列，双向溢出）")
    import frozen_tree as ft

    host = tk.Tk()
    try:
        host.tk.call("tk", "scaling", 1.0)
    except tk.TclError:
        pass
    host.geometry("900x420+120+120")
    host.title("冻结表格 · 自动隐藏滚动条")
    ui_theme.apply_theme(host)
    columns = [ft.Column(f"c{i}", f"列{i}", 170) for i in range(6)]
    tree = ft.FrozenTreeview(host, columns, height=6)
    tree.pack(fill="both", expand=True)
    for i in range(60):
        tree.insert("", "end", values=[f"{i}-{j}" for j in range(6)])
    pump(host, 20)
    tree.refresh_scrollbars()
    pump(host, 6)
    host.lift()
    host.attributes("-topmost", True)
    pump(host, 8)

    park(host)
    print("  鼠标移出后：")
    state_line("_vsb", tree._vsb_binder)
    state_line("_hsb", tree._hsb_binder)
    grab(host, "frozen_outside_no_bars.png")

    print("  鼠标进入表格后：")
    if not hover(tree._right):
        print("    警告：真实鼠标未进入冻结表格")
    pump(host, 8, 0.02)
    state_line("_vsb", tree._vsb_binder)
    state_line("_hsb", tree._hsb_binder)
    grab(host, "frozen_hover_bars.png")

    park(host)
    print("  再次移出后：")
    state_line("_vsb", tree._vsb_binder)
    state_line("_hsb", tree._hsb_binder)
    host.attributes("-topmost", False)
    host.destroy()


def main():
    template_shots()
    frozen_shots()
    print(f"\n输出目录：{OUT}")
    print(f"全局活动滚动目标数：{len(ui_controls.active_bar_targets())}")


if __name__ == "__main__":
    main()
