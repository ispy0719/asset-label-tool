# -*- coding: utf-8 -*-
"""资产标签渲染器 —— 60×40mm 热敏标签，含全信息二维码。

设计规格见同目录 DESIGN.md。
本模块只产出 PIL Image，不涉及打印机，便于嵌进前端/后端/桌面程序。

核心约束（改动前务必读 DESIGN.md 的「硬约束」一节）：
- 二维码承载标签上全部 7 个字段，模块数 33~85，因此边长必须按模块数动态算，
  最小 18.5mm；低于此值在 203dpi 热敏打印后会扫不出来。
- 24 位财政编号单行会缩到 3mm 以下，失去主标识地位，必须拆两行。

用法：
    from label_renderer import LabelRenderer, load_rows
    r = LabelRenderer(dpi=300)              # 屏显/PDF 用 300
    img = r.render(item)                     # item 见 load_rows() 返回结构
    img.save("label.png", dpi=(300, 300))
"""
from __future__ import annotations

import os
import unicodedata
from PIL import Image, ImageDraw, ImageFont
import qrcode

# ---------------------------------------------------------------- 默认值 ----
DEFAULT_FONT = r"C:\Windows\Fonts\simhei.ttf"          # 黑体，笔画实，热敏打印不糊
ORG_DEFAULT = "上海市黄浦区香山中医医院（黄家路院区）"   # 标签机构名（2026-12-09 用户指定带院区）
HOSPITAL_TAG = "固定资产"

# ------------------------------------------------------ 版面常量（毫米）----
W_MM, H_MM = 60.0, 40.0
MARGIN = 2.0                # 安全边距
X0, XR = MARGIN, W_MM - MARGIN          # 2.0 / 58.0
CODE_W = 36.0               # 编号区可用宽度（x 2.0 -> 38.0）

HEADER_SZ = 2.1             # 页眉字号
HEADER_Y = 1.5
RULE_Y = 4.2                # 页眉分隔线
RULE_H = 1.2

BODY = 2.2                  # 正文字号（科室/名称/型号/入账日期）
BODY_TOP = 5.0
STEP_1LINE = 3.4            # 型号单行时的正文行距
STEP_2LINE = 2.9            # 型号折两行时收紧
INDENT = 4.6                # 型号续行缩进（约两字）
MODEL_LINE_H = 3.1          # 型号行高

MID_RULE_Y = 19.6           # 编号区分隔线（已停用，2026-12-09 去掉日期行下方横线）
CZ_LABEL_Y = 20.2
CZ_VALUE_Y = 21.4
CZ_LABEL_SZ = 1.5
CZ_MAX_SZ = 4.0             # 财政编号最大字号（主标识）
CZ_MIN_SZ = 3.2             # 低于此值不缩，改为拆两行
CZ_SPLIT_MIN_SZ = 2.8       # 拆两行后的字号下限
ZC_MAX_SZ = 3.0             # 资产编号字号（次标识，固定小于财政编号）

QR_MIN = 18.5               # 二维码最小边长（见硬约束）
QR_QUIET = 2                # 静区模块数
QR_DOTS_PER_MODULE = 2      # @203dpi 每模块最少打印点数
QR_PAD = 2.0                # 二维码距右下角

LINE_GAP = 0.5              # 编号行间距
ZC_LABEL_GAP = 0.9          # 资产编号小标签相对上一块底部的间距
ZC_VALUE_GAP = 1.2

BREAK_AFTER = set("：（）、，。；/·)）")


# ------------------------------------------------------------ 工具函数 ----
def clean_model(s: str) -> str:
    """去掉型号字段里的「另附：」等引导词（三类变体），保留其余内容与括号。"""
    if not s:
        return ""
    for p in ("另附：", "另附:", "另附 "):
        s = s.replace(p, "")
    return s.replace("另附", "").strip()


def display_width(s: str) -> int:
    """估算显示宽度：全角算 2，半角算 1。用于挑「最长」样张。"""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


# 地点字段里这些写法等于「没有地点」，不能当成真实库房拼进科室
LOC_EMPTY = {"", "无", "/", "-", "—", "－", "／", "未知", "待定"}


def merge_dept(dept: str, loc: str) -> str:
    """使用部门 + 存放地点合并成「科室」：地点已在部门内则不重复。

    地点写「无」/空/斜杠这类占位值时只保留部门，否则会拼成
    「财务科（黄）（无）」这种明显是数据缺陷的样子。
    """
    dept = (dept or "").strip()
    loc = (loc or "").strip()
    if loc in LOC_EMPTY or loc in dept:
        return dept
    return f"{dept}（{loc}）"


