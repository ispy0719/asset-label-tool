# -*- coding: utf-8 -*-
"""把 C 稿 v4 的 6 张样品按 203dpi 原生渲染，验证后以 ZPL 原始指令发送到 DASCOM DL-210Z。

原生 203dpi 渲染：直接让 sample_v4 以打印机实际分辨率出图（480x320 dots），
不做 300->203 降采样，避免细笔画与二维码模块边缘被插值糊掉。

用法：
  python print_v4.py --render      只渲染+验证，不打印
  python print_v4.py --print 1     试打第 1 张
  python print_v4.py --print all   打全部 6 张（逐张发送，每张确认进机后再发下一张）
"""
import os, sys, time, ctypes
from ctypes import wintypes
from PIL import Image, ImageFilter
import zxingcpp

SCRIPTS = r"C:\Users\ASUS\WorkBuddy\2026-12-08-12-09-08\scripts"
OUT = r"C:\Users\ASUS\WorkBuddy\2026-12-08-12-09-08\out\labels"
PRN_DIR = os.path.join(OUT, "zpl_v4")
os.makedirs(PRN_DIR, exist_ok=True)
sys.path.insert(0, SCRIPTS)

PRINTER = "DASCOM DL-210Z"
DPI = 203
W_DOT = int(round(60 / 25.4 * DPI))   # 480
H_DOT = int(round(40 / 25.4 * DPI))   # 320


def native_render():
    """让 sample_v4 以 203dpi 原生分辨率出图"""
    import sample_v4 as S
    S.DPI = DPI
    S.W = W_DOT
    S.H = H_DOT
    rows = S.load_rows()
    picks = [
        ("① 24位财政编号", max(rows, key=lambda x: len(x["cz"]))),
        ("② 型号最长", max(rows, key=lambda x: S.dw(x["model"]))),
        ("③ 名称最长", max(rows, key=lambda x: S.dw(x["name"]))),
        ("④ 科室+地点最长", max(rows, key=lambda x: S.dw(x["dept"]))),
        ("⑤ 典型12位码", [x for x in rows if len(x["cz"]) == 12][100]),
        # 资产编号最长（排除第2行，避免与①重复成两张一样的标签）
        ("⑥ 资产编号最长", max((x for x in rows if x["row"] != 2),
                            key=lambda x: len(x["zc"]))),
    ]
    items = []
    for i, (title, it) in enumerate(picks, 1):
        im = S.label(it)
        assert im.size == (W_DOT, H_DOT), f"尺寸异常 {im.size}"
        bw = im.point(lambda v: 0 if v < 128 else 255).convert("1")
        bw.save(os.path.join(PRN_DIR, f"v4_{i}_203.png"), dpi=(DPI, DPI))
        items.append({"i": i, "title": title, "row": it["row"], "bw": bw,
                      "cz": it["cz"], "zc": it["zc"],
                      "expect": S.qr_payload(it)})
    return items


def verify(it):
    """三重校验：原始位图解码 / 打印劣化模拟解码 / 内容逐字段比对"""
    bw = it["bw"].convert("L")
    r1 = zxingcpp.read_barcodes(bw)
    # 模拟热敏点扩散：轻微模糊后重新二值化
    deg = bw.filter(ImageFilter.GaussianBlur(0.7)).point(lambda v: 0 if v < 150 else 255)
    r2 = zxingcpp.read_barcodes(deg)
    t1 = r1[0].text if r1 else None
    t2 = r2[0].text if r2 else None
    exp = it["expect"]
    return {
        "raw": t1, "degraded": t2,
        "ok_raw": t1 == exp,
        "ok_degraded": t2 == exp,
        "fields": sum(1 for k in ("医院", "科室", "名称", "型号", "入账日期", "财政编号", "资产编号")
                      if f"{k}：" in (t1 or "")),
    }


