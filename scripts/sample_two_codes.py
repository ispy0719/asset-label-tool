# -*- coding: utf-8 -*-
"""C 稿 v3：财政编号下方增加资产编号。
版面：二维码 15mm 固定右下，编号区占左侧 40mm 宽，两个编号各自按宽度动态定字号。
"""
import os, unicodedata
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

BODY = 2.3
LINE_H = 3.3
INDENT = 4.6
X0, XR = 2.0, 58.0
CODE_W = 41.5          # 编号区可用宽度（2.0 -> 43.5）
QR_MM = 13.5           # 二维码（右下角，给编号行让出横向空间）
LOG = []


def mm(v):
    return v / 25.4 * DPI


def font(sz):
    return ImageFont.truetype(FONT, max(6, int(round(mm(sz)))))


def wmm(s, sz):
    b = font(sz).getbbox(s)
    return (b[2] - b[0]) / DPI * 25.4


def fit_sz(s, max_w, max_sz, min_sz):
    """在 max_w 内取最大可用字号"""
    sz = max_sz
    while sz > min_sz and wmm(s, sz) > max_w:
        sz -= 0.05
    return round(sz, 2)


def wrap(s, sz, first_avail, rest_avail, max_lines=2):
    lines, cur, avail = [], "", first_avail
    i = 0

    def is_ascii(c):
        return ord(c) < 128 and c.isalnum()

    BREAK_AFTER = set("：（）、，。；/·)）")
    while i < len(s):
        ch = s[i]
        if wmm(cur + ch, sz) <= avail:
            cur += ch
            i += 1
            continue
        if not cur:
            cur, i = ch, i + 1
        cut = len(cur)
        best = None
        for j in range(len(cur) - 1, max(0, len(cur) - 6), -1):
            if cur[j] in BREAK_AFTER:
                best = j + 1
                break
        if best is None:
            for j in range(len(cur) - 1, max(0, len(cur) - 6), -1):
                nxt = cur[j + 1] if j + 1 < len(cur) else ""
                if nxt and (is_ascii(cur[j]) != is_ascii(nxt)):
                    best = j + 1
                    break
        if best is None:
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


def label(it):
    LOG.clear()
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)

    # ---- 页眉 ----
    txt(d, (X0, 1.6), "黄浦区中西医结合医院", 2.2, 33.0, "机构名")
    txt(d, (W_MM - 2, 1.6), "固定资产", 2.2, 13.0, "标题", anchor="ra")
    d.rectangle([mm(X0), mm(4.6), mm(XR), mm(4.6) + 1.2], fill=0)

    # ---- 正文 4 行，型号可折 2 行 ----
    lines, overflow = wrap("型号：" + it["model"], BODY, XR - X0, XR - X0 - INDENT, 2)
    n = len(lines)
    step = 3.3 if n == 2 else 4.2
    top = 5.6
    txt(d, (X0, top), f"科室：{it['dept']}", BODY, XR - X0, "科室")
    txt(d, (X0, top + step), f"名称：{it['name']}", BODY, XR - X0, "名称")

    y0 = top + 2 * step
    for li, ln in enumerate(lines):
        xx = X0 if li == 0 else X0 + INDENT
        d.text((mm(xx), mm(y0 + li * LINE_H)), ln, font=font(BODY), fill=0)
    if overflow:
        last = lines[-1]
        s2 = last
        while s2 and wmm(s2 + "…", BODY) > XR - X0 - INDENT:
            s2 = s2[:-1]
        d.rectangle([mm(X0), mm(y0 + (n - 1) * LINE_H - 0.6), W,
                     mm(y0 + (n - 1) * LINE_H + LINE_H)], fill=255)
        d.text((mm(X0 + INDENT), mm(y0 + (n - 1) * LINE_H)), s2 + "…",
               font=font(BODY), fill=0)
        LOG.append(("型号", it["model"], BODY, wmm("型号：" + it["model"], BODY),
                    XR - X0, f"折2行+截断{len(last)-len(s2)}字"))
    else:
        LOG.append(("型号", it["model"], BODY, wmm("型号：" + it["model"], BODY),
                    XR - X0, f"折{n}行" if n > 1 else "FIT"))

    txt(d, (X0, y0 + n * LINE_H + 0.3), f"入账日期：{it['date']}", BODY, 40.0, "入账日期")

    # ---- 编号区：财政编号在上，资产编号在下 ----
    d.rectangle([mm(X0), mm(21.9), mm(XR), mm(21.9) + 1.2], fill=0)

    # 财政编号
    cz = it["cz"]
    sz_cz = fit_sz(cz, CODE_W, 4.2, 2.6)
    d.text((mm(X0), mm(23.1)), "财政编号", font=font(1.6), fill=0)
    d.text((mm(X0), mm(24.7)), cz, font=font(sz_cz), fill=0)
    LOG.append(("财政编号", cz, sz_cz, wmm(cz, sz_cz), CODE_W, "动态字号"))

    # 资产编号
    zc = it["zc"]
    sz_zc = fit_sz(zc, CODE_W, 3.0, 2.4)
    d.text((mm(X0), mm(30.4)), "资产编号", font=font(1.6), fill=0)
    d.text((mm(X0), mm(31.9)), zc, font=font(sz_zc), fill=0)
    LOG.append(("资产编号", zc, sz_zc, wmm(zc, sz_zc), CODE_W, "动态字号"))

    # ---- 二维码 ----
    qr(d, W_MM - 2 - QR_MM, H_MM - 2 - QR_MM, QR_MM, cz)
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
                     "cz": cz,
                     "zc": str(ws.cell(row=r, column=3).value or "").strip()})
    return rows


if __name__ == "__main__":
    rows = load_rows()
    picks = [
        ("① 两编号都最长", sorted(rows, key=lambda x: -(len(x["cz"]) + len(x["zc"])))[0]),
        ("② 24位财政编号", max(rows, key=lambda x: len(x["cz"]))),
        ("③ 型号最长(折2行)", max(rows, key=lambda x: dw(x["model"]))),
        ("④ 名称最长", max(rows, key=lambda x: dw(x["name"]))),
        ("⑤ 科室+地点最长", max(rows, key=lambda x: dw(x["dept"]))),
        ("⑥ 典型(12位+TJ码)", [x for x in rows if len(x["cz"]) == 12 and x["zc"].startswith("06")][100]),
    ]
    imgs = []
    for t, it in picks:
        im = label(it)
        imgs.append((t, it, im))
        print(f"\n== {t} 第{it['row']}行")
        print(f"   财政编号 {it['cz']} ({len(it['cz'])}位)")
        print(f"   资产编号 {it['zc']} ({len(it['zc'])}位)")
        for f, s, sz, need, av, st in LOG:
            if f in ("财政编号", "资产编号"):
                print(f"   {f}: 字号{sz}mm 宽{need:.1f}/{av}mm {st}")
            elif st not in ("FIT",):
                print(f"   !! {f}: {st}")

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
        im.save(os.path.join(OUT, f"two_{i+1}.png"), dpi=(DPI, DPI))
    sp = os.path.join(OUT, "samples_two_codes.png")
    sheet.save(sp, dpi=(DPI, DPI))
    print("\n拼版 ->", sp, sheet.size)
