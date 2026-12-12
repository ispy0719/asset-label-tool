# -*- mode: python ; coding: utf-8 -*-
"""单文件 exe（免安装）：双击即用，不带安装程序。

构建：
    python -m PyInstaller packaging/label_app_onefile.spec --noconfirm \
        --distpath dist/portable --workpath build/work_onefile

产物：dist/portable/资产标签打印工具_单文件版.exe（约 30MB）

代价：单文件每次启动要把内容解到 %TEMP%\_MEIxxxx 再运行，冷启动比目录版多 1~2 秒，
且解包目录会被杀软重点盯。日常用装安装包，这个版本用于临时借电脑或拷 U 盘。
"""
import os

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
    a.binaries,
    a.datas,
    [],
    name="资产标签打印工具_单文件版",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    icon=os.path.join(APP, "label_icon.ico"),
    version=os.path.join(SPECPATH, "version_info.txt"),
)
