# -*- coding: utf-8 -*-
"""渲染说明书用的标签成品图（使用脱敏台账第一行）。

用法：D:\\Python313\\python.exe scripts/render_label_sample.py
产物：docs/images/label_sample.png
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))

from label_renderer import LabelRenderer, read_any_sheet   # noqa: E402

SRC = os.path.join(ROOT, "out", "_masked", "演示台账.xlsx")
OUT = os.path.join(ROOT, "docs", "images", "label_sample.png")


def main() -> None:
    rows, meta = read_any_sheet(SRC)
    print("rows:", len(rows), "meta:", {k: meta[k] for k in ("sheet", "header_row") if k in meta})
    it = rows[0]
    print("sample:", it["cz"], it["zc"], it["name"], it["model"], it["date"])

    r = LabelRenderer(dpi=300)
    img = r.render(it)
    img.save(OUT)
    print("saved:", OUT, img.size)


if __name__ == "__main__":
    main()
