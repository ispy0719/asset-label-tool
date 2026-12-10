# -*- coding: utf-8 -*-
"""为使用说明书批量截取 v1.0.3 界面图。

用法：D:\\Python313\\python.exe scripts/shots_manual.py
产物：docs/images/ui_*.png
"""
import ctypes
import ctypes.wintypes
import os
import sys
import time

ctypes.windll.shcore.SetProcessDpiAwareness(1)   # 物理像素，截图坐标才和窗口对得上

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

from PIL import ImageGrab                                  # noqa: E402
import app as appmod                                       # noqa: E402

OUT = os.path.join(ROOT, "docs", "images")
os.makedirs(OUT, exist_ok=True)
# 说明书截图统一使用脱敏台账（编号与金额已替换），避免真实资产信息外泄。
# 脱敏副本由 scripts/make_masked_xlsx.py 生成。
SRC = os.path.join(ROOT, "out", "_masked", "演示台账.xlsx")


def pump(a, n=25, dt=0.03):
    for _ in range(n):
        a.update()
        time.sleep(dt)


def box_of(a):
    """窗口外框 + 客户区右下角：保留标题栏，同时去掉 Windows 8px 阴影边。

    只按 GetWindowRect 抓会把 DWM 阴影一起抓进来，底部多出一条桌面上其他窗口的残影。
    """
    hwnd = int(a.wm_frame(), 16)
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    r = ctypes.wintypes.RECT()
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
    a.update_idletasks()
    cx, cy = a.winfo_rootx(), a.winfo_rooty()
    cw, ch = a.winfo_width(), a.winfo_height()
    return (r.left, r.top, cx + cw + 1, cy + ch + 1)


def force_redraw(a):
    # 尺寸抖 1~2 像素再复原：强制整窗全量重绘，清掉 place 面板盖在 Treeview 上的残影
    w, h = a.winfo_width(), a.winfo_height()
    x, y = a.winfo_x(), a.winfo_y()
    a.geometry(f"{w + 2}x{h + 2}+{x}+{y}")
    pump(a, 12, 0.04)
    a.geometry(f"{w}x{h}+{x}+{y}")
    pump(a, 12, 0.04)
    hwnd = int(a.wm_frame(), 16)
    # RDW_INVALIDATE|RDW_ERASE|RDW_UPDATENOW|RDW_ALLCHILDREN
    ctypes.windll.user32.RedrawWindow(hwnd, None, None,
                                      0x0001 | 0x0004 | 0x0100 | 0x0080)
    pump(a, 15, 0.04)


def grab_stable(box):
    """连抓几帧，取连续两帧完全一致的，避免截到重绘中间态（面板重影）。"""
    prev = None
    img = None
    for _ in range(6):
        img = ImageGrab.grab(bbox=box, all_screens=True)
        if prev is not None and img.tobytes() == prev.tobytes():
            break
        prev = img
        time.sleep(0.35)
    return img


def ensure_sel(a):
    """重建列表会丢选中行，导致右侧预览空白；截图前强制重选第一行。

    先 remove 再 set，避免 iid 复用时 <<TreeviewSelect>> 不触发。
    """
    kids = a.tree.get_children()
    if not kids:
        return
    sel = a.tree.selection()
    if sel:
        a.tree.selection_remove(*sel)
        time.sleep(0.05)
    a.tree.selection_set(kids[0])
    a.tree.focus(kids[0])
    a.tree.see(kids[0])
    pump(a, 35, 0.04)


def shot(a, name):
    pump(a)
    force_redraw(a)
    img = grab_stable(box_of(a))
    img.save(os.path.join(OUT, name))
    print(f"{name}  {img.size}")


def grab_widget(a, name, x, y, w, h):
    pump(a)
    force_redraw(a)
    img = grab_stable((x, y, x + w, y + h))
    img.save(os.path.join(OUT, name))
    print(f"{name}  {img.size}")


def main():
    a = appmod.App()
    # 本机屏幕只有 1280×1024：窗口必须完整落在屏幕内，否则右/左侧会被屏幕边界裁掉，
    # 截出来就是「预览缺一块、按钮缺半字」。1258+边框 ≈ 1274，刚好放得下。
    a.geometry("1258x770+2+2")
    a.attributes("-topmost", True)
    pump(a, 20)
    a.load_file(SRC)
    pump(a, 60)

    kids = a.tree.get_children()
    if kids:
        a.tree.selection_set(kids[0])
        a.tree.focus(kids[0])
    pump(a, 30)

    # 1. 总览
    shot(a, "ui_overview.png")

    # 2. 存放地点多选面板（有台数、勾选框）
    a.fbox["loc_raw"].open_panel()
    pump(a, 60, 0.05)          # 等 Listbox 完全重绘，否则会截到残影
    ensure_sel(a)
    shot(a, "ui_filter_panel.png")
    # 同一面板里勾两项，关掉面板后展示「龙泉路仓库 等2项」的摘要
    avail = [v for v, c in a.fbox["loc_raw"]._avail.items() if c > 0][:3]
    if len(avail) >= 2:
        a.fbox["loc_raw"].set_many(set(avail[:2]))
        a.fbox["loc_raw"].close_panel()
        pump(a, 50, 0.05)
        ensure_sel(a)
        shot(a, "ui_filter_selected.png")
    a.fbox["loc_raw"].reset()
    a.apply_filter()
    pump(a, 30)

    # 3. 使用状况面板（始终列出全部取值，当前范围没有的标 0 台）
    a.fbox["status"].open_panel()
    pump(a, 60, 0.05)
    ensure_sel(a)
    shot(a, "ui_status_panel.png")
    a.fbox["status"].close_panel()
    pump(a, 20)

    # 4. 搜索框拼音联想
    a.var_search.set("xxk")
    pump(a, 15)
    ensure_sel(a)              # 先恢复选中行与预览，再把焦点交回搜索框
    a.ent_search.focus_set()
    a._sug_update()
    pump(a, 30, 0.04)
    shot(a, "ui_pinyin_suggest.png")
    a.var_search.set("")
    a._sug_hide()
    a.apply_filter()
    pump(a, 20)

    # 5. 右侧预览区特写（重建列表会丢选中行，先重新选第一行）
    a.var_search.set("")
    a.apply_filter()
    pump(a, 30)
    ensure_sel(a)
    pump(a, 20, 0.05)
    x, y = a.cv.winfo_rootx(), a.cv.winfo_rooty()
    w, h = a.cv.winfo_width(), a.cv.winfo_height()
    grab_widget(a, "ui_preview_panel.png", x - 8, y - 46, w + 22, h + 240)

    a.destroy()


if __name__ == "__main__":
    main()
