# -*- coding: utf-8 -*-
"""极限测试：用表内每个字段的真实最长值渲染 60x40mm 标签，检验是否放得下。
两种策略：
  hard = 强行缩字号塞下（记录被压到多小，判断可读性）
  clip = 固定字号 + 截断省略号（记录截掉了多少）
"""
import os
from PIL import Image, ImageDraw, ImageFont
import qrcode

OUT = r"C:\Users\ASUS\WorkBuddy\2026-12-08-12-09-08\out\labels"
os.makedirs(OUT, exist_ok=True)
DPI = 300
W_MM, H_MM = 60.0, 40.0
W = int(round(W_MM / 25.4 * DPI))
H = int(round(H_MM / 25.4 * DPI))
FONT = r"C:\Windows\Fonts\simhei.ttf"

# 表内实测最长值
MAX = {
    "org":   "黄浦区中西医结合医院  固定资产",
    "dept":  "挂号收费处（出入院）（中医楼收费处）",
    "name":  "热敏式打印机（核检通桌面设备）",
    "model": "另附：1台高清视频（型号：FOL YCOM HDX8000-7201套路由器（型号：H3C smb-er5100-cn）1台液晶电视（品名：夏普型号：LCD-60LX51A 60英寸）1辆电视机特制移动推车",
    "date":  "2025-11-19",
    "cz":    "310101E78803438219000001",   # 财政编号最长
    "zc":    "06-71-1-6-07-0306-0006",     # 资产编号最长
}

LOG = []   # (字段, 原字号, 实得字号, 需要的宽度mm, 可用宽度mm, 状态)


def mm(v):
    return v / 25.4 * DPI


def font(sz_mm):
    return ImageFont.truetype(FONT, max(6, int(round(mm(sz_mm)))))


def wmm(s, sz_mm):
    b = font(sz_mm).getbbox(s)
    return (b[2] - b[0]) / DPI * 25.4


def draw_text(d, xy, s, sz, avail_mm, field="", mode="clip", fill=0, anchor="la"):
    """按策略绘制，记录日志"""
    need = wmm(s, sz)
    if need <= avail_mm:
        LOG.append((field, sz, sz, need, avail_mm, "FIT"))
        d.text((mm(xy[0]), mm(xy[1])), s, font=font(sz), fill=fill, anchor=anchor)
        return sz
    if mode == "hard":
        # 缩字号直到塞下，下限 1.8mm
        s2 = sz
        while s2 > 1.8 and wmm(s, s2) > avail_mm:
            s2 -= 0.05
        LOG.append((field, sz, round(s2, 2), need, avail_mm, f"HARD-缩到{s2:.2f}mm"))
        d.text((mm(xy[0]), mm(xy[1])), s, font=font(s2), fill=fill, anchor=anchor)
        return s2
    # clip：逐字回退到放得下 + …
    s2 = s
    while s2 and wmm(s2 + "…", sz) > avail_mm:
        s2 = s2[:-1]
    cut = len(s) - len(s2)
    LOG.append((field, sz, sz, need, avail_mm, f"CLIP-截掉{cut}字"))
    txt = s2 + "…" if cut else s
    d.text((mm(xy[0]), mm(xy[1])), txt, font=font(sz), fill=fill, anchor=anchor)
    return sz