def primary_code(it: dict) -> tuple:
    """返回 (主标识文本, 行首标签, 是否存在财政编号)。

    有财政编号时它就是主标识，资产编号排在下面一行；
    分批盘点表里没有财政编号时，资产编号顶到主标识位，不会留一行空白。
    """
    cz = (it.get("cz") or "").strip()
    if cz:
        return cz, "财政编号", True
    return (it.get("zc") or "").strip(), "资产编号", False


# --------------------------------------------------------------- 渲染器 ----
class LabelRenderer:
    def __init__(self, dpi: int = 300, org: str = ORG_DEFAULT,
                 font_path: str = DEFAULT_FONT):
        self.dpi = dpi
        self.org = org
        self.font_path = font_path
        self.W = int(round(W_MM / 25.4 * dpi))
        self.H = int(round(H_MM / 25.4 * dpi))

    # -- 单位与字体 --
    def mm(self, v: float) -> float:
        return v / 25.4 * self.dpi

    def font(self, sz_mm: float) -> ImageFont.FreeTypeFont:
        return ImageFont.truetype(self.font_path, max(6, int(round(self.mm(sz_mm)))))

    def wmm(self, s: str, sz_mm: float) -> float:
        b = self.font(sz_mm).getbbox(s)
        return (b[2] - b[0]) / self.dpi * 25.4

    def fit_sz(self, s: str, max_w: float, max_sz: float, min_sz: float) -> float:
        sz = max_sz
        while sz > min_sz and self.wmm(s, sz) > max_w:
            sz -= 0.05
        return round(sz, 2)

    # -- 二维码内容：标签上的全部字段 --
    def qr_payload(self, it: dict) -> str:
        return (f"医院：{self.org}\n"
                f"科室：{it['dept']}\n"
                f"名称：{it['name']}\n"
                f"型号：{it['model']}\n"
                f"入账日期：{it['date']}\n"
                f"财政编号：{it['cz']}\n"
                f"资产编号：{it['zc']}")

    # -- 编号：优先单行，缩太小则拆两行换回大字 --
    def split_code(self, c: str, avail: float, max_sz: float):
        sz = self.fit_sz(c, avail, max_sz, CZ_MIN_SZ)
        if self.wmm(c, sz) <= avail:
            return [c], sz
        h = (len(c) + 1) // 2
        parts = [c[:h], c[h:]]
        widest = max(parts, key=lambda p: self.wmm(p, max_sz))
        sz2 = self.fit_sz(widest, avail, max_sz, CZ_SPLIT_MIN_SZ)
        return parts, sz2

    # -- 折行：优先标点，其次中英交界，避免拆开英文型号 --
    def wrap(self, s: str, sz: float, first_avail: float, rest_avail: float,
             max_lines: int = 2):
        lines, cur, avail = [], "", first_avail
        i = 0

        def is_ascii(c):
            return ord(c) < 128 and c.isalnum()

        while i < len(s):
            ch = s[i]
            if self.wmm(cur + ch, sz) <= avail:
                cur += ch
                i += 1
                continue
            if not cur:
                cur, i = ch, i + 1
            best = None
            for j in range(len(cur) - 1, max(0, len(cur) - 6), -1):
                if cur[j] in BREAK_AFTER:
                    best = j + 1
                    break
            if best is None:
                for j in range(len(cur) - 1, max(0, len(cur) - 6), -1):
                    nxt = cur[j + 1] if j + 1 < len(cur) else ""
                    if nxt and (is_ascii(cur[j]) != is_ascii(nxt)):
                        best = j + 1
                        break
            if best is None:
                j = len(cur)
                while j > 0 and is_ascii(cur[j - 1]):
                    j -= 1
                best = j if j > 0 else len(cur)
            lines.append(cur[:best])
            cur = cur[best:]
            avail = rest_avail
            if len(lines) >= max_lines - 1:
                cur += s[i:]
                break
        if cur:
            lines.append(cur)
        lines = lines[:max_lines]
        overflow = self.wmm(lines[-1], sz) > (first_avail if len(lines) == 1 else rest_avail)
        return lines, overflow

    # -- 二维码：按模块数定尺寸，保证每模块 >= QR_DOTS_PER_MODULE 点 --
    def qr_size_mm(self, text: str) -> tuple:
        q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,
                          border=QR_QUIET)
        q.add_data(text)
        q.make(fit=True)
        n = len(q.get_matrix())
        need = n * QR_DOTS_PER_MODULE / 203 * 25.4
        return max(QR_MIN, need + 0.3), n

    def qr_draw(self, d: ImageDraw.ImageDraw, text: str):
        q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,
                          border=QR_QUIET)
        q.add_data(text)
        q.make(fit=True)
        m = q.get_matrix()
        n = len(m)
        size, _ = self.qr_size_mm(text)
        box = int(round(self.mm(size)))
        mod = max(1, box // n)
        x = self.W - box - int(round(self.mm(QR_PAD)))
        y = self.H - box - int(round(self.mm(QR_PAD)))
        for r in range(n):
            for c in range(n):
                if m[r][c]:
                    d.rectangle([x + c * mod, y + r * mod,
                                 x + (c + 1) * mod - 1, y + (r + 1) * mod - 1],
                                fill=0)
        return size, n, mod

    # -- 主渲染 --
    def render(self, it: dict) -> Image.Image:
        """it 需含键：dept / name / model / date / cz / zc"""
        img = Image.new("L", (self.W, self.H), 255)
        d = ImageDraw.Draw(img)
        mm, wmm, font = self.mm, self.wmm, self.font

        # 页眉
        d.text((mm(X0), mm(HEADER_Y)), self.org, font=font(HEADER_SZ), fill=0)
        d.text((mm(XR), mm(HEADER_Y)), HOSPITAL_TAG, font=font(HEADER_SZ),
               fill=0, anchor="ra")
        d.rectangle([mm(X0), mm(RULE_Y), mm(XR), mm(RULE_Y) + RULE_H], fill=0)

        # 正文
        lines, overflow = self.wrap("型号：" + it["model"], BODY,
                                    XR - X0, XR - X0 - INDENT, 2)
        n = len(lines)
        step = STEP_2LINE if n == 2 else STEP_1LINE
        d.text((mm(X0), mm(BODY_TOP)), f"科室：{it['dept']}", font=font(BODY), fill=0)
        d.text((mm(X0), mm(BODY_TOP + step)), f"名称：{it['name']}",
               font=font(BODY), fill=0)
        y0 = BODY_TOP + 2 * step
        for li, ln in enumerate(lines):
            xx = X0 if li == 0 else X0 + INDENT
            d.text((mm(xx), mm(y0 + li * MODEL_LINE_H)), ln, font=font(BODY), fill=0)
        if overflow:
            # 截断：先把整行盖白到图片右缘，否则超宽字符会残留成重影
            s2 = lines[-1]
            while s2 and wmm(s2 + "…", BODY) > XR - X0 - INDENT:
                s2 = s2[:-1]
            d.rectangle([mm(X0), mm(y0 + (n - 1) * MODEL_LINE_H - 0.6), self.W,
                         mm(y0 + (n - 1) * MODEL_LINE_H + MODEL_LINE_H)], fill=255)
            d.text((mm(X0 + INDENT), mm(y0 + (n - 1) * MODEL_LINE_H)), s2 + "…",
                   font=font(BODY), fill=0)
        d.text((mm(X0), mm(y0 + n * MODEL_LINE_H + 0.2)), f"入账日期：{it['date']}",
               font=font(BODY), fill=0)

        # 编号区（2026-12-09 用户要求：去掉日期行下方的横线，原横线见 MID_RULE_Y）

        # 分批盘点表常常没有财政编号，这时把资产编号提到主标识位，
        # 避免打出一行空白的「财政编号」。
        main_txt, main_lbl, has_cz = primary_code(it)
        cz_lines, sz_cz = self.split_code(main_txt, CODE_W, CZ_MAX_SZ)
        d.text((mm(X0), mm(CZ_LABEL_Y)), main_lbl, font=font(CZ_LABEL_SZ), fill=0)
        for i, ln in enumerate(cz_lines):
            d.text((mm(X0), mm(CZ_VALUE_Y + i * (sz_cz + LINE_GAP))), ln,
                   font=font(sz_cz), fill=0)

        if has_cz:
            cz_bottom = CZ_VALUE_Y + len(cz_lines) * (sz_cz + LINE_GAP)
            zc_lines, sz_zc = self.split_code(it["zc"], CODE_W, ZC_MAX_SZ)
            zc_lbl = cz_bottom + ZC_LABEL_GAP
            d.text((mm(X0), mm(zc_lbl)), "资产编号", font=font(CZ_LABEL_SZ), fill=0)
            for i, ln in enumerate(zc_lines):
                d.text((mm(X0), mm(zc_lbl + ZC_VALUE_GAP + i * (sz_zc + 0.4))), ln,
                       font=font(sz_zc), fill=0)

        # 二维码（右下角）
        self.qr_draw(d, self.qr_payload(it))
        return img

    # -- 版面体检：返回可能的溢出项，正常应为空列表 --
    def audit(self, it: dict) -> list:
        problems = []
        main_txt, _main_lbl, has_cz = primary_code(it)
        cz_lines, sz_cz = self.split_code(main_txt, CODE_W, CZ_MAX_SZ)
        zc_lines, sz_zc = self.split_code(it.get("zc", ""), CODE_W, ZC_MAX_SZ)
        for ln in cz_lines:
            if self.wmm(ln, sz_cz) > CODE_W + 0.01:
                problems.append(("主标识溢出", ln))
        for ln in zc_lines:
            if self.wmm(ln, sz_zc) > CODE_W + 0.01:
                problems.append(("资产编号溢出", ln))
        cz_bottom = CZ_VALUE_Y + len(cz_lines) * (sz_cz + LINE_GAP)
        if has_cz:
            zc_bottom = cz_bottom + ZC_LABEL_GAP + ZC_VALUE_GAP + \
                len(zc_lines) * (sz_zc + 0.4)
            if zc_bottom > H_MM - MARGIN:
                problems.append(("纵向超界", round(zc_bottom, 1)))
        else:
            if cz_bottom > H_MM - MARGIN:
                problems.append(("纵向超界", round(cz_bottom, 1)))
        # 主标识不得小于拆行下限；低于 2.8mm 视为不可接受
        if sz_cz < 2.8 - 1e-6:
            problems.append(("主标识字号过小", sz_cz))
        # 资产编号缺失会导致照片索引键不全
        if not (it.get("zc") or "").strip():
            problems.append(("资产编号为空", ""))
        return problems


# -------------------------------------------------- 按表头名读任意表格 ----
# 分批盘点表每次列序可能不同（比如多一列备注或二维码），所以按表头名识别，
# 不写死列号。别名按优先级排列，先精确匹配再包含匹配。
COLUMN_ALIASES = {
    "cz":    ["财政编号", "财政编码", "财政码", "财政"],
    "zc":    ["资产编号", "资产编码", "资产码", "资产号", "卡片编号",
              "设备编号", "设备编码"],
    "name":  ["资产名称", "设备名称", "名称", "品名"],
    "dept":  ["使用部门", "使用科室", "科室", "部门"],
    "loc":   ["存放地点", "存放位置", "地点", "位置"],
    "model": ["规格型号", "型号", "规格"],
    "date":  ["入账日期", "购置日期", "购入日期", "购建日期", "日期"],
    # 以下五项标签版面上不打，只用于程序里做筛选联动
    "owner": ["归属", "资产归属", "归属类别", "设备归属"],
    "mgmt":  ["管理部门", "归口部门", "归口科室", "管理科室"],
    "status": ["使用状况", "使用状态", "资产状况", "资产状态", "使用情况"],
    "cat":   ["资产分类代码", "资产分类编码", "分类代码", "分类编码"],
}
# 财政编号、资产编号至少要有一个，否则这张标签无法唯一对应到一台设备。
# 分批盘点表经常只有其中一个，所以不强制要求 cz 必须存在。
REQUIRED_ANY = ["cz", "zc"]


def _cell_text(v) -> str:
    """单元格值统一成字符串：日期取日期部分，整数型浮点去掉 .0。"""
    if v is None:
        return ""
    if hasattr(v, "strftime"):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _map_columns(header_cells) -> dict:
    """把表头行映射成 {字段: 列号(1 基)}。

    先全表做一轮精确匹配，再对没找到的字段做包含匹配，且**不重复占用同一列**——
    否则「使用部门」的包含匹配会把「管理部门」那列抢走。
    """
    names = {i: _cell_text(v) for i, v in enumerate(header_cells, 1)}
    found = {}
    # 第一轮：精确
    for field, aliases in COLUMN_ALIASES.items():
        for a in aliases:
            hit = next((c for c, t in names.items() if t == a), None)
            if hit:
                found[field] = hit
                break
    # 第二轮：包含（长的别名优先，避免「编号」误配到「资产编号」）
    for field, aliases in COLUMN_ALIASES.items():
        if field in found:
            continue
        taken = set(found.values())
        for a in aliases:
            hit = next((c for c, t in names.items()
                        if a in t and c not in taken), None)
            if hit:
                found[field] = hit
                break
    return found


class _CsvSheet:
    """把 CSV 包成和 openpyxl 工作表一样的取值接口，让读取逻辑只有一套。"""

    class _Cell:
        __slots__ = ("value",)

        def __init__(self, v):
            self.value = v

    def __init__(self, data, title):
        self._d = data
        self.title = title
        self.max_row = len(data)
        self.max_column = max((len(r) for r in data), default=0)

    def cell(self, row, column):
        r = self._d[row - 1] if 0 < row <= len(self._d) else []
        return self._Cell(r[column - 1] if 0 < column <= len(r) else None)


def _open_workbook(path: str):
    """打开 xlsx/xlsm/csv；.xls 老格式给出明确提示，不让用户对着乱码猜。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        import csv
        last = None
        for enc in ("utf-8-sig", "gbk", "utf-16", "gb18030"):
            try:
                with open(path, encoding=enc, newline="") as f:
                    data = [r for r in csv.reader(f)]
                return [_CsvSheet(data, os.path.splitext(os.path.basename(path))[0])]
            except UnicodeError as e:
                last = e
        raise ValueError(f"CSV 编码认不出来（试过 UTF-8 / GBK）：{last}")
    if ext == ".xls":
        raise ValueError("这是老的 .xls 格式，读不了。请用 Excel 打开后"
                         "「另存为」.xlsx，再选它。")
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True)
    return [wb[s] for s in wb.sheetnames]


def read_any_sheet(path: str, sheet: str = None, header_scan: int = 15) -> tuple:
    """按表头名读取任意结构的资产表，返回 (rows, meta)。

    能自动处理：表头不在第 1 行、列序与总表不同、多出无关列、
    日期是 datetime 对象、编号是数字型、CSV（UTF-8/GBK）。
    sheet 不指定时，自动挑第一个能认出编号列的工作表。

    rows 结构与 load_rows() 一致，可直接喂给 LabelRenderer.render()。
    meta 里给出用了哪个 sheet、表头在第几行、识别到/缺失哪些字段、
    有多少行因为两个编号都空而被跳过。
    """
    sheets = _open_workbook(path)

    # 选 sheet：指定优先，否则找第一个能在前 15 行里认出编号列的表头
    target, cols, hrow = None, {}, 0
    for ws in sheets:
        if sheet and ws.title != sheet:
            continue
        for r in range(1, min(header_scan, ws.max_row) + 1):
            cells = [ws.cell(row=r, column=c).value
                     for c in range(1, min(ws.max_column, 40) + 1)]
            c = _map_columns(cells)
            if any(f in c for f in REQUIRED_ANY):
                target, cols, hrow = ws, c, r
                break
        if target is not None:
            break
    if target is None:
        raise ValueError(
            "这个文件里没找到「财政编号」或「资产编号」列。"
            f"请确认表头里有其中一列，且在表头前 {header_scan} 行内。")

    ws = target
    out = []
    skipped = 0        # 两个编号都空的行，无法出标签
    no_cz = 0          # 只有资产编号，标签会用资产编号当主标识
    for r in range(hrow + 1, ws.max_row + 1):
        def get(field):
            col = cols.get(field)
            return _cell_text(ws.cell(row=r, column=col).value) if col else ""

        cz, zc = get("cz"), get("zc")
        if not (cz or zc):
            # 只统计带名称的行，纯空行/表尾不计
            if get("name") or get("model") or get("dept"):
                skipped += 1
            continue
        if cz == "":
            no_cz += 1
        out.append({
            "row": r,
            "dept": merge_dept(get("dept"), get("loc")),
            "dept_raw": get("dept"),   # 只含使用部门，供按科室筛选
            "loc_raw": get("loc"),
            "owner": get("owner"),     # 归属（不上标签，仅供筛选：信息/后勤/…）
            "mgmt": get("mgmt"),       # 管理部门（不上标签，仅供筛选）
            "status": get("status"),   # 使用状况
            "cat": get("cat"),         # 资产分类代码
            "name": get("name"),
            "model": clean_model(get("model")),
            "date": get("date"),
            "cz": cz,
            "zc": zc,
        })

    meta = {
        "sheet": ws.title,
        "header_row": hrow,
        "columns": cols,
        "missing": [f for f in COLUMN_ALIASES if f not in cols],
        "count": len(out),
        "no_cz": no_cz,
        "skipped": skipped,
        "total_rows": ws.max_row - hrow,
    }
    return out, meta


# ------------------------------------------------------------ 数据来源 ----
def load_rows(xlsx_path: str, sheet: str = "Sheet1") -> list:
    """从资产表读成 [{row, dept, name, model, date, cz, zc}]，跳过无财政编号的行。

    列位（1 基）：
      C=3 资产编号 · E=5 财政编号 · G=7 资产名称 ·
      L=12 入账日期 · P=16 使用部门 · R=18 存放地点 · U=21 规格型号
    """
    from openpyxl import load_workbook
    ws = load_workbook(xlsx_path)[sheet]
    out = []
    for r in range(2, ws.max_row + 1):
        cz = str(ws.cell(row=r, column=5).value or "").strip()
        if not cz:
            continue
        out.append({
            "row": r,
            "dept": merge_dept(ws.cell(row=r, column=16).value,
                               ws.cell(row=r, column=18).value),
            "name": str(ws.cell(row=r, column=7).value or "").strip(),
            "model": clean_model(str(ws.cell(row=r, column=21).value or "").strip()),
            "date": str(ws.cell(row=r, column=12).value or "")[:10],
            "cz": cz,
            "zc": str(ws.cell(row=r, column=3).value or "").strip(),
        })
    return out


def pick_samples(rows: list) -> list:
    """挑 6 台最有代表性的极端样张，用于出稿评审或打样。"""
    return [
        ("① 24位财政编号", max(rows, key=lambda x: len(x["cz"]))),
        ("② 型号最长", max(rows, key=lambda x: display_width(x["model"]))),
        ("③ 名称最长", max(rows, key=lambda x: display_width(x["name"]))),
        ("④ 科室+地点最长", max(rows, key=lambda x: display_width(x["dept"]))),
        ("⑤ 典型12位码", [x for x in rows if len(x["cz"]) == 12][100]),
        ("⑥ 资产编号最长", max(rows, key=lambda x: len(x["zc"]))),
    ]


# -------------------------------------------------------------- 校验 ----
def verify(img, expect: str) -> dict:
    """打印/出稿前的硬校验：两个分辨率层级都必须能解出完整内容。

    - raw      : 位图直接解码
    - degraded : 高斯模糊 0.7 + 阈值 150，模拟热敏点扩散与墨晕
    需要 zxingcpp（pip install zxing-cpp）；缺失时返回 skipped。
    """
    try:
        import zxingcpp
        from PIL import ImageFilter
    except ImportError:
        return {"skipped": True}

    g = img.convert("L")
    r1 = zxingcpp.read_barcodes(g)
    deg = g.filter(ImageFilter.GaussianBlur(0.7)).point(lambda v: 0 if v < 150 else 255)
    r2 = zxingcpp.read_barcodes(deg)
    t1 = r1[0].text if r1 else None
    t2 = r2[0].text if r2 else None
    fields = sum(1 for k in ("医院", "科室", "名称", "型号", "入账日期", "财政编号", "资产编号")
                 if f"{k}：" in (t1 or ""))
    return {"raw": t1, "degraded": t2,
            "ok_raw": t1 == expect, "ok_degraded": t2 == expect,
            "fields": fields, "ok": t1 == expect and t2 == expect and fields == 7}


if __name__ == "__main__":
    import sys, os
    XLSX = r"C:\Users\ASUS\Desktop\信息资产（新）xlsx(1).xlsx"
    OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
    os.makedirs(OUT, exist_ok=True)
    rows = load_rows(XLSX)
    r300 = LabelRenderer(dpi=300)
    print(f"{len(rows)} 台，版式 60x40mm，二维码最小 {QR_MIN}mm")
    for title, it in pick_samples(rows):
        img = r300.render(it)
        v = verify(img, r300.qr_payload(it))
        probs = r300.audit(it)
        print(f"  {title:14s} 第{it['row']:>5}行 cz={it['cz']} "
              f"{'PASS' if v.get('ok') else 'FAIL'} 字段{v.get('fields')}/7 问题{probs}")
