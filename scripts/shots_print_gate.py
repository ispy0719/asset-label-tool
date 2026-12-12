# -*- coding: utf-8 -*-
"""打印门禁修订（合格子集打印）的界面截图。

用法：D:\\Tools\\Python311\\python.exe scripts\\shots_print_gate.py
产物：docs/print-gate-shots/print_gate_*.png

截图全部来自真实 App 窗口和真实 Tk 弹框：脚本只替换选中行与审核结果，
其余逻辑走 app.start_print 原实现，弹框内容即为用户实际看到的文字。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import os
import sys
import threading
import time

ctypes.windll.shcore.SetProcessDpiAwareness(1)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

from PIL import ImageGrab                                    # noqa: E402
import app as appmod                                         # noqa: E402

OUT = os.path.join(ROOT, "docs", "print-gate-shots")

user32 = ctypes.WinDLL("user32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
RECT = ctypes.wintypes.RECT
user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
user32.FindWindowW.restype = ctypes.wintypes.HWND
user32.GetWindowRect.argtypes = [
    ctypes.wintypes.HWND, ctypes.POINTER(ctypes.wintypes.RECT)]
user32.GetWindowRect.restype = ctypes.wintypes.BOOL
user32.SendMessageW.argtypes = [
    ctypes.wintypes.HWND, ctypes.c_uint, ctypes.wintypes.WPARAM,
    ctypes.wintypes.LPARAM]
user32.SendMessageW.restype = ctypes.c_void_p
dwmapi.DwmGetWindowAttribute.argtypes = [
    ctypes.wintypes.HWND, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]

WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
IDNO = 7
DWMWA_EXTENDED_FRAME_BOUNDS = 9


def pump(win, rounds=25, delay=0.03):
    for _ in range(rounds):
        win.update()
        time.sleep(delay)


def force_redraw(win):
    w, h = win.winfo_width(), win.winfo_height()
    x, y = win.winfo_x(), win.winfo_y()
    win.geometry(f"{w + 2}x{h + 2}+{x}+{y}")
    pump(win, 12, 0.04)
    win.geometry(f"{w}x{h}+{x}+{y}")
    pump(win, 12, 0.04)
    hwnd = int(win.wm_frame(), 16)
    user32.RedrawWindow(hwnd, None, None, 0x0001 | 0x0004 | 0x0100 | 0x0080)
    pump(win, 15, 0.04)


def grab_stable(box):
    prev = None
    img = None
    for _ in range(6):
        img = ImageGrab.grab(bbox=box, all_screens=True)
        if prev is not None and img.tobytes() == prev.tobytes():
            break
        prev = img
        time.sleep(0.3)
    return img


def frame_rect(hwnd):
    """DWM 可见边框：普通 GetWindowRect 会把窗口阴影一起截进来。"""
    rect = RECT()
    if not dwmapi.DwmGetWindowAttribute(
            hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect),
            ctypes.sizeof(rect)):
        return rect
    rect2 = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect2))
    return rect2


def grab_dialog(title: str, name: str, trigger, close_id: int | None = None,
                wait: float = 0.8) -> object:
    """在模态弹框显示期间抓屏，然后关闭弹框并返回 trigger 的结果。

    ``close_id`` 为空时按 WM_CLOSE 关闭（提示框）；yes/no 弹框用
    WM_COMMAND + IDNO 关闭，避免 Tk 在关闭过程中崩溃。
    """
    path = os.path.join(OUT, name)

    def worker():
        time.sleep(wait)
        hwnd = None
        for _ in range(60):
            hwnd = user32.FindWindowW(None, title)
            if hwnd:
                break
            time.sleep(0.1)
        if not hwnd:
            print(f"[WARN] 找不到弹框窗口：{title}")
            return
        rect = frame_rect(hwnd)
        img = ImageGrab.grab(
            bbox=(rect.left, rect.top, rect.right, rect.bottom),
            all_screens=True)
        # DWM 边框按含阴影的外框返回，四周各内缩 8px 去掉阴影残留
        img = img.crop((8, 8, img.width - 8, img.height - 8))
        img.save(path)
        print(f"{name}  {img.size}")
        if close_id is None:
            user32.SendMessageW(hwnd, WM_CLOSE, 0, 0)
        else:
            user32.SendMessageW(hwnd, WM_COMMAND, close_id, 0)

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    result = trigger()
    thread.join(timeout=10)
    return result


def make_rows(count: int, start: int = 2):
    rows = []
    for index in range(count):
        number = start + index
        rows.append({
            "row": number,
            "cz": f"310101E7880343821900{number:04d}",
            "zc": f"06-00-0-0-00-0000-{number:04d}",
        })
    return rows


def install_state(application, rows, results, override_rows=()):
    application._print_thread = None
    application.view = list(rows)
    application._selected_rows = lambda: list(rows)
    application._layout_audit_results = results
    application._layout_audit_completed_sig = \
        application._layout_template_signature()
    application._has_saved_label_override = \
        lambda row: row["row"] in override_rows


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    # 截图过程不写用户配置，也不真的发打印任务。
    appmod.save_app_config = lambda _cfg: None

    application = appmod.App()
    application.geometry("1258x770+2+2")
    application.attributes("-topmost", True)
    pump(application, 30)

    real_askyesno = appmod.messagebox.askyesno
    real_showwarning = appmod.messagebox.showwarning

    def ask_with_shot(title, message, **options):
        return grab_dialog(
            title, "print_gate_01_batch_confirm.png",
            trigger=lambda: real_askyesno(title, message, **options),
            close_id=IDNO)

    def warn_with_shot(title, message, **options):
        return grab_dialog(
            title, "print_gate_02_no_valid.png",
            trigger=lambda: real_showwarning(title, message, **options))

    print("模板：", application._current_template()["name"],
          "sheet=", application._current_template()["sheet"]["enabled"])
    application.var_printer.set("ZDesigner ZD888-203dpi ZPL")
    application.cfg["last_dir"] = ROOT
    pump(application, 10)

    # ---- 1. 1254 张里 58 张有问题：确认弹框给出请求/跳过/实际打印 ----
    rows = make_rows(1254)
    problems = [{"row": row, "problems": [("型号折行溢出",)],
                 "text": "型号折行溢出"} for row in rows[:53]]
    problems += [{"row": row,
                  "problems": [("Logo遮挡文字", "value:dept")],
                  "text": "Logo遮挡文字：科室"} for row in rows[53:58]]
    install_state(application, rows, problems,
                  override_rows={row["row"] for row in rows[100:104]})

    appmod.messagebox.askyesno = ask_with_shot
    try:
        application.start_print(only_selected=False)
    finally:
        appmod.messagebox.askyesno = real_askyesno
    pump(application, 20)

    # ---- 2. 全部不合格：停止并提示 ----
    bad_rows = make_rows(5, start=900)
    bad_results = [{"row": row, "problems": [("型号折行溢出",)],
                    "text": "型号折行溢出"} for row in bad_rows]
    install_state(application, bad_rows, bad_results, override_rows=())

    appmod.messagebox.showwarning = warn_with_shot
    try:
        application.start_print(only_selected=False)
    finally:
        appmod.messagebox.showwarning = real_showwarning
    pump(application, 20)

    # ---- 3. 真实日志区（start_print 实际写入的两条门禁日志）----
    # 日志区默认 see("end") 会横向滚到行尾，这里只把视图滚回行首再截。
    application.txt.xview_moveto(0)
    pump(application, 10)
    force_redraw(application)
    x, y = application.txt.winfo_rootx(), application.txt.winfo_rooty()
    w, h = application.txt.winfo_width(), application.txt.winfo_height()
    img = grab_stable((x, y, x + w, y + h))
    img.save(os.path.join(OUT, "print_gate_03_skip_log.png"))
    print("print_gate_03_skip_log.png  ", img.size)

    print("日志行：")
    for line in application.txt.get("1.0", "end").strip().splitlines():
        print("  " + line)
    application.destroy()
    return 0


if __name__ == "__main__":
    sys.exit(main())
