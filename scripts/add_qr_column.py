# -*- coding: utf-8 -*-
"""
在「财政编号」(E列) 右侧插入一列「二维码」，按财政编号生成二维码图片并嵌入单元格。

设计要点：
1. 不用 ws.insert_cols（openpyxl 不会同步列宽、易丢格式），改为手工把 F..V 列整体右移一列，
   单元格值与样式（_style：字体/边框/填充/数字格式/对齐）随单元格一起搬移。
2. 列宽按字符宽度同步右移；新列 F 设为固定宽度。
3. 二维码以 OneCellAnchor 锚定到单元格，像素尺寸为「模块数 x 整数倍」，避免缩放导致的模糊。
4. 数据行行高统一抬到不低于 QR_ROW_H_PT，保证图片不被裁切。
"""
import io
import sys
import json
from copy import copy
from pathlib import Path

import qrcode
from openpyxl import load_workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.drawing.spreadsheet_drawing import OneCellAnchor, AnchorMarker
from openpyxl.drawing.xdr import XDRPositiveSize2D
from openpyxl.styles import Alignment, Border, Side
from openpyxl.utils import get_column_letter

SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
    r"C:\Users\ASUS\Desktop\信息资产（新）xlsx(1).备份_20261208_121157.xlsx")
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(
    r"C:\Users\ASUS\WorkBuddy\2026-12-08-12-09-08\out\信息资产（新）xlsx(1).xlsx")

SHEET = "Sheet1"
SRC_COL = 5          # E 列 财政编号
NEW_COL = 6          # F 列 二维码（插在 E 右侧）
HEADER_ROW = 1
NEW_HEADER = "二维码"

QR_BORDER = 2        # quiet zone 模块数
QR_ECC = qrcode.constants.ERROR_CORRECT_M
QR_MAX_PX = 56       # 图片目标最大边长(px)
NEW_COL_W = 12       # 新列列宽（字符）
QR_ROW_H_PT = 48     # 数据行行高(pt)，48pt = 64px

EMU_PER_PX = 9525
PX_PER_PT = 96 / 72


def make_qr_png(data: str, max_px: int = QR_MAX_PX):
    """生成二维码 PNG 字节流；边长取 模块数 x 整数倍，保证模块边界清晰。返回 (bytes, px, modules)"""
    qr = qrcode.QRCode(error_correction=QR_ECC, border=QR_BORDER)
    qr.add_data(data)
    qr.make(fit=True)
    modules = qr.modules_count + QR_BORDER * 2
    scale = max(1, int(round(max_px / modules)))
    px = modules * scale
    img = qr.make_image(fill_color="black", back_color="white").convert("1")
    # PIL 生成的是 1px/模块，放大到 px（最近邻，保持锐利）
    if img.size[0] != px:
        img = img.resize((px, px), resample=0)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue(), px, modules


def rebuild_cols(src_xlsx: Path, out_xlsx: Path, new_col: int, new_width: float):
    """用源文件的 <cols> 分组定义重建目标 <cols>，避免 openpyxl 幻影列宽(默认13)覆盖真实组宽。

    openpyxl 加载分组 <col min=3 max=5/> 时，会为组内每个字母造出 width=13 的幻影维度，
    保存时又被实体化成单列 <col min=4 max=4 width=13/>，覆盖真实组宽 -> Excel 渲染失真。
    这里直接把源 <cols> 平移一列后原样写回，新列单独插入一条。
    """
    import re, zipfile, shutil, os

    with zipfile.ZipFile(src_xlsx) as z:
        sx = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
    m = re.search(r"<cols>(.*?)</cols>", sx, re.S)
    if not m:
        print("WARN: 源文件无 <cols>，跳过列宽重建")
        return
    segs = []  # (min, max, width, customWidth)
    for e in re.findall(r"<col\s([^/>]*)/>", m.group(1)):
        d = dict(re.findall(r'([\w]+)="([^"]*)"', e))
        mn, mx = int(d["min"]), int(d["max"])
        if mx < new_col:
            segs.append((mn, mx, d["width"], d.get("customWidth", "1")))
        elif mn >= new_col:
            segs.append((mn + 1, mx + 1, d["width"], d.get("customWidth", "1")))
        else:  # 跨过新列位置：拆成两段
            segs.append((mn, new_col - 1, d["width"], d.get("customWidth", "1")))
            segs.append((new_col + 1, mx + 1, d["width"], d.get("customWidth", "1")))
    segs.append((new_col, new_col, str(new_width), "1"))
    segs.sort()
    new_cols = "<cols>" + "".join(
        f'<col min="{a}" max="{b}" width="{w}" customWidth="{c}"/>'
        for a, b, w, c in segs) + "</cols>"

    tmp = out_xlsx.with_suffix(".tmp.xlsx")
    with zipfile.ZipFile(out_xlsx) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                t = data.decode("utf-8")
                if re.search(r"<cols>.*?</cols>", t, re.S):
                    t = re.sub(r"<cols>.*?</cols>", new_cols, t, count=1, flags=re.S)
                else:
                    t = t.replace("<sheetData>", new_cols + "<sheetData>", 1)
                data = t.encode("utf-8")
            zout.writestr(item, data)
    os.replace(tmp, out_xlsx)
    print("cols rebuilt:", new_cols)


