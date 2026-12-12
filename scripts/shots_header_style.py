# -*- coding: utf-8 -*-
"""生成页眉两个元素的独立样式截图（docs/header-drag-shots/）。

产出：
- 04-hospital-style.png：只有医院抬头改字体/字号/颜色/加粗
- 05-asset-tag-style.png：只有固定资产标识改字体/字号/颜色/加粗
- 06-combined-style-moved.png：两者各自样式 + 各自坐标移动
- 07/08：真实模板窗口的两个样式子页签

仅用于人工核验，不参与运行时。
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

OUT_DIR = os.path.join(ROOT, "docs", "header-drag-shots")
ROW = {
    "row": 2,
    "dept": "信息科（机房）",
    "name": "高清视讯终端",
    "model": "视联动力：Venus-MGO-HDU2",
    "date": "2025-11-19",
    "cz": "310101E00000000000000008",
    "zc": "06-00-0-0-00-0000-0001",
}


def render(template: dict, path: str):
    image = LabelRenderer(template=template).render(dict(ROW))
    image.save(path)
    print(f"  已保存 {os.path.relpath(path, ROOT)}  {image.size}")


def capture(widget, path: str):
    widget.update_idletasks()
    widget.update()
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    w, h = widget.winfo_width(), widget.winfo_height()
    ImageGrab.grab(bbox=(x, y, x + w, y + h)).save(path)
    print(f"  已保存 {os.path.relpath(path, ROOT)}  {(w, h)}")


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)

    # 1) 医院抬头独立样式，固定资产标识保持默认。
    hospital = lt.default_template("60x40")
    hospital["header"].update({
        "hospital_text": "上海市黄浦区香山中医医院",
        "hospital_font_family": "宋体",
        "hospital_font_mm": 2.8,
        "hospital_color": "#C62828",
        "hospital_bold": True,
    })
    render(lt.normalize_template(hospital),
           os.path.join(OUT_DIR, "04-hospital-style.png"))

    # 2) 固定资产标识独立样式，医院抬头保持默认。
    asset = lt.default_template("60x40")
    asset["header"].update({
        "asset_tag_font_family": "黑体",
        "asset_tag_font_mm": 2.8,
        "asset_tag_color": "#1565C0",
        "asset_tag_bold": True,
    })
    render(lt.normalize_template(asset),
           os.path.join(OUT_DIR, "05-asset-tag-style.png"))

    # 3) 两者各自样式 + 各自坐标移动：医院抬头左上，资产标识下移到右侧。
    both = lt.default_template("60x40")
    both["header"].update({
        "hospital_font_family": "宋体",
        "hospital_font_mm": 2.6,
        "hospital_color": "#C62828",
        "hospital_bold": True,
        "hospital_x_mm": 5.0,
        "hospital_y_mm": 3.0,
        "asset_tag_font_family": "黑体",
        "asset_tag_font_mm": 2.8,
        "asset_tag_color": "#1565C0",
        "asset_tag_bold": True,
        "asset_tag_x_mm": 55.0,
        "asset_tag_y_mm": 8.0,
    })
    render(lt.normalize_template(both),
           os.path.join(OUT_DIR, "06-combined-style-moved.png"))

    # 4) 真实模板窗口：两个样式子页签的控件状态。
    root = tk.Tk()
    root.withdraw()
    try:
        root.tk.call("tk", "scaling", 1.0)
    except tk.TclError:
        pass
    ui_theme.apply_theme(root)
    # 模板窗口 transient 于 root，root 收起时会一起隐藏，先正常映射 root。
    root.deiconify()
    root.geometry("220x120+0+0")
    root.update()
    cfg = lt.default_config()
    dialog = td.LabelTemplateDialog(root, cfg, cfg["active_template_id"])
    dialog.update()
    try:
        dialog.deiconify()
        dialog.lift()
        try:
            dialog.attributes("-topmost", True)
        except tk.TclError:
            pass
        dialog.update()
        time.sleep(0.4)
        dialog.update()
        for region, name in (
                ("hospital", "07-dialog-hospital-style-tab.png"),
                ("asset_tag", "08-dialog-asset-style-tab.png")):
            vars_ = dialog._header_style_vars
            if region == "hospital":
                vars_["hospital"]["text"].set("上海市黄浦区香山中医医院")
                vars_["hospital"]["family"].set("宋体")
                vars_["hospital"]["font"].set("2.8")
                vars_["hospital"]["color"].set("#C62828")
                vars_["hospital"]["bold"].set(True)
                vars_["asset_tag"]["color"].set("#000000")
                vars_["asset_tag"]["bold"].set(False)
            else:
                vars_["hospital"]["text"].set(
                    "上海市黄浦区香山中医医院（黄家路院区）")
                vars_["hospital"]["family"].set("黑体")
                vars_["hospital"]["font"].set("2.1")
                vars_["hospital"]["color"].set("#000000")
                vars_["hospital"]["bold"].set(False)
                vars_["asset_tag"]["font"].set("2.8")
                vars_["asset_tag"]["color"].set("#1565C0")
                vars_["asset_tag"]["bold"].set(True)
            dialog._apply_header_style()
            dialog.nb.select(0)
            dialog._reveal_header_style(region)
            dialog._set_active_region(region)
            dialog._refresh_preview()
            dialog.update()
            time.sleep(0.3)
            dialog.update()
            capture(dialog, os.path.join(OUT_DIR, name))
    finally:
        pending = getattr(dialog, "_preview_after", None)
        if pending:
            try:
                dialog.after_cancel(pending)
            except Exception:
                pass
        dialog.destroy()
        root.destroy()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
