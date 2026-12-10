# -*- coding: utf-8 -*-
"""C 稿 v2：型号超宽时自动折行，续行缩进两格（2 字符 = 4.8mm）。
型号区固定预留 2 行高度，保证批量打印版面统一。
"""
import os, re, unicodedata
from PIL import Image, ImageDraw, ImageFont
import qrcode
from openpyxl import load_workbook

XLSX = r"C:\Users\ASUS\Desktop\信息资产（新）xlsx(1).xlsx"
OUT = r"C:\Users\ASUS\WorkBuddy\2026-12-08-12-09-08\out\labels"
DPI = 300
W_MM, H_MM = 60.0, 40.0
W = int(round(W_MM / 25.4 * DPI))
H = int(round(H_MM / 25.4 * DPI))
FONT = r"C:\Windows\Fonts\simhei.ttf"

BODY = 2.4          # 正文字号 mm
LINE_H = 3.9        # 行高 mm
INDENT = 4.8        # 续行缩进（2 个字符）
X0, XR = 2.0, 58.0  # 正文左右边界
LOG = []

# 断行优先级：这些字符后面可断
BREAK_AFTER = set("：（）、，。；/·)）")


def mm(v):
    return v / 25.4 * DPI


def font(sz):
    return ImageFont.truetype(FONT, max(6, int(round(mm(sz)))))


def wmm(s, sz):
    b = font(sz).getbbox(s)
    return (b[2] - b[0]) / DPI * 25.4


def wrap(s, sz, first_avail, rest_avail, max_lines=2):
    """中文折行：优先在标点/中英交界断，续行可用宽度已扣除缩进"""
    lines, cur, avail = [], "", first_avail
    i = 0
    while i < len(s):
        ch = s[i]
        if wmm(cur + ch, sz) <= avail:
            cur += ch
            i += 1
            continue
        if not cur:              # 单字都放不下
            cur, i = ch, i + 1
        # 找可断点：优先标点，其次中英交界，避免拆开英文型号
        cut = len(cur)

        def is_ascii(c):
            return ord(c) < 128 and c.isalnum()

        best = None
        for j in range(len(cur) - 1, max(0, len(cur) - 6), -1):
            if cur[j] in BREAK_AFTER:
                best = j + 1
                break
        if best is None:
            # 中英交界
            for j in range(len(cur) - 1, max(0, len(cur) - 6), -1):
                prev, nxt = cur[j], cur[j + 1] if j + 1 < len(cur) else ""
                if nxt and (is_ascii(prev) != is_ascii(nxt)):
                    best = j + 1
                    break
        if best is None:
            # 仍在英文数字串中，回退到串首
            j = len(cur)
            while j > 0 and is_ascii(cur[j - 1]):
                j -= 1
            best = j if j > 0 else len(cur)
        cut = best
        lines.append(cur[:cut])
        cur = cur[cut:]
        avail = rest_avail
        if len(lines) >= max_lines - 1:
            cur += s[i:]
            break
    if cur:
        lines.append(cur)
    lines = lines[:max_lines]
    # 最后一行若超宽说明内容未排完，需截断
    overflow = wmm(lines[-1], sz) > (first_avail if len(lines) == 1 else rest_avail)
    return lines, overflow


def txt(d, xy, s, sz, avail, field, fill=0, anchor="la"):
    need = wmm(s, sz)
    if need <= avail:
        LOG.append((field, s, sz, need, avail, "FIT"))
        d.text((mm(xy[0]), mm(xy[1])), s, font=font(sz), fill=fill, anchor=anchor)
        return
    s2 = s
    while s2 and wmm(s2 + "…", sz) > avail:
        s2 = s2[:-1]
    LOG.append((field, s, sz, need, avail, f"CLIP-{len(s)-len(s2)}字"))
    d.text((mm(xy[0]), mm(xy[1])), s2 + "…", font=font(sz), fill=fill, anchor=anchor)


