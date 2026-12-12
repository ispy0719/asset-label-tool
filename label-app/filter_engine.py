# -*- coding: utf-8 -*-
"""筛选引擎：纯逻辑，不依赖 tkinter，便于自动化测试。

- 四类控件：input / select / multi_select / date_range
- 必填校验、模糊匹配、拼音首字母、字段联动（parent）
- 分页切片

界面只负责采集状态和渲染，过滤规则全部在这里，避免 UI 和测试两套逻辑。
"""
from __future__ import annotations

import datetime as _dt
import re
from collections import Counter

import pinyin as py
from filter_config import normalized_fields

# rows 里由 read_any_sheet 生成的标准键（动态列不能用这些键，避免取值串台）
ROW_KEYS = {"row", "dept", "dept_raw", "loc_raw", "owner", "mgmt", "status",
            "cat", "name", "model", "date", "cz", "zc", "raw", "raw_by_index"}

_DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d",
                 "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S")

# 常见日期写法：2026-1-2 / 2026/1/2 / 2026.1.2 / 2026年1月2日，
# 允许带时分秒。只认这种“年-月-日”骨架，其余文本一律当非日期。
_DATE_RE = re.compile(
    r"^\s*(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*日?"
    r"(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?\s*$")
_COMPACT_DATE_RE = re.compile(r"^\s*(\d{4})(\d{2})(\d{2})\s*$")


def _norm_fields(fields) -> list:
    if fields and all(isinstance(f, dict) and "control" in f and "empty_label" in f
                      for f in fields):
        return list(fields)
    return normalized_fields(fields)


def _ensure_field(field: dict) -> dict:
    if isinstance(field, dict) and "control" in field and "empty_label" in field:
        return field
    return normalized_fields([field])[0]


def _field_of_key(fields: list, key: str):
    for f in fields:
        if f["key"] == key:
            return f
    return None


def _raw_value(row: dict, field: dict) -> str:
    """取字段值：标准键用解析后的值，动态列用 raw 映射。

    动态列优先读 ``raw_source``（重名列的唯一键，如「供应商#2」）；
    旧配置没有 raw_source 时回落到 source，行为不变。
    """
    key = field["key"]
    raw_key = field.get("raw_source") or field["source"]
    if key not in ROW_KEYS:
        raw = row.get("raw") or {}
        return str(raw.get(raw_key, "") or "").strip()
    v = row.get(key)
    if v is None:
        return ""
    v = str(v).strip()
    if key == "cat":
        v = v.lstrip("*").strip()
    return v


def field_value(row: dict, field: dict) -> str:
    """字段的展示/筛选值，空值替换成配置里的占位符（保持旧版「未填」可筛选）。"""
    field = _ensure_field(field)
    v = _raw_value(row, field)
    if v:
        return v
    return field.get("empty_label") or ""


def _date_key(s: str):
    """日期文本 → ``YYYY-MM-DD``；无法识别的值返回 None（筛选时排除）。

    旧实现兜底 ``s[:10]``，会把「2026/1/2 13:00」截成不可比较的片段，
    也会让「待定」「无」这类文本参与字典序比较。现在只接受能解析成真实
    日期的写法，其余返回 None，由调用方当作“日期无效”排除。
    """
    s = (s or "").strip()
    if not s:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return _dt.datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except (ValueError, TypeError):
            pass
    match = _DATE_RE.match(s) or _COMPACT_DATE_RE.match(s)
    if not match:
        return None
    year, month, day = (int(part) for part in match.groups())
    try:
        return _dt.date(year, month, day).strftime("%Y-%m-%d")
    except ValueError:
        return None


def _pinyin_hit(value: str, kw: str, fuzzy: bool) -> bool:
    if not kw or not kw.isascii() or not kw.isalnum():
        return False
    letters = py.first_letters(value)
    return kw in letters if fuzzy else letters.startswith(kw)


