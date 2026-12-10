# -*- coding: utf-8 -*-
"""60x40mm 固定资产标签：含二维码的三个版式初稿（真尺寸渲染，300dpi）"""
import os
from PIL import Image, ImageDraw, ImageFont
import qrcode

OUT = r"C:\Users\ASUS\WorkBuddy\2026-12-08-12-09-08\out\labels"
os.makedirs(OUT, exist_ok=True)

DPI = 300
W_MM, H_MM = 60.0, 40.0
W = int(round(W_MM / 25.4 * DPI))
H = int(round(H_MM / 25.4 * DPI))

F_BOLD = r"C:\Windows\Fonts\simhei.ttf"
F_REG = r"C:\Windows\Fonts\simhei.ttf"

DATA = {
    "org": "黄浦区中西医结合医院  固定资产",
    "dept": "信息科（培训室）",
    "name": "数字式一体化速印机",
    "model": "理想 ZJE3791",
    "date": "2016-02-15",
    "code": "TY2016000005",
}


def mm(v):
    return v / 25.4 * DPI


def font(size_mm, bold=True):
    return ImageFont.truetype(F_BOLD if bold else F_REG, int(round(mm(size_mm))))


def fit_font(text, size_mm, max_w_mm, bold=True):
    """按宽度自动缩字号，避免溢出"""
    sz = size_mm
    while sz > 1.2:
        f = font(sz, bold)
        if f.getbbox(text)[2] - f.getbbox(text)[0] <= mm(max_w_mm):
            return f, sz
        sz -= 0.05
    return font(sz, bold), sz


def text(d, xy_mm, s, size_mm, max_w_mm=None, bold=True, fill=0, anchor="la"):
    f = font(size_mm, bold)
    if max_w_mm:
        f, size_mm = fit_font(s, size_mm, max_w_mm, bold)
    d.text((mm(xy_mm[0]), mm(xy_mm[1])), s, font=f, fill=fill, anchor=anchor)


def draw_qr(d, x_mm, y_mm, box_mm, data, quiet=2):
    """按整数像素/模块直接绘制（无重采样），返回实际占位 mm"""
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


# ---------------- A：左文右码 ----------------
def variant_a():
    img, d = canvas()
    text(d, (2.0, 1.9), DATA["org"], 2.6, max_w_mm=W_MM - 4)
    d.rectangle([mm(2), mm(6.4), mm(W_MM - 2), mm(6.4) + 3], fill=0)
    lines = [("科室", DATA["dept"]), ("名称", DATA["name"]),
             ("型号", DATA["model"]), ("入账日期", DATA["date"])]
    y = 8.4
    for k, v in lines:
        text(d, (2.0, y), f"{k}：{v}", 2.45, max_w_mm=37.0)
        y += 4.9
    d.rectangle([mm(2), mm(27.4), mm(39.5), mm(27.4) + 3], fill=0)
    text(d, (2.0, 28.3), "资产编号", 1.95, max_w_mm=30)
    text(d, (2.0, 30.2), DATA["code"], 3.8, max_w_mm=37.0)
    draw_qr(d, W_MM - 2 - 17.0, 8.4, 17.0, DATA["code"])
    return img


# ---------------- B：黑底顶栏 + 左码右信息 ----------------
def variant_b():
    img, d = canvas()
    d.rectangle([0, 0, W, mm(6.4)], fill=0)
    text(d, (2.0, 1.6), DATA["org"], 2.5, max_w_mm=W_MM - 4, fill=255)
    draw_qr(d, 2.6, 8.2, 17.0, DATA["code"])
    text(d, (2.6, 26.0), "扫码查询", 1.85, max_w_mm=17.0)
    x, y = 22.4, 8.4
    for k, v in [("科室", DATA["dept"]), ("名称", DATA["name"]),
                 ("型号", DATA["model"]), ("入账日期", DATA["date"])]:
        text(d, (x, y), f"{k}：{v}", 2.45, max_w_mm=W_MM - x - 2)
        y += 4.9
    text(d, (x, 27.5), "资产编号", 1.95, max_w_mm=30)
    text(d, (x, 29.4), DATA["code"], 3.6, max_w_mm=W_MM - x - 2)
    return img


# ---------------- C：信息在上 + 码贴右下角 ----------------
def variant_c():
    img, d = canvas()
    text(d, (2.0, 1.9), "黄浦区中西医结合医院", 2.35, max_w_mm=36)
    text(d, (W_MM - 2, 1.9), "固定资产", 2.35, max_w_mm=15, anchor="ra")
    d.rectangle([mm(2), mm(5.4), mm(W_MM - 2), mm(5.4) + 3], fill=0)
    y = 7.2
    for k, v in [("科室", DATA["dept"]), ("名称", DATA["name"]),
                 ("型号", DATA["model"]), ("入账日期", DATA["date"])]:
        text(d, (2.0, y), f"{k}：{v}", 2.45, max_w_mm=37.5)
        y += 4.9
    d.rectangle([mm(2), mm(25.6), mm(38.0), mm(25.6) + 3], fill=0)
    text(d, (2.0, 26.5), "资产编号", 1.95, max_w_mm=30)
    text(d, (2.0, 28.4), DATA["code"], 3.9, max_w_mm=36.0)
    draw_qr(d, W_MM - 2 - 16.0, H_MM - 2 - 16.0, 16.0, DATA["code"])
    return img


VARIANTS = [("A", "左文右码", variant_a),
            ("B", "顶栏黑带 + 左码右信息", variant_b),
            ("C", "信息在上 + 码贴右下角", variant_c)]

if __name__ == "__main__":
    imgs = []
    for key, name, fn in VARIANTS:
        im = fn()
        p = os.path.join(OUT, f"label_{key}.png")
        im.save(p, dpi=(DPI, DPI))
        # 203dpi 热敏实际打印尺寸
        im2 = im.resize((int(60 / 25.4 * 203), int(40 / 25.4 * 203)), Image.LANCZOS)
        im2.save(os.path.join(OUT, f"label_{key}_203dpi.png"), dpi=(203, 203))
        imgs.append((key, name, im))
        print(f"{key} {name} -> {p}  {im.size}")

    # 三联对比图
    gap, pad = 24, 40
    cw = W * 3 + gap * 2 + pad * 2
    ch = H + pad * 2 + 40
    sheet = Image.new("L", (cw, ch), 255)
    ds = ImageDraw.Draw(sheet)
    fl = font(2.9)
    for i, (key, name, im) in enumerate(imgs):
        x = pad + i * (W + gap)
        sheet.paste(im, (x, pad))
        ds.rectangle([x - 1, pad - 1, x + W, pad + H], outline=200)
        ds.text((x, pad + H + 10), f"{key}. {name}", font=fl, fill=0)
    sp = os.path.join(OUT, "labels_compare.png")
    sheet.save(sp, dpi=(DPI, DPI))
    print("compare ->", sp, sheet.size)