def draw_qr(d, x_mm, y_mm, box_mm, data, quiet=2):
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=quiet)
    qr.add_data(data)
    qr.make(fit=True)
    m = qr.get_matrix()
    n = len(m)
    mod = max(1, int(mm(box_mm) // n))
    side = mod * n
    x0 = mm(x_mm) + (mm(box_mm) - side) / 2
    y0 = mm(y_mm) + (mm(box_mm) - side) / 2
    for r in range(n):
        for c in range(n):
            if m[r][c]:
                d.rectangle([x0 + c * mod, y0 + r * mod,
                             x0 + (c + 1) * mod - 1, y0 + (r + 1) * mod - 1], fill=0)
    return side / DPI * 25.4


def canvas():
    img = Image.new("L", (W, H), 255)
    return img, ImageDraw.Draw(img)


def label_b(mode):
    """B 稿：顶栏黑带 + 左码右信息（扫码体验最好，用它做极限测试）"""
    img, d = canvas()
    d.rectangle([0, 0, W, mm(6.4)], fill=0)
    draw_text(d, (2.0, 1.6), MAX["org"], 2.5, W_MM - 4, "机构名", mode, fill=255)
    draw_qr(d, 2.6, 8.4, 16.0, MAX["cz"])
    draw_text(d, (2.6, 25.4), "扫码查询", 1.85, 16.0, "扫码提示", mode)
    x = 20.8
    avail = W_MM - x - 1.8   # 37.4
    y = 8.4
    for field, val, sz in [("科室", MAX["dept"], 2.45), ("名称", MAX["name"], 2.45),
                           ("型号", MAX["model"], 2.45), ("入账日期", MAX["date"], 2.45)]:
        draw_text(d, (x, y), f"{field}：{val}", sz, avail, field, mode)
        y += 4.9
    draw_text(d, (x, 27.2), "财政编号", 1.85, avail, "编号标签", mode)
    draw_text(d, (x, 28.9), MAX["cz"], 3.5, avail, "财政编号", mode)
    return img


def label_c(mode):
    """C 稿：信息在上 + 码贴右下角"""
    img, d = canvas()
    draw_text(d, (2.0, 1.9), "黄浦区中西医结合医院", 2.3, 34.0, "机构名", mode)
    draw_text(d, (W_MM - 2, 1.9), "固定资产", 2.3, 14.0, "标题", mode, anchor="ra")
    d.rectangle([mm(2), mm(5.4), mm(W_MM - 2), mm(5.4) + 3], fill=0)
    y = 7.2
    avail = 56.0
    for field, val in [("科室", MAX["dept"]), ("名称", MAX["name"]),
                       ("型号", MAX["model"]), ("入账日期", MAX["date"])]:
        draw_text(d, (2.0, y), f"{field}：{val}", 2.45, avail, field, mode)
        y += 4.9
    d.rectangle([mm(2), mm(25.6), mm(38.0), mm(25.6) + 3], fill=0)
    draw_text(d, (2.0, 26.5), "财政编号", 1.85, 34.0, "编号标签", mode)
    draw_text(d, (2.0, 28.3), MAX["cz"], 3.7, 34.0, "财政编号", mode)
    draw_qr(d, W_MM - 2 - 15.0, H_MM - 2 - 15.0, 15.0, MAX["cz"])
    return img


if __name__ == "__main__":
    made = []
    for mode in ("hard", "clip"):
        for key, fn in (("B", label_b), ("C", label_c)):
            LOG.clear()
            im = fn(mode)
            p = os.path.join(OUT, f"limit_{key}_{mode}.png")
            im.save(p, dpi=(DPI, DPI))
            made.append((mode, key, im))
            print(f"\n===== {key} 稿 / {mode} 策略 =====")
            for f, o, r, need, av, st in LOG:
                print(f"  {f:6s} 原{o}mm -> {r}mm | 需{need:6.2f}mm 可用{av:5.2f}mm | {st}")

    # 四联对比（上行 hard，下行 clip）
    gap, pad, cap = 22, 36, 34
    cw = W * 2 + gap + pad * 2
    chh = (H + cap) * 2 + pad * 2
    sheet = Image.new("L", (cw, chh), 255)
    ds = ImageDraw.Draw(sheet)
    fl = font(2.6)
    for i, (mode, key, im) in enumerate(made):
        row, col = (0 if mode == "hard" else 1), (0 if key == "B" else 1)
        x = pad + col * (W + gap)
        y = pad + row * (H + cap)
        sheet.paste(im, (x, y))
        ds.rectangle([x - 1, y - 1, x + W, y + H], outline=180)
        ds.text((x, y + H + 8), f"{key} 稿 · {'强行缩字号' if mode=='hard' else '截断省略'}", font=fl, fill=0)
    sp = os.path.join(OUT, "limit_compare.png")
    sheet.save(sp, dpi=(DPI, DPI))
    print("\n对比图 ->", sp, sheet.size)
