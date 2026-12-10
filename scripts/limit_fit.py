# -*- coding: utf-8 -*-
"""可行方案验证：用表内最长值，型号单行截断、24位财政编号分两行，检验 60x40mm 是否放得下且可读。"""
import os
from PIL import Image, ImageDraw, ImageFont
import qrcode

OUT = r"C:\Users\ASUS\WorkBuddy\2026-12-08-12-09-08\out\labels"
DPI = 300
W_MM, H_MM = 60.0, 40.0
W = int(round(W_MM / 25.4 * DPI))
H = int(round(H_MM / 25.4 * DPI))
FONT = r"C:\Windows\Fonts\simhei.ttf"

MAX = {
    "org":   "黄浦区中西医结合医院  固定资产",
    "dept":  "挂号收费处（出入院）",          # 部门不合并地点，最长 20 宽
    "loc":   "中医楼收费处",
    "name":  "热敏式打印机（核检通桌面设备）",
    "model": "另附：1台高清视频（型号：FOL YCOM HDX8000-7201套路由器（型号：H3C smb-er5100-cn）1台液晶电视（品名：夏普型号：LCD-60LX51A 60英寸）1辆电视机特制移动推车",
    "date":  "2025-11-19",
    "cz":    "310101E78803438219000001",
}
LOG = []


def mm(v):
    return v / 25.4 * DPI


def font(sz):
    return ImageFont.truetype(FONT, max(6, int(round(mm(sz)))))


def wmm(s, sz):
    b = font(sz).getbbox(s)
    return (b[2] - b[0]) / DPI * 25.4


def txt(d, xy, s, sz, avail, field, fill=0, anchor="la"):
    need = wmm(s, sz)
    if need <= avail:
        LOG.append((field, sz, need, avail, "FIT"))
        d.text((mm(xy[0]), mm(xy[1])), s, font=font(sz), fill=fill, anchor=anchor)
        return
    s2 = s
    while s2 and wmm(s2 + "…", sz) > avail:
        s2 = s2[:-1]
    LOG.append((field, sz, need, avail, f"CLIP-{len(s)-len(s2)}字"))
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
                d.rectangle([x0 + c * mod, y0 + r * mod, x0 + (c + 1) * mod - 1,
                             y0 + (r + 1) * mod - 1], fill=0)
    return side / DPI * 25.4


def canvas():
    img = Image.new("L", (W, H), 255)
    return img, ImageDraw.Draw(img)


def split24(code):
    """24 位分两行：12 + 12"""
    if len(code) > 14:
        h = (len(code) + 1) // 2
        return code[:h], code[h:]
    return code, ""


def label_b():
    img, d = canvas()
    d.rectangle([0, 0, W, mm(6.2)], fill=0)
    txt(d, (2.0, 1.55), MAX["org"], 2.45, W_MM - 4, "机构名", fill=255)
    qr(d, 2.4, 7.6, 16.5, MAX["cz"])
    txt(d, (2.4, 24.6), "扫码查询", 1.9, 16.5, "提示")
    x = 20.6
    avail = W_MM - x - 1.6          # 37.8
    y = 7.8
    rows = [("科室", MAX["dept"] + "（" + MAX["loc"] + "）"),
            ("名称", MAX["name"]), ("型号", MAX["model"]), ("入账日期", MAX["date"])]
    for k, v in rows:
        txt(d, (x, y), f"{k}：{v}", 2.3, avail, k)
        y += 4.4
    d.rectangle([mm(x), mm(25.4), mm(W_MM - 1.6), mm(25.4) + 1.5], fill=0)
    txt(d, (x, 26.2), "财政编号", 1.85, avail, "编号标签")
    a, b = split24(MAX["cz"])
    txt(d, (x, 27.9), a, 4.2, avail, "编号上")
    if b:
        txt(d, (x, 32.4), b, 4.2, avail, "编号下")
    return img


def label_c():
    img, d = canvas()
    txt(d, (2.0, 1.8), "黄浦区中西医结合医院", 2.3, 33.0, "机构名")
    txt(d, (W_MM - 2, 1.8), "固定资产", 2.3, 14.0, "标题", anchor="ra")
    d.rectangle([mm(2), mm(5.2), mm(W_MM - 2), mm(5.2) + 1.5], fill=0)
    y = 7.0
    avail = 56.0
    for k, v in [("科室", MAX["dept"] + "（" + MAX["loc"] + "）"),
                 ("名称", MAX["name"]), ("型号", MAX["model"]), ("入账日期", MAX["date"])]:
        txt(d, (2.0, y), f"{k}：{v}", 2.4, avail, k)
        y += 4.5
    d.rectangle([mm(2), mm(25.2), mm(37.0), mm(25.2) + 1.5], fill=0)
    txt(d, (2.0, 26.0), "财政编号", 1.85, 33.0, "编号标签")
    a, b = split24(MAX["cz"])
    txt(d, (2.0, 27.7), a, 4.0, 33.0, "编号上")
    if b:
        txt(d, (2.0, 32.0), b, 4.0, 33.0, "编号下")
    qr(d, W_MM - 2 - 15.0, H_MM - 2 - 15.0, 15.0, MAX["cz"])
    return img


if __name__ == "__main__":
    made = []
    for key, fn in (("B", label_b), ("C", label_c)):
        LOG.clear()
        im = fn()
        p = os.path.join(OUT, f"fit_{key}.png")
        im.save(p, dpi=(DPI, DPI))
        made.append((key, im))
        print(f"\n===== {key} 稿（最长值 / 可行方案）=====")
        for f, sz, need, av, st in LOG:
            flag = "OK " if st == "FIT" else "!! "
            print(f"  {flag}{f:6s} {sz}mm 需{need:6.2f} 可用{av:6.2f} -> {st}")

    gap, pad, cap = 24, 40, 36
    cw = W * 2 + gap + pad * 2
    ch = H + cap + pad * 2
    sheet = Image.new("L", (cw, ch), 255)
    ds = ImageDraw.Draw(sheet)
    fl = font(2.6)
    for i, (key, im) in enumerate(made):
        x = pad + i * (W + gap)
        sheet.paste(im, (x, pad))
        ds.rectangle([x - 1, pad - 1, x + W, pad + H], outline=180)
        ds.text((x, pad + H + 8), f"{key} 稿 · 最长值可行版", font=fl, fill=0)
    sp = os.path.join(OUT, "fit_compare.png")
    sheet.save(sp, dpi=(DPI, DPI))
    print("\n对比图 ->", sp)