def to_zpl(bw, darkness=16, speed=3):
    """PIL 1-bit 图 -> ZPL ^GFA 位图指令（黑点=1）"""
    w, h = bw.size
    bpr = (w + 7) // 8
    raw = bw.tobytes()
    inv = bytes(b ^ 0xFF for b in raw)
    total = bpr * h
    return (f"^XA\n"
            f"^PW{w}\n"
            f"^LL{h}\n"
            f"^LH0,0\n"
            f"^MD{darkness}\n"          # 打印浓度（二维码密，加浓更实）
            f"^PR{speed}\n"             # 速度 3ips，慢打更清晰
            f"^MNA\n"                   # 自动测纸（间隙标签）
            f"^FO0,0^GFA,{total},{total},{bpr},{inv.hex().upper()}\n"
            f"^XZ\n"), total, bpr


class DOC_INFO_1(ctypes.Structure):
    _fields_ = [("pDocName", wintypes.LPWSTR),
                ("pOutputFile", wintypes.LPWSTR),
                ("pDatatype", wintypes.LPWSTR)]


def send_raw(printer, data: bytes, doc="资产标签"):
    sp = ctypes.WinDLL("winspool.drv")
    sp.OpenPrinterW.argtypes = [wintypes.LPWSTR, ctypes.POINTER(wintypes.HANDLE), ctypes.c_void_p]
    sp.StartDocPrinterW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(DOC_INFO_1)]
    sp.StartPagePrinter.argtypes = [wintypes.HANDLE]
    sp.WritePrinter.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                ctypes.POINTER(wintypes.DWORD)]
    sp.EndPagePrinter.argtypes = [wintypes.HANDLE]
    sp.EndDocPrinter.argtypes = [wintypes.HANDLE]
    sp.ClosePrinter.argtypes = [wintypes.HANDLE]

    h = wintypes.HANDLE()
    if not sp.OpenPrinterW(printer, ctypes.byref(h), None):
        raise OSError(f"无法打开打印机 {printer}")
    try:
        di = DOC_INFO_1(doc, None, "RAW")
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


if __name__ == "__main__":
    print(f"打印机 {PRINTER} | {DPI}dpi | 标签 {W_DOT}x{H_DOT} dots = 60.0x40.0mm")
    print("原生 203dpi 渲染中...\n")
    items = native_render()

    bad = []
    for it in items:
        v = verify(it)
        flag = "OK" if (v["ok_raw"] and v["ok_degraded"]) else "FAIL"
        if flag == "FAIL":
            bad.append(it)
        print(f"  第{it['i']}张 {it['title']:12s} 第{it['row']:>5}行")
        print(f"     财政 {it['cz']} / 资产 {it['zc']}")
        print(f"     二维码 原始:{'OK' if v['ok_raw'] else 'FAIL'} "
              f"劣化模拟:{'OK' if v['ok_degraded'] else 'FAIL'} "
              f"字段 {v['fields']}/7 -> {flag}")
        zpl, total, bpr = to_zpl(it["bw"])
        it["zpl"] = zpl
        with open(os.path.join(PRN_DIR, f"label_{it['i']}.zpl"), "w", encoding="ascii") as f:
            f.write(zpl)
        print(f"     图形 {total} 字节 {bpr}/行 | ZPL {len(zpl)} 字符")

    print()
    if bad:
        print(f"有 {len(bad)} 张未通过验证，已中止，不发送打印。")
        sys.exit(2)
    print(f"全部 {len(items)} 张验证通过。")

    args = sys.argv[1:]
    if "--print" not in args:
        print("仅渲染完成（加 --print 1 或 --print all 才会真打）")
        sys.exit(0)

    which = args[args.index("--print") + 1]
    targets = items if which == "all" else [x for x in items if x["i"] == int(which)]
    for it in targets:
        n = send_raw(PRINTER, it["zpl"].encode("ascii"), f"标签-{it['i']}")
        print(f"已发送第{it['i']}张（{it['cz']}），{n} 字节")
        if len(targets) > 1:
            time.sleep(2.5)
    print("\n全部发送完毕。")
