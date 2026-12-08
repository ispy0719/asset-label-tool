# -*- coding: utf-8 -*-
"""把 C 稿标签以 203dpi 位图 + ZPL 原始指令发送到 DASCOM DL-210Z。
用法：
  python print_labels.py --render        # 只生成 203dpi 位图并验证二维码，不打印
  python print_labels.py --print 1       # 试打第 1 张
  python print_labels.py --print all     # 打全部 6 张
"""
import os, sys, ctypes, struct
from ctypes import wintypes
from PIL import Image
import zxingcpp

OUT = r"C:\Users\ASUS\WorkBuddy\2026-12-08-12-09-08\out\labels"
PRN_DIR = os.path.join(OUT, "zpl")
os.makedirs(PRN_DIR, exist_ok=True)

PRINTER = "DASCOM DL-210Z"
DPI = 203
W_DOT = int(round(60 / 25.4 * DPI))   # 479
H_DOT = int(round(40 / 25.4 * DPI))   # 320


def to_bitmap(src):
    """300dpi 原图 -> 203dpi 单色位图（尺寸精确到点）"""
    im = Image.open(src).convert("L")
    im = im.resize((W_DOT, H_DOT), Image.LANCZOS)
    # 阈值二值化：128 为界，保证二维码模块与细线不丢
    bw = im.point(lambda v: 0 if v < 128 else 255).convert("1")
    return bw


def verify(bw, expect):
    """反解二值后的二维码，确认打印前可读"""
    r = zxingcpp.read_barcodes(bw.convert("L"))
    got = r[0].text if r else None
    return got, (got == expect)


def to_zpl(bw):
    """PIL 1-bit 图 -> ZPL ^GFA 图形指令；黑点=1"""
    w, h = bw.size
    bpr = (w + 7) // 8              # 每行字节数
    raw = bw.tobytes()              # 每字节 8 像素，MSB 在前；255(白) -> bit0
    # 反转：ZPL 中 1 表示打印
    inv = bytes(b ^ 0xFF for b in raw)
    total = bpr * h
    hexdata = inv.hex().upper()
    zpl = (f"^XA\n"
           f"^PW{w}\n"
           f"^LL{h}\n"
           f"^LH0,0\n"
           f"^MNA\n"                       # 自动测纸（间隙标签）
           f"^FO0,0^GFA,{total},{total},{bpr},{hexdata}\n"
           f"^XZ\n")
    return zpl, total, bpr


# ---------- Windows RAW 打印 ----------
class DOC_INFO_1(ctypes.Structure):
    _fields_ = [("pDocName", wintypes.LPWSTR),
                ("pOutputFile", wintypes.LPWSTR),
                ("pDatatype", wintypes.LPWSTR)]


def send_raw(printer, data: bytes):
    sp = ctypes.WinDLL("winspool.drv")
    sp.OpenPrinterW.argtypes = [wintypes.LPWSTR, ctypes.POINTER(wintypes.HANDLE),
                                ctypes.c_void_p]
    sp.StartDocPrinterW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                    ctypes.POINTER(DOC_INFO_1)]
    sp.StartPagePrinter.argtypes = [wintypes.HANDLE]
    sp.WritePrinter.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                ctypes.POINTER(wintypes.DWORD)]
    sp.EndPagePrinter.argtypes = [wintypes.HANDLE]
    sp.EndDocPrinter.argtypes = [wintypes.HANDLE]
    sp.ClosePrinter.argtypes = [wintypes.HANDLE]

    h = wintypes.HANDLE()
    if not sp.OpenPrinterW(printer, ctypes.byref(h), None):
        raise OSError(f"无法打开打印机 {printer}，错误码 {ctypes.get_last_error()}")
    try:
        di = DOC_INFO_1("资产标签", None, "RAW")
        if sp.StartDocPrinterW(h, 1, ctypes.byref(di)) == 0:
            raise OSError("StartDocPrinter 失败")
        try:
            sp.StartPagePrinter(h)
            written = wintypes.DWORD()
            buf = ctypes.create_string_buffer(data, len(data))
            ok = sp.WritePrinter(h, buf, len(data), ctypes.byref(written))
            sp.EndPagePrinter(h)
            if not ok:
                raise OSError("WritePrinter 失败")
            return written.value
        finally:
            sp.EndDocPrinter(h)
    finally:
        sp.ClosePrinter(h)


def build_all():
    """生成 6 张的 203dpi 位图 + ZPL，并逐张验证二维码"""
    items = []
    for i in range(1, 7):
        src = os.path.join(OUT, f"wrap_{i}.png")
        if not os.path.exists(src):
            print(f"  第{i}张源图缺失: {src}")
            continue
        bw = to_bitmap(src)
        bw.save(os.path.join(PRN_DIR, f"label_{i}_203.png"), dpi=(DPI, DPI))
        # 期望值：取原图里 6 张的编号
        exp = ["TY2013000017", "TY2017000031", "TY2022000299",
               "310101E78803438225000133", "TY2023000013",
               "310101E78803438219000001"][i - 1]
        got, ok = verify(bw, exp)
        zpl, total, bpr = to_zpl(bw)
        zp = os.path.join(PRN_DIR, f"label_{i}.zpl")
        with open(zp, "w", encoding="ascii") as f:
            f.write(zpl)
        items.append({"i": i, "bw": bw, "zpl": zpl, "exp": exp,
                      "got": got, "ok": ok, "size": (total, bpr),
                      "zpl_bytes": len(zpl)})
        print(f"  第{i}张 {W_DOT}x{H_DOT} | 二维码 {got} {'OK' if ok else '失败!'} "
              f"| 图形 {total} 字节 {bpr}/行 | ZPL {len(zpl)} 字符")
    return items


if __name__ == "__main__":
    print(f"目标打印机: {PRINTER} ({DPI}dpi, 标签 {W_DOT}x{H_DOT} dots = 60x40mm)")
    items = build_all()
    bad = [x for x in items if not x["ok"]]
    if bad:
        print(f"\n有 {len(bad)} 张二维码在 203dpi 下无法反解，已中止，不发送打印。")
        sys.exit(2)

    args = sys.argv[1:]
    if "--print" not in args:
        print("\n仅渲染完成，未发送打印（加 --print 1 或 --print all 才会真打）")
        sys.exit(0)

    which = args[args.index("--print") + 1]
    targets = items if which == "all" else [x for x in items if x["i"] == int(which)]
    for it in targets:
        n = send_raw(PRINTER, it["zpl"].encode("ascii"))
        print(f"已发送第{it['i']}张，{n} 字节")
