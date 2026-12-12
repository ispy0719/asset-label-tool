# -*- coding: utf-8 -*-
"""应用图标（concept-01）落地的针对性测试。

覆盖：
a) label_icon.png 为 512 透明底正方形，四角透明、内容非空白；
b) label_icon.ico 内含 16/20/24/32/40/48/64/128/256 多尺寸；
c) 32px 帧不是空白，也不是糊成单块；
d) app.apply_app_icon 能挂上 PhotoImage/iconbitmap，图标缺失时安全退化；
e) 打包 spec 仍以 label_icon.ico 作为 exe 图标。

窗口用例全部 withdraw + alpha=0 + 移到屏幕外，不会弹到桌面。
"""
from __future__ import annotations

import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.join(ROOT, "label-app")
sys.path.insert(0, APP_DIR)
sys.path.insert(0, os.path.join(ROOT, "label-kit"))

from PIL import Image  # noqa: E402

PNG_PATH = os.path.join(APP_DIR, "label_icon.png")
ICO_PATH = os.path.join(APP_DIR, "label_icon.ico")
REQUIRED_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def _open_frame(path: str, size: int) -> Image.Image:
    with Image.open(path) as image:
        image.size = (size, size)
        return image.convert("RGBA")


def _luminance_stats(image: Image.Image):
    """只统计不透明像素的亮度分布，空白图会得到极小的标准差。"""
    gray = image.convert("L")
    width, height = gray.size
    values = [gray.getpixel((x, y))
              for y in range(height) for x in range(width)
              if image.getpixel((x, y))[3] > 0]
    if not values:                    # 全透明：交给调用方的断言报「近似空白」
        return 0, 0
    mean = sum(values) / len(values)
    var = sum((v - mean) ** 2 for v in values) / len(values)
    return mean, var ** 0.5


def _strong_edges(image: Image.Image, threshold: int = 20) -> int:
    """相邻像素亮度跳变数：糊成一块的图几乎没有内部边缘。"""
    gray = image.convert("L")
    width, height = gray.size
    count = 0
    for y in range(height):
        for x in range(width - 1):
            if abs(gray.getpixel((x, y)) - gray.getpixel((x + 1, y))) > threshold:
                count += 1
    for y in range(height - 1):
        for x in range(width):
            if abs(gray.getpixel((x, y)) - gray.getpixel((x, y + 1))) > threshold:
                count += 1
    return count


class TestAppIconPng(unittest.TestCase):
    def test_png_is_transparent_square_and_not_blank(self):
        self.assertTrue(os.path.isfile(PNG_PATH), PNG_PATH)
        with Image.open(PNG_PATH) as image:
            self.assertEqual(image.mode, "RGBA")
            width, height = image.size
            self.assertEqual(width, height)
            self.assertGreaterEqual(width, 256)
            self.assertEqual(width, 512)   # 运行时 iconphoto 用 512
            corners = [(0, 0), (width - 1, 0), (0, height - 1),
                       (width - 1, height - 1)]
            alphas = [image.getpixel(point)[3] for point in corners]
            self.assertEqual(alphas, [0, 0, 0, 0])
            self.assertGreater(len(image.getcolors(maxcolors=1 << 20)), 1000)

            _, std = _luminance_stats(image)
            self.assertGreater(std, 20, "PNG 近似空白")
            # 铭牌砖红仍在：右下方向应出现明显的红色分量
            reddish = sum(1 for y in range(0, height, 4) for x in range(0, width, 4)
                          if (lambda p: p[3] > 200 and p[0] > 100
                              and p[0] - p[2] > 60)(image.getpixel((x, y))))
            self.assertGreater(reddish, 100, "没有砖红铭牌像素")


