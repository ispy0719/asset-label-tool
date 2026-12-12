# -*- coding: utf-8 -*-
"""C3 主题窗口级截图 + 1100x700 主界面布局自检。

用法：D:\\Tools\\Python311\\python.exe scripts/shots_theme.py
产物：docs/theme-shots/*.png
说明：只读取界面，不修改 Excel、配置、标签覆盖或打印队列。
"""
import os
import sys
import tempfile
import time

import ctypes
import ctypes.wintypes

# 与项目原有 shots_manual.py 一致：启用 DPI 感知，保证 ImageGrab 坐标准确。
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-app"))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))

from PIL import Image, ImageGrab                          # noqa: E402
from openpyxl import Workbook, load_workbook              # noqa: E402

import app as appmod                                      # noqa: E402
import ui_theme                                           # noqa: E402
from import_dialog import ImportCheckDialog               # noqa: E402
from template_dialog import LabelTemplateDialog           # noqa: E402
from layout_audit_dialog import LayoutAuditDialog         # noqa: E402

OUT = os.path.join(ROOT, "docs", "theme-shots")
os.makedirs(OUT, exist_ok=True)


def pump(widget, n=20, dt=0.03):
    for _ in range(n):
        widget.update()
        time.sleep(dt)


def shot(widget, name):
    widget.update_idletasks()
    pump(widget, 12)
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    w, h = widget.winfo_width(), widget.winfo_height()
    img = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    path = os.path.join(OUT, name)
    img.save(path)
    print(f"  {name}  {img.size}  -> {path}")


def box(widget, base):
    """相对 base 窗口的 (left, top, right, bottom)，统一用屏幕坐标换算。"""
    bx, by = base.winfo_rootx(), base.winfo_rooty()
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    return (x - bx, y - by, x - bx + widget.winfo_width(),
            y - by + widget.winfo_height())


def check_1100(a):
    """1100x700 下检查裁切、左右栏重叠与底部操作区遮挡。"""
    a.geometry("1100x700")
    pump(a, 30, 0.02)
    issues = []
    W, H = 1100, 700

    # 1) 所有可见子控件不得越出窗口
    def walk(widget, depth=0):
        if depth > 6:
            return
        if widget is getattr(a, "_right_canvas", None):
            return  # 滚动内容允许超出可视区，由滚动条覆盖
        for child in widget.winfo_children():
            try:
                if not child.winfo_ismapped():
                    continue
                l, t, r, b = box(child, a)
            except Exception:
                continue
            if l < -2 or t < -2 or r > W + 2 or b > H + 2:
                issues.append(f"越界: {child.winfo_class()} "
                              f"({l},{t},{r},{b})")
            walk(child, depth + 1)

    walk(a)

    # 2) 底部操作区（导出/打印/停止/日志）必须在窗口内
    for label, widget in (("打印按钮", a.btn_sel), ("打印全部", a.btn_all),
                          ("停止", a.btn_stop), ("运行日志", a.txt)):
        if not widget.winfo_ismapped():
            issues.append(f"底部操作区未显示: {label}")
            continue
        l, t, r, b = box(widget, a)
        if b > H or r > W or t < 0 or l < 0:
            issues.append(f"底部操作区被裁切: {label} ({l},{t},{r},{b})")

    # 3) 左列表与右预览不得重叠
    ll, lt_, lr, lb = box(a._left, a)
    rl, rt, rr, rb = box(a.cv, a)
    if lr > rl:
        issues.append(f"左列表与右预览重叠: left.right={lr}, preview.left={rl}")

    # 4) 操作行不得压住数据表
    _, _, _, action_b = box(a._action_row, a)
    _, table_t, _, _ = box(a.tree_wrap, a)
    if action_b > table_t:
        issues.append(f"操作行遮挡数据表: action.bottom={action_b}, "
                      f"table.top={table_t}")

    # 右栏滚动容器必须覆盖全部内容
    rc = getattr(a, "_right_canvas", None)
    if rc is not None:
        region = rc.cget("scrollregion")
        if region:
            _x1, _y1, _x2, y2 = [int(float(v)) for v in str(region).split()]
            if y2 <= rc.winfo_height():
                issues.append(f"右栏滚动容器未覆盖全部内容: {y2} <= "
                              f"{rc.winfo_height()}")

    return issues


def main():
    print("C3 主题截图与布局自检")
    print("主题色:", ui_theme.PAPER, ui_theme.BRICK, ui_theme.DANGER)

    a = appmod.App()
    a.geometry("1260x800")
    a.attributes("-topmost", True)
    pump(a, 25)

    print("主界面 1260x800")
    shot(a, "theme_01_main_1260x800.png")
    a.destroy()

    # 独立创建 1100x700 窗口：避免缩放后控件未完成重排导致截图失真
    a = appmod.App()
    a.geometry("1100x700")
    a.attributes("-topmost", True)
    pump(a, 35)

    print("主界面 1100x700 布局自检")
    issues = check_1100(a)
    shot(a, "theme_02_main_1100x700.png")
    if issues:
        for item in issues:
            print("  [布局问题]", item)
    else:
        print("  1100x700 无裁切 / 无重叠 / 无遮挡")

    # 帮助
    help_dlg = appmod.HelpDialog(a)
    pump(help_dlg, 15)
    print("帮助窗口")
    shot(help_dlg, "theme_03_help.png")
    help_dlg.destroy()

    # 筛选配置
    fcfg = appmod.FilterConfigDialog(a)
    pump(fcfg, 15)
    print("筛选配置窗口")
    shot(fcfg, "theme_04_filter_config.png")
    fcfg.destroy()

    # 导入校验（临时合成工作簿，不碰真实台账）
    fd, path = tempfile.mkstemp(prefix="theme_shot_", suffix=".xlsx")
    os.close(fd)
    wb = Workbook()
    ws = wb.active
    ws.title = "资产台账"
    ws.append(["财政编号", "资产编号", "资产名称", "使用部门", "存放地点"])
    ws.append(["310101E00000000000000001", "06-00-0-0-00-0000-0001",
               "网络审计", "信息科", "机房"])
    ws.append(["310101E00000000000000002", "06-00-0-0-00-0000-0002",
               "针式打印机", "财务科", "财务仓库"])
    wb.save(path)
    sheets = load_workbook(path, read_only=False).worksheets
    imp = ImportCheckDialog(a, path, sheets, {"sheet": "资产台账",
                                              "header_row": 1,
                                              "skip_rows": 0})
    pump(imp, 20)
    print("导入校验窗口")
    shot(imp, "theme_05_import_check.png")
    imp.destroy()
    os.remove(path)

    # 模板设置
    tpl = LabelTemplateDialog(
        a, a.template_cfg, a.active_template_id,
        available_fields=a.fields, sample_row=None, auto_layout=False)
    pump(tpl, 20)
    print("模板设置窗口")
    shot(tpl, "theme_06_template.png")
    tpl.destroy()

    # 审核结果（空结果也要能打开并显示统计）
    audit = LayoutAuditDialog(
        a, a._current_template(), [], 0, available_fields=a.fields)
    pump(audit, 15)
    print("审核结果窗口")
    shot(audit, "theme_07_layout_audit.png")
    audit.destroy()

    print("主题样式拒绝项:", ui_theme.REJECTED or "无")
    a.destroy()
    print("完成；截图目录:", OUT)


if __name__ == "__main__":
    main()