def qr(d, x, y, box, data, quiet=2):
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=quiet)
    q.add_data(data)
    q.make(fit=True)
    m = q.get_matrix()
    n = len(m)
    mod = max(1, int(mm(box) // n))
    side = mod * n
    x0 = mm(x) + (mm(box) - side) / 2
    y0 = mm(y) + (mm(box) - side) / 2
    for r in range(n):
        for c in range(n):
            if m[r][c]:
                d.rectangle([x0 + c * mod, y0 + r * mod,
                             x0 + (c + 1) * mod - 1, y0 + (r + 1) * mod - 1], fill=0)


def split_code(c):
    if len(c) > 14:
        h = (len(c) + 1) // 2
        return c[:h], c[h:]
    return c, ""


def label(it):
    """C 稿 v2：型号折行续行缩进两格，型号区固定占 2 行"""
    LOG.clear()
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)

    txt(d, (X0, 1.8), "黄浦区中西医结合医院", 2.3, 33.0, "机构名")
    txt(d, (W_MM - 2, 1.8), "固定资产", 2.3, 14.0, "标题", anchor="ra")
    d.rectangle([mm(X0), mm(5.0), mm(XR), mm(5.0) + 1.5], fill=0)

    prefix = "型号："
    # 先算型号行数，再决定整块行距（1 行时拉开，2 行时收紧）
    _lines, _ = wrap(prefix + it["model"], BODY, XR - X0, XR - X0 - INDENT, max_lines=2)
    nlines = len(_lines)
    top, bottom = 6.5, 21.6          # 内容块上下边界
    step = (bottom - top) / (2 + nlines) if nlines == 2 else (bottom - top) / 3

    txt(d, (X0, top), f"科室：{it['dept']}", BODY, XR - X0, "科室")
    txt(d, (X0, top + step), f"名称：{it['name']}", BODY, XR - X0, "名称")

    y0 = top + 2 * step
    mtext = it["model"]
    lines, overflow = wrap(prefix + mtext, BODY, XR - X0, XR - X0 - INDENT, max_lines=2)
    for li, ln in enumerate(lines):
        xx = X0 if li == 0 else X0 + INDENT
        d.text((mm(xx), mm(y0 + li * LINE_H)), ln, font=font(BODY), fill=0)
    LOG.append(("型号", mtext, BODY, wmm(prefix + mtext, BODY), XR - X0,
                f"折{len(lines)}行" if len(lines) > 1 else "FIT"))
    if overflow:
        last = lines[-1]
        s2 = last
        while s2 and wmm(s2 + "…", BODY) > XR - X0 - INDENT:
            s2 = s2[:-1]
        d.rectangle([mm(X0), mm(y0 + (len(lines) - 1) * LINE_H - 0.6),
                     W, mm(y0 + (len(lines) - 1) * LINE_H + LINE_H)], fill=255)
        d.text((mm(X0 + INDENT), mm(y0 + (len(lines) - 1) * LINE_H)), s2 + "…",
               font=font(BODY), fill=0)
        LOG[-1] = ("型号", mtext, BODY, wmm(prefix + mtext, BODY), XR - X0,
                   f"折2行+截断{len(last)-len(s2)}字")

    # 入账日期行：紧跟型号最后一行
    yq = y0 + nlines * LINE_H + 0.4
    txt(d, (X0, yq), f"入账日期：{it['date']}", BODY, 40.0, "入账日期")

    # 编号区
    d.rectangle([mm(X0), mm(25.4), mm(37.0), mm(25.4) + 1.5], fill=0)
    txt(d, (X0, 26.2), "财政编号", 1.85, 33.0, "编号标签")
    a, b = split_code(it["cz"])
    txt(d, (X0, 27.8), a, 4.0, 33.0, "编号上")
    if b:
        txt(d, (X0, 32.2), b, 4.0, 33.0, "编号下")

    qr(d, W_MM - 2 - 15.0, H_MM - 2 - 15.0, 15.0, it["cz"])
    return img


def dw(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def load_rows():
    ws = load_workbook(XLSX)["Sheet1"]
    rows = []
    for r in range(2, ws.max_row + 1):
        cz = str(ws.cell(row=r, column=5).value or "").strip()
        if not cz:
            continue
        dept = str(ws.cell(row=r, column=16).value or "").strip()
        loc = str(ws.cell(row=r, column=18).value or "").strip()
        sd = dept if (not loc or loc in dept) else f"{dept}（{loc}）"
        rows.append({"row": r, "dept": sd,
                     "name": str(ws.cell(row=r, column=7).value or "").strip(),
                     "model": str(ws.cell(row=r, column=21).value or "").strip(),
                     "date": str(ws.cell(row=r, column=12).value or "")[:10],
                     "cz": cz})
    return rows


if __name__ == "__main__":
    rows = load_rows()
    picks = [
        ("① 型号最长(179mm)", max(rows, key=lambda x: dw(x["model"]))),
        ("② 型号次长(100mm)", sorted(rows, key=lambda x: -dw(x["model"]))[1]),
        ("③ 名称最长", max(rows, key=lambda x: dw(x["name"]))),
        ("④ 科室+地点最长", max(rows, key=lambda x: dw(x["dept"]))),
        ("⑤ 典型(型号单行)", sorted(rows, key=lambda x: dw(x["model"]))[len(rows) // 2]),
        ("⑥ 24位财政编号", max(rows, key=lambda x: dw(x["cz"]))),
    ]
    imgs = []
    for title, it in picks:
        im = label(it)
        imgs.append((title, it, im))
        print(f"\n== {title} 第{it['row']}行 | 型号宽 {wmm('型号：'+it['model'],BODY):.1f}mm")
        print(f"   型号: {it['model'][:70]}")
        for f, s, sz, need, av, st in LOG:
            if f == "型号":
                print(f"   -> {st}")

    cols, rws_, gap, pad, cap = 3, 2, 20, 34, 30
    cw = W * cols + gap * (cols - 1) + pad * 2
    ch = (H + cap) * rws_ + pad * 2
    sheet = Image.new("L", (cw, ch), 255)
    ds = ImageDraw.Draw(sheet)
    fl = font(2.3)
    for i, (t, it, im) in enumerate(imgs):
        r, c = divmod(i, cols)
        x, y = pad + c * (W + gap), pad + r * (H + cap)
        sheet.paste(im, (x, y))
        ds.rectangle([x - 1, y - 1, x + W, y + H], outline=170)
        ds.text((x, y + H + 7), t, font=fl, fill=0)
        im.save(os.path.join(OUT, f"wrap_{i+1}.png"), dpi=(DPI, DPI))
    sp = os.path.join(OUT, "samples_wrap.png")
    sheet.save(sp, dpi=(DPI, DPI))
    print("\n拼版 ->", sp, sheet.size)