def match_field(field: dict, value: str, condition, pinyin_enabled: bool = True) -> bool:
    """单个字段的匹配规则。condition 为空表示不限制。"""
    field = _ensure_field(field)
    ctrl = field["control"]
    use_py = pinyin_enabled and field.get("pinyin", True) and value

    if ctrl == "multi_select":
        if not condition:
            return True
        return value in set(condition)

    if ctrl == "date_range":
        if not isinstance(condition, dict):
            return True
        lo, hi = _date_key(condition.get("from")), _date_key(condition.get("to"))
        if not lo and not hi:
            return True
        dv = _date_key(value)
        if not dv:
            return False
        if lo and dv < lo:
            return False
        if hi and dv > hi:
            return False
        return True

    if ctrl == "select":
        kw = str(condition or "").strip()
        if not kw:
            return True
        if value == kw:
            return True
        return bool(use_py and kw.lower().isascii() and _pinyin_hit(value, kw.lower(), False))

    # input
    kw = str(condition or "").strip()
    if not kw:
        return True
    low = kw.lower()
    if field.get("fuzzy", True):
        if low in value.lower():
            return True
        return bool(use_py and _pinyin_hit(value, low, True))
    if value.lower() == low:
        return True
    return bool(use_py and _pinyin_hit(value, low, False))


# 输入联想最多返回多少个候选（太多会盖住下面的数据表）
SUGGEST_LIMIT = 8


def suggest_values(rows: list, field: dict, keyword: str,
                   pinyin_enabled: bool = True,
                   limit: int = SUGGEST_LIMIT) -> list:
    """模糊输入框的候选值，只对勾了「模糊匹配」的 input 字段生效。

    候选来自当前数据的真实取值（跳过空值和「空值占位」）：
    - 中文按「包含」匹配；
    - 拼音首字母也按包含匹配，受字段拼音开关和全局拼音开关共同控制。

    去重后按「前缀命中 → 短值」排序，最多返回 ``limit`` 个。
    """
    field = _ensure_field(field)
    if field["control"] != "input" or not field.get("fuzzy"):
        return []
    kw = str(keyword or "").strip().lower()
    if not kw:
        return []
    use_py = pinyin_enabled and field.get("pinyin", True)
    seen, hits = set(), []
    for row in rows:
        value = _raw_value(row, field)
        if not value or value in seen:
            continue
        seen.add(value)
        low = value.lower()
        if kw in low:
            rank = 0 if low.startswith(kw) else 1
        elif use_py and _pinyin_hit(value, kw, True):
            rank = 2
        else:
            continue
        hits.append((rank, len(value), value))
    hits.sort(key=lambda x: (x[0], x[1], x[2]))
    if limit:
        hits = hits[:int(limit)]
    return [value for _rank, _len, value in hits]


def empty_condition(field: dict, condition) -> bool:
    ctrl = field["control"]
    if ctrl == "multi_select":
        return not condition
    if ctrl == "date_range":
        return not isinstance(condition, dict) or not (condition.get("from") or condition.get("to"))
    return not str(condition or "").strip()


def required_missing(fields, state: dict) -> list:
    out = []
    for f in _norm_fields(fields):
        if not f["visible"] or not f["required"]:
            continue
        if empty_condition(f, state.get(f["key"])):
            out.append(f["label"])
    return out


def descendants(fields, key: str) -> set:
    """沿 parent 链求所有下级字段键（用于联动可选值与自动清理）。"""
    fields = _norm_fields(fields)
    children = {}
    for f in fields:
        if f.get("parent"):
            children.setdefault(f["parent"], set()).add(f["key"])
    out, stack = set(), [key]
    while stack:
        cur = stack.pop()
        for c in children.get(cur, ()):
            if c not in out:
                out.add(c)
                stack.append(c)
    return out


def search_match(row: dict, keyword: str, fields, search_fields, pinyin_enabled=True) -> bool:
    kw = (keyword or "").strip().lower()
    if not kw:
        return True
    fields = _norm_fields(fields)
    for key in search_fields or []:
        f = _field_of_key(fields, key)
        if f is not None:
            v = field_value(row, f)
        elif key in ROW_KEYS:
            v = str(row.get(key) or "").strip()
        else:
            v = str((row.get("raw") or {}).get(key, "") or "").strip()
        if not v:
            continue
        if kw in v.lower():
            return True
        if pinyin_enabled and py.hit(v, kw):
            return True
    return False


