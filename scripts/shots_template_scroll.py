# -*- coding: utf-8 -*-
"""模板页签自动隐藏滚动条截图。

用法：D:\\Tools\\Python311\\python.exe scripts\\shots_template_scroll.py
产物：docs/template-scroll-shots/*.png
说明：只打开窗口抓图，不保存模板，不改 Excel、配置或打印队列。
"""
import ctypes
import os
import sys
import time

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-app"))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))

import tkinter as tk                                       # noqa: E402

from PIL import ImageGrab                                  # noqa: E402

import label_template as lt                                # noqa: E402
import ui_theme                                            # noqa: E402
from template_dialog import LabelTemplateDialog            # noqa: E402

OUT = os.path.join(ROOT, "docs", "template-scroll-shots")
os.makedirs(OUT, exist_ok=True)
TABS = ("尺寸与页眉", "字段与字号", "二维码与纸张", "二维码内容",
        "Logo", "默认绑定")


def pump(widget, rounds=15, delay=0.03):
    for _ in range(rounds):
        widget.update()
        time.sleep(delay)


def grab(widget, name):
    widget.update_idletasks()
    pump(widget, 8)
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    w, h = widget.winfo_width(), widget.winfo_height()
    img = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    path = os.path.join(OUT, name)
    img.save(path)
    print(f"  {name}  {img.size} -> {path}")


def report(dialog):
    print("页签内容 / 视口 / 溢出：")
    for index, name in enumerate(TABS):
        dialog.nb.select(index)
        pump(dialog, 6)
        scroll = dialog._tab_scrolls[name]
        scroll.refresh()
        pump(dialog, 3)
        content = scroll.content_size()
        view = scroll.viewport_size()
        print(f"  {name}: 内容 {content} 视口 {view} "
              f"竖向={'是' if scroll.needs_vertical else '否'} "
              f"横向={'是' if scroll.needs_horizontal else '否'}")


def main():
    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling", 1.0)
    except tk.TclError:
        pass
    root.geometry("240x120+0+0")
    root.title("scroll-shot-host")
    ui_theme.apply_theme(root)
    config = lt.default_config()
    dialog = LabelTemplateDialog(root, config, config["active_template_id"])
    dialog.geometry("1080x760+40+20")
    # 截图前把窗口提到最前，避免被其他窗口盖住截到错误画面。
    dialog.lift()
    dialog.attributes("-topmost", True)
    pump(dialog, 25)

    report(dialog)

    dialog.nb.select(2)                     # 二维码与纸张
    pump(dialog, 10)
    qr = dialog._tab_scrolls["二维码与纸张"]
    qr.hide_delay = 0
    qr.refresh()
    # 1) 未悬停：滚动条隐藏
    qr.pointer_probe = lambda: False
    qr.hide_scrollbars()
    qr.canvas.yview_moveto(0.0)
    pump(dialog, 8)
    print(f"顶部 yview={qr.canvas.yview()} 滚动条={qr.bars_visible}")
    grab(dialog, "qr_page_top_no_bars.png")

    # 2) 模拟鼠标进入：竖向滚动条出现
    qr.pointer_probe = lambda: True
    qr.notify_enter()
    pump(dialog, 6)
    print(f"悬停 yview={qr.canvas.yview()} "
          f"竖条={qr.vbar_visible} 横条={qr.hbar_visible}")
    grab(dialog, "qr_page_top_hover_bars.png")

    # 3) 滚动到底：纸张与多联布局完整可见
    qr.canvas.yview_moveto(1.0)
    pump(dialog, 6)
    print(f"底部 yview={qr.canvas.yview()} "
          f"竖条={qr.vbar_visible} 横条={qr.hbar_visible}")
    grab(dialog, "qr_page_bottom_sheet.png")

    # 4) 窄窗口下横向滚动条
    dialog.geometry("620x760+40+20")
    pump(dialog, 12)
    dialog.nb.select(4)                     # Logo
    pump(dialog, 10)
    logo = dialog._tab_scrolls["Logo"]
    logo.hide_delay = 0
    logo.pointer_probe = lambda: True
    logo.refresh()
    logo.notify_enter()
    pump(dialog, 6)
    print(f"窄窗口 Logo 内容={logo.content_size()} "
          f"视口={logo.viewport_size()} 竖条={logo.vbar_visible} "
          f"横条={logo.hbar_visible}")
    grab(dialog, "narrow_logo_horizontal_bar.png")

    dialog.attributes("-topmost", False)
    dialog.destroy()
    root.destroy()


if __name__ == "__main__":
    main()