def main():
    wb = load_workbook(SRC)
    ws = wb[SHEET]
    max_row = ws.max_row
    max_col = ws.max_column
    print(f"loaded: max_row={max_row} max_col={max_col}")

    # ---------- 1. 记录插列前的元信息 ----------
    old_widths = {}
    for c in range(1, max_col + 1):
        d = ws.column_dimensions[get_column_letter(c)]
        old_widths[c] = d.width
    print("autofilter:", ws.auto_filter.ref, "| freeze:", ws.freeze_panes)

    # ---------- 2. F..max_col 整体右移一列 ----------
    for r in range(HEADER_ROW, max_row + 1):
        for c in range(max_col, SRC_COL, -1):   # 从右往左，避免覆盖
            src = ws.cell(row=r, column=c)
            dst = ws.cell(row=r, column=c + 1)
            dst.value = src.value
            if src.has_style:
                dst._style = copy(src._style)
            src.value = None            # 清空原格，稍后由新列填充
    print("shift done")

    # ---------- 3. 列宽交给 XML 层重建（见 rebuild_cols）----------

    # ---------- 4. 表头 ----------
    hdr_src = ws.cell(row=HEADER_ROW, column=SRC_COL)      # E1 财政编号
    hdr = ws.cell(row=HEADER_ROW, column=NEW_COL)
    hdr.value = NEW_HEADER
    hdr._style = copy(hdr_src._style)
    hdr.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    # ---------- 5. 逐行生成并插入二维码 ----------
    body_style_src_col = NEW_COL + 1   # 原 F（资产名称）现在在 G，取它的样式做边框/字体模板
    qr_cache = {}
    placed = 0
    blank = 0
    skipped = []
    widths = set()

    for r in range(HEADER_ROW + 1, max_row + 1):
        cell = ws.cell(row=r, column=NEW_COL)
        tpl = ws.cell(row=r, column=body_style_src_col)
        cell._style = copy(tpl._style)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=False)

        code = ws.cell(row=r, column=SRC_COL).value
        code = "" if code is None else str(code).strip()

        # 行高抬到不低于 QR_ROW_H_PT
        rd = ws.row_dimensions[r]
        cur = rd.height
        if cur is None or cur < QR_ROW_H_PT:
            rd.height = QR_ROW_H_PT

        if not code:
            blank += 1
            continue

        if code in qr_cache:
            png, px = qr_cache[code]
        else:
            png, px, modules = make_qr_png(code)
            qr_cache[code] = (png, px)
            widths.add(modules)
        if len(qr_cache) <= 3:
            print(f"  sample {code!r} -> {px}px, modules={modules}")

        img = XLImage(io.BytesIO(png))
        img.width = px
        img.height = px

        # 居中偏移：单元格宽高(px) - 图片尺寸
        col_px = NEW_COL_W * 7 + 5
        row_px = (rd.height or QR_ROW_H_PT) * PX_PER_PT
        off_x = max(0, int((col_px - px) / 2))
        off_y = max(0, int((row_px - px) / 2))
        anchor = OneCellAnchor(
            _from=AnchorMarker(col=NEW_COL - 1, colOff=off_x * EMU_PER_PX,
                               row=r - 1, rowOff=off_y * EMU_PER_PX),
            ext=XDRPositiveSize2D(cx=px * EMU_PER_PX, cy=px * EMU_PER_PX),
        )
        img.anchor = anchor
        ws.add_image(img)
        placed += 1

    # ---------- 6. 修正筛选/打印区域范围 ----------
    if ws.auto_filter.ref:
        from openpyxl.worksheet.cell_range import CellRange
        cr = CellRange(ws.auto_filter.ref)
        cr.max_col = cr.max_col + 1
        ws.auto_filter.ref = cr.coord
        print("autofilter ->", ws.auto_filter.ref)
    if ws.print_area:
        print("print_area:", ws.print_area)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    rebuild_cols(SRC, OUT, NEW_COL, NEW_COL_W)

    meta = {
        "src": str(SRC), "out": str(OUT),
        "max_row": max_row, "new_cols": max_col + 1,
        "placed": placed, "blank_rows": blank,
        "unique_codes": len(qr_cache),
        "qr_modules_versions": sorted(widths),
    }
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    print("size:", OUT.stat().st_size)


if __name__ == "__main__":
    sys.exit(main())
