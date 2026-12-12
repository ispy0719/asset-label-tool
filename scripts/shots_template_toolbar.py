# -*- coding: utf-8 -*-
"""模板预览工具栏截图：自动排版完整文字 + 前进/撤回紧凑图标。

用法：D:\\Tools\\Python311\\python.exe scripts/shots_template_toolbar.py
产物：docs/theme-shots/template_toolbar_*.png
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

from PIL import Image, ImageGrab                           # noqa: E402

import label_template as lt                                # noqa: E402
import ui_theme                                            # noqa: E402
from template_dialog import LabelTemplateDialog            # noqa: E402

OUT = os.path.join(ROOT, "docs", "theme-shots")
os.makedirs(OUT, exist_ok=True)


def pump(widget, rounds=20, delay=0.03):
    for _ in range(rounds):
        widget.update()
        time.sleep(delay)


def grab(widget, path, scale=1):
    widget.update_idletasks()
    pump(widget, 12)
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    w, h = widget.winfo_width(), widget.winfo_height()
    img = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    if scale != 1:
        img = img.resize((img.width * scale, img.height * scale),
                         Image.NEAREST)
    img.save(path)
    print(f"  {os.path.basename(path)}  {img.size} -> {path}")


def main():
    root = tk.Tk()
    # 与 app.App 一致：固定 96dpi 文字缩放，截图才与程序实际显示相同。
    try:
        root.tk.call("tk", "scaling", 1.0)
    except tk.TclError:
        pass
    root.geometry("240x120+0+0")
    root.title("toolbar-shot-host")
    ui_theme.apply_theme(root)
    config = lt.default_config()
    dialog = LabelTemplateDialog(root, config, config["active_template_id"])
    dialog.geometry("1080x760+60+40")
    pump(dialog, 25)

    bar = dialog.btn_auto_layout.master
    print("工具栏区域:", bar.winfo_width(), "x", bar.winfo_height())

    theme_shot = os.path.join(OUT, "template_toolbar_full.png")
    grab(dialog, theme_shot)

    # 1) 初始状态：撤回/前进均为禁用（灰）
    grab(bar, os.path.join(OUT, "template_toolbar_disabled_zoom.png"),
         scale=2)

    # 2) 造两条历史，让两个图标变为可用（墨色 / 悬浮砖红）
    dialog._undo_stack.append(dialog._history_snapshot())
    dialog._redo_stack.append(dialog._history_snapshot())
    dialog._update_history_buttons()
    pump(dialog, 10)
    grab(bar, os.path.join(OUT, "template_toolbar_enabled_zoom.png"),
         scale=2)

    dialog.btn_undo.event_generate("<Enter>")
    pump(dialog, 6)
    grab(bar, os.path.join(OUT, "template_toolbar_hover_zoom.png"), scale=2)
    dialog.btn_undo.event_generate("<Leave>")

    font = dialog.btn_auto_layout._font
    print("「自动排版」文字宽:", font.measure("自动排版"),
          "按钮宽:", dialog.btn_auto_layout.winfo_width())
    print("图标按钮:", dialog.btn_redo.winfo_width(), "x",
          dialog.btn_redo.winfo_height(),
          "| text=", repr(dialog.btn_redo.cget("text")))

    dialog.destroy()
    root.destroy()
    print("完成；截图目录:", OUT)


if __name__ == "__main__":
    main()
