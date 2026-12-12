# -*- coding: utf-8 -*-
"""冻结表格的窗口级交互验证 + 三档截图。

用法：D:\\Tools\\Python311\\python.exe scripts/shots_frozen_tree.py
产物：docs/frozen-shots/*.png
说明：全部使用临时合成工作簿；不读写真实 Excel、筛选配置、模板、标签覆盖
      或打印队列（配置写入函数在这里被替换为空操作）。
"""
from __future__ import annotations

import ctypes
import os
import sys
import tempfile
import time

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:                                   # 非 Windows 或已设置
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-app"))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))

from PIL import Image, ImageGrab                        # noqa: E402
from openpyxl import Workbook, load_workbook            # noqa: E402

import app as appmod                                    # noqa: E402
import frozen_tree as ft                                # noqa: E402
from import_dialog import ImportCheckDialog             # noqa: E402
from layout_audit_dialog import LayoutAuditDialog       # noqa: E402

OUT = os.path.join(ROOT, "docs", "frozen-shots")
os.makedirs(OUT, exist_ok=True)

# 任何配置写盘都不允许发生（本脚本只验证界面）
appmod.save_app_config = lambda *a, **k: None
appmod.save_config = lambda *a, **k: None

RESULTS: list[tuple[bool, str]] = []


def check(name: str, ok: bool, detail: str = ""):
    RESULTS.append((bool(ok), name))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}"
          f"{('  ' + detail) if detail else ''}")


def pump(widget, times=14, dt=0.02):
    for _ in range(times):
        widget.update()
        time.sleep(dt)


def shot(widget, name):
    widget.update_idletasks()
    pump(widget, 8)
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    w, h = widget.winfo_width(), widget.winfo_height()
    image = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    path = os.path.join(OUT, name)
    image.save(path)
    print(f"  shot {name}  {image.size}")
    return image


def shot_table(app, name, label, pad=6):
    """只截数据表（含表头），用于冻结前/后/拖宽对比。"""
    app.update_idletasks()
    pump(app, 6)
    widget = app.tree_wrap
    x, y = widget.winfo_rootx() - pad, widget.winfo_rooty() - pad
    w, h = widget.winfo_width() + pad * 2, widget.winfo_height() + pad * 2
    image = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    image.save(os.path.join(OUT, name))
    print(f"  shot {name}  {image.size}  ({label})")
    return image


