# -*- coding: utf-8 -*-
"""C 稿 v4：医院名更新、二维码承载全部字段、财政编号下方加资产编号、型号去「另附」。
二维码按模块数动态定尺寸（每模块至少 2 个打印点 @203dpi，实测可抗热敏扩散）。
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

ORG = "上海市黄浦区香山中医医院（黄家路院区）"
BODY = 2.2
X0, XR = 2.0, 58.0
CODE_W = 36.0          # 编号区宽度（x 2.0 -> 38.0）
QR_MIN = 18.5          # 二维码最小边长
QR_X = W_MM - 2 - QR_MIN   # 39.5
QR_Y = 19.5
LOG = []


def mm(v):
    return v / 25.4 * DPI


def font(sz):
    return ImageFont.truetype(FONT, max(6, int(round(mm(sz)))))


def wmm(s, sz):
    b = font(sz).getbbox(s)
    return (b[2] - b[0]) / DPI * 25.4


def fit_sz(s, max_w, max_sz, min_sz):
    sz = max_sz
    while sz > min_sz and wmm(s, sz) > max_w:
        sz -= 0.05
    return round(sz, 2)


def clean_model(s):
    for p in ("另附：", "另附:", "另附 "):
        s = s.replace(p, "")
    return s.replace("另附", "").strip()


def qr_payload(it):
    """二维码内容：标签上的全部字段"""
    return (f"医院：{ORG}\n"
            f"科室：{it['dept']}\n"
            f"名称：{it['name']}\n"
            f"型号：{it['model']}\n"
            f"入账日期：{it['date']}\n"
            f"财政编号：{it['cz']}\n"
            f"资产编号：{it['zc']}")


def qr_modules(text):
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=2)
    q.add_data(text)
    q.make(fit=True)
    return q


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
        lines.append(cur[:best])
        cur = cur[best:]
        avail = rest_avail
        if len(lines) >= max_lines - 1:
            cur += s[i:]
            break
    if cur:
        lines.append(cur)
    lines = lines[:max_lines]
    overflow = wmm(lines[-1], sz) > (first_avail if len(lines) == 1 else rest_avail)
    return lines, overflow


def split_code(c, avail, max_sz):
    """编号优先单行；若单行字号会小到 3.2mm 以下，则拆两行换回大字"""
    sz = fit_sz(c, avail, max_sz, 3.2)
    if wmm(c, sz) <= avail:
        return [c], sz
    h = (len(c) + 1) // 2
    parts = [c[:h], c[h:]]
    widest = max(parts, key=lambda p: wmm(p, max_sz))
    sz2 = fit_sz(widest, avail, max_sz, 2.8)
    return parts, sz2


def qr_draw(d, text, quiet=2):
    """按模块数定尺寸：每模块至少 2 个打印点 @203dpi"""
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=quiet)
    q.add_data(text)
    q.make(fit=True)
    m = q.get_matrix()
    n = len(m)
    need_mm = n * 2 / 203 * 25.4      # 2 点/模块所需最小物理尺寸
    size = max(QR_MIN, need_mm + 0.3)
    box = int(round(mm(size)))
    mod = max(1, box // n)
    side = mod * n
    x = W - box - int(round(mm(2)))
    y = H - box - int(round(mm(2)))
    for r in range(n):
        for c in range(n):
            if m[r][c]:
                d.rectangle([x + c * mod, y + r * mod,
                             x + (c + 1) * mod - 1, y + (r + 1) * mod - 1], fill=0)
    return size, n, mod


def label(it):
    LOG.clear()
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)

    # ---- 页眉 ----
    d.text((mm(X0), mm(1.5)), ORG, font=font(2.1), fill=0)
    tw = wmm("固定资产", 2.1)
    d.text((mm(XR), mm(1.5)), "固定资产", font=font(2.1), fill=0, anchor="ra")
    d.rectangle([mm(X0), mm(4.2), mm(XR), mm(4.2) + 1.2], fill=0)

    # ---- 正文 ----
    lines, overflow = wrap("型号：" + it["model"], BODY, XR - X0, XR - X0 - 4.6, 2)
    n = len(lines)
    step = 2.9 if n == 2 else 3.4
    top = 5.0
    d.text((mm(X0), mm(top)), f"科室：{it['dept']}", font=font(BODY), fill=0)
    d.text((mm(X0), mm(top + step)), f"名称：{it['name']}", font=font(BODY), fill=0)
    y0 = top + 2 * step
    for li, ln in enumerate(lines):
        xx = X0 if li == 0 else X0 + 4.6
        d.text((mm(xx), mm(y0 + li * 3.1)), ln, font=font(BODY), fill=0)
    if overflow:
        last = lines[-1]
        s2 = last
        while s2 and wmm(s2 + "…", BODY) > XR - X0 - 4.6:
            s2 = s2[:-1]
        d.rectangle([mm(X0), mm(y0 + (n - 1) * 3.1 - 0.6), W,
                     mm(y0 + (n - 1) * 3.1 + 3.1)], fill=255)
        d.text((mm(X0 + 4.6), mm(y0 + (n - 1) * 3.1)), s2 + "…",
               font=font(BODY), fill=0)
    d.text((mm(X0), mm(y0 + n * 3.1 + 0.2)), f"入账日期：{it['date']}",
           font=font(BODY), fill=0)

    # ---- 编号区 ----
    d.rectangle([mm(X0), mm(19.6), mm(XR), mm(19.6) + 1.2], fill=0)

    cz_lines, sz_cz = split_code(it["cz"], CODE_W, 4.0)
    d.text((mm(X0), mm(20.2)), "财政编号", font=font(1.5), fill=0)
    for i, ln in enumerate(cz_lines):
        d.text((mm(X0), mm(21.4 + i * (sz_cz + 0.5))), ln, font=font(sz_cz), fill=0)
    cz_bottom = 21.4 + len(cz_lines) * (sz_cz + 0.5)

    zc_lines, sz_zc = split_code(it["zc"], CODE_W, 3.0)
    zc_lbl = cz_bottom + 0.9
    d.text((mm(X0), mm(zc_lbl)), "资产编号", font=font(1.5), fill=0)
    for i, ln in enumerate(zc_lines):
        d.text((mm(X0), mm(zc_lbl + 1.2 + i * (sz_zc + 0.4))), ln,
               font=font(sz_zc), fill=0)

    # ---- 二维码 ----
    text = qr_payload(it)
    size, nmod, mod = qr_draw(d, text)

    LOG.append(("财政编号", it["cz"], sz_cz, wmm(it["cz"], sz_cz), CODE_W,
                f"{len(cz_lines)}行"))
    LOG.append(("资产编号", it["zc"], sz_zc, wmm(it["zc"], sz_zc), CODE_W,
                f"{len(zc_lines)}行"))
    LOG.append(("二维码", f"{len(text.encode())}字节", size, nmod, mod,
                f"{size:.1f}mm/{nmod}模块/{mod}点每模块"))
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
                     "model": clean_model(str(ws.cell(row=r, column=21).value or "").strip()),
                     "date": str(ws.cell(row=r, column=12).value or "")[:10],
                     "cz": cz,
                     "zc": str(ws.cell(row=r, column=3).value or "").strip()})
    return rows


if __name__ == "__main__":
    rows = load_rows()
    picks = [
        ("① 24位财政编号", max(rows, key=lambda x: len(x["cz"]))),
        ("② 型号最长(去另附)", max(rows, key=lambda x: dw(x["model"]))),
        ("③ 名称最长", max(rows, key=lambda x: dw(x["name"]))),
        ("④ 科室+地点最长", max(rows, key=lambda x: dw(x["dept"]))),
        ("⑤ 典型(12位财政码)", [x for x in rows if len(x["cz"]) == 12][100]),
        ("⑥ 资产编号最长", max(rows, key=lambda x: len(x["zc"]))),
    ]
    imgs = []
    for t, it in picks:
        im = label(it)
        imgs.append((t, it, im))
        print(f"\n== {t} 第{it['row']}行")
        print(f"   财政 {it['cz']} / 资产 {it['zc']}")
        for f, s, a, b, c_, st in LOG:
            print(f"   {f}: {st}")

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
        im.save(os.path.join(OUT, f"v4_{i+1}.png"), dpi=(DPI, DPI))
    sp = os.path.join(OUT, "samples_v4.png")
    sheet.save(sp, dpi=(DPI, DPI))
    print("\n拼版 ->", sp, sheet.size)
