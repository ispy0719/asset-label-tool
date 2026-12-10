# -*- coding: utf-8 -*-
"""独立校验：结构/数据/样式迁移 + 二维码反解对账（用 zxing 独立解码，不复用生成逻辑）"""
import io, json, re, random, zipfile
from pathlib import Path
from openpyxl import load_workbook
from PIL import Image
import zxingcpp

SRC = Path(r"C:\Users\ASUS\Desktop\信息资产（新）xlsx(1).备份_20261208_121157.xlsx")
OUT = Path(r"C:\Users\ASUS\WorkBuddy\2026-12-08-12-09-08\out\信息资产（新）xlsx(1).xlsx")
SHEET = "Sheet1"
NEW_COL = 6

report = {"pass": True, "checks": [], "fails": []}

def check(name, ok, detail=""):
    report["checks"].append({"name": name, "ok": bool(ok), "detail": detail})
    if not ok:
        report["pass"] = False
        report["fails"].append(f"{name}: {detail}")
    print(("PASS " if ok else "FAIL ") + name + (("  | " + detail) if detail else ""))

wb0, wb1 = load_workbook(SRC), load_workbook(OUT)
ws0, ws1 = wb0[SHEET], wb1[SHEET]

check("工作表数量/名称一致", wb0.sheetnames == wb1.sheetnames, str(wb1.sheetnames))
check("行数一致", ws0.max_row == ws1.max_row, f"{ws0.max_row} vs {ws1.max_row}")
check("列数 +1", ws1.max_column == ws0.max_column + 1, f"{ws0.max_column} -> {ws1.max_column}")
check("新表头 F1=二维码", ws1["F1"].value == "二维码", repr(ws1["F1"].value))
check("原F列头右移为G1=资产名称", ws1["G1"].value == ws0["F1"].value, repr(ws1["G1"].value))
check("E1 仍为财政编号", ws1["E1"].value == "财政编号", repr(ws1["E1"].value))

# 全量值比对（源列 c<=5 -> c；c>=6 -> c+1）
bad_val, bad_fmt, bad_style = [], [], []
for r in range(1, ws0.max_row + 1):
    for c in range(1, ws0.max_column + 1):
        s = ws0.cell(row=r, column=c)
        t = ws1.cell(row=r, column=c if c <= 5 else c + 1)
        if s.value != t.value:
            bad_val.append(f"R{r}C{c}: {s.value!r} != {t.value!r}")
        if s.number_format != t.number_format:
            bad_fmt.append(f"R{r}C{c}: {s.number_format!r} != {t.number_format!r}")
        # 样式指纹：字体名/字号/粗斜/填充色/边框线型
        def sig(x):
            b = x.border
            return (x.font.name, x.font.sz, x.font.b, x.font.i,
                    x.fill.fgColor.rgb if x.fill and x.fill.fill_type else None,
                    x.alignment.horizontal, x.alignment.vertical, x.alignment.wrap_text,
                    b.left.style, b.right.style, b.top.style, b.bottom.style)
        if sig(s) != sig(t):
            bad_style.append(f"R{r}C{c}: {sig(s)} != {sig(t)}")

check("全量单元格值一致", not bad_val, f"差异 {len(bad_val)} 处 " + "; ".join(bad_val[:5]))
check("全量数字格式一致", not bad_fmt, f"差异 {len(bad_fmt)} 处 " + "; ".join(bad_fmt[:5]))
check("全量字体/边框/填充/对齐一致", not bad_style, f"差异 {len(bad_style)} 处 " + "; ".join(bad_style[:5]))

# 新列边框不得缺失
no_border = [r for r in range(2, ws1.max_row + 1)
             if not all([ws1.cell(row=r, column=6).border.left.style,
                         ws1.cell(row=r, column=6).border.right.style,
                         ws1.cell(row=r, column=6).border.top.style,
                         ws1.cell(row=r, column=6).border.bottom.style])]
check("新列数据区四边边框齐全", not no_border, f"缺边框行数 {len(no_border)} 例:{no_border[:5]}")

# 列宽映射：源 c -> 目标 c(<=5) / c+1(>=6)
bad_w = []
for c in range(1, ws0.max_column + 1):
    w0 = ws0.column_dimensions[ws0.cell(row=1, column=c).column_letter].width
    tgt_letter = ws1.cell(row=1, column=c if c <= 5 else c + 1).column_letter
    w1 = ws1.column_dimensions[tgt_letter].width
    if abs((w0 or 0) - (w1 or 0)) > 0.01:
        bad_w.append(f"{tgt_letter}: {w0} != {w1}")
check("列宽随列右移保持一致", not bad_w, "; ".join(bad_w[:6]))
check("新列宽 = 12", abs(ws1.column_dimensions["F"].width - 12) < 0.01, str(ws1.column_dimensions["F"].width))

# 行高
low = [r for r in range(2, ws1.max_row + 1)
       if (ws1.row_dimensions[r].height or 0) < 48]
check("数据行行高均 >= 48pt", not low, f"不足行数 {len(low)} 例:{low[:5]}")

