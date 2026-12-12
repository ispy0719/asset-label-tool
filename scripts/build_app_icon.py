# -*- coding: utf-8 -*-
"""把已确认的 concept-01 图标方案落成 Windows 应用图标。

源稿（docs/icon-redesign/）：
    concept-01.png        1024 主稿，缩放 16/20/24/40/48/64/128/256
    concept-01-32.png     32 小尺寸光学稿（内部空隙已合并，避免亚像素灰糊）

产物：
    label-app/label_icon.png                   512 透明底正方形
    label-app/label_icon.ico                   16/20/24/32/40/48/64/128/256
    docs/icon-redesign/applied-icon-preview.png  256/64/32/16 实际像素对照

用法：python scripts/build_app_icon.py
"""
from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "docs", "icon-redesign")
APP_DIR = os.path.join(ROOT, "label-app")

MASTER = os.path.join(SRC_DIR, "concept-01.png")          # 1024 主稿
SMALL32 = os.path.join(SRC_DIR, "concept-01-32.png")      # 32 光学稿

PNG_OUT = os.path.join(APP_DIR, "label_icon.png")
ICO_OUT = os.path.join(APP_DIR, "label_icon.ico")
PREVIEW_OUT = os.path.join(SRC_DIR, "applied-icon-preview.png")

ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
SMALL_SIZE = 32          # 该尺寸用光学稿，其余用主稿
PNG_SIZE = 512           # 运行时 iconphoto 用的单张 PNG
PAPER = (251, 249, 244, 255)   # 底板左上角纸色：填平透明像素，缩放时不吸黑边


def _load(path: str) -> Image.Image:
    with Image.open(path) as source:
        return source.convert("RGBA")


def _flatten(image: Image.Image) -> Image.Image:
    """把透明像素的 RGB 铺成纸色：LANCZOS 只从铺平后的彩色图取色。

    直接把带透明黑底的 RGBA 缩小，圆角边缘会吸出一圈黑边；先合成到纸色上，
    再单独缩放 alpha 通道，边缘就只剩「纸色渐隐」，在任何背景上都干净。
    纸色取底板左上角色值，右下圆角处比渐变末端略亮，但只落在半透明
    边缘 1px 上，合成后肉眼不可辨（512 PNG 实测最大偏差 11.9/255）。
    """
    if image.width == 0 or image.height == 0:
        raise ValueError("空图标")
    canvas = Image.new("RGBA", image.size, PAPER)
    return Image.alpha_composite(canvas, image)


def render_frame(master: Image.Image, small32: Image.Image,
                 size: int) -> Image.Image:
    """按目标尺寸出一帧：32 用光学稿，其余从 1024 主稿等比缩小。"""
    if size == SMALL_SIZE:
        source = small32
    elif size > master.width:
        raise ValueError(f"{size}px 超过主稿分辨率")
    else:
        source = master
    color = _flatten(source).resize((size, size), Image.LANCZOS)
    # alpha 必须单独缩放后盖回去，否则 _flatten 的不透明纸色会把圆角填实
    color.putalpha(source.getchannel("A").resize((size, size), Image.LANCZOS))
    return color


def build_frames() -> dict[int, Image.Image]:
    master = _load(MASTER)
    small32 = _load(SMALL32)
    if small32.size != (SMALL_SIZE, SMALL_SIZE):
        raise ValueError(f"32px 光学稿尺寸不对：{small32.size}")
    return {size: render_frame(master, small32, size)
            for size in ICO_SIZES}


def write_png(frames: dict[int, Image.Image]):
    """运行时 PNG：512 透明底正方形，供 Tk iconphoto 使用。"""
    frame = render_frame(_load(MASTER), _load(SMALL32), PNG_SIZE)
    frame.save(PNG_OUT, format="PNG", optimize=True)
    return frame


def write_ico(frames: dict[int, Image.Image]):
    """单个 ICO 内嵌全部尺寸；Pillow 按 exact size 匹配 append_images。

    用 DIB（bitmap_format="bmp"）而不是 PNG 帧：PNG 帧是 Vista 才为 256×256
    引入的扩展，PyInstaller / Inno Setup / 旧资源编辑器读小尺寸 PNG 帧并不可靠。
    DIB 帧体积大约 360KB，换来全链路都能正确读，值得。
    """
    base = frames[max(ICO_SIZES)]
    others = [frames[size] for size in ICO_SIZES if size != max(ICO_SIZES)]
    base.save(ICO_OUT, format="ICO",
              sizes=[(size, size) for size in ICO_SIZES],
              append_images=others, bitmap_format="bmp")


def _label_font(size: int = 13):
    for name in ("msyh.ttc", "simhei.ttf"):
        path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"),
                            "Fonts", name)
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def write_preview(ico_path: str = ICO_OUT):
    """1:1 像素对照图，直接读回 ICO 里的帧，证明交付的就是这些像素。"""
    with Image.open(ico_path) as ico:
        frames = {}
        for size in (256, 64, 32, 16):
            ico.size = (size, size)
            frames[size] = ico.convert("RGBA").copy()

    canvas = Image.new("RGBA", (430, 340), (247, 245, 240, 255))
    draw = ImageDraw.Draw(canvas)
    font = _label_font(13)
    small = _label_font(12)
    draw.text((24, 16), "concept-01 已应用 · ICO 实际帧（1:1 像素）",
              fill=(46, 43, 38, 255), font=font)

    canvas.alpha_composite(frames[256], (24, 52))
    draw.text((24, 314), "256 px（图标主尺寸）", fill=(90, 84, 74, 255), font=small)

    canvas.alpha_composite(frames[64], (300, 52))
    draw.text((300, 120), "64 px", fill=(90, 84, 74, 255), font=small)

    canvas.alpha_composite(frames[32], (300, 146))
    draw.text((300, 182), "32 px（光学稿）", fill=(90, 84, 74, 255), font=small)

    canvas.alpha_composite(frames[16], (300, 210))
    draw.text((300, 230), "16 px（任务栏）", fill=(90, 84, 74, 255), font=small)

    canvas.convert("RGB").save(PREVIEW_OUT, format="PNG", optimize=True)


def main():
    frames = build_frames()
    write_png(frames)
    write_ico(frames)
    write_preview()
    print(f"PNG  {PNG_OUT}")
    print(f"ICO  {ICO_OUT}")
    print(f"预览 {PREVIEW_OUT}")
    print("尺寸 " + " / ".join(str(size) for size in ICO_SIZES))


if __name__ == "__main__":
    main()
