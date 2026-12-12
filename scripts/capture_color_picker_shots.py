# -*- coding: utf-8 -*-
"""生成应用内选色器与彩色标签预览截图（docs/color-picker-shots/）。

用真实 ColorPickerDialog 点色块、看 HEX/RGB、点确定，再把真实选出的颜色
经 LabelTemplateDialog 的 _pick_color 写进“资产编号”字段内容，渲染标签并
统计蓝色像素。仅用于人工核验，不参与运行时。
"""
from __future__ import annotations

import os
import sys
import time

# 截图前声明 DPI 感知，避免 Tk 逻辑坐标与 ImageGrab 物理像素错位导致裁切。
try:
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

import tkinter as tk                                                  # noqa: E402
from PIL import ImageGrab                                             # noqa: E402

import label_template as lt                                           # noqa: E402
from label_renderer import LabelRenderer                              # noqa: E402
import template_dialog as td                                          # noqa: E402
import ui_theme                                                       # noqa: E402

OUT_DIR = os.path.join(ROOT, "docs", "color-picker-shots")


def capture(widget, path: str):
    """按控件屏幕位置截图并保存，返回图片。"""
    widget.update_idletasks()
    widget.update()
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    w, h = widget.winfo_width(), widget.winfo_height()
    image = ImageGrab.grab(bbox=(x, y, x + w, y + h))
    image.save(path)
    return image


def blue_pixels(image) -> int:
    getter = getattr(image, "get_flattened_data", None)
    pixels = list(getter() if getter else image.getdata())
    return sum(1 for r, g, b in pixels
               if b > 150 and b > r + 50 and b > g + 30)


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    root = tk.Tk()
    root.withdraw()
    try:
        root.tk.call("tk", "scaling", 1.0)
    except tk.TclError:
        pass
    ui_theme.apply_theme(root)

    # 1) 真实选色器：点红色块 -> 确定
    picker = td.ColorPickerDialog(root, initial="#000000")
    picker.update()
    picker.deiconify()
    picker.lift()
    try:
        picker.attributes("-topmost", True)
    except tk.TclError:
        pass
    picker.update()
    picker.swatch_buttons["#E53935"].invoke()
    picker.update()
    time.sleep(0.25)
    picker.update()
    picker_hex = picker.var_hex.get()
    picker_rgb = picker.lbl_rgb.cget("text")
    picker_shot = os.path.join(OUT_DIR, "01-color-picker-red.png")
    capture(picker, picker_shot)
    picker._confirm()
    picker_result = picker.result
    print(f"picker hex={picker_hex} rgb={picker_rgb} "
          f"result={picker_result} shot={picker_shot}")

    # 2) 真实模板窗口：资产编号字段内容用选色器选蓝色并立即应用
    # 模板窗口 transient 于 root，root 收起时会一起隐藏，先正常映射 root。
    root.deiconify()
    root.geometry("220x120+0+0")
    root.update()
    cfg = lt.default_config()
    dialog = td.LabelTemplateDialog(root, cfg, cfg["active_template_id"])
    dialog.update()
    dialog.deiconify()
    dialog.lift()
    try:
        dialog.attributes("-topmost", True)
    except tk.TclError:
        pass
    dialog.update()
    fields = dialog._current()["fields"]
    index = next(i for i, f in enumerate(fields) if f["key"] == "zc")
    dialog._field_index = index
    dialog._load_field(index)
    dialog._active_region = "value:zc"
    dialog._selected_components = {"value:zc"}

    blue_picker = td.ColorPickerDialog(dialog, initial="#000000")
    blue_picker.update()
    blue_picker.swatch_buttons["#1E88E5"].invoke()
    blue_picker._confirm()
    chosen = blue_picker.result
    dialog._ask_color = lambda initial: chosen
    dialog._pick_color("value")
    dialog.update()
    time.sleep(0.2)
    dialog.update()

    active = next(t for t in dialog.config_data["templates"]
                  if t["id"] == dialog.active_id)
    stored = next(f for f in active["fields"] if f["key"] == "zc")
    stored_color = stored["value_box"]["color"]

    renderer = LabelRenderer(template=dialog._current())
    label_image = renderer.render(dialog.sample_row)
    label_path = os.path.join(OUT_DIR, "02-label-preview-blue.png")
    label_image.save(label_path)
    count = blue_pixels(label_image)

    preview_path = os.path.join(OUT_DIR, "03-template-preview-blue.png")
    capture(dialog, preview_path)
    photo_w = dialog._preview_photo.width() if dialog._preview_photo else 0
    photo_h = dialog._preview_photo.height() if dialog._preview_photo else 0

    print(f"picked blue={chosen} stored value_box.color={stored_color}")
    print(f"preview_photo={photo_w}x{photo_h} preview_after={dialog._preview_after}")
    print(f"label png={label_path} blue_pixels={count}")
    print(f"template preview shot={preview_path}")

    dialog.destroy()
    root.destroy()
    return 0 if picker_result == "#E53935" and stored_color == "#1E88E5" and count > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