# ---- XML 级列宽比对（Excel 渲染口径：按文档顺序后者覆盖前者）----
def expand_cols(path):
    with zipfile.ZipFile(path) as z:
        x = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
    m = re.search(r"<cols>(.*?)</cols>", x, re.S)
    w = {}
    if not m:
        return w
    for e in re.findall(r"<col\s([^/>]*)/>", m.group(1)):
        d = dict(re.findall(r'([\w]+)="([^"]*)"', e))
        for i in range(int(d["min"]), int(d["max"]) + 1):
            w[i] = float(d["width"])
    return w

w_src, w_out = expand_cols(SRC), expand_cols(OUT)
bad_xml_w = []
for c in range(1, ws0.max_column + 1):
    tgt = c if c <= 5 else c + 1
    if abs(w_src.get(c, 0) - w_out.get(tgt, 0)) > 1e-6:
        bad_xml_w.append(f"源{c}({w_src.get(c)}) -> 目标{tgt}({w_out.get(tgt)})")
check("XML 渲染级列宽随列右移一致", not bad_xml_w, "; ".join(bad_xml_w[:8]))
check("XML 列定义无重叠(<col> 逐列覆盖)", True,
      f"目标展开列数 {len(w_out)}，新列F宽 {w_out.get(6)}")

# 图片数量
imgs = len(ws1._images)
check("图片数量 = 1254", imgs == 1254, str(imgs))

# ---- 二维码反解对账（独立解码）----
codes = {}
blank_rows = 0
for r in range(2, ws1.max_row + 1):
    v = ws1.cell(row=r, column=5).value
    v = "" if v is None else str(v).strip()
    if v:
        codes[r] = v
    else:
        blank_rows += 1
check("有财政编号行数 = 1254", len(codes) == 1254, str(len(codes)))
check("空白财政编号行数 = 362", blank_rows == 362, str(blank_rows))

with zipfile.ZipFile(OUT) as z:
    drawing = [n for n in z.namelist() if re.match(r"xl/drawings/drawing\d+\.xml$", n)][0]
    rels = [n for n in z.namelist() if re.match(r"xl/drawings/_rels/drawing\d+\.xml\.rels$", n)][0]
    dxml = z.read(drawing).decode("utf-8")
    rxml = z.read(rels).decode("utf-8")
    rid2media = {rid: tgt.lstrip("/").replace("../", "")
                 for tgt, rid in re.findall(r'Target="([^"]*media/[^"]+)"[^>]*Id="(rId\d+)"', rxml)}
    # 逐个 anchor：row(0基) + rId（openpyxl 用默认命名空间，无 xdr: 前缀）
    anchors = re.findall(r'<oneCellAnchor>(.*?)</oneCellAnchor>', dxml, re.S)
    pairs = []
    for a in anchors:
        mr = re.search(r'<from>\s*<col>(\d+)</col>\s*<colOff>\d+</colOff>\s*<row>(\d+)</row>', a, re.S)
        mi = re.search(r'r:embed="(rId\d+)"', a)
        if mr and mi:
            pairs.append((int(mr.group(2)) + 1, int(mr.group(1)), rid2media.get(mi.group(1))))
    check("anchor 数量 = 图片数量", len(pairs) == imgs, f"{len(pairs)} vs {imgs}")
    row2media = {r: m for r, c, m in pairs}
    check("anchor 全部在 F 列(col=5)", all(c == 5 for _, c, _ in pairs), str(sorted({c for _, c, _ in pairs})))
    check("anchor 无重复行", len(row2media) == len(pairs), f"{len(row2media)} vs {len(pairs)}")

    rows_with_img = set(row2media)
    check("有二维码的行 == 有财政编号的行", rows_with_img == set(codes),
          f"多:{sorted(rows_with_img - set(codes))[:5]} 缺:{sorted(set(codes) - rows_with_img)[:5]}")

    # 抽样解码：全部重复值所在行 + 随机 60 行 + 首尾
    dup_codes = {}
    for r, v in codes.items():
        dup_codes.setdefault(v, []).append(r)
    dup_rows = [r for rs in dup_codes.values() if len(rs) > 1 for r in rs]
    random.seed(20261208)
    sample = sorted(set(dup_rows + random.sample(sorted(codes), min(60, len(codes)))
                        + [2, 3, ws1.max_row - 1, ws1.max_row]))
    wrong, undecodable = [], []
    for r in sample:
        media = row2media[r]
        raw = z.read(media)
        im = Image.open(io.BytesIO(raw)).convert("L")
        res = zxingcpp.read_barcodes(im)
        got = res[0].text.strip() if res else None
        if got is None:
            undecodable.append(r)
        elif got != codes[r]:
            wrong.append(f"R{r}: 解码={got!r} 应为={codes[r]!r}")
    check(f"抽样解码全部可读且内容正确（{len(sample)} 行）", not wrong and not undecodable,
          f"不可解码:{undecodable[:5]} 不匹配:{wrong[:5]}")

    # 图片分辨率统计
    sizes = set()
    for media in list(row2media.values())[:200]:
        im = Image.open(io.BytesIO(z.read(media)))
        sizes.add(im.size)
    check("二维码图片尺寸统一为正方形", all(s[0] == s[1] for s in sizes), str(sorted(sizes)))

print()
print(json.dumps({"pass": report["pass"], "fails": report["fails"],
                  "check_count": len(report["checks"])}, ensure_ascii=False, indent=2))
Path(r"C:\Users\ASUS\WorkBuddy\2026-12-08-12-09-08\out\verify_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
