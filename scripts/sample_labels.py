# -*- coding: utf-8 -*-
"""C 稿样品：从表中挑 6 台代表性设备（各字段最长 + 典型值）出 60x40mm 标签。
规则：型号去除"另附"字样后单行截断；24 位财政编号拆两行完整显示。
"""
import os, unicodedata
from PIL import Image, ImageDraw, ImageFont
import qrcode
from openpyxl import load_workbook

XLSX = r"C:\Users\ASUS\Desktop\信息资产（新）xlsx(1).xlsx"
OUT = r"C:\Users\ASUS\WorkBuddy\2026-12-08-12-09-08\out\labels"
os.makedirs(OUT, exist_ok=True)

DPI = 300
W_MM, H_MM = 60.0, 40.0
W = int(round(W_MM / 25.4 * DPI))
H = int(round(H_MM / 25.4 * DPI))
FONT = r"C:\Windows\Fonts\simhei.ttf"

LOG = []


def mm(v):
    return v / 25.4 * DPI


def font(sz):
    return ImageFont.truetype(FONT, max(6, int(round(mm(sz)))))


def wmm(s, sz):
    b = font(sz).getbbox(s)
    return (b[2] - b[0]) / DPI * 25.4


def dw(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def clean_model(s):
    """去掉"另附"及其后紧跟的冒号、空格"""
    for pat in ("另附：", "另附:", "另附 "):
        s = s.replace(pat, "")
    s = s.replace("另附", "")
    return s.strip()


def txt(d, xy, s, sz, avail, field, fill=0, anchor="la"):
    need = wmm(s, sz)
    if need <= avail:
        LOG.append((field, s, sz, need, avail, "FIT"))
        d.text((mm(xy[0]), mm(xy[1])), s, font=font(sz), fill=fill, anchor=anchor)
        return
    s2 = s
    while s2 and wmm(s2 + "…", sz) > avail:
        s2 = s2[:-1]
    LOG.append((field, s, sz, need, avail, f"CLIP-{len(s)-len(s2)}字->{s2}…"))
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


def split_code(code):
    if len(code) > 14:
        h = (len(code) + 1) // 2
        return code[:h], code[h:]
    return code, ""


def label_c(it, note=""):
    """C 稿：信息在上 + 码贴右下角"""
    LOG.clear()
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)

    txt(d, (2.0, 1.8), "黄浦区中西医结合医院", 2.3, 33.0, "机构名")
    txt(d, (W_MM - 2, 1.8), "固定资产", 2.3, 14.0, "标题", anchor="ra")
    d.rectangle([mm(2), mm(5.2), mm(W_MM - 2), mm(5.2) + 1.5], fill=0)

    y = 7.0
    avail = 56.0
    rows = [("科室", it["dept"]), ("名称", it["name"]),
            ("型号", it["model"]), ("入账日期", it["date"])]
    for k, v in rows:
        txt(d, (2.0, y), f"{k}：{v}", 2.4, avail, k)
        y += 4.5

    d.rectangle([mm(2), mm(25.2), mm(37.0), mm(25.2) + 1.5], fill=0)
    txt(d, (2.0, 26.0), "财政编号", 1.85, 33.0, "编号标签")
    a, b = split_code(it["cz"])
    txt(d, (2.0, 27.7), a, 4.0, 33.0, "编号上")
    if b:
        txt(d, (2.0, 32.0), b, 4.0, 33.0, "编号下")

    qr(d, W_MM - 2 - 15.0, H_MM - 2 - 15.0, 15.0, it["cz"])
    return img


def load_rows():
    ws = load_workbook(XLSX)["Sheet1"]
    rows = []
    for r in range(2, ws.max_row + 1):
        cz = str(ws.cell(row=r, column=5).value or "").strip()
        if not cz:
            continue
        dept = str(ws.cell(row=r, column=16).value or "").strip()
        loc = str(ws.cell(row=r, column=18).value or "").strip()
        s_dept = dept if (not loc or loc in dept) else f"{dept}（{loc}）"
        name = str(ws.cell(row=r, column=7).value or "").strip()
        model = clean_model(str(ws.cell(row=r, column=21).value or "").strip())
        date = ws.cell(row=r, column=12).value
        date = str(date)[:10] if date else ""
        rows.append({"row": r, "dept": s_dept, "name": name, "model": model,
                     "date": date, "cz": cz})
    return rows


if __name__ == "__main__":
    rows = load_rows()
    print(f"可出标签 {len(rows)} 台")

    picks = []
    picks.append(("① 各字段最长组合", max(rows, key=lambda x: dw(x["model"]))))
    picks.append(("② 名称最长", max(rows, key=lambda x: dw(x["name"]))))
    picks.append(("③ 科室+地点最长", max(rows, key=lambda x: dw(x["dept"]))))
    picks.append(("④ 型号次长(带审计备注)", sorted(rows, key=lambda x: -dw(x["model"]))[3]))
    picks.append(("⑤ 财政编号最长", max(rows, key=lambda x: dw(x["cz"]))))
    med = sorted(rows, key=lambda x: dw(x["model"]))[len(rows) // 2]
    picks.append(("⑥ 典型中位数", med))

    imgs = []
    for title, it in picks:
        im = label_c(it)
        imgs.append((title, it, im))
        print(f"\n== {title}  (表第{it['row']}行)")
        print(f"   科室 {it['dept']} | 名称 {it['name']}")
        print(f"   型号 {it['model'][:40]}{'…' if len(it['model'])>40 else ''}")
        print(f"   编号 {it['cz']}")
        for f, s, sz, need, av, st in LOG:
            if st != "FIT":
                print(f"   !! {f} {sz}mm 需{need:.1f} 可用{av:.1f} {st}")

    # 拼版 2x3
    gap, pad, cap = 20, 34, 30
    cols, rws = 3, 2
    cw = W * cols + gap * (cols - 1) + pad * 2
    ch = (H + cap) * rws + pad * 2
    sheet = Image.new("L", (cw, ch), 255)
    ds = ImageDraw.Draw(sheet)
    fl = font(2.3)
    for i, (title, it, im) in enumerate(imgs):
        r, c = divmod(i, cols)
        x = pad + c * (W + gap)
        y = pad + r * (H + cap)
        sheet.paste(im, (x, y))
        ds.rectangle([x - 1, y - 1, x + W, y + H], outline=170)
        ds.text((x, y + H + 7), title, font=fl, fill=0)
        for j, (key, im2) in enumerate([("", None)]):
            pass
        im.save(os.path.join(OUT, f"sample_{i+1}.png"), dpi=(DPI, DPI))

    sp = os.path.join(OUT, "samples_C.png")
    sheet.save(sp, dpi=(DPI, DPI))
    print("\n拼版 ->", sp, sheet.size)
