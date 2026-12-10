# -*- coding: utf-8 -*-
"""生成脱敏台账副本，供说明书截图使用。

脱敏字段：
  资产编号 / 财政编号 / 卡片编号  -> 同长度占位串（保持格式与位数，便于版面与拆行逻辑不变）
  原值（单价） / 估值（单价）      -> 固定占位金额
  二维码图片列                    -> 丢弃（不复制原表图片，避免残留真实二维码）

其余列（名称、型号、部门、存放地点、日期等）保留，说明书需要靠这些讲清功能。

用法：D:\\Python313\\python.exe scripts/make_masked_xlsx.py
产物：out/_masked/信息资产台账.xlsx
"""
import os
import re
from openpyxl import Workbook, load_workbook

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = r"C:\Users\ASUS\Desktop\信息资产（新）xlsx(1).xlsx"
OUT_DIR = os.path.join(ROOT, "out", "_masked")
OUT = os.path.join(OUT_DIR, "信息资产台账.xlsx")

FAKE_MONEY = 12000


def fake_cz(n: int) -> str:
    """财政编号：24 位，前 7 位保持机构段形态，其余补零 + 序号。"""
    return f"310101E{n:017d}"


def fake_zc(n: int) -> str:
    """资产编号：保留 06-XX-X-X-XX-XXXX-XXXX 分段结构。"""
    return f"06-00-0-0-00-0000-{n:04d}"


def fake_card(n: int) -> str:
    return f"TEST{n:05d}"


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    src = load_workbook(SRC, read_only=True, data_only=True)
    ws = src["Sheet1"]
    rows = list(ws.iter_rows(values_only=True))
    src.close()

    header = list(rows[0])
    idx_cz = header.index("财政编号")
    idx_zc = header.index("资产编号")
    idx_card = header.index("卡片编号")
    idx_qr = header.index("二维码")
    money_idx = [i for i, h in enumerate(header) if h and ("原值" in str(h) or "估值" in str(h))]

    wb = Workbook()
    out = wb.active
    out.title = "Sheet1"
    out.append(header)

    n = 0
    for row in rows[1:]:
        vals = list(row)
        # 资产编号/财政编号都空的视为无效行，原样保留空行结构（程序会跳过）
        if vals[idx_zc] or vals[idx_cz]:
            n += 1
            if vals[idx_zc]:
                vals[idx_zc] = fake_zc(n)
            if vals[idx_cz]:
                vals[idx_cz] = fake_cz(n)
            if vals[idx_card]:
                vals[idx_card] = fake_card(n)
            for i in money_idx:
                if vals[i] not in (None, ""):
                    vals[i] = FAKE_MONEY
        if idx_qr is not None:
            vals[idx_qr] = None          # 丢弃原始二维码图片
        out.append(vals)

    wb.save(OUT)
    print("rows:", len(rows) - 1, "masked:", n)
    print("out :", OUT)
    print("size:", os.path.getsize(OUT))

    # 自检：确认没有残留真实编号形态（除占位串外）
    chk = load_workbook(OUT, read_only=True, data_only=True)["Sheet1"]
    bad = 0
    for r in chk.iter_rows(min_row=2, values_only=True):
        cz = r[idx_cz]
        if cz and not re.fullmatch(r"310101E\d{17}", str(cz)):
            bad += 1
        if cz and not str(cz).startswith("310101E000000"):
            bad += 1
    print("遗留异常编号行:", bad)


if __name__ == "__main__":
    main()