def row_matches(row: dict, fields, state: dict, keyword: str = "",
                skip=(), pinyin_enabled=True) -> bool:
    fields = _norm_fields(fields)
    for f in fields:
        if not f["visible"] or f["key"] in skip:
            continue
        if not match_field(f, field_value(row, f), state.get(f["key"]), pinyin_enabled):
            return False
    return True


def filter_rows(rows: list, fields, state: dict, keyword: str = "",
                search_fields=None, pinyin_enabled=True) -> tuple:
    """返回 (结果列表, 诊断信息)。必填未选时结果为空，但保留全部行供提示。"""
    fields = _norm_fields(fields)
    missing = required_missing(fields, state)
    if missing:
        return [], {"required_missing": missing, "searched": bool(keyword)}
    if search_fields is None:
        search_fields = [f["key"] for f in fields if f["visible"]]
    out = []
    for r in rows:
        if not search_match(r, keyword, fields, search_fields, pinyin_enabled):
            continue
        ok = True
        for f in fields:
            if not f["visible"]:
                continue
            if not match_field(f, field_value(r, f), state.get(f["key"]), pinyin_enabled):
                ok = False
                break
        if ok:
            out.append(r)
    return out, {"required_missing": [], "searched": bool(keyword)}


def options_for(rows: list, fields, state: dict, key: str, keyword: str = "",
                search_fields=None, pinyin_enabled=True) -> dict:
    """某字段的可选值 → 台数；跳过自己和所有下级，保证联动是单向的。

    - option_mode=custom 只列自定义子集（当前范围没有的标 0 台）
    - always_all 的字段列出全表出现过的值（当前范围没有的标 0 台）
    """
    fields = _norm_fields(fields)
    f = _field_of_key(fields, key)
    if f is None:
        return {}
    skip = {key} | descendants(fields, key)
    if search_fields is None:
        search_fields = [x["key"] for x in fields if x["visible"]]
    cnt = Counter()
    all_vals = set()
    for r in rows:
        val = field_value(r, f)
        if not val:
            continue
        all_vals.add(val)
        if not search_match(r, keyword, fields, search_fields, pinyin_enabled):
            continue
        ok = True
        for other in fields:
            if not other["visible"] or other["key"] in skip:
                continue
            if not match_field(other, field_value(r, other), state.get(other["key"]),
                               pinyin_enabled):
                ok = False
                break
        if ok:
            cnt[val] += 1

    if f.get("option_mode") == "custom":
        pool = list(f.get("custom_options") or [])
    elif f.get("always_all"):
        pool = list(all_vals)
    else:
        pool = list(cnt.keys())
    table = {v: cnt.get(v, 0) for v in pool}
    if f.get("option_mode") == "all" and not f.get("always_all"):
        table = {v: c for v, c in table.items() if c > 0}
    return dict(sorted(table.items(), key=lambda kv: (-kv[1], kv[0])))


def select_all_indices(total: int) -> set:
    """「全选」= 选中全部筛选结果（不是当前页）。"""
    total = max(0, int(total))
    return set(range(total))


def invert_selection(selected, total: int) -> set:
    """「反选」= 在全部筛选结果范围内取反，跨页选中项一起参与。"""
    total = max(0, int(total))
    return set(range(total)) - {int(i) for i in selected or ()}


def paginate(rows: list, page: int, page_size: int) -> dict:
    size = max(1, int(page_size or 1))
    total = len(rows)
    pages = max(1, (total + size - 1) // size)
    try:
        page = int(page)
    except (TypeError, ValueError):
        page = 1
    page = max(1, min(pages, page))
    start = (page - 1) * size
    end = min(total, start + size)
    return {"items": rows[start:end], "page": page, "pages": pages,
            "total": total, "start": start, "end": end, "page_size": size}


def all_option_values(rows: list, field: dict) -> list:
    field = _ensure_field(field)
    return sorted({field_value(r, field) for r in rows if field_value(r, field)})
