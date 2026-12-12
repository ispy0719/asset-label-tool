# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包脚本：资产标签打印工具（onedir，免 Python 运行环境）。

构建：
    python -m PyInstaller packaging/label_app.spec --noconfirm \
        --distpath dist --workpath build/work

产物：dist/资产标签打印工具/资产标签打印工具.exe
选 onedir 不选 onefile：onefile 每次启动要把 30MB 解到临时目录，冷启动要多等 2 秒，
而这个工具现场盘点时会反复开关。
"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(SPECPATH))
KIT = os.path.join(ROOT, "label-kit")
APP = os.path.join(ROOT, "label-app")

a = Analysis(
    [os.path.join(APP, "app.py")],
    pathex=[KIT, APP],
    binaries=[],
    datas=[(os.path.join(APP, "help-images"), "help-images"),
           (os.path.join(APP, "label_icon.png"), "."),
           (os.path.join(APP, "label_icon.ico"), "."),
           (os.path.join(ROOT, "docs",
                         "资产标签打印工具_使用说明_v1.0.3.html"), "docs"),
           (os.path.join(ROOT, "docs",
                         "资产标签打印工具_使用说明_v1.0.3.pdf"), "docs")],
    hiddenimports=[
                   "app", "filter_config", "filter_engine",
                   "filter_layout", "frozen_tree", "import_check",
                   "import_dialog", "label_audit", "layout_audit_dialog",
                   "pinyin", "template_dialog", "ui_controls",
                   "ui_theme", "ui_tooltip", "label_renderer",
                   "label_template", "pdf_writer", "zpl_printer",
                   "atomic_io",
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "numpy", "pandas", "matplotlib", "scipy", "IPython",
        "pytest", "setuptools", "pip", "test", "unittest",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="资产标签打印工具",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,                      # 桌面工具，不要黑框
    disable_windowed_traceback=False,   # 崩溃时给出提示而不是静默退出
    icon=os.path.join(APP, "label_icon.ico"),
    version=os.path.join(SPECPATH, "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="资产标签打印工具",
)