def build_workbook(path: str, rows: int = 180) -> None:
    """造一份和现场表头一致的合成台账，行数足够翻页和纵向滚动。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "资产台账"
    ws.append(["财政编号", "资产编号", "资产名称", "使用部门", "存放地点",
               "规格型号", "入账日期", "管理部门", "使用状况",
               "资产分类代码", "备注"])
    depts = ["信息科", "财务科", "总务科", "放射科", "检验科", "药剂科"]
    names = ["网络交换机", "台式计算机", "激光打印机", "针式打印机",
             "显示器", "服务器", "防火墙", "投影仪"]
    status = ["在用", "暂存", "待报"]
    for i in range(rows):
        ws.append([
            f"310000E70000{i:012d}",
            f"06-00-0-0-00-0000-{i:04d}",
            f"{names[i % len(names)]} {i % 97 + 1}",
            f"{depts[i % len(depts)]}（{['门诊', '病房', '仓库'][i % 3]}）",
            f"{['机房', '财务仓库', '总务仓库'][i % 3]} {i % 20 + 1} 号架",
            f"{['天融信：TopAudit', '惠普：HP pro6300', 'DELL：P2419H'][i % 3]}",
            f"20{10 + i % 14}-0{i % 9 + 1}-1{i % 9}",
            depts[i % len(depts)],
            status[i % len(status)],
            ["安全审计设备", "台式机", "打印设备"][i % 3],
            "",
        ])
    wb.save(path)


def click_header_chip(app, cid):
    """在表头的冻结图标上模拟一次真实鼠标点击（图标中心 9,9）。"""
    cell = app.tree.header_cell(cid)
    cell.chip.event_generate("<ButtonPress-1>", x=9, y=9)
    cell.chip.event_generate("<ButtonRelease-1>", x=9, y=9)
    pump(app, 6)


def icon_texts(chip):
    return [item for item in chip.find_all() if chip.type(item) == "text"]


def icon_alignment_issues(tree):
    """逐列核对：图标列内右对齐、与列宽手柄间距 6px、字段名不压图标。"""
    issues = []
    for column in tree._columns:
        cell = tree.header_cell(column.id)
        if cell is None:
            issues.append(f"{column.id} 缺少表头单元")
            continue
        width = tree.display_widths()[column.id]
        try:
            label_x = int(cell.label.place_info()["x"])
            label_w = int(cell.label.place_info()["width"])
            chip_x = int(cell.chip.place_info()["x"])
            chip_w = int(cell.chip.place_info()["width"])
            grip_x = int(cell.grip.place_info()["x"])
        except (KeyError, ValueError, TypeError):
            issues.append(f"{column.id} 表头几何未布局")
            continue
        if label_x != ft.CELL_PAD_X:
            issues.append(f"{column.id} 字段名未左对齐: x={label_x}")
        if chip_w != ft.CHIP_SIZE:
            issues.append(f"{column.id} 图标宽度 {chip_w}px")
        if grip_x != width - ft.GRIP_LINE:
            issues.append(f"{column.id} 手柄位置 {grip_x}px")
        if grip_x - (chip_x + chip_w) != ft.CHIP_RIGHT_GAP:
            issues.append(
                f"{column.id} 图标与手柄间距 {grip_x - (chip_x + chip_w)}px")
        if chip_x + chip_w > width - ft.GRIP_PX:
            issues.append(f"{column.id} 图标压住拖拽热区")
        if label_x + label_w > chip_x - ft.CHIP_GAP:
            issues.append(f"{column.id} 字段名压住图标")
    return issues


def drag_header(app, cid, delta):
    """在表头右边缘按下并拖动 delta 像素，模拟拖拽列宽。"""
    cell = app.tree.header_cell(cid)
    width = cell._width
    x = width - 3
    root_x = cell.winfo_rootx() + x
    cell.event_generate("<ButtonPress-1>", x=x, y=10)
    app.update()
    cell.event_generate("<B1-Motion>", x=x + delta, y=10)
    app.update()
    cell.event_generate("<ButtonRelease-1>", x=x + delta, y=10)
    pump(app, 6)
    return root_x


def column_screen_x(tree, region, cid, iid="0"):
    inner = tree._left if region == "left" else tree._right
    try:
        box = inner.bbox(iid, cid)
    except Exception:
        return None
    if not box:
        return None
    return inner.winfo_rootx() + box[0]


def check_layout(app, width, height):
    """三档窗口自检：控件不出界、表格不被遮挡、操作区不被裁切。"""
    app.geometry(f"{width}x{height}")
    pump(app, 24, 0.02)
    issues = []

    def box(widget):
        return (widget.winfo_rootx() - app.winfo_rootx(),
                widget.winfo_rooty() - app.winfo_rooty(),
                widget.winfo_rootx() - app.winfo_rootx() + widget.winfo_width(),
                widget.winfo_rooty() - app.winfo_rooty() + widget.winfo_height())

    for label, widget in (("打印选中", app.btn_sel), ("打印全部结果", app.btn_all),
                          ("停止", app.btn_stop), ("运行日志", app.txt),
                          ("数据表", app.tree_wrap)):
        if not widget.winfo_ismapped():
            issues.append(f"{label} 未显示")
            continue
        left, top, right, bottom = box(widget)
        if left < 0 or top < 0 or right > width + 1 or bottom > height + 1:
            issues.append(f"{label} 越界/被裁切 ({left},{top},{right},{bottom})")

    table_left, table_top, table_right, table_bottom = box(app.tree_wrap)
    action_left, action_top, action_right, action_bottom = box(app._action_row)
    if action_bottom > table_top + 1:
        issues.append(f"操作行压住数据表: {action_bottom} > {table_top}")
    preview_left, _, _, _ = box(app.cv)
    if table_right > preview_left:
        issues.append(f"数据表与预览重叠: {table_right} > {preview_left}")
    if width == 1100 and app.tree._hsb.winfo_ismapped() is False:
        issues.append("数据表缺少横向滚动条")

    return issues


def main() -> int:
    tmpdir = tempfile.mkdtemp(prefix="frozen_shots_")
    xlsx = os.path.join(tmpdir, "frozen-demo.xlsx")
    build_workbook(xlsx)

    print("1) 1440×900 主表：冻结前")
    app = appmod.App()
    app.geometry("1440x900")
    app.attributes("-topmost", True)
    app.load_file(xlsx)
    pump(app, 20)
    src_before = shot_table(app, "frozen_cmp_01_before.png", "冻结前")

    frozen_before = app.tree.frozen_columns()
    check("默认没有冻结列", frozen_before == (), str(frozen_before))
    check("表头每列都有冻结图标",
          all(app.tree.header_cell(c.id) is not None
              for c in app.tree._columns),
          f"{len(app.tree._columns)} 列")
    check("冻结图标不含任何文字",
          all(not icon_texts(app.tree.header_cell(c.id).chip)
              for c in app.tree._columns))
    align_issues = icon_alignment_issues(app.tree)
    check("每列图标右对齐，距列宽手柄 6px", not align_issues,
          "；".join(align_issues))

    print("2) 点击表头冻结按钮，冻结两列")
    click_header_chip(app, "cz")
    click_header_chip(app, "zc")
    frozen = app.tree.frozen_columns()
    check("点击冻结按钮后两列进入冻结区", frozen == ("cz", "zc"), str(frozen))
    check("冻结区列顺序与原字段顺序一致",
          tuple(app.tree._left.cget("columns")) == ("cz", "zc"),
          str(app.tree._left.cget("columns")))
    check("滚动区保留其余列",
          tuple(app.tree._right.cget("columns"))[:3] == ("no", "name", "dept"),
          str(app.tree._right.cget("columns")))
    check("冻结图标切换为已冻结状态",
          app.tree.header_cell("cz").chip.frozen is True
          and not icon_texts(app.tree.header_cell("cz").chip))
    frozen_align = icon_alignment_issues(app.tree)
    check("冻结后图标仍右对齐，距列宽手柄 6px", not frozen_align,
          "；".join(frozen_align))
    shot(app, "frozen_02_main_1440x900_frozen.png")
    src_frozen = shot_table(app, "frozen_cmp_02_frozen.png", "冻结后")

    print("3) 横向滚动：只动未冻结列（1260×800 视口，内容超出）")
    app.geometry("1260x800")
    pump(app, 18)
    check("滚动区内容超出视口，确实出现横向滚动",
          app.tree._right.xview()[1] < 1.0, f"xview={app.tree._right.xview()}")
    cz_x_before = app.tree.header_cell("cz").winfo_rootx()
    name_x_before = app.tree.header_cell("name").winfo_rootx()
    frozen_xview_before = app.tree._left.xview()[0]
    app.tree.xview_moveto(1.0)
    pump(app, 10)
    cz_x_after = app.tree.header_cell("cz").winfo_rootx()
    name_x_after = app.tree.header_cell("name").winfo_rootx()
    check("冻结列位置不变", cz_x_before == cz_x_after,
          f"{cz_x_before} -> {cz_x_after}")
    check("冻结区自身不横向滚动",
          app.tree._left.xview()[0] == frozen_xview_before == 0.0,
          f"left xview={app.tree._left.xview()}")
    check("未冻结列随横向滚动移动", name_x_after != name_x_before,
          f"{name_x_before} -> {name_x_after}")
    check("滚动区确实发生了横向滚动",
          app.tree.xview()[0] > 0.0, f"xview={app.tree.xview()}")
    shot(app, "frozen_03_hscroll_1260x800.png")
    app.geometry("1440x900")
    pump(app, 14)

    print("4) 纵向滚动与翻页")
    app.tree.xview_moveto(0.0)
    pump(app, 6)
    app.tree.yview_moveto(0.5)
    pump(app, 8)
    check("纵向滚动两侧同步",
          abs(app.tree._left.yview()[0] - app.tree._right.yview()[0]) < 0.01,
          f"{app.tree._left.yview()[0]:.3f} / "
          f"{app.tree._right.yview()[0]:.3f}")
    page_before = app.page
    app.tree.delete(*app.tree.get_children())          # 模拟刷新当前页
    app._fill_tree({"required_missing": []})
    pump(app, 6)
    check("刷新当前页后冻结列仍保留",
          app.tree.frozen_columns() == ("cz", "zc"))

    print("5) 选中行（点击右侧滚动区）")
    inner = app.tree._right
    pump(app, 4)
    inner.event_generate("<Button-1>", x=60, y=40)
    pump(app, 8)
    sel = app.tree.selection()
    check("点击行后两侧选中一致",
          tuple(app.tree._left.selection()) == sel and len(sel) >= 1,
          f"selection={sel}, left={app.tree._left.selection()}")
    selected_count = len(app._sel)
    check("业务选中集合同步更新", selected_count >= 1,
          f"已选 {selected_count} 台")
    shot(app, "frozen_04_selection_1440x900.png")

    print("6) 拖动表头改变列宽")
    width_before = app.tree.display_widths()["name"]
    drag_header(app, "name", 80)
    width_after = app.tree.display_widths()["name"]
    check("拖动后列宽增加", width_after > width_before,
          f"{width_before} -> {width_after}")
    frozen_width_before = app.tree.display_widths()["cz"]
    drag_header(app, "cz", 40)
    check("冻结列同样可以拖动",
          app.tree.display_widths()["cz"] > frozen_width_before,
          f"{frozen_width_before} -> {app.tree.display_widths()['cz']}")
    drag_align = icon_alignment_issues(app.tree)
    check("拖动列宽后图标仍右对齐", not drag_align, "；".join(drag_align))
    shot(app, "frozen_05_colwidth_1440x900.png")
    src_width = shot_table(app, "frozen_cmp_03_colwidth.png", "拖动列宽后")

    print("7) 翻页后列宽与冻结状态保持")
    kept = dict(app.tree.display_widths())
    app._change_page(1)
    pump(app, 10)
    check("翻页成功", app.page == page_before + 1,
          f"page {page_before} -> {app.page}")
    check("翻页后列宽保持", app.tree.display_widths() == kept,
          f"name={app.tree.display_widths()['name']}")
    check("翻页后冻结状态保持", app.tree.frozen_columns() == ("cz", "zc"))
    check("翻页后冻结选择仍同步",
          set(app.tree._left.selection()) == set(app.tree._right.selection()),
          f"{app.tree._left.selection()} / {app.tree._right.selection()}")
    shot(app, "frozen_06_page2_1440x900.png")

    print("8) 解冻恢复原字段顺序")
    sel_before_unfreeze = set(app.tree.selection())
    click_header_chip(app, "cz")
    click_header_chip(app, "zc")
    restored = tuple(app.tree._right.cget("columns"))
    check("解冻后没有冻结列", app.tree.frozen_columns() == ())
    check("解冻后列回到原字段顺序",
          restored[:4] == ("no", "cz", "zc", "name"), str(restored))
    check("解冻不清空当前页选择",
          set(app.tree.selection()) == sel_before_unfreeze,
          f"{sel_before_unfreeze} -> {app.tree.selection()}")
    app.tree.toggle_freeze("cz")
    app.tree.toggle_freeze("zc")
    pump(app, 8)
    shot(app, "frozen_07_unfreeze_restored.png")

    print("9) 1260×800 与 1100×700")
    issues_1260 = check_layout(app, 1260, 800)
    shot(app, "frozen_08_main_1260x800.png")
    check("1260×800 无裁切/重叠", not issues_1260, "；".join(issues_1260))
    check("1260×800 数据表可显示多行",
          app.tree.winfo_height() > 150 and app.tree._left_box.winfo_ismapped(),
          f"表高 {app.tree.winfo_height()}")

    issues_1100 = check_layout(app, 1100, 700)
    shot(app, "frozen_09_main_1100x700.png")
    check("1100×700 无裁切/重叠", not issues_1100, "；".join(issues_1100))
    # 1100×700 下筛选栏展开时列表只剩 2 行（与改造前一致）；
    # 收起筛选后验证冻结区在最小窗口里仍完整可用。
    app._toggle_filters()
    pump(app, 12)
    issues_1100_collapsed = check_layout(app, 1100, 700)
    shot(app, "frozen_10_main_1100x700_filters_collapsed.png")
    check("1100×700 收起筛选后无裁切/重叠", not issues_1100_collapsed,
          "；".join(issues_1100_collapsed))
    check("1100×700 冻结区完整显示",
          app.tree._left_box.winfo_ismapped()
          and app.tree._left_box.winfo_width() > 100,
          f"冻结区宽 {app.tree._left_box.winfo_width()}")
    check("1100×700 数据表可显示多行", app.tree.winfo_height() > 150,
          f"表高 {app.tree.winfo_height()}")
    app._toggle_filters()
    pump(app, 8)

    print("10) 其它业务表格共用同一组件")
    app.geometry("1260x800")
    pump(app, 10)

    fcfg = appmod.FilterConfigDialog(app)
    pump(fcfg, 12)
    fcfg.tree.toggle_freeze("label")
    pump(fcfg, 6)
    check("筛选字段列表可冻结",
          fcfg.tree.frozen_columns() == ("label",),
          str(fcfg.tree.frozen_columns()))
    check("候选池使用冻结表格",
          isinstance(fcfg.ctree, ft.FrozenTreeview)
          and len(fcfg.ctree._columns) == 5)
    shot(fcfg, "frozen_11_filter_config.png")
    fcfg.destroy()

    sheets = load_workbook(xlsx, read_only=True).worksheets
    imp = ImportCheckDialog(app, xlsx, sheets,
                            {"sheet": "资产台账", "header_row": 1,
                             "skip_rows": 0})
    pump(imp, 14)
    imp.tree.toggle_freeze("c2")
    pump(imp, 6)
    check("导入预览可冻结",
          imp.tree.frozen_columns() == ("c2",),
          str(imp.tree.frozen_columns()))
    check("问题数据表使用冻结表格",
          isinstance(imp.result_tree, ft.FrozenTreeview)
          and len(imp.result_tree._columns) == 4)
    shot(imp, "frozen_12_import_preview.png")
    imp.destroy()

    audit_rows = app.view[:3]
    results = []
    for row in audit_rows:
        problems = app._make_renderer().layout_audit(row)
        results.append({"row": row, "problems": problems,
                        "text": "；".join(str(p[0]) for p in problems)})
    audit = LayoutAuditDialog(app, app._current_template(), results,
                              len(app.view), available_fields=app.fields)
    pump(audit, 12)
    audit.tree.toggle_freeze("code")
    pump(audit, 6)
    check("标签审核列表可冻结",
          audit.tree.frozen_columns() == ("code",),
          str(audit.tree.frozen_columns()))
    shot(audit, "frozen_13_label_audit.png")
    audit.destroy()

    print("11) 对比图拼版")
    if src_before and src_frozen and src_width:
        width = max(src_before.width, src_frozen.width, src_width.width)
        height = src_before.height + src_frozen.height + src_width.height + 24
        canvas = Image.new("RGB", (width, height), "#F4F1EA")
        y = 0
        for image in (src_before, src_frozen, src_width):
            canvas.paste(image, (0, y))
            y += image.height + 12
        canvas.save(os.path.join(OUT, "frozen_00_compare.png"))
        print("  shot frozen_00_compare.png")

    app.destroy()

    failed = [name for ok, name in RESULTS if not ok]
    print()
    print(f"交互验证 {len(RESULTS) - len(failed)}/{len(RESULTS)} 项通过")
    if failed:
        print("未通过：")
        for name in failed:
            print("  -", name)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
