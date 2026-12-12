# -*- coding: utf-8 -*-
"""生成资产标签打印工具新版使用说明的 HTML 与 PDF。

HTML 是单文件，图片以 data URI 内嵌，便于直接分发。
PDF 使用 Edge Headless 从同一份 HTML 打印，保证两版内容一致。
"""
from __future__ import annotations

import base64
import html
import io
import os
import re
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
import qrcode


ROOT = Path(__file__).resolve().parents[1]
OUT_HTML = ROOT / "output" / "html"
OUT_PDF = ROOT / "output" / "pdf"
OUT_ASSETS = ROOT / "output" / "manual-assets"
HTML_NAME = "资产标签打印工具_使用说明_v1.0.3_新版.html"
PDF_NAME = "资产标签打印工具_使用说明_v1.0.3_新版.pdf"
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
LEGACY_STYLE_COMMIT = "edf3a99"
LEGACY_STYLE_PATH = "docs/资产标签打印工具_使用说明_v1.0.3.html"


def esc(value) -> str:
    return html.escape(str(value or ""), quote=True)


def image_uri(rel_path: str) -> str:
    image = source_image(rel_path)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    data = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{data}"


_ANNOTATED_SEQ = 0
_SANITIZED_SEQ = 0

DEMO_QR_TEXT = "\n".join([
    "PRIMARY_KEY:DEMO-ASSET-0001",
    "医院：上海市黄浦区香山中医医院（演示）",
    "科室：信息科（演示）",
    "名称：演示服务器",
    "型号：DEMO-X100",
    "入账日期：2025-01-01",
    "财政编号：310101E00000000000000001",
    "资产编号：06-00-0-0-00-0000-0001",
])


def _font(size: int, bold: bool = False):
    name = "msyhbd.ttc" if bold else "msyh.ttc"
    path = Path(r"C:\Windows\Fonts") / name
    try:
        return ImageFont.truetype(str(path), size)
    except OSError:
        return ImageFont.load_default()


def _fake_qr(size: int) -> Image.Image:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(DEMO_QR_TEXT)
    qr.make(fit=True)
    image = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    return image.resize((size, size), Image.Resampling.NEAREST)


