# -*- coding: utf-8 -*-
"""把连续的标签位图写成多页 PDF。

PDF 虚拟打印机不认识 ZPL RAW 数据。这里直接写 PDF 图像页，
逐页压缩，避免一次性把所有 1254 张图放进内存。
"""
from __future__ import annotations

import os
import tempfile
import zlib


def write_label_pdf(images, output_path: str, dpi: int = 300) -> int:
    """把迭代器中的 PIL 图像逐页写入 PDF，返回页数。"""
    page_ids = []
    objects = {}
    next_id = 1
    catalog_id = next_id
    next_id += 1
    pages_id = next_id
    next_id += 1
    page_count = 0

    folder = os.path.dirname(output_path) or "."
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".label-pdf-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(b"%PDF-1.4\n")
            f.write(b"%\xe2\xe3\xcf\xd3\n")

            def write_obj(obj_id, body):
                objects[obj_id] = f.tell()
                f.write(f"{obj_id} 0 obj\n".encode("ascii"))
                f.write(body)
                f.write(b"\nendobj\n")

            for image in images:
                page_count += 1
                if image.mode == "L":
                    page_image = image
                    color_space = "/DeviceGray"
                else:
                    page_image = image.convert("RGB")
                    color_space = "/DeviceRGB"
                width, height = page_image.size
                compressed = zlib.compress(page_image.tobytes(), 6)
                image_id = next_id
                content_id = next_id + 1
                page_id = next_id + 2
                next_id += 3

                image_head = (
                    f"<< /Type /XObject /Subtype /Image /Width {width} "
                    f"/Height {height} /ColorSpace {color_space} "
                    f"/BitsPerComponent 8 /Filter /FlateDecode "
                    f"/Length {len(compressed)} >>\nstream\n"
                ).encode("ascii")
                write_obj(image_id, image_head + compressed + b"\nendstream")

                page_w = width / max(1, dpi) * 72.0
                page_h = height / max(1, dpi) * 72.0
                content = (
                    f"q\n{page_w:.4f} 0 0 {page_h:.4f} 0 0 cm\n"
                    f"/Im0 Do\nQ\n"
                ).encode("ascii")
                write_obj(
                    content_id,
                    f"<< /Length {len(content)} >>\nstream\n".encode("ascii")
                    + content + b"endstream")
                write_obj(
                    page_id,
                    (
                        f"<< /Type /Page /Parent {pages_id} 0 R "
                        f"/MediaBox [0 0 {page_w:.4f} {page_h:.4f}] "
                        f"/Resources << /ProcSet [/PDF /ImageC] "
                        f"/XObject << /Im0 {image_id} 0 R >> >> "
                        f"/Contents {content_id} 0 R >>"
                    ).encode("ascii"))
                page_ids.append(page_id)

            kids = " ".join(f"{pid} 0 R" for pid in page_ids)
            write_obj(
                pages_id,
                f"<< /Type /Pages /Kids [{kids}] /Count {page_count} >>".encode(
                    "ascii"))
            write_obj(
                catalog_id,
                f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii"))

            xref = f.tell()
            f.write(f"xref\n0 {next_id}\n".encode("ascii"))
            f.write(b"0000000000 65535 f \n")
            for obj_id in range(1, next_id):
                f.write(f"{objects[obj_id]:010d} 00000 n \n".encode("ascii"))
            f.write(
                (
                    f"trailer\n<< /Size {next_id} /Root {catalog_id} 0 R >>\n"
                    f"startxref\n{xref}\n%%EOF\n"
                ).encode("ascii"))
        os.replace(tmp, output_path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return page_count
