# -*- coding: utf-8 -*-
"""加严验证：全量 1254 张反解 + 模拟拍摄场景（放大/模糊/低分辨率）可读性"""
import io, re, zipfile, json
from pathlib import Path
from PIL import Image, ImageFilter
from openpyxl import load_workbook
import zxingcpp

OUT = Path(r"C:\Users\ASUS\WorkBuddy\2026-12-08-12-09-08\out\信息资产（新）xlsx(1).xlsx")
ws = load_workbook(OUT)["Sheet1"]

codes = {}
for r in range(2, ws.max_row + 1):
    v = ws.cell(row=r, column=5).value
    if v is not None and str(v).strip():
        codes[r] = str(v).strip()

z = zipfile.ZipFile(OUT)
dxml = z.read("xl/drawings/drawing1.xml").decode("utf-8")
rxml = z.read("xl/drawings/_rels/drawing1.xml.rels").decode("utf-8")
rid2media = {rid: tgt.lstrip("/").replace("../", "")
             for tgt, rid in re.findall(r'Target="([^"]*media/[^"]+)"[^>]*Id="(rId\d+)"', rxml)}

row2media = {}
for a in re.findall(r'<oneCellAnchor>(.*?)</oneCellAnchor>', dxml, re.S):
    mr = re.search(r'<from>\s*<col>(\d+)</col>\s*<colOff>\d+</colOff>\s*<row>(\d+)</row>', a, re.S)
    mi = re.search(r'r:embed="(rId\d+)"', a)
    if mr and mi:
        row2media[int(mr.group(2)) + 1] = rid2media[mi.group(1)]

# 1) 全量反解
fail = []
for r, media in sorted(row2media.items()):
    im = Image.open(io.BytesIO(z.read(media))).convert("L")
    res = zxingcpp.read_barcodes(im)
    got = res[0].text.strip() if res else None
    if got != codes.get(r):
        fail.append((r, got, codes.get(r)))
print(f"[全量反解] 共 {len(row2media)} 张，失败 {len(fail)} 张", fail[:5])

# 2) 模拟拍摄：放大到 240px 加轻微模糊 + JPEG 有损，再解码
cam_fail = []
sample_rows = sorted(row2media)[::23]  # 约 55 张
for r in sample_rows:
    im = Image.open(io.BytesIO(z.read(row2media[r]))).convert("L")
    cap = im.resize((240, 240), Image.BICUBIC).filter(ImageFilter.GaussianBlur(1.1))
    buf = io.BytesIO(); cap.convert("RGB").save(buf, "JPEG", quality=55)
    got = None
    res = zxingcpp.read_barcodes(Image.open(io.BytesIO(buf.getvalue())))
    if res:
        got = res[0].text.strip()
    if got != codes.get(r):
        cam_fail.append((r, got, codes.get(r)))
print(f"[模拟拍摄] 抽样 {len(sample_rows)} 张，失败 {len(cam_fail)} 张", cam_fail[:5])

# 3) 小尺寸下每模块像素数统计
sizes = {}
for r in list(row2media)[:200]:
    im = Image.open(io.BytesIO(z.read(row2media[r])))
    sizes[im.size[0]] = sizes.get(im.size[0], 0) + 1
print("[图片尺寸分布]", sizes)

result = {"full_decode_fail": len(fail), "full_decode_total": len(row2media),
          "camera_sim_fail": len(cam_fail), "camera_sim_total": len(sample_rows),
          "sizes": sizes}
Path(r"C:\Users\ASUS\WorkBuddy\2026-12-08-12-09-08\out\strict_report.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(result, ensure_ascii=False))