class TestAppIconIco(unittest.TestCase):
    def test_ico_contains_all_required_sizes(self):
        self.assertTrue(os.path.isfile(ICO_PATH), ICO_PATH)
        with Image.open(ICO_PATH) as image:
            sizes = {size for size in image.ico.sizes()}
        missing = [size for size in REQUIRED_SIZES if (size, size) not in sizes]
        self.assertEqual(missing, [], f"ICO 缺少尺寸: {missing}")

    def test_32px_frame_is_legible(self):
        frame = _open_frame(ICO_PATH, 32)
        self.assertEqual(frame.size, (32, 32))
        colors = len(frame.getcolors(maxcolors=1 << 16))
        self.assertGreaterEqual(colors, 40, "32px 帧颜色过少，像空白")
        _, std = _luminance_stats(frame)
        self.assertGreaterEqual(std, 25, "32px 帧对比度太低，糊成单块")
        self.assertGreaterEqual(_strong_edges(frame), 40,
                                "32px 帧缺少内部边缘，糊成单块")
        # 不能是整块实心：圆角处必须仍是透明
        self.assertEqual(frame.getpixel((0, 0))[3], 0)

    def test_16px_frame_is_not_empty(self):
        frame = _open_frame(ICO_PATH, 16)
        _, std = _luminance_stats(frame)
        self.assertGreater(std, 20, "16px 帧近似空白")
        opaque = sum(1 for y in range(16) for x in range(16)
                     if frame.getpixel((x, y))[3] > 0)
        self.assertGreater(opaque, 16 * 16 * 0.8)


class TestApplyAppIcon(unittest.TestCase):
    """真实建一个 Tk 根窗口，但 withdraw + alpha=0，不弹到桌面。"""

    def setUp(self):
        try:
            import tkinter as tk
        except Exception as e:               # pragma: no cover - 无图形环境
            self.skipTest(f"没有 Tk：{e}")
        try:
            self.root = tk.Tk()
        except Exception as e:               # pragma: no cover - 无图形环境
            self.skipTest(f"无法创建 Tk 窗口：{e}")
        self.root.withdraw()
        try:
            self.root.attributes("-alpha", 0.0)
        except Exception:
            pass
        self.root.geometry("200x120+-3000+-3000")

    def tearDown(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    def test_apply_app_icon_sets_photoimage(self):
        import app as label_app
        from PIL import ImageTk

        ref = label_app.apply_app_icon(self.root)
        self.assertIsInstance(ref.photo, ImageTk.PhotoImage)
        self.assertGreater(ref.photo.width(), 0)
        self.assertGreater(ref.photo.height(), 0)
        if os.name == "nt":
            self.assertEqual(ref.via, "ico")
            self.assertEqual(ref.warnings, [])
        else:
            # 非 Windows 没有 iconbitmap，photo 成功即可（会留下一条 ico 警告）
            self.assertEqual(ref.via, "png")
        # 句柄必须由调用方持有；这里确认挂在窗口上后 Tk 仍可用
        self.assertTrue(self.root.winfo_exists())

    def test_apply_app_icon_degrades_when_files_missing(self):
        import app as label_app

        with tempfile.TemporaryDirectory() as tmp:
            png = os.path.join(tmp, "missing.png")
            ico = os.path.join(tmp, "missing.ico")
            ref = label_app.apply_app_icon(self.root, png_path=png, ico_path=ico)
        self.assertIsNone(ref.photo)
        self.assertEqual(ref.via, "")
        self.assertEqual(len(ref.warnings), 2)
        self.assertTrue(any("iconphoto" in w for w in ref.warnings))
        self.assertTrue(any("iconbitmap" in w for w in ref.warnings))
        self.assertTrue(self.root.winfo_exists(), "图标失败不应影响窗口")


class TestPackagingIcon(unittest.TestCase):
    def test_specs_still_use_label_icon_ico(self):
        for name in ("label_app.spec", "label_app_onefile.spec"):
            path = os.path.join(ROOT, "packaging", name)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            match = re.search(r'icon=os\.path\.join\(APP,\s*"([^"]+)"\)', text)
            self.assertIsNotNone(match, f"{name} 里找不到 icon= 配置")
            self.assertEqual(match.group(1), "label_icon.ico")
            self.assertTrue(os.path.isfile(os.path.join(APP_DIR, "label_icon.ico")))

    def test_specs_bundle_both_icon_files_for_runtime(self):
        """冻结后 HERE=sys._MEIPASS，PNG/ICO 都必须随包，否则启动时必然退化。"""
        for name in ("label_app.spec", "label_app_onefile.spec"):
            path = os.path.join(ROOT, "packaging", name)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            for icon in ("label_icon.png", "label_icon.ico"):
                entry = re.search(
                    r'\(os\.path\.join\(APP,\s*"%s"\),\s*"\."\)'
                    % re.escape(icon), text)
                self.assertIsNotNone(entry, f"{name} 的 datas 未打包 {icon}")
                self.assertTrue(os.path.isfile(os.path.join(APP_DIR, icon)))


if __name__ == "__main__":
    unittest.main()
