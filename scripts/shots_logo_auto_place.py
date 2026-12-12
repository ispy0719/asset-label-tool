# -*- coding: utf-8 -*-
"""Logo 自动找位 / 选中 / 缩放移动 / 二维码冲突审核截图。

用法：D:\\Tools\\Python311\\python.exe scripts\\shots_logo_auto_place.py
产物：docs/theme-shots/logo_*.png
说明：只用合成样例和临时 Logo 图片，不保存模板，不改 Excel、配置或打印队列。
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

import tkinter as tk                                           # noqa: E402
from types import SimpleNamespace                              # noqa: E402

from PIL import Image, ImageDraw, ImageFont, ImageGrab         # noqa: E402

import label_template as lt                                    # noqa: E402
import ui_theme                                                # noqa: E402
from label_audit import audit_rows                             # noqa: E402
from label_renderer import LabelRenderer                       # noqa: E402
from layout_audit_dialog import LayoutAuditDialog               # noqa: E402
import template_dialog                                         # noqa: E402
from template_dialog import LabelTemplateDialog                # noqa: E402

OUT = os.path.join(ROOT, "docs", "theme-shots")
os.makedirs(OUT, exist_ok=True)
LOGO_SOURCE = os.path.join(OUT, "_logo_source.png")

ROW = {
    "row": 2,
    "dept": "信息科（黄）",
    "name": "高清视讯终端",
    "model": "视联动力：Venus-MGO-HDU2",
    "date": "2025-11-19",
    "cz": "310101E00000000000000008",
    "zc": "06-00-0-0-00-0000-0001",
}


def make_logo():
    """生成一张示例 Logo，只为截图，不进入真实配置。"""
    image = Image.new("RGBA", (360, 180), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([2, 2, 357, 177], radius=36,
                           fill="#A8412F", outline="#8E3828", width=6)
    font = ImageFont.truetype(lt.FONT_FILES["黑体"], 62)
    draw.text((44, 48), "香山", font=font, fill="#FBF9F4")
    font_small = ImageFont.truetype(lt.FONT_FILES["黑体"], 34)
    draw.text((44, 118), "LOGO 示例", font=font_small, fill="#F4F1EA")
    image.save(LOGO_SOURCE)
    return LOGO_SOURCE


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


def widget_point(dialog, box):
    """元素框（预览图像坐标）换成画布控件坐标。"""
    origin = dialog._preview_origin
    return (origin[0] + (box[0] + box[2]) // 2,
            origin[1] + (box[1] + box[3]) // 2)


def main():
    make_logo()
    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling", 1.0)
    except tk.TclError:
        pass
    root.geometry("240x120+0+0")
    root.title("logo-shot-host")
    ui_theme.apply_theme(root)

    config = lt.default_config()
    dialog = LabelTemplateDialog(root, config, config["active_template_id"])
    dialog.geometry("1080x900+40+30")
    pump(dialog, 25)

    # 1) 走真实的「选择图片」路径：对话框返回临时文件，插入后自动找空白。
    original_ask = template_dialog.filedialog.askopenfilename
    template_dialog.filedialog.askopenfilename = lambda **_: LOGO_SOURCE
    try:
        dialog._choose_logo()
    finally:
        template_dialog.filedialog.askopenfilename = original_ask
    pump(dialog, 20)
    logo = dict(dialog._current()["logo"])
    print("自动位置:", {k: logo[k] for k in
                     ("x_mm", "y_mm", "width_mm", "height_mm")})
    renderer = LabelRenderer(template=dialog._current())
    print("实际绘制尺寸 mm:", renderer.logo_rect_mm())
    print("审核问题:", renderer.layout_audit(dialog.sample_row))
    grab(dialog, os.path.join(OUT, "logo_auto_place.png"))

    # 2) 点击 Logo：进入 Logo 页签并选中（放大到 200% 让遮罩看得清）。
    box = dialog._preview_region_boxes.get("logo")
    if box:
        x, y = widget_point(dialog, box)
        dialog.preview_canvas.event_generate("<Button-1>", x=int(x), y=int(y))
        pump(dialog, 16)
    dialog._set_preview_zoom(2.0)
    pump(dialog, 16)
    print("点击后当前页签:", dialog.nb.tab(dialog.nb.select(), "text"),
          "| 遮罩:", dialog._active_region,
          "| 缩放:", dialog.var_preview_zoom.get(), "%")
    grab(dialog, os.path.join(OUT, "logo_selected.png"))

    def drag_logo_to(box_name):
        """把 Logo 从当前位置拖到指定元素框中心，返回是否拖动成功。"""
        logo_box = dialog._preview_region_boxes.get("logo")
        target_box = dialog._preview_region_boxes.get(box_name)
        if not logo_box or not target_box:
            print(f"  跳过拖动：缺少 {box_name} 命中区")
            return False
        start = widget_point(dialog, logo_box)
        target = widget_point(dialog, target_box)
        canvas = dialog.preview_canvas
        canvas.event_generate("<ButtonPress-1>", x=int(start[0]),
                              y=int(start[1]))
        pump(dialog, 4)
        steps = 8
        for index in range(1, steps + 1):
            x = int(start[0] + (target[0] - start[0]) * index / steps)
            y = int(start[1] + (target[1] - start[1]) * index / steps)
            canvas.event_generate("<B1-Motion>", x=x, y=y, state=0x0100)
            pump(dialog, 3)
        canvas.event_generate("<ButtonRelease-1>", x=int(target[0]),
                              y=int(target[1]))
        pump(dialog, 16)
        return True

    # 3) 修改宽高：仍可继续调整尺寸，并自动复查版面。
    dialog._reset_preview_zoom()
    pump(dialog, 8)
    dialog.var_logo_width.set("20")
    dialog.var_logo_height.set("11")
    dialog._sync_current()
    dialog._place_logo_in_blank()
    dialog._sync_current()
    dialog._refresh_preview()
    pump(dialog, 16)
    logo = dict(dialog._current()["logo"])
    print("改尺寸后:", {k: logo[k] for k in
                    ("x_mm", "y_mm", "width_mm", "height_mm")})
    grab(dialog, os.path.join(OUT, "logo_after_resize.png"))

    # 4) 拖到页眉文字上：Logo 页签红字 + 预览警告必须立即出现。
    dialog.nb.select(dialog.logo_tab)
    dialog._set_active_region("logo")
    pump(dialog, 8)
    drag_logo_to("header")
    logo = dict(dialog._current()["logo"])
    print("拖到页眉后位置:", {k: logo[k] for k in ("x_mm", "y_mm")})
    print("Logo 页签提示:", dialog.lbl_logo_warning.cget("text"))
    print("预览警告:", dialog.lbl_layout_warning.cget("text"))
    grab(dialog, os.path.join(OUT, "logo_overlap_text_warning.png"))

    # 5) 拖到二维码保护区：两个提示都要写明二维码。
    drag_logo_to("qr_protected")
    logo = dict(dialog._current()["logo"])
    print("拖到二维码后位置:", {k: logo[k] for k in ("x_mm", "y_mm")})
    print("Logo 页签提示:", dialog.lbl_logo_warning.cget("text"))
    print("预览警告:", dialog.lbl_layout_warning.cget("text"))
    grab(dialog, os.path.join(OUT, "logo_overlap_qr_warning.png"))

    # 6) 全量审核结果窗口：问题行必须出现 Logo 遮挡，预览按 logo 高亮。
    results = audit_rows([dict(ROW)], dialog._current())
    print("全量审核结果:", [(r["row"]["row"], r["text"]) for r in results])
    audit = LayoutAuditDialog(root, dialog._current(), results, 1)
    audit.geometry("1120x760+140+60")
    pump(audit, 24)
    if results:
        audit.tree.selection_set("0")
        audit._on_select(SimpleNamespace())
        pump(audit, 16)
        print("问题行:", audit.tree.item("0").get("values"))
    grab(audit, os.path.join(OUT, "logo_overlap_audit.png"))

    audit.destroy()
    dialog.destroy()
    root.destroy()
    print("完成；截图目录:", OUT)


if __name__ == "__main__":
    main()