def _fake_label(width: int, height: int, with_logo: bool = False) -> Image.Image:
    """生成完全使用演示数据的标签，供说明书截图替换。"""
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    scale = min(width / 709, height / 472)
    f_head = _font(max(11, int(15 * scale)), True)
    f_body = _font(max(9, int(13 * scale)))
    f_small = _font(max(8, int(10 * scale)))
    margin = max(10, int(width * 0.025))
    line = max(24, int(31 * scale))
    y = max(12, int(height * 0.045))
    draw.text((margin, y), "上海市黄浦区香山中医医院（演示）",
              font=f_head, fill="#111")
    right = "固定资产"
    bbox = draw.textbbox((0, 0), right, font=f_head)
    draw.text((width - margin - (bbox[2] - bbox[0]), y),
              right, font=f_head, fill="#111")
    y += max(24, int(31 * scale))
    draw.line((margin, y, width - margin, y), fill="#111", width=2)
    y += max(12, int(18 * scale))
    qr_size = min(max(58, int(width * 0.23)),
                  max(58, int(height * 0.38)))
    qr_x = width - margin - qr_size
    text_width = max(40, qr_x - margin - 8)
    body_lines = [
        "科室：信息科（演示）",
        "名称：演示服务器",
        "型号：DEMO-X100",
        "入账日期：2025-01-01",
    ]
    for text in body_lines:
        draw.text((margin, y), text, font=f_body, fill="#111")
        y += line
    y += max(6, int(8 * scale))
    draw.text((margin, y), "财政编号", font=f_small, fill="#111")
    y += max(14, int(16 * scale))
    draw.text((margin, y), "310101E00000000000000001",
              font=f_body, fill="#111")
    y += line
    draw.text((margin, y), "资产编号", font=f_small, fill="#111")
    y += max(14, int(16 * scale))
    draw.text((margin, y), "06-00-0-0-00-0000-0001",
              font=f_body, fill="#1d6fa5")
    qr_y = height - margin - qr_size
    image.paste(_fake_qr(qr_size), (qr_x, qr_y))
    if with_logo:
        logo_size = max(28, int(width * 0.10))
        lx = qr_x - logo_size - max(8, int(10 * scale))
        ly = max(8, int(height * 0.12))
        draw.rounded_rectangle(
            (lx, ly, lx + logo_size, ly + int(logo_size * 0.65)),
            radius=max(4, logo_size // 10), fill="#a8412f")
        draw.ellipse(
            (lx + 5, ly + 5, lx + 12, ly + 12), fill="#f4f1ea")
    return image


STAMP_POSITIONS = {
    "docs/filter-alignment-shots/filter-align-1440x900.png": {
        1: (0.100, 0.030),
        2: (0.385, 0.070),
        3: (0.012, 0.110),
        4: (0.012, 0.173),
        5: (0.655, 0.520),
        6: (0.720, 0.110),
        7: (0.720, 0.940),
    },
    "docs/import-dialog-shots/import-dialog-1160x680-result.png": {
        1: (0.070, 0.072),
        2: (0.040, 0.370),
        3: (0.040, 0.610),
        4: (0.240, 0.720),
        5: (0.940, 0.715),
    },
    "docs/theme-shots/theme_04_filter_config.png": {
        1: (0.320, 0.092),
        2: (0.640, 0.055),
        3: (0.600, 0.298),
        4: (0.600, 0.525),
        5: (0.600, 0.775),
        6: (0.100, 0.580),
    },
    "docs/frozen-shots/frozen_02_main_1440x900_frozen.png": {
        1: (0.150, 0.437),
        2: (0.033, 0.550),
        3: (0.390, 0.840),
        4: (0.590, 0.487),
        5: (0.515, 0.487),
    },
    "docs/header-drag-shots/07-dialog-hospital-style-tab.png": {
        1: (0.170, 0.083),
        2: (0.080, 0.210),
        3: (0.120, 0.550),
        4: (0.770, 0.110),
        5: (0.840, 0.950),
    },
    "docs/header-drag-shots/08-dialog-asset-style-tab.png": {
        1: (0.150, 0.475),
        2: (0.160, 0.535),
        3: (0.130, 0.600),
        4: (0.130, 0.670),
        5: (0.130, 0.780),
        6: (0.890, 0.385),
    },
    "docs/color-picker-shots/01-color-picker-red.png": {
        1: (0.090, 0.110),
        2: (0.090, 0.570),
        3: (0.500, 0.940),
    },
    "docs/color-picker-shots/02-label-preview-blue.png": {
        1: (0.020, 0.020),
        2: (0.035, 0.570),
        3: (0.860, 0.790),
    },
    "docs/theme-shots/logo_auto_place.png": {
        1: (0.070, 0.250),
        2: (0.740, 0.110),
        3: (0.900, 0.480),
        4: (0.780, 0.880),
    },
    "docs/theme-shots/theme_07_layout_audit.png": {
        1: (0.150, 0.110),
        2: (0.650, 0.110),
        3: (0.800, 0.760),
    },
    "docs/print-gate-shots/print_gate_01_batch_confirm.png": {
        1: (0.940, 0.150),
        2: (0.080, 0.370),
        3: (0.680, 0.930),
    },
}


def source_image(rel_path: str) -> Image.Image:
    """返回脱敏后的截图；只在内存和 manual-assets 中保存，不改原截图。"""
    global _SANITIZED_SEQ
    path = ROOT / rel_path
    image = Image.open(path).convert("RGB")
    changed = False
    if rel_path in {
        "docs/header-drag-shots/07-dialog-hospital-style-tab.png",
        "docs/header-drag-shots/08-dialog-asset-style-tab.png",
    }:
        x1, y1, x2, y2 = 770, 176, 1064, 672
        image.paste(_fake_label(x2 - x1, y2 - y1), (x1, y1))
        changed = True
    elif rel_path == "docs/theme-shots/theme_04_filter_config.png":
        draw = ImageDraw.Draw(image)
        draw.rectangle((91, 13, 765, 34), fill="#ffffff")
        draw.text(
            (95, 16),
            "D:/演示目录/filter-config.json",
            font=_font(15),
            fill="#2e2b26",
        )
        changed = True
    elif rel_path == "docs/theme-shots/logo_auto_place.png":
        x1, y1, x2, y2 = 774, 410, 1039, 570
        image.paste(_fake_label(x2 - x1, y2 - y1, with_logo=True), (x1, y1))
        draw = ImageDraw.Draw(image)
        draw.rectangle((29, 204, 525, 242), fill="white", outline="#c6bfb0")
        draw.text((35, 214), "D:/演示目录/logo.png",
                  font=_font(13), fill="#2e2b26")
        draw.rectangle((29, 251, 205, 278), fill="white")
        draw.text((32, 255), "demo-logo.png", font=_font(12), fill="#666")
        changed = True
    elif rel_path == "docs/color-picker-shots/02-label-preview-blue.png":
        image = _fake_label(image.width, image.height)
        changed = True
    if changed:
        OUT_ASSETS.mkdir(parents=True, exist_ok=True)
        _SANITIZED_SEQ += 1
        out = OUT_ASSETS / f"sanitized-source-{_SANITIZED_SEQ:02d}.png"
        image.save(out, optimize=True)
    return image


def annotated_image_uri(rel_path: str,
                        annotations: list[tuple[int, tuple[float, ...]]]) -> str:
    """给截图叠加校准后的圆形编号图章，返回内嵌 data URI。"""
    global _ANNOTATED_SEQ
    image = source_image(rel_path).convert("RGBA")
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    width, height = image.size
    radius = max(9, min(15, int(min(width, height) * 0.017)))
    font_path = Path(r"C:\Windows\Fonts\msyhbd.ttc")
    try:
        font = ImageFont.truetype(
            str(font_path), max(12, int(radius * 1.15)))
    except OSError:
        font = ImageFont.load_default()
    positions = STAMP_POSITIONS.get(rel_path, {})
    for number, (x1, y1, x2, y2) in annotations:
        px, py = positions.get(
            number,
            ((x1 + x2) / 2, (y1 + y2) / 2),
        )
        cx = min(width - radius - 2, max(radius + 2, int(width * px)))
        cy = min(height - radius - 2, max(radius + 2, int(height * py)))
        draw.ellipse(
            (cx - radius + 1, cy - radius + 1,
             cx + radius + 1, cy + radius + 1),
            fill=(0, 0, 0, 70),
        )
        draw.ellipse(
            (cx - radius, cy - radius, cx + radius, cy + radius),
            fill=(171, 48, 31, 238),
            outline=(255, 255, 255, 255),
            width=max(1, radius // 5),
        )
        label = str(number)
        bbox = draw.textbbox((0, 0), label, font=font)
        tx = cx - (bbox[2] - bbox[0]) / 2
        ty = cy - (bbox[3] - bbox[1]) / 2 - bbox[1]
        draw.text((tx, ty), label, fill="white", font=font)
    annotated = Image.alpha_composite(image, overlay).convert("RGB")
    OUT_ASSETS.mkdir(parents=True, exist_ok=True)
    _ANNOTATED_SEQ += 1
    out = OUT_ASSETS / f"annotated-{_ANNOTATED_SEQ:02d}.png"
    annotated.save(out, optimize=True)
    data = base64.b64encode(out.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{data}"


def pic(rel_path: str, caption: str, extra_class: str = "",
        annotations: list[tuple[int, tuple[float, ...]]] | None = None,
        legend: list[tuple[int, str]] | None = None) -> str:
    annotations = annotations or []
    legend = legend or []
    src = (annotated_image_uri(rel_path, annotations)
           if annotations else image_uri(rel_path))
    legend_html = ""
    if legend:
        legend_html = '<div class="shot-legend">' + "".join(
            f'<div><span>{number}</span>{esc(text)}</div>'
            for number, text in legend
        ) + "</div>"
    return (
        f'<figure class="shot {extra_class}{" with-legend" if legend else ""}">'
        f'<img src="{src}" alt="{esc(caption)}">'
        f'<figcaption>{esc(caption)}</figcaption>{legend_html}</figure>'
    )


def table(headers: list[str], rows: list[list[str]],
          compact: bool = False) -> str:
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>"
        for row in rows
    )
    return (
        f'<table class="{"compact" if compact else ""}">'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
    )


def info(title: str, body: str, kind: str = "info") -> str:
    return f'<aside class="callout {kind}"><strong>{esc(title)}</strong>{body}</aside>'


def card(title: str, body: str) -> str:
    return f'<div class="mini-card"><strong>{esc(title)}</strong><p>{body}</p></div>'


def footer(page_no: int) -> str:
    return (
        '<footer class="page-footer">'
        '<span>上海市黄浦区香山中医医院 · 信息科</span>'
        '<span>资产标签打印工具 · 使用说明书 v1.0.3 新版</span>'
        f'<span class="page-no">{page_no:02d}</span>'
        "</footer>"
    )


def page(page_no: int, title: str, section: str, body: str,
         page_class: str = "") -> str:
    return (
        f'<section class="page {page_class}" data-page="{page_no}">'
        f'<header class="page-head"><span>{esc(section)}</span>'
        f'<span>{esc(title)}</span></header>'
        f'<main class="page-body">{body}</main>'
        f"{footer(page_no)}</section>"
    )


def legacy_style_css() -> str:
    """从 GitHub 已提交的参考说明书读取旧版样式。"""
    source = subprocess.check_output(
        [
            "git",
            "-C",
            str(ROOT),
            "show",
            f"{LEGACY_STYLE_COMMIT}:{LEGACY_STYLE_PATH}",
        ],
        text=True,
        encoding="utf-8",
    )
    match = re.search(r"<style>(.*?)</style>", source, re.S)
    if not match:
        raise RuntimeError("参考说明书中未找到样式表")
    return match.group(1)


LEGACY_EXTRA_CSS = r"""
.cover{position:relative;padding-bottom:16pt}
.cover-rule{height:6px;background:#a8412f;margin:-4pt 0 20pt}
.cover-title-row{display:flex;align-items:center;justify-content:space-between;gap:24px}
.cover-title-row h1{color:#1f3a5f;margin-bottom:4pt}
.cover-sub{margin:0;color:#3d4a5c;font-size:15px}
.cover-icon{width:118px;height:118px;object-fit:contain;flex:none}
.cover-meta{margin:18px 0 0;display:grid;grid-template-columns:1fr 1fr;border-top:1px solid #dde2e9;border-left:1px solid #dde2e9}
.cover-meta>div{padding:10px 12px;border-right:1px solid #dde2e9;border-bottom:1px solid #dde2e9}
.cover-meta span{display:block;font-size:12px;color:#6b7787;margin-bottom:3px}
.cover-meta strong{font-size:14px;color:#1c2430}
.cover-intro{margin-top:16px;padding:12px 15px;background:#f4f8fb;border-left:4px solid #2f6f8f}
.cover-note{margin-top:12px;padding:11px 14px;background:#fdf7f0;color:#1c2430;border-left:4px solid #b45309;font-size:13px}
.quick-grid,.change-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:14px 0}
.mini-card{border:1px solid #dde2e9;border-radius:8px;background:#f6f8fa;padding:11px 13px}
.mini-card strong{display:block;color:#1f3a5f;margin-bottom:4px}
.mini-card p{margin:0;color:#3d4a5c;font-size:13px;line-height:1.65}
.callout{margin:12px 0;padding:10px 14px;border-left:4px solid #2f6f8f;background:#f4f8fb;border-radius:0 6px 6px 0;font-size:13.8px}
.callout strong{display:block;margin-bottom:3px;color:#1f3a5f}
.callout.warning{border-color:#b45309;background:#fdf7f0}
.callout.warning strong{color:#8b4307}
.callout.danger{border-color:#b23a2f;background:#fff1ef}
.callout.danger strong{color:#8a251e}
.shot-legend{display:grid;grid-template-columns:1fr 1fr;gap:5px 18px;margin-top:8px;font-size:12.5px;color:#3d4a5c}
.shot-legend div{display:flex;gap:7px;align-items:flex-start}
.shot-legend span{flex:none;display:inline-flex;align-items:center;justify-content:center;width:20px;height:20px;border-radius:50%;background:#1f3a5f;color:#fff;font-weight:700;font-size:11px}
ol.steps{margin-left:22px}
ol.steps li{margin:6px 0}
.two-col{display:grid;grid-template-columns:1fr 1fr;gap:16px;align-items:start}
.panel{padding:12px 14px;border:1px solid #dde2e9;border-radius:8px;background:#f8fafc}
.small{font-size:12.5px;color:#6b7787}
.doc-section{margin-top:28px}
.doc-section>h2{margin-top:28px}
@media(max-width:820px){
  .quick-grid,.change-grid,.two-col,.shot-legend,.cover-meta{grid-template-columns:1fr}
  .cover-title-row{align-items:flex-start}
  .cover-icon{width:82px;height:82px}
}
@media print{
  .cover-rule{margin:-2pt 0 8pt;height:4px}
  .cover-title-row h1{font-size:22pt}
  .cover-sub{font-size:11pt}
  .cover-icon{width:24mm;height:24mm}
  .cover-meta,.quick-grid,.change-grid,.two-col,.shot-legend{grid-template-columns:repeat(2,minmax(0,1fr))!important}
  .cover-meta{margin-top:8pt}
  .cover-meta>div{padding:4pt 6pt}
  .cover-intro,.cover-note{margin-top:6pt;padding:5pt 8pt}
  .quick-grid,.change-grid{gap:6pt;margin:7pt 0}
  .mini-card{padding:6pt 8pt;min-height:0}
  .mini-card p{font-size:9pt;line-height:1.5}
  .callout{padding:6pt 9pt;margin:6pt 0;font-size:9.5pt}
  .shot-legend{gap:2pt 12pt;margin-top:4pt;font-size:8.8pt}
  .shot-legend span{width:14pt;height:14pt;font-size:8pt}
  .doc-section{margin-top:0}
  .doc-section>h2{margin-top:12pt}
  .two-col{gap:8pt}
  .panel{padding:6pt 8pt}
  .cover{page-break-after:auto}
}
"""


def render_legacy_html(document_html: str) -> str:
    """把新版内容装入 GitHub 旧版说明书的网页与打印版式。"""
    section_pattern = re.compile(
        r'<section class="page(?P<classes>[^"]*)" data-page="(?P<num>\d+)">'
        r"(?P<body>.*?)</section>",
        re.S,
    )
    sections = list(section_pattern.finditer(document_html))
    if not sections:
        raise RuntimeError("未找到说明书页面内容")

    cover_body = sections[0].group("body")
    cover_body = re.sub(
        r'<footer class="cover-footer">.*?</footer>',
        "",
        cover_body,
        flags=re.S,
    )
    blocks = [f'<div class="cover">{cover_body}</div>']
    toc = ['<nav class="toc"><h4>目 录</h4>']

    for section in sections[1:]:
        page_no = int(section.group("num"))
        body = section.group("body")
        head = re.search(
            r'<header class="page-head"><span>(.*?)</span>'
            r"<span>(.*?)</span></header>",
            body,
            re.S,
        )
        title = head.group(2) if head else f"第 {page_no} 部分"
        main = re.search(r'<main class="page-body">(.*?)</main>', body, re.S)
        content = main.group(1) if main else body

        content = re.sub(r"<h3(\b[^>]*)>", r"<h4\1>", content)
        content = content.replace("</h3>", "</h4>")
        content = re.sub(r"<h2(\b[^>]*)>", r"<h3\1>", content)
        content = content.replace("</h2>", "</h3>")

        anchor = f"s{page_no}"
        number = page_no - 1
        toc.append(
            f'<a href="#{anchor}">{number} {html.unescape(title)}</a>'
        )
        blocks.append(
            f'<section class="doc-section" id="{anchor}">'
            f'<h2><span class="num">{number}</span>{title}</h2>'
            f"{content}</section>"
        )

    toc.append("</nav>")
    style = legacy_style_css()
    return (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>资产标签打印工具 · 使用说明书 v1.0.3</title>"
        f"<style>{style}\n{LEGACY_EXTRA_CSS}</style></head><body>"
        '<div class="toolbar no-print"><b>资产标签打印工具 · 使用说明书</b>'
        '<span>v1.0.3 新版</span><span class="sp"></span>'
        '<button type="button" onclick="window.print()">打印 / 存为 PDF</button>'
        f'</div><div class="layout">{"".join(toc)}'
        f'<main class="page">{"".join(blocks)}</main></div></body></html>'
    )


def build_html() -> str:
    update_date = datetime.now().strftime("%Y-%m-%d")
    cover = f"""
<section class="page cover" data-page="1">
  <div class="cover-rule"></div>
  <p class="kicker">产品使用说明书</p>
  <div class="cover-title-row">
    <div>
      <h1>资产标签打印工具</h1>
      <p class="cover-sub">任意格式资产表适配 · 标签样式自由编辑 · 动态筛选 · 二维码校验 · 批量打印</p>
    </div>
    <img class="cover-icon" src="{image_uri('docs/icon-redesign/concept-01.png')}" alt="资产标签打印工具图标">
  </div>
  <div class="cover-meta">
    <div><span>版本</span><strong>v1.0.3 · 新版</strong></div>
    <div><span>适用范围</span><strong>固定资产标签制作、补打与盘点</strong></div>
    <div><span>使用单位</span><strong>上海市黄浦区香山中医医院 · 信息科</strong></div>
    <div><span>更新日期</span><strong>{update_date}</strong></div>
  </div>
  <div class="cover-intro"><strong>本版修改目的</strong>
    让系统不再依赖固定表头和固定资产台账格式，可适配任意结构的 Excel/CSV；
    同时加入资产标签样式自由编辑，覆盖表头、字段内容、二维码、Logo、尺寸和位置。
  </div>
  <div class="quick-grid">
    {card("第一次使用", "先阅读第 2 章快速开始，再按第 3 章导入一份测试表。")}
    {card("维护筛选", "阅读第 4 章，理解字段候选池、后台配置和前端动态表单。")}
    {card("调整标签", "阅读第 6-9 章，完成尺寸、模板、字段、二维码和 Logo 设置。")}
    {card("正式打印", "阅读第 10-12 章，先保存模板并通过标签样式全量审核。")}
  </div>
  <div class="cover-note"><b>数据安全</b> 文档截图中的资产编号、科室、名称、型号和二维码内容均为演示数据。
  实际台账只在本机读取，程序不会主动上传资产数据。</div>
  <footer class="cover-footer"><span>内部培训与操作手册</span><span>v1.0.3 新版</span></footer>
</section>
"""

    contents = ""
    contents += page(2, "新版概览与阅读路线", "01 文档说明", f"""
<h2>本版修改目的</h2>
<p>本版重点解决不同来源资产表结构不一致的问题，并把标签从“选择固定模板”升级为“可视自由编辑”。用户可以按实际表头配置筛选，也可以直接调整标签上的每一类内容。</p>
<div class="change-grid">
  {card("任意格式资产表", "不要求固定表头或固定列顺序。上传 Excel/CSV 后解析表头，形成字段候选池，并按字段元数据动态生成筛选栏。")}
  {card("自由编辑标签样式", "在模板编辑器中直接选择表头名称、字段内容、二维码或 Logo，调整字体、字号、颜色、位置、换行和层级。")}
  {card("导入校验", "先确认工作表与表头行，再绑定必填字段、扫描空值和异常类型，问题行可保留或排除。")}
  {card("打印门禁", "所有打印和图片导出都基于当前模板的全量审核结果，只打印合格或人工修改后重新审核通过的行。")}
</div>
<h2>文档结构</h2>
{table(["章节", "内容", "建议读者"], [
  ["第 1 章", "系统组成、角色与主流程", "所有用户"],
  ["第 2-3 章", "快速开始、Excel 导入与校验", "首次使用、换新台账"],
  ["第 4-5 章", "动态筛选配置、筛选操作、数据表", "日常盘点、资产管理员"],
  ["第 6-9 章", "标签模板、字段样式、二维码、Logo", "模板维护人员"],
  ["第 10-13 章", "自动排版、全量审核、问题标签、打印与导出", "正式打印人员"],
  ["第 14-17 章", "典型场景、数据规范、FAQ、快捷键", "所有用户"],
], compact=True)}
<h2>三条必须记住的规则</h2>
{info("先保存模板", "标签尺寸、字段、颜色、二维码和 Logo 修改后，先点「保存模板」。未保存的修改不能用于正式审核和打印。")}
{info("先全量审核", "打印、PDF 和 PNG 都必须基于当前模板、当前单行模板和当前数据行的全量审核结果。模板或数据变化后需要重新审核。", "warning")}
{info("只打印合格子集", "有问题的标签会跳过并提示；人工修改单标签后必须重新审核通过，才允许与合格标签一起打印。", "danger")}
<h2>用途与对象</h2>
<p>本工具面向 Windows 桌面环境，主要供资产管理部门维护人员、资产管理员和临时补打人员使用。普通操作人员只需掌握导入、筛选、预览和打印；模板维护人员还需要理解字段样式、二维码主键和审核规则。</p>
""")

    contents += page(3, "系统组成、安装版本与标准流程", "02 快速开始", f"""
<h2>安装版本选择</h2>
<p>三个版本使用相同的程序功能和数据格式，不需要安装 Python。初次部署优先使用安装包；不能安装软件时使用绿色免安装版；临时借用电脑或通过 U 盘携带时使用单文件版。</p>
{table(["版本", "交付文件", "适用场景", "主要特点"], [
  ["安装包", "资产标签打印工具_v1.0.3_安装包.exe", "医院固定工作站、需要桌面快捷方式和卸载入口", "约 16.5 MB；按向导安装，可创建快捷方式"],
  ["绿色免安装版", "资产标签打印工具_绿色版_v1.0.3.zip", "不能安装软件或需要指定目录直接运行", "约 21.6 MB；解压后运行，不写安装项"],
  ["单文件版", "资产标签打印工具_单文件版.exe", "临时借用电脑、U 盘携带、快速复制", "约 21.4 MB；单个 exe，冷启动比目录版稍慢"],
], compact=True)}
{info("推荐顺序", "固定电脑优先选择安装包；受权限限制时选择绿色免安装版；只在临时电脑上短时间使用时选择单文件版。三个版本不要同时放在同一目录运行。", "info")}
<h2>系统组成</h2>
{table(["组成", "作用", "典型入口"], [
  ["Excel / CSV 台账", "提供资产原始数据和所有可配置筛选字段", "「选择 Excel 文件…」"],
  ["导入校验窗口", "确认工作表、表头和必填字段，扫描问题数据", "选择文件后自动打开"],
  ["动态筛选栏", "按后台字段配置自动生成搜索和筛选控件", "主界面筛选区"],
  ["资产数据表", "显示筛选结果，支持选择、分页、冻结和列宽调整", "主界面左侧"],
  ["标签模板编辑器", "配置尺寸、字段、样式、二维码、Logo 和纸张", "「模板设置…」"],
  ["全量审核", "检查全部行的文字、二维码、Logo 与安全边界", "「标签样式全量审核」"],
  ["打印与导出", "打印选中/全部结果，或生成 PDF、PNG 和问题标签副本", "底部操作区"],
], compact=True)}
<h2>标准流程</h2>
<ol class="steps">
  <li><b>选择台账。</b>选择 .xlsx、.xlsm 或 .csv 文件，不要直接修改原文件。</li>
  <li><b>完成导入校验。</b>核对工作表、表头行和必填字段，决定保留全部行或只导入合格行。</li>
  <li><b>配置筛选字段。</b>首次使用新表时，在「筛选配置…」中把表头字段加入前端筛选栏。</li>
  <li><b>确认标签模板。</b>选择尺寸和模板，配置显示字段、页眉、字段内容和二维码。</li>
  <li><b>保存模板并全量审核。</b>审核完成后查看问题标签列表。</li>
  <li><b>筛出目标资产。</b>使用动态筛选、搜索、拼音首字母和数据表选择功能。</li>
  <li><b>预览并打印。</b>打印选中或全部结果，完成后按需导出 PDF、PNG 和问题标签副本。</li>
</ol>
<h2>角色分工建议</h2>
{table(["角色", "建议权限", "主要工作"], [
  ["模板维护员", "可修改筛选配置和模板", "维护字段、标签尺寸、二维码主键和通用模板"],
  ["资产管理员", "可导入、筛选、审核、打印", "确认数据、处理问题标签、完成批量打印"],
  ["补打人员", "使用已保存模板", "筛选和打印已审核合格的标签"],
], compact=True)}
""")

    contents += page(4, "主界面总览", "03 主界面", f"""
<p>主界面由顶部文件与模板区、左侧动态筛选与资产表、右侧标签预览、底部打印与日志区组成。滚动条默认隐藏，鼠标进入对应区域时才显示。</p>
{pic("docs/filter-alignment-shots/filter-align-1440x900.png", "图 3-1 主界面：动态筛选栏、资产表、标签预览和打印区",
     annotations=[
       (1, (0.00, 0.00, 0.16, 0.07)), (2, (0.13, 0.04, 0.49, 0.09)),
       (3, (0.00, 0.08, 0.50, 0.13)), (4, (0.00, 0.12, 0.50, 0.31)),
       (5, (0.00, 0.38, 0.50, 0.81)), (6, (0.52, 0.06, 0.80, 0.40)),
       (7, (0.52, 0.80, 0.99, 0.98))],
     legend=[(1, "选择文件和当前台账信息"), (2, "标签尺寸、模板与设置入口"),
             (3, "全局搜索与按钮"), (4, "动态筛选字段"),
             (5, "资产数据表"), (6, "标签实时预览"),
             (7, "打印、导出、状态和日志")])}
{table(["区域", "主要功能"], [
  ["顶部文件区", "选择 Excel、显示文件名、台数、工作表、表头行和缺列提醒"],
  ["模板工具区", "选择标签尺寸、当前模板，打开模板设置和全量审核"],
  ["动态筛选区", "搜索、字段筛选、清空、全选、反选、分页和结果计数"],
  ["资产数据表", "显示筛选结果，支持选择、冻结列、拖动列宽和每页条数"],
  ["标签预览", "显示当前选中资产的真实模板效果，可与打印、PDF、PNG 共用快照"],
  ["底部打印区", "选择打印机、二维码校验、打印选中/全部、停止、导出 PNG"],
], compact=True)}
<p class="small">主界面右上角显示医院、科室和版本号。按 F1 可随时打开帮助窗口，查看全部快捷键。</p>
""")

    contents += page(5, "Excel 导入与表头校验", "04 导入与校验", f"""
<h2>选择文件</h2>
<p>点「选择 Excel 文件…」，支持 .xlsx、.xlsm 和 .csv。选择文件后会先打开导入校验窗口，不会直接覆盖当前主界面数据。</p>
<h2>确认工作表、表头行与字段</h2>
<ol class="steps">
  <li>在「工作表」下拉框中选择实际包含台账的工作表。</li>
  <li>在「表头行」填写真正列名所在的行号，或先在预览中点击该行，再点「设为表头」。</li>
  <li>在必填字段区勾选需要检查空值或类型的字段，支持中文、拼音首字母和多选。</li>
  <li>点「开始校验」。未点击前，「继续导入」和「只导入合格数据」保持禁用。</li>
</ol>
{pic("docs/import-dialog-shots/import-dialog-1160x680-result.png", "图 4-1 导入校验结果：问题行分页、每页条数和导出问题数据",
     annotations=[
       (1, (0.01, 0.04, 0.99, 0.31)), (2, (0.01, 0.31, 0.99, 0.50)),
       (3, (0.01, 0.51, 0.62, 0.64)), (4, (0.01, 0.64, 0.99, 0.94)),
       (5, (0.72, 0.56, 0.99, 0.64))],
     legend=[(1, "工作表、表头行和设为表头"),
             (2, "字段搜索与必填字段"),
             (3, "开始校验和导入策略"),
             (4, "问题数据分页与滚动"),
             (5, "导出问题数据")])}
{info("表头与跳过行", "新版把表头行和字段绑定放在导入校验窗口中确认。表尾、合计或说明行会尽量排除在校验数据区外；无法确定的内容仍会保留，避免误删真实数据。", "info")}
""")

    contents += page(6, "导入策略与异常处理", "04 导入与校验", f"""
<h2>校验结果如何阅读</h2>
{table(["列", "说明"], [
  ["Excel 行号", "问题所在的原表真实行号，便于回 Excel 查找"],
  ["字段名", "未通过当前规则的字段"],
  ["当前值", "该单元格的实际值；空值显示为空"],
  ["原因", "例如必填为空、类型异常或与同列多数行不一致"],
], compact=True)}
<h2>两种继续方式</h2>
<div class="two-col">
  <div class="panel"><h3>继续导入，保留全部行</h3><p>问题只作提示，所有可识别的数据行进入主界面。后续可通过筛选和标签审核继续处理。</p></div>
  <div class="panel"><h3>只导入合格数据</h3><p>从本次载入数据中排除校验问题行，再进入筛选、预览和打印。原始 Excel 不会被修改。</p></div>
</div>
<h2>导出问题数据</h2>
<p>点「导出问题数据…」会生成一个 Excel 副本。第一个工作表写明来源、行号和规则，数据工作表只保留问题行，并保留原始行号；未通过的单元格会加浅红底色。</p>
{info("导入失败时", "如果新文件无法读取，主界面会明确提示“当前仍显示上一批数据”，避免把旧表误认为新表。", "warning")}
<h2>字段候选池</h2>
<p>导入成功后，所有 Excel 表头都会进入字段候选池。未被选作筛选项的字段默认隐藏，可在「筛选配置…」中启用。</p>
""")

    contents += page(7, "筛选字段后台配置", "05 动态筛选", f"""
{pic("docs/theme-shots/theme_04_filter_config.png", "图 5-1 筛选配置：字段开关、显示名、控件类型、排序、默认值、必填和选项",
     annotations=[
       (1, (0.00, 0.18, 0.38, 0.88)), (2, (0.41, 0.08, 0.99, 0.94)),
       (3, (0.44, 0.20, 0.95, 0.32)), (4, (0.44, 0.34, 0.95, 0.47)),
       (5, (0.44, 0.49, 0.95, 0.75)), (6, (0.44, 0.72, 0.95, 0.91))],
     legend=[(1, "字段列表和启用状态"), (2, "当前字段编辑区"),
             (3, "显示名和控件类型"), (4, "默认值与选项模式"),
             (5, "必填、模糊匹配与拼音首字母"), (6, "显示位置和上下移动")])}
<p>「筛选配置…」由 JSON Schema 和配置文件驱动。所有写死字段已迁移为默认配置，新 Excel 的表头会自动加入候选池。</p>
{table(["配置项", "作用"], [
  ["显示", "决定字段是否出现在前端筛选栏"],
  ["显示名", "可把 Excel 原始表头改成更短、更清楚的中文名称"],
  ["控件类型", "输入框、下拉单选、下拉多选、日期区间"],
  ["显示位置", "按“第 1 行第 2 位”这种标签设置排序"],
  ["默认值", "打开程序或清空筛选后自动带入的条件"],
  ["必填", "未选择时阻止提交，并显示提示"],
  ["模糊搜索", "允许中文包含、编号和拼音首字母联想"],
  ["选项来源", "全部值、常驻选项或自定义值"],
], compact=True)}
{info("导入字段修改保护", "如果字段来自当前 Excel，修改源列名、类型、默认值或选项前会弹窗确认，防止随手修改导致文件读取失败。", "warning")}
""")

    contents += page(8, "动态筛选与搜索", "05 动态筛选", f"""
<h2>筛选栏布局规则</h2>
<ul>
  <li>输入框优先，其次日期区间、单选、多选，再按表头字数排序。</li>
  <li>同一区域的所有筛选控件保持同宽同高，搜索框除外。</li>
  <li>筛选栏最多显示 3 行，超出时右侧出现自动隐藏滚动条。</li>
  <li>鼠标移入页面才显示滚动条，离开后自动隐藏。</li>
</ul>
<h2>搜索与拼音首字母</h2>
{table(["输入", "可命中"], [
  ["信息科", "包含“信息科”的字段值"],
  ["xxk", "信息科、信息机房等首字母前缀"],
  ["DYJ", "打印机，拼音首字母不区分大小写"],
  ["06-71", "资产编号中包含该片段的值"],
], compact=True)}
<p>搜索结果可多选；候选项标明来源字段。点击搜索框或候选框以外区域会自动收起。</p>
<h2>清空、全选和反选</h2>
<p><b>清空</b>恢复所有筛选默认值；<b>全选结果</b>选中当前筛选结果全部行；<b>反选结果</b>交换选中状态。筛选条件和行选择互不影响。</p>
{info("自动回退", "先选下级字段再修改上级字段时，不再成立的下级值会自动移除，避免筛选结果卡在 0 台。", "info")}
""")

    contents += page(9, "资产数据表", "06 数据表", f"""
{pic("docs/frozen-shots/frozen_02_main_1440x900_frozen.png", "图 6-1 资产数据表支持冻结列、拖宽和跨页选择",
     annotations=[
       (1, (0.00, 0.36, 0.23, 0.44)), (2, (0.00, 0.42, 0.50, 0.55)),
       (3, (0.00, 0.73, 0.50, 0.84)), (4, (0.52, 0.30, 0.70, 0.36)),
       (5, (0.72, 0.30, 0.99, 0.36))],
     legend=[(1, "字段列内的冻结图标"), (2, "按行选择和跨页勾选"),
             (3, "横向滚动和列宽调整"), (4, "每页条数与翻页"),
             (5, "结果数量和当前页信息")])}
<h2>列与选择</h2>
<ul>
  <li>第一列是勾选状态，第二列是结果序号；序号不等于 Excel 原始行号。</li>
  <li>单击选择一行，Ctrl+单击增加/取消，Shift+单击连续选择。</li>
  <li>每页条数可在下拉框调整，支持 50、100、200、500、1000 条。</li>
  <li>列宽可拖动，冻结按钮是 Excel 风格图标，点击后把该列移到左侧冻结区。</li>
</ul>
<h2>在数据表显示字段</h2>
<p>筛选配置中的「数据表列」开关可以为标准字段和自定义 Excel 列增加数据表列。列顺序和冻结状态使用稳定字段键保存，不会因字段显示/隐藏而串位。</p>
{table(["提示", "处理建议"], [
  ["编号重复", "确认是否同一批次共用编号；二维码内容仍按每行生成"],
  ["无财政编号", "允许打印，系统会使用资产编号作为主标识"],
  ["无资产编号", "需要核对，照片索引可能不完整"],
  ["空编号行", "无法生成有效标签，导入时会被识别为问题数据"],
], compact=True)}
""")

    contents += page(10, "标签尺寸与模板体系", "07 标签模板", f"""
<h2>模板属于哪一层</h2>
<p>标签尺寸决定物理纸张，模板决定该尺寸下的字段显示、位置、字体、二维码、Logo 和整页多联方式。一个尺寸可以有多个模板，也可以按科室或资产类型保存默认绑定。</p>
{table(["层级", "可配置内容"], [
  ["标签尺寸", "60×40、70×50、80×50、100×60、A4 多联或自定义宽高"],
  ["页面方向", "纵向、横向"],
  ["DPI", "常见标签机 203dpi；高质量导出可选 300dpi 或更高"],
  ["安全边距", "保证内容不进入打印机偏移或裁切区域"],
  ["纸张多联", "纸张宽高、行数、列数、横向间隙、纵向间隙"],
], compact=True)}
<h2>模板设置入口</h2>
<p>主界面选择「标签尺寸」和「当前模板」后，点「模板设置…」。对于 A4 多联或较大尺寸模板，会打开独立的空白编辑页，包含完整字段和工具。</p>
{info("预览与打印同源", "预览、PNG、PDF 和实际打印使用同一模板数据与渲染器。切换尺寸后先观察预览，再保存模板。", "info")}
<h2>模板版本与默认绑定</h2>
<p>每套模板保存独立名称、版本、更新时间、尺寸和绑定条件。复制当前模板后再修改，可避免覆盖已经在使用的模板。</p>
""")

    contents += page(11, "模板编辑器总览", "07 标签模板", f"""
{pic("docs/header-drag-shots/07-dialog-hospital-style-tab.png", "图 7-1 模板编辑器：左侧配置、右侧实时预览，支持自动隐藏滚动条",
     annotations=[
       (1, (0.00, 0.04, 0.39, 0.09)), (2, (0.00, 0.47, 0.38, 0.90)),
       (3, (0.39, 0.42, 0.69, 0.96)), (4, (0.69, 0.05, 0.99, 0.92)),
       (5, (0.78, 0.94, 0.99, 0.995))],
     legend=[(1, "模板与功能页签"), (2, "标签尺寸、安全边距、DPI 与默认字体"),
             (3, "当前页眉字段和样式"), (4, "实时预览与缩放工具"),
             (5, "保存模板")])}
<h2>页面组成</h2>
{table(["区域", "功能"], [
  ["模板栏", "切换、复制、删除模板"],
  ["页签", "尺寸与页眉、字段与字号、二维码与纸张、二维码内容、Logo、默认绑定"],
  ["实时预览", "显示与打印同源的标签效果，选中元素会出现低透明度遮罩"],
  ["工具栏", "自动排版、框选、撤回、前进、放大、缩小、恢复"],
  ["底部", "保存模板、取消"],
], compact=True)}
<h2>选择元素</h2>
<p>单击文字、二维码或 Logo 即可选中。表头名称和字段内容是独立元素，可分别调整位置和样式。点空白处取消选择；拖动空白区域可框选多个元素。</p>
<p>也可以点击预览工具栏中的「框选」按钮，开启后用鼠标在预览图上拖出矩形。矩形碰到的医院抬头、固定资产标识、表头名称和字段内容会一次性加入多选；再次点击「框选」按钮关闭该模式。</p>
""")

    contents += page(12, "页眉与字段样式", "08 字段与样式", f"""
<h2>医院抬头和固定资产标识</h2>
<p>两个页眉元素支持独立文字、字体、字号、颜色、加粗、X/Y 坐标、鼠标拖动和方向键微调。点击预览中的某个页眉，会切换到对应样式页签。</p>
<p>医院抬头和固定资产标识还可以通过 Ctrl+单击，与表头名称、字段内容组合选中；组合后可以统一修改字体、字号、颜色、加粗，执行自动对齐，或一起拖动和微调位置。</p>
<p>页眉横线和页面竖线也作为独立元素处理：可在预览中直接选中、拖动或按方向键微调；在「页眉横线样式」和「页面竖线样式」中可分别设置显示状态、颜色、线粗、长度及 X/Y 坐标。旧模板未修改横线时会保持原来的自动位置。</p>
{pic("docs/header-drag-shots/08-dialog-asset-style-tab.png", "图 8-1 固定资产标识独立样式与坐标",
     annotations=[
       (1, (0.02, 0.43, 0.36, 0.48)), (2, (0.05, 0.49, 0.37, 0.55)),
       (3, (0.05, 0.55, 0.37, 0.70)), (4, (0.05, 0.70, 0.37, 0.77)),
       (5, (0.05, 0.78, 0.37, 0.91)), (6, (0.62, 0.08, 0.99, 0.79))],
     legend=[(1, "表头名称和字段内容样式页"), (2, "当前元素显示文字"),
             (3, "字体与字号"), (4, "颜色与加粗"),
             (5, "X/Y 坐标"), (6, "选中区域实时预览")])}
<h2>字段样式</h2>
{table(["设置", "说明"], [
  ["显示字段", "控制字段是否出现在标签上"],
  ["表头名称", "例如把“资产名称”改为“名称”"],
  ["字体与字号", "按字段单独覆盖模板默认字体"],
  ["颜色", "点击「选色」使用应用内色板或输入 #RRGGBB"],
  ["加粗", "分别作用于表头或字段内容"],
  ["X/Y 坐标", "毫米单位，可用鼠标或方向键微调"],
  ["宽度与最大行数", "控制内容换行范围和最多显示行数"],
  ["行距", "0 表示自动；多行文字可单独设置"],
  ["手动内容", "只改标签显示，二维码仍读取 Excel 原值"],
], compact=True)}
""")

    contents += page(13, "颜色、拖动与快捷键", "08 字段与样式", f"""
<div class="two-col">
  <div>{pic("docs/color-picker-shots/01-color-picker-red.png", "图 8-2 应用内选色器",
       annotations=[(1, (0.04, 0.11, 0.95, 0.28)),
                    (2, (0.04, 0.48, 0.95, 0.78)),
                    (3, (0.20, 0.86, 0.91, 0.98))],
       legend=[(1, "当前颜色和 HEX/RGB"), (2, "常用颜色色块"),
               (3, "确定与取消")])}</div>
  <div>{pic("docs/color-picker-shots/02-label-preview-blue.png", "图 8-3 字段内容改为蓝色后的真实渲染",
       annotations=[(1, (0.01, 0.02, 0.99, 0.15)),
                    (2, (0.02, 0.72, 0.56, 0.85)),
                    (3, (0.62, 0.42, 0.99, 0.94))],
       legend=[(1, "页眉文字"), (2, "独立字段颜色"),
               (3, "二维码原始数据")])}</div>
</div>
<h2>实时编辑原则</h2>
<ul>
  <li>选择颜色并确认后立即写入当前模板并刷新预览，不需要额外点“应用”。</li>
  <li>输入合法 #RRGGBB 时立即应用；输入不完整时保留上一次有效颜色。</li>
  <li>多选多个元素后可统一修改字体、字号、颜色和加粗，也可自动对齐。</li>
  <li>鼠标拖动用于粗调，方向键和 Ctrl+方向键每次移动 0.2mm。</li>
</ul>
{table(["操作", "效果"], [
  ["单击元素", "单选并切换到对应样式页"],
  ["Ctrl+单击", "增加或取消多选"],
  ["拖动元素", "移动位置"],
  ["方向键", "0.2mm 微调选中元素"],
  ["Ctrl+Z / Ctrl+Y", "撤回 / 前进，最多保留 100 步"],
  ["Ctrl+滚轮", "以选中区域为中心缩放预览"],
], compact=True)}
""")

    contents += page(14, "二维码内容与主键", "09 二维码", f"""
<h2>二维码内容</h2>
<p>默认选择与标签显示字段相同的项目，但二维码读取的始终是 Excel 原始值，不读取标签上的人工修改内容。可自由增加未显示在标签上的 Excel 列，也可取消默认字段。</p>
{table(["项目", "说明"], [
  ["已选字段数", "当前二维码包含多少个非空字段"],
  ["字符数和字节数", "中文按 UTF-8 字节计算，字节越多二维码越密"],
  ["密度等级", "正常、偏高、过高；过高时红色提示"],
  ["明文隐私提示", "所选字段会以明文写入二维码，请确认没有敏感信息"],
  ["扫码内容预览", "显示扫码后的完整文本，便于核对"],
], compact=True)}
<h2>二维码关联主键</h2>
<ul>
  <li>主键用于移动端扫码定位资产，建议选择唯一且非空字段，如资产编号。</li>
  <li>有重复值或空值时不能作为主键；未绑定主键的标签不允许打印。</li>
  <li>中文主键系统会生成稳定 ASCII 名称，并可导出主键映射表，便于外部 App 管理。</li>
  <li>二维码内容可自定义，但主键映射和照片绑定仍以主键字段为准。</li>
</ul>
{info("坏码处理", "打印、PDF 和 PNG 前都会逐张校验二维码。单张坏码只跳过该张并提示，其他合格标签继续；全部坏码时停止输出。", "warning")}
""")

    contents += page(15, "Logo 与排版保护", "10 Logo", f"""
{pic("docs/theme-shots/logo_auto_place.png", "图 10-1 Logo 自动放到空白处，并在预览中可拖动",
     annotations=[
       (1, (0.01, 0.10, 0.42, 0.89)), (2, (0.50, 0.05, 0.99, 0.76)),
       (3, (0.62, 0.23, 0.82, 0.39)), (4, (0.50, 0.80, 0.99, 0.97))],
     legend=[(1, "Logo 文件、位置和大小"), (2, "标签实时预览"),
             (3, "可拖动的 Logo 图层"), (4, "尺寸、DPI 和当前遮罩")])}
<h2>支持格式与默认行为</h2>
<ul>
  <li>支持 JPG、JPEG、PNG。透明 PNG 会保留透明区域。</li>
  <li>插入后默认寻找不压文字和二维码的空白区；空间不足时按比例缩小。</li>
  <li>Logo 显示在最上层，方便鼠标选择、拖动、缩放和微调。</li>
  <li>Logo 位置继承二维码的鼠标拖动、方向键和快捷键操作。</li>
</ul>
<h2>遮挡保护</h2>
{table(["遮挡对象", "系统行为"], [
  ["医院抬头或字段文字", "标记 Logo 遮挡文字，禁止直接打印"],
  ["二维码或二维码保护区", "标记遮挡二维码保护区，必须移动 Logo"],
  ["安全边距外", "超过标签可打印范围时标红提示"],
  ["内容放不下", "提示更换更大尺寸，但允许继续手动编辑试用"],
], compact=True)}
<p>单标签保存不能绕过 Logo 冲突。保存后必须重新审核该标签，冲突消失才允许打印。</p>
""")

    contents += page(16, "自动排版与全量审核", "11 审核", f"""
<h2>自动排版</h2>
<p>导入新表、切换尺寸或改变显示字段后，系统先按当前模板自动生成初版布局。若内容放不下，会提示更换标签尺寸；提示不会阻止你继续手动编辑。</p>
<h2>为什么需要全量审核</h2>
<ul>
  <li>检查全部数据行在标签上是否溢出、遮挡或超出安全边距。</li>
  <li>检查二维码是否真实可解码，以及主键是否唯一、非空。</li>
  <li>检查 Logo 是否压住文字或二维码。</li>
  <li>生成问题标签列表，供逐条查看和单独修改。</li>
</ul>
{info("审核前的必要条件", "模板必须已保存。未保存模板时「标签样式全量审核」不可用；审核期间会锁住会改变输出内容的入口。", "warning")}
<h2>审核期间</h2>
<p>进度条显示已审核数量和问题数量。停止审核会终止线程并作废本轮结果。审核完成后，按钮显示问题数量，可点击进入问题标签列表。</p>
""")

    contents += page(17, "问题标签与单标签修改", "11 审核", f"""
{pic("docs/theme-shots/theme_07_layout_audit.png", "图 11-1 问题标签列表：按原始行号展示，可逐条查看问题区域",
     annotations=[
       (1, (0.00, 0.12, 0.39, 0.84)), (2, (0.39, 0.10, 0.82, 0.84)),
       (3, (0.82, 0.10, 0.99, 0.65))],
     legend=[(1, "问题标签与原始行号"), (2, "问题区域预览"),
             (3, "具体问题原因")])}
<h2>问题标签如何处理</h2>
<ol class="steps">
  <li>点击问题行，右侧或预览窗口显示该标签，并用红色标出具体问题区域。</li>
  <li>选择单独编辑该标签，不修改通用模板。</li>
  <li>完成拖动、换行、字号、颜色或 Logo 调整后，保存单标签模板。</li>
  <li>重新审核该标签。问题消失后，它会进入可打印集合。</li>
</ol>
{info("打印门禁", "未修改且仍有问题的标签不能打印；修改但仍未通过审核的标签也不能打印。审核通过的标签和修改后重新审核通过的标签可以一起批量打印。", "danger")}
<h2>单标签保存范围</h2>
<p>单标签模板只对当前文件和当前 Excel 行生效，原通用模板不变。清除单标签模板后恢复通用模板，并需要重新审核。</p>
""")

    contents += page(18, "打印流程与审核门禁", "12 打印", f"""
{pic("docs/print-gate-shots/print_gate_01_batch_confirm.png", "图 12-1 打印确认：显示请求张数、跳过问题标签、实际打印张数",
     annotations=[
       (1, (0.04, 0.05, 0.97, 0.16)), (2, (0.04, 0.22, 0.97, 0.68)),
       (3, (0.52, 0.85, 0.99, 0.98))],
     legend=[(1, "目标打印机与模板"), (2, "请求、跳过和实际打印数"),
             (3, "确认或取消本次任务")])}
<h2>打印范围</h2>
{table(["按钮", "范围"], [
  ["打印选中", "只打印当前勾选行"],
  ["打印全部结果", "打印当前筛选和搜索后的全部结果，不只是当前页"],
], compact=True)}
<h2>打印门禁</h2>
<ul>
  <li>单张和批量都必须有当前有效的全量审核结果。</li>
  <li>模板、字段、二维码、Logo、单标签模板或数据行发生变化后，旧审核立即失效。</li>
  <li>实际打印使用任务开始时的不可变快照，任务运行中不会混入新模板或新尺寸。</li>
  <li>审核问题标签跳过，二维码坏码标签也跳过；全部标签不可用时整次任务停止。</li>
</ul>
{info("打印期间锁定", "打印、PDF、PNG 和审核任务运行期间，会锁住导入、模板设置、筛选配置和重新审核入口，并保留「停止」按钮。", "warning")}
""")

    contents += page(19, "PDF、PNG 与问题副本", "13 导出", f"""
<h2>Microsoft Print to PDF</h2>
<p>选择该虚拟打印机时，程序直接生成标准 PDF。PDF 使用与打印相同的任务快照和审核门禁，完成后自动打开保存目录并选中文件。</p>
<h2>导出 PNG</h2>
<ul>
  <li>使用当前模板与任务快照渲染，不读取实时模板。</li>
  <li>导出前逐张校验二维码，单张坏码跳过并报告原因。</li>
  <li>同名文件自动增加序号，不覆盖历史图片。</li>
  <li>停止后保留已生成文件，并显示已停止而不是完成。</li>
</ul>
<h2>标签未审核通过副本</h2>
<p>打印或 PDF 成功完成后，若本次有审核问题标签被跳过，会在源文件同目录生成“原文件名 + 标签未审核通过.xlsx”。</p>
{table(["特性", "说明"], [
  ["原格式", "保留工作表、前置说明、列顺序、列宽、行高和主要格式"],
  ["数据范围", "数据工作表只保留本次实际跳过的问题行"],
  ["行号对照", "新增“原始行号对照”，列出 Excel 行号、编号、名称和问题"],
  ["文件名", "同名副本已存在时自动加时间戳或序号，不覆盖旧文件"],
  ["导出失败", "打印/PDF仍保持成功，并弹出专用警告提示副本导出失败"],
], compact=True)}
""")

    contents += page(20, "典型场景", "14 场景", f"""
<h2>场景 A：第一次导入新格式台账</h2>
<ol class="steps">
  <li>选择 Excel，确认工作表和真实表头行。</li>
  <li>绑定必填字段并开始校验。先导出问题数据排查空值和类型异常。</li>
  <li>进入「筛选配置…」，按业务需要启用字段、修改显示名和控件类型。</li>
  <li>保存模板，执行标签样式全量审核，处理问题标签后再打印。</li>
</ol>
<h2>场景 B：给某科室补打 10 台</h2>
<ol class="steps">
  <li>搜索“xxk”或选择“使用部门 = 信息科”。</li>
  <li>在结果中按 Ctrl 选择 10 行，右侧预览切换核对。</li>
  <li>执行或确认该模板已有当前审核，点「打印选中」。</li>
  <li>确认弹框显示请求 10 张、跳过数和实际打印数。</li>
</ol>
<h2>场景 C：生成用于归档的 PDF</h2>
<ol class="steps">
  <li>筛选并全选需要归档的资产。</li>
  <li>选择 Microsoft Print to PDF。</li>
  <li>完成审核门禁确认，选择 PDF 保存路径。</li>
  <li>生成后检查保存目录和同目录下的未审核通过副本。</li>
</ol>
""")

    contents += page(21, "数据表要求与字段别名", "15 数据规范", f"""
<h2>文件与表头</h2>
{table(["项目", "要求"], [
  ["格式", ".xlsx、.xlsm、.csv；CSV 自动尝试 UTF-8 与 GBK"],
  ["编号列", "至少存在财政编号或资产编号之一"],
  ["表头", "位置可配置，不再固定第 1 行；前 15 行可自动扫描"],
  ["列顺序", "任意；多余列进入候选池，不会自动丢失"],
  ["工作表", "可在导入窗口中指定，也可自动识别"],
  ["空编号行", "两列编号都为空时无法生成二维码，导入或审核会提示"],
], compact=True)}
<h2>常见表头别名</h2>
{table(["标准字段", "可识别写法"], [
  ["财政编号", "财政编号、财政编码、财政码、财政"],
  ["资产编号", "资产编号、资产编码、资产码、卡片编号、设备编号"],
  ["资产名称", "资产名称、设备名称、名称、品名"],
  ["使用部门", "使用部门、使用科室、科室、部门"],
  ["存放地点", "存放地点、存放位置、地点、位置"],
  ["规格型号", "规格型号、型号、规格"],
  ["入账日期", "入账日期、购置日期、购入日期、购建日期、日期"],
  ["归属", "归属、资产归属、归属类别、设备归属"],
  ["管理部门", "管理部门、归口部门、归口科室、管理科室"],
  ["使用状况", "使用状况、使用状态、资产状况、资产状态、使用情况"],
], compact=True)}
""")

    contents += page(22, "常见问题", "16 FAQ", f"""
<h2>导入与筛选</h2>
<p><b>导入后列表为空？</b> 先检查是否只导入了合格数据并排除了全部问题行；再点「清空」清除默认筛选。若仍为空，查看导入日志和跳过行数。</p>
<p><b>新表头没有出现在筛选栏？</b> 打开「筛选配置…」，新表头会进入候选池，需要手动启用并设置控件类型。</p>
<p><b>筛选框只有 3 行，后面的在哪里？</b> 将鼠标移入筛选区，右侧会出现竖向滚动条，滚动查看后续字段。</p>
<p><b>为什么搜索结果或候选项消失？</b> 点击搜索框、候选框或其他面板之外区域会自动收起，再点输入框即可恢复。</p>
<h2>模板与二维码</h2>
<p><b>颜色选了但预览不变？</b> 新版使用应用内选色器，确认后立即刷新。请确认选中的是“表头名称”还是“字段内容”，并检查当前遮罩名称。</p>
<p><b>二维码内容可以改吗？</b> 可以。字段自由勾选，但值始终来自 Excel 原始数据；高密度会提示，打印时会实际解码校验。</p>
<p><b>为什么二维码不能打印？</b> 检查是否绑定唯一主键、主键是否为空/重复，并查看二维码解码提示。</p>
<p><b>Logo 遮住文字或二维码怎么办？</b> 移动 Logo 到空白处并重新审核。单标签保存不能绕过遮挡门禁。</p>
<h2>打印与导出</h2>
<p><b>为什么打印按钮提示先全量审核？</b> 当前模板或数据与上次审核不一致。保存模板后重新执行「标签样式全量审核」。</p>
<p><b>为什么只打印了一部分？</b> 问题标签会被跳过。确认框会显示请求、跳过和实际打印数量；被跳过行会进入问题副本。</p>
<p><b>PDF 生成后打不开？</b> 先确认文件大小不是 0，再用 Edge 或 Adobe Reader 打开。若目标目录被占用，重新导出到其他目录。</p>
""")

    contents += page(23, "快捷键与操作表", "17 附录", f"""
<h2>通用快捷键</h2>
{table(["位置", "操作", "效果"], [
  ["任意窗口", "F1", "打开或切换到帮助窗口"],
  ["任意窗口", "Esc", "关闭帮助、筛选配置、候选面板或当前弹窗"],
  ["文本输入框", "Ctrl+A / C / X / V", "全选、复制、剪切、粘贴"],
  ["资产表", "Ctrl+单击", "增加或取消单行选择"],
  ["资产表", "Shift+单击", "连续选择一段资产"],
], compact=True)}
<h2>搜索与候选</h2>
{table(["位置", "操作", "效果"], [
  ["主搜索框", "输入中文或拼音首字母", "实时联想和筛选"],
  ["主搜索框", "↑ / ↓", "在候选中移动"],
  ["主搜索框", "Enter", "应用当前候选"],
  ["主搜索框", "Esc", "收起候选"],
  ["筛选多选面板", "↑ / ↓ / 空格", "移动并勾选当前行"],
], compact=True)}
<h2>模板编辑</h2>
{table(["操作", "效果"], [
  ["单击文字/二维码/Logo", "选中并切换对应样式页"],
  ["Ctrl+单击", "多选元素"],
  ["拖动元素", "鼠标移动位置"],
  ["方向键", "每次微调 0.2mm"],
  ["Ctrl+方向键", "每次微调 0.2mm"],
  ["Ctrl+Z / Ctrl+Y", "连续撤回 / 前进"],
  ["Ctrl+鼠标滚轮", "以选中区域为中心缩放"],
], compact=True)}
""")

    contents += page(24, "技术参数与版本记录", "17 附录", f"""
<h2>技术参数</h2>
{table(["项目", "说明"], [
  ["桌面环境", "Windows，tkinter 桌面应用"],
  ["读取格式", ".xlsx、.xlsm、.csv"],
  ["标签尺寸", "常用预设和自定义毫米尺寸"],
  ["渲染", "预览与打印共用同一模板和渲染器"],
  ["二维码校验", "原图解码 + 热敏劣化模拟解码"],
  ["任务快照", "打印、PDF、PNG 使用不可变模板与行快照"],
  ["配置目录", "%APPDATA%/AssetLabel/ 或源码运行目录"],
  ["帮助入口", "主界面「帮助」或 F1"],
], compact=True)}
<h2>新版包含的主要能力</h2>
<ul>
  <li>动态 Excel 表头解析与字段候选池。</li>
  <li>筛选配置后台与前端动态渲染。</li>
  <li>导入校验、问题数据分页与问题工作簿导出。</li>
  <li>多尺寸、自定义尺寸、纸张方向和整页多联模板。</li>
  <li>医院抬头、固定资产标识、字段内容和二维码独立编辑。</li>
  <li>文字颜色、字体、字号、加粗、换行、行距、拖动和快捷键。</li>
  <li>二维码字段自由配置、主键唯一性校验和明文/密度提示。</li>
  <li>Logo 自动排位、遮挡保护、拖动缩放和单标签覆盖。</li>
  <li>全量审核、问题标签列表、单标签修改与打印门禁。</li>
  <li>打印选中/全部、PDF、PNG 和未审核通过标签副本。</li>
</ul>
<h2>版本记录</h2>
{table(["版本", "说明"], [
  ["v1.0.0", "首版：读表、筛选、预览、ZPL 打印、二维码校验和 PNG"],
  ["v1.0.1", "安装程序快捷方式容错"],
  ["v1.0.2", "标签机构名调整，去掉日期行横线"],
  ["v1.0.3", "归属筛选与入账日期调整；新版继续增加动态筛选、模板编辑、全量审核和问题副本"],
], compact=True)}
<div class="closing">
  <img src="{image_uri('docs/icon-redesign/applied-icon-preview.png')}" alt="新版应用图标">
  <div><strong>资产标签打印工具</strong><p>文档结束。维护新功能前，请先执行标签样式全量审核和真实打印/扫码验收。</p></div>
</div>
""")

    css = """
@font-face { font-family: "ManualCN"; src: local("Microsoft YaHei"); }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body { font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif;
       color: #20242a; background: #d9d5cc; font-size: 9.5pt; line-height: 1.58; }
.page { width: 210mm; height: 297mm; margin: 0 auto; padding: 13mm 15mm 15mm;
        background: #fff; page-break-after: always; position: relative; overflow: hidden; }
.page:last-child { page-break-after: auto; }
.page-head { display:flex; justify-content:space-between; padding-bottom:2.5mm;
             border-bottom:.35mm solid #a8412f; color:#8e3828; font-size:8pt; font-weight:700; }
.page-body { padding-top: 7mm; }
h1 { margin: 0; font-size: 31pt; letter-spacing: 0; line-height:1.2; }
h2 { margin: 5.5mm 0 2.2mm; font-size: 15pt; color:#8e3828; line-height:1.3; }
h3 { margin: 3mm 0 1.2mm; font-size: 10.5pt; color:#2e2b26; }
p { margin: 1.5mm 0 2.3mm; }
ul, ol { margin: 1.5mm 0 3mm; padding-left: 6mm; }
li { margin: 1.1mm 0; }
table { width:100%; border-collapse:collapse; margin:2mm 0 4mm; font-size:8.5pt; line-height:1.42; }
th { background:#2f343b; color:#fff; font-weight:700; text-align:left; padding:1.5mm 1.7mm; }
td { border-bottom:.22mm solid #d9dde2; padding:1.35mm 1.7mm; vertical-align:top; }
tbody tr:nth-child(even) td { background:#f7f6f3; }
table.compact { font-size:8.2pt; }
.page-footer { position:absolute; left:15mm; right:15mm; bottom:6mm;
               display:grid; grid-template-columns:1fr 1.5fr auto; gap:5mm;
               border-top:.22mm solid #d6d2ca; padding-top:2mm; color:#777; font-size:7.2pt; }
.page-no { font-weight:700; color:#a8412f; }
.cover { padding:0; background:linear-gradient(155deg,#fcfbf8 0%,#f4f1ea 72%,#eadfd9 100%); }
.cover-rule { height:7mm; background:#a8412f; }
.kicker { margin:19mm 18mm 4mm; color:#a8412f; font-size:9pt; letter-spacing:.28em; font-weight:700; }
.cover-title-row { margin:0 18mm; display:flex; align-items:center; justify-content:space-between; }
.cover-title-row h1 { font-size:38pt; color:#24272b; }
.cover-sub { margin-top:4mm; color:#5f5a53; font-size:12pt; }
.cover-icon { width:42mm; height:42mm; object-fit:contain; }
.cover-meta { margin:16mm 18mm 0; display:grid; grid-template-columns:1fr 1fr; border-top:.25mm solid #c9c2b6;
              border-left:.25mm solid #c9c2b6; }
.cover-meta div { padding:4mm; border-right:.25mm solid #c9c2b6; border-bottom:.25mm solid #c9c2b6; }
.cover-meta span { display:block; font-size:7.5pt; color:#8b857c; margin-bottom:1mm; }
.cover-meta strong { font-size:10pt; color:#2d3035; }
.cover-intro { margin:8mm 18mm 0; padding:5mm; background:#fff8f4; border-left:1.2mm solid #a8412f; }
.cover-note { margin:7mm 18mm 0; padding:4mm; background:#2f343b; color:#fff; font-size:8.5pt; }
.cover-footer { position:absolute; bottom:10mm; left:18mm; right:18mm; display:flex;
                justify-content:space-between; color:#777; font-size:8pt; }
.quick-grid { margin:8mm 18mm 0; display:grid; grid-template-columns:1fr 1fr; gap:3mm; }
.mini-card { border:.25mm solid #d8d1c5; background:#fffdf9; padding:3.5mm; min-height:22mm; }
.mini-card strong { color:#a8412f; font-size:9.5pt; }
.mini-card p { margin:1.2mm 0 0; font-size:8.2pt; color:#56514a; }
.change-grid { display:grid; grid-template-columns:1fr 1fr; gap:3mm; margin:2mm 0 4mm; }
.callout { margin:3mm 0; padding:3mm 3.5mm; border-left:1mm solid #4c78a8; background:#eef4fa; font-size:8.6pt; }
.callout strong { display:block; margin-bottom:.8mm; color:#264f79; }
.callout.warning { border-color:#d18b23; background:#fff7e6; }
.callout.warning strong { color:#8d5909; }
.callout.danger { border-color:#b23a2f; background:#fff0ed; }
.callout.danger strong { color:#8a251e; }
.shot { margin:3mm 0 4mm; text-align:center; page-break-inside:avoid; }
.shot img { display:block; max-width:100%; max-height:102mm; margin:0 auto; object-fit:contain;
            border:.3mm solid #b9b2a6; box-shadow:0 1.5mm 4mm rgba(45,40,35,.13); }
.shot figcaption { margin-top:1.5mm; color:#6b665e; font-size:7.8pt; }
.shot.with-legend img { max-height:82mm; }
.shot-legend { display:grid; grid-template-columns:1fr 1fr; gap:1.2mm 5mm;
               margin:2mm auto 0; text-align:left; font-size:7.7pt; color:#4e4a44; }
.shot-legend div { display:flex; align-items:flex-start; gap:1.5mm; }
.shot-legend span { flex:0 0 auto; display:inline-flex; width:4.6mm; height:4.6mm;
                    align-items:center; justify-content:center; border-radius:50%;
                    background:#ab301f; color:white; font-weight:700; font-size:7.3pt; }
.steps li { margin:2mm 0; }
.two-col { display:grid; grid-template-columns:1fr 1fr; gap:5mm; align-items:start; }
.panel { padding:3.5mm; border:.25mm solid #d4cec2; background:#faf8f4; }
.small { font-size:8pt; color:#666; }
.closing { margin-top:8mm; display:flex; gap:7mm; align-items:center; padding:5mm;
           background:#f7f4ee; border-top:.7mm solid #a8412f; }
.closing img { width:38mm; }
.closing strong { font-size:15pt; color:#8e3828; }
@page { size:A4; margin:0; }
@media print {
  body { background:#fff; -webkit-print-color-adjust:exact; print-color-adjust:exact; }
  .page { margin:0; }
}
@media screen {
  body { padding:20px 0; }
  .page { box-shadow:0 8px 30px rgba(0,0,0,.16); margin-bottom:24px; }
}
"""
    return render_legacy_html(f"{cover}{contents}")


def main():
    OUT_HTML.mkdir(parents=True, exist_ok=True)
    OUT_PDF.mkdir(parents=True, exist_ok=True)
    html_path = OUT_HTML / HTML_NAME
    pdf_path = OUT_PDF / PDF_NAME
    temp_pdf = OUT_PDF / f"{pdf_path.stem}.tmp.pdf"
    temp_pdf.unlink(missing_ok=True)
    html_path.write_text(build_html(), encoding="utf-8")

    if not EDGE.is_file():
        raise FileNotFoundError(f"Edge not found: {EDGE}")
    with tempfile.TemporaryDirectory(prefix="assetlabel-manual-") as profile:
        cmd = [
            str(EDGE),
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--no-first-run",
            "--disable-extensions",
            "--no-pdf-header-footer",
            "--run-all-compositor-stages-before-draw",
            "--virtual-time-budget=5000",
            f"--user-data-dir={profile}",
            f"--print-to-pdf={temp_pdf}",
            html_path.resolve().as_uri(),
        ]
        subprocess.run(cmd, check=True)
    if not temp_pdf.is_file() or temp_pdf.stat().st_size == 0:
        raise RuntimeError(f"PDF was not created: {temp_pdf}")
    os.replace(temp_pdf, pdf_path)
    if not pdf_path.is_file() or pdf_path.stat().st_size == 0:
        raise RuntimeError(f"PDF was not created: {pdf_path}")
    print(html_path)
    print(pdf_path)


if __name__ == "__main__":
    main()
