# -*- coding: utf-8 -*-
"""筛选配置模型：版本化 JSON + JSON Schema + 旧固定筛选的默认迁移。

设计要点
- 配置是「过滤器定义」，不是数据快照；换一张表后新增列进入候选池，等后台启用。
- 旧版 7 个写死的筛选（归属/管理部门/使用部门/存放地点/使用状况/资产分类/规格型号）
  全部由 DEFAULT_FIELDS 表达，控件、联动、拼音能力不丢。
- 字段 key 是稳定的内部标识：标准字段沿用 cz/zc/... ；新列用源列名当 key。
- 读取 Excel 的表头行、sheet、扫描范围、跳过行数放在全局 excel 段。
"""
from __future__ import annotations

import copy
import json
import os
import re
import tempfile

CONFIG_VERSION = 1
CONTROL_TYPES = ("input", "select", "multi_select", "date_range")
CONTROL_DISPLAY_PRIORITY = {
    "input": 0,
    "date_range": 1,
    "select": 2,
    "multi_select": 3,
}
OPTION_MODES = ("all", "custom")

# 界面显示的控件类型说明。配置文件里始终写内部值（input/select/...），
# 只有界面下拉框和列表列换成中文，旧配置因此照常读取。
CONTROL_LABELS = {
    "input": "文本输入",
    "select": "下拉单选",
    "multi_select": "下拉多选",
    "date_range": "日期区间",
}
# 选项模式同理：内部存 all/custom，界面显示中文说明。
OPTION_MODE_LABELS = {
    "all": "自动使用数据中的全部值",
    "custom": "只使用我填写的自定义值",
}


def control_label(value: str) -> str:
    """内部控件值 → 界面中文说明；未知值原样返回，界面不至于留空。"""
    text = str(value or "")
    return CONTROL_LABELS.get(text, text)


def control_value(text: str) -> str:
    """界面中文说明 → 内部控件值；也接受内部值本身，认不出时回落到文本输入。"""
    s = str(text or "").strip()
    if s in CONTROL_TYPES:
        return s
    for value, label in CONTROL_LABELS.items():
        if s == label:
            return value
    return "input"


def option_mode_label(value: str) -> str:
    """内部选项模式 → 界面中文说明；未知值原样返回。"""
    text = str(value or "")
    return OPTION_MODE_LABELS.get(text, text)


def option_mode_value(text: str) -> str:
    """界面中文说明 → 内部选项模式；也接受内部值，认不出时回落到自动取值。"""
    s = str(text or "").strip()
    if s in OPTION_MODES:
        return s
    for value, label in OPTION_MODE_LABELS.items():
        if s == label:
            return value
    return "all"

# 旧版空值占位符。保留它，筛选面板里「未填」仍然能作为一个可选项被选中。
EMPTY_LABELS = {
    "owner": "（未填归属）",
    "mgmt": "（未填管理部门）",
    "dept_raw": "（未填使用部门）",
    "loc_raw": "（未填地点）",
    "status": "（未填使用状况）",
    "cat": "（未填资产分类）",
    "model": "（未填规格型号）",
}

# 标准字段 → 中文名（用于表头缺失提示、列元数据）
STANDARD_LABELS = {
    "cz": "财政编号", "zc": "资产编号", "name": "资产名称",
    "dept": "使用部门", "loc": "存放地点", "model": "规格型号",
    "date": "入账日期", "owner": "归属", "mgmt": "管理部门",
    "status": "使用状况", "cat": "资产分类代码",
}

# rows 里由 read_any_sheet 生成的标准键；动态列不能复用它，避免取值串台
STANDARD_ROW_KEYS = {"row", "dept", "dept_raw", "loc_raw", "owner", "mgmt",
                     "status", "cat", "name", "model", "date", "cz", "zc",
                     "raw", "raw_by_index"}

# 标准字段 key → 表头识别用的规范列名：dept_raw/loc_raw 的取值来自 dept/loc 列。
# 表头写「使用科室」时，使用部门字段仍是从导入文件取数，需要按规范列名判断。
STANDARD_SOURCE_KEYS = {"dept_raw": "dept", "loc_raw": "loc"}

# 这 7 个是旧版筛选栏的完整能力，作为默认配置原样迁移。
DEFAULT_FIELDS = [
    {"source": "归属", "key": "owner", "label": "归属", "control": "multi_select",
     "visible": True, "order": 10, "default": [], "required": False,
     "fuzzy": False, "pinyin": True, "option_mode": "all",
     "custom_options": [], "parent": None, "table_visible": False,
     "empty_label": EMPTY_LABELS["owner"]},
    {"source": "管理部门", "key": "mgmt", "label": "管理部门", "control": "multi_select",
     "visible": True, "order": 20, "default": [], "required": False,
     "fuzzy": False, "pinyin": True, "option_mode": "all",
     "custom_options": [], "parent": "owner", "table_visible": False,
     "empty_label": EMPTY_LABELS["mgmt"]},
    {"source": "使用部门", "key": "dept_raw", "label": "使用部门", "control": "multi_select",
     "visible": True, "order": 30, "default": [], "required": False,
     "fuzzy": False, "pinyin": True, "option_mode": "all",
     "custom_options": [], "parent": "mgmt", "table_visible": False,
     "empty_label": EMPTY_LABELS["dept_raw"]},
    {"source": "存放地点", "key": "loc_raw", "label": "存放地点", "control": "multi_select",
     "visible": True, "order": 40, "default": [], "required": False,
     "fuzzy": False, "pinyin": True, "option_mode": "all",
     "custom_options": [], "parent": "dept_raw", "table_visible": False,
     "empty_label": EMPTY_LABELS["loc_raw"]},
    {"source": "使用状况", "key": "status", "label": "使用状况", "control": "multi_select",
     "visible": True, "order": 50, "default": [], "required": False,
     "fuzzy": False, "pinyin": True, "option_mode": "all",
     "custom_options": [], "parent": "owner", "table_visible": False,
     "empty_label": EMPTY_LABELS["status"], "always_all": True},
    {"source": "资产分类代码", "key": "cat", "label": "资产分类代码",
     "control": "multi_select", "visible": True, "order": 60, "default": [],
     "required": False, "fuzzy": False, "pinyin": True, "option_mode": "all",
     "custom_options": [], "parent": "owner", "table_visible": False,
     "empty_label": EMPTY_LABELS["cat"]},
    {"source": "规格型号", "key": "model", "label": "规格型号", "control": "multi_select",
     "visible": True, "order": 70, "default": [], "required": False,
     "fuzzy": False, "pinyin": True, "option_mode": "all",
     "custom_options": [], "parent": "cat", "table_visible": False,
     "empty_label": EMPTY_LABELS["model"]},
]

GLOBAL_DEFAULTS = {
    "version": CONFIG_VERSION,
    "pinyin_enabled": True,
    "page_size": 100,
    "search_fields": ["cz", "zc", "name", "dept_raw", "loc_raw", "model",
                      "owner", "mgmt", "status", "cat"],
    "excel": {
        "sheet": "",
        "header_row": 0,       # 0 = 自动扫描
        "header_scan": 15,
        "skip_rows": 0,
    },
}

CONFIG_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Asset Label Filter Config",
    "type": "object",
    "required": ["version", "pinyin_enabled", "page_size", "search_fields",
                 "excel", "fields"],
    "additionalProperties": False,
    "properties": {
        "version": {"type": "integer", "minimum": 1},
        "pinyin_enabled": {"type": "boolean"},
        "page_size": {"type": "integer", "minimum": 10, "maximum": 1000},
        "search_fields": {"type": "array", "items": {"type": "string"}},
        "excel": {
            "type": "object",
            "additionalProperties": False,
            "required": ["sheet", "header_row", "header_scan", "skip_rows"],
            "properties": {
                "sheet": {"type": "string"},
                "header_row": {"type": "integer", "minimum": 0},
                "header_scan": {"type": "integer", "minimum": 1, "maximum": 200},
                "skip_rows": {"type": "integer", "minimum": 0},
            },
        },
        "fields": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["source", "key", "label", "control", "visible",
                             "order", "default", "required", "fuzzy", "pinyin",
                             "option_mode", "custom_options"],
                "additionalProperties": False,
                "properties": {
                    "source": {"type": "string", "minLength": 1},
                    "raw_source": {"type": "string"},
                    "key": {"type": "string", "minLength": 1},
                    "label": {"type": "string", "minLength": 1},
                    "control": {"enum": list(CONTROL_TYPES)},
                    "visible": {"type": "boolean"},
                    "order": {"type": "integer"},
                    "default": {},
                    "required": {"type": "boolean"},
                    "fuzzy": {"type": "boolean"},
                    "pinyin": {"type": "boolean"},
                    "option_mode": {"enum": list(OPTION_MODES)},
                    "custom_options": {"type": "array", "items": {"type": "string"}},
                    "parent": {"type": ["string", "null"]},
                    "table_visible": {"type": "boolean"},
                    "empty_label": {"type": "string"},
                    "always_all": {"type": "boolean"},
                },
            },
        },
    },
}


def default_config() -> dict:
    cfg = {k: copy.deepcopy(v) for k, v in GLOBAL_DEFAULTS.items()}
    cfg["fields"] = [normalize_field(f) for f in DEFAULT_FIELDS]
    return cfg


def _as_bool(v, default=False) -> bool:
    return bool(v) if isinstance(v, (bool, int)) else default


def _clean_key(s: str) -> str:
    s = (s or "").strip()
    return re.sub(r"\s+", " ", s)


def normalize_field(raw: dict, fallback_order: int = 0) -> dict:
    """把任意来源的字段补齐成完整结构，字段值类型按控件归一。"""
    raw = raw or {}
    control = raw.get("control") if raw.get("control") in CONTROL_TYPES else "input"
    key = _clean_key(raw.get("key")) or _clean_key(raw.get("source")) or "field"
    source = _clean_key(raw.get("source")) or key
    label = str(raw.get("label") or source)
    option_mode = raw.get("option_mode") if raw.get("option_mode") in OPTION_MODES else "all"
    custom = raw.get("custom_options")
    if not isinstance(custom, list):
        custom = []
    custom = [str(v).strip() for v in custom if str(v).strip()]

    default = raw.get("default")
    if control == "multi_select":
        if isinstance(default, str):
            default = [default] if default.strip() else []
        elif not isinstance(default, list):
            default = []
        default = [str(v) for v in default if str(v).strip()]
    elif control == "date_range":
        if not isinstance(default, dict):
            default = {}
        default = {"from": str(default.get("from") or ""),
                   "to": str(default.get("to") or "")}
    else:
        if isinstance(default, (list, tuple)):
            default = default[0] if default else ""
        elif isinstance(default, dict):
            default = ""
        default = "" if default is None else str(default)

    parent = raw.get("parent")
    parent = str(parent).strip() if parent else None
    if parent == key:
        parent = None

    order = raw.get("order", fallback_order)
    try:
        order = int(order)
    except (TypeError, ValueError):
        order = fallback_order

    # raw_source 是读取 row.raw 的真实键：重名列是「列名#2」，与展示用 source 分离。
    # 旧配置没有这个字段，回落到 source，行为与之前一致。
    raw_source = _clean_key(raw.get("raw_source")) or source

    return {
        "source": source,
        "raw_source": raw_source,
        "key": key,
        "label": label,
        "control": control,
        "visible": _as_bool(raw.get("visible"), True),
        "order": order,
        "default": default,
        "required": _as_bool(raw.get("required"), False),
        "fuzzy": _as_bool(raw.get("fuzzy"), False),
        "pinyin": _as_bool(raw.get("pinyin"), True),
        "option_mode": option_mode,
        "custom_options": custom,
        "parent": parent,
        "table_visible": _as_bool(raw.get("table_visible"), False),
        "empty_label": str(raw.get("empty_label") or ""),
        "always_all": _as_bool(raw.get("always_all"), False),
    }


def merge_config(user: dict) -> dict:
    """用户配置 → 完整配置。缺省项补默认值，旧固定筛选始终保留（可隐藏）。

    合并按 key 进行：用户改显示名/控件/顺序不会丢字段；新表出现的新字段由
    UI 追加进数组即可。用户配置里的 version 会被抬到当前版本。
    """
    base = default_config()
    if not isinstance(user, dict):
        return base

    for k in ("pinyin_enabled", "page_size", "search_fields", "excel"):
        if k in user:
            base[k] = copy.deepcopy(user[k])
    base["version"] = CONFIG_VERSION

    try:
        base["page_size"] = max(10, min(1000, int(base["page_size"])))
    except (TypeError, ValueError):
        base["page_size"] = GLOBAL_DEFAULTS["page_size"]
    base["pinyin_enabled"] = _as_bool(base["pinyin_enabled"], True)
    if not isinstance(base["search_fields"], list):
        base["search_fields"] = list(GLOBAL_DEFAULTS["search_fields"])
    base["search_fields"] = [str(v) for v in base["search_fields"] if str(v).strip()]

    excel = base.get("excel") if isinstance(base.get("excel"), dict) else {}
    merged_excel = copy.deepcopy(GLOBAL_DEFAULTS["excel"])
    merged_excel.update({k: v for k, v in excel.items() if k in merged_excel})
    try:
        merged_excel["header_row"] = max(0, int(merged_excel["header_row"] or 0))
    except (TypeError, ValueError):
        merged_excel["header_row"] = 0
    try:
        merged_excel["header_scan"] = max(1, min(200, int(merged_excel["header_scan"] or 15)))
    except (TypeError, ValueError):
        merged_excel["header_scan"] = 15
    try:
        merged_excel["skip_rows"] = max(0, int(merged_excel["skip_rows"] or 0))
    except (TypeError, ValueError):
        merged_excel["skip_rows"] = 0
    merged_excel["sheet"] = str(merged_excel.get("sheet") or "")
    base["excel"] = merged_excel

    user_fields = user.get("fields")
    fields, seen = [], set()
    if isinstance(user_fields, list):
        for i, f in enumerate(user_fields):
            if not isinstance(f, dict):
                continue
            nf = normalize_field(f, fallback_order=(i + 1) * 10)
            if nf["key"] in seen:
                continue
            seen.add(nf["key"])
            fields.append(nf)
    for i, f in enumerate(DEFAULT_FIELDS):
        if f["key"] not in seen:
            nf = normalize_field(f, fallback_order=(i + 1) * 10)
            fields.append(nf)
    base["fields"] = fields
    return base


def load_config(path: str) -> tuple:
    """读配置。返回 (config, warning)。文件缺失/损坏时回落到默认并给出提示。"""
    if not os.path.isfile(path):
        return default_config(), ""
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except Exception as e:                       # noqa: BLE001 - 配置损坏必须能继续启动
        return default_config(), f"筛选配置读取失败，已用默认配置：{e}"
    cfg = merge_config(raw)
    warn = ""
    try:
        old = int(raw.get("version") or 0)
        if old > CONFIG_VERSION:
            warn = f"配置版本 {old} 高于程序支持的 {CONFIG_VERSION}，已按兼容方式读取。"
    except (TypeError, ValueError):
        pass
    return cfg, warn


def _atomic_json(path: str, data: dict):
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-cfg-", suffix=".json", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())      # 先落盘再改名，避免断电留下半截文件
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def save_config(path: str, cfg: dict) -> dict:
    """保存配置并同步写 schema 文件，返回实际落盘的规范化配置。"""
    cfg = merge_config(cfg)
    _atomic_json(path, cfg)
    schema_path = os.path.join(os.path.dirname(path) or ".",
                               "filter-config.schema.json")
    _atomic_json(schema_path, CONFIG_SCHEMA)
    return cfg


def ensure_config(path: str) -> tuple:
    """程序启动时保证配置文件存在。返回 (config, warning)。"""
    if os.path.isfile(path):
        return load_config(path)
    cfg = default_config()
    try:
        save_config(path, cfg)
        return cfg, ""
    except OSError as e:
        return cfg, f"无法写入筛选配置（{path}）：{e}"


def field_display_sort_key(field: dict) -> tuple:
    """全局筛选栏顺序：控件类型 → 表头字数 → 配置顺序 → 名称。"""
    control = control_value(field.get("control"))
    label = str(field.get("label") or "").strip()
    try:
        order = int(field.get("order") or 0)
    except (TypeError, ValueError):
        order = 0
    label_length = len("".join(label.split()))
    return (
        CONTROL_DISPLAY_PRIORITY.get(control, 99),
        label_length,
        order,
        label,
    )


def sorted_fields(cfg: dict, visible_only: bool = False) -> list:
    fields = [normalize_field(f) for f in cfg.get("fields", [])]
    if visible_only:
        fields = [f for f in fields if f["visible"]]
    return sorted(fields, key=field_display_sort_key)


# 主数据表固定列（表头固定存在，不随 table_visible 变化）。动态列永远不
# 复用这些 key，避免出现两列同名或取值串台。
TABLE_FIXED_KEYS = ("no", "cz", "zc", "name", "dept", "tip")


def table_column_id(key: str) -> str:
    """动态数据列的稳定 ID：按字段 key，而不是按位置（x0/x1…）。

    列宽和冻结状态都按这个 ID 记录，字段顺序变化或先隐藏再显示时，
    宽度/冻结仍跟随原字段，不会错套到别的列上。
    """
    return f"f_{key}"


def table_visible_fields(cfg: dict) -> list:
    """主表动态列：所有 table_visible=True 且不是固定列的字段。

    顺序按配置里的 ``order``（同序按显示名），与筛选栏的控件排版顺序无关，
    保证每次构建表格时列顺序稳定、可预期。
    """
    fields = [normalize_field(f) for f in cfg.get("fields", [])]
    fields = [f for f in fields
              if f.get("table_visible") and f["key"] not in TABLE_FIXED_KEYS]
    return sorted(fields, key=lambda f: (f["order"], f["label"], f["key"]))


# ---- 位置（行-列）标签：界面显示用，底层仍存数字 order ----
# 配置编辑器用 4 列作为「行-列」参考；主界面会按窗口宽度自动换行。
FILTER_COLUMNS = 4
_POSITION_RE = re.compile(r"^([1-9]\d*)\s*[-－—–]\s*([1-9]\d*)$")


def position_label(index: int, per_row: int = FILTER_COLUMNS) -> str:
    """0 基位置序号 → 「行-列」标签，例如 0 → 1-1，5 → 2-2。"""
    if not isinstance(index, int) or index < 0:
        raise ValueError("位置序号必须是非负整数")
    return f"{index // per_row + 1}-{index % per_row + 1}"


def parse_position(text: str, per_row: int = FILTER_COLUMNS) -> int:
    """「2-2」→ 0 基位置序号 5；格式不对或列号超出行宽时抛 ValueError。"""
    m = _POSITION_RE.match(str(text or "").strip())
    if not m:
        raise ValueError("位置要写成「行-列」，例如 1-1、2-2")
    row, col = int(m.group(1)), int(m.group(2))
    if col > per_row:
        raise ValueError(f"每行只有 {per_row} 个位置，列号填 1~{per_row}")
    return (row - 1) * per_row + (col - 1)


def position_to_order(index: int) -> int:
    """0 基位置序号 → 排序数字：第 n 个位置保存为 n×10（1-1=10，2-2=60）。"""
    return (int(index) + 1) * 10


def order_to_position(order: int, per_row: int = FILTER_COLUMNS) -> str:
    """排序数字 → 位置标签：10 → 1-1，60 → 2-2；非整十按所在档位向下取。"""
    try:
        order = int(order)
    except (TypeError, ValueError):
        order = 10
    index = max(0, order // 10 - 1) if order > 0 else 0
    return position_label(index, per_row)


def visible_positions(fields, per_row: int = FILTER_COLUMNS) -> dict:
    """按筛选栏实际排列给出 key → 位置标签（只算可见字段，隐藏字段不占位置）。"""
    visible = sorted(
        (f for f in fields if f.get("visible")),
        key=field_display_sort_key)
    return {f["key"]: position_label(i, per_row) for i, f in enumerate(visible)}


def normalized_fields(fields) -> list:
    """把字段列表统一补全成完整结构（引擎入口用，容忍手工构造的残缺字段）。"""
    return [normalize_field(f, fallback_order=(i + 1) * 10)
            for i, f in enumerate(fields or [])]


def find_field(cfg: dict, key: str):
    for f in cfg.get("fields", []):
        if f["key"] == key:
            return f
    return None


def _used_raw_sources(cfg: dict) -> set:
    """配置已占用的真实读取键（重名列用 raw_source，旧配置回落到 source）。"""
    return {(f.get("raw_source") or f.get("source")) for f in cfg.get("fields", [])}


def candidate_columns(column_meta: list, cfg: dict) -> list:
    """Excel 里未映射、且配置里没有的列（原始列元数据，供候选池列表展示）。

    判断占用用 raw_key，不是表头文字：同一张表两列都叫「供应商」时，
    启用第一列后第二列仍应留在候选池。
    """
    used_raw = _used_raw_sources(cfg)
    out = []
    for m in column_meta or []:
        if m.get("standard"):
            continue
        if (m.get("raw_key") or m["source"]) in used_raw:
            continue
        out.append(m)
    return out


def candidate_field_for(col_meta: dict, cfg: dict) -> dict:
    """把一列候选元数据转成默认隐藏的筛选项配置。

    key / raw_source 都基于 raw_key（重名列是「列名#2」），保证读到正确的那一列。
    """
    used_raw = _used_raw_sources(cfg)
    used_keys = {f["key"] for f in cfg.get("fields", [])}
    raw_key = col_meta.get("raw_key") or col_meta["source"]
    key = raw_key
    if key in used_keys or key in STANDARD_ROW_KEYS or key in used_raw:
        key = f"{raw_key}#{col_meta['index']}"
    order = (len(cfg.get("fields", [])) + 1) * 10
    return make_candidate_field(col_meta, order, key)


def candidate_fields(column_meta: list, cfg: dict) -> list:
    """Excel 里未映射、且配置里没有的列 → 候选字段（默认隐藏）。"""
    return [candidate_field_for(m, cfg)
            for m in candidate_columns(column_meta, cfg)]


def make_candidate_field(col_meta: dict, order: int, key: str | None = None) -> dict:
    """新列默认隐藏，等后台配置窗口启用后才进筛选栏。"""
    unique = int(col_meta.get("unique") or 0)
    dtype = col_meta.get("dtype") or "text"
    control = "select" if 0 < unique <= 30 else "input"
    source = col_meta.get("source") or ""
    raw_key = col_meta.get("raw_key") or source
    # 重名列显示名带上 #2，配置窗口里两列「供应商」才分得清
    label = raw_key if raw_key != source else source
    return normalize_field({
        "source": source,
        "raw_source": raw_key,
        "key": key or raw_key or "field",
        "label": label,
        "control": control,
        "visible": False,
        "order": order,
        "default": [] if control in ("select", "multi_select") else "",
        "required": False,
        "fuzzy": dtype == "text",
        "pinyin": dtype == "text",
        "option_mode": "all",
        "custom_options": [],
        "parent": None,
        "table_visible": False,
        "empty_label": "（未填）",
    }, fallback_order=order)


def default_state(fields: list) -> dict:
    """按字段默认值生成筛选状态。"""
    state = {}
    for f in fields:
        f = normalize_field(f)
        d = copy.deepcopy(f["default"])
        if f["control"] == "multi_select":
            state[f["key"]] = list(d) if isinstance(d, list) else []
        elif f["control"] == "date_range":
            state[f["key"]] = dict(d) if isinstance(d, dict) else {"from": "", "to": ""}
        else:
            state[f["key"]] = "" if d is None else str(d)
    return state


def _same_state_value(ctrl: str, value, default) -> bool:
    """值是否仍等于字段默认值；多选按集合比较，避免顺序差异误判为用户自定义。"""
    if ctrl == "multi_select":
        if not isinstance(value, list) or not isinstance(default, list):
            return value == default
        return sorted({str(x) for x in value}) == sorted({str(x) for x in default})
    if ctrl == "date_range":
        if not isinstance(value, dict) or not isinstance(default, dict):
            return value == default
        return (str(value.get("from") or "") == str(default.get("from") or "")
                and str(value.get("to") or "") == str(default.get("to") or ""))
    return str(value) == str(default)


def _coerce_state_value(ctrl: str, value, default):
    """把筛选值按控件类型归一；类型不符时回落到 default。"""
    if ctrl == "multi_select":
        return [str(x) for x in value] if isinstance(value, list) else default
    if ctrl == "date_range":
        return value if isinstance(value, dict) else default
    return str(value) if isinstance(value, (str, int, float)) else default


def reconcile_state(fields: list, old_state: dict | None) -> dict:
    """配置变化后保留仍兼容的值，控件类型变了则回落到默认值。"""
    out = {}
    old_state = old_state or {}
    for f in fields:
        f = normalize_field(f)
        key, ctrl = f["key"], f["control"]
        default = default_state([f])[key]
        if key not in old_state:
            out[key] = default
            continue
        out[key] = _coerce_state_value(ctrl, old_state[key], default)
    return out


def apply_saved_defaults(fields: list, old_state: dict | None,
                         old_fields: list | None) -> dict:
    """保存配置后重算筛选状态，让新默认值即时生效，但不吞掉用户自定义值。

    规则：
    - 新增字段：直接采用新默认值。
    - 控件类型变化：无法安全沿用旧值，回落到新默认值。
    - 当前值仍等于旧字段默认值：视为「用户没动过」，切换到新默认值。
    - 当前值是用户自定义的：保留原值（只做类型归一）。
    """
    old_state = old_state or {}
    old_by_key = {}
    for f in old_fields or []:
        nf = normalize_field(f)
        old_by_key[nf["key"]] = nf
    new_defaults = default_state(fields)
    out = {}
    for f in fields:
        f = normalize_field(f)
        key, ctrl = f["key"], f["control"]
        new_default = new_defaults[key]
        if key not in old_state:
            out[key] = new_default
            continue
        cur = old_state[key]
        old_f = old_by_key.get(key)
        if old_f is not None and old_f["control"] != ctrl:
            out[key] = new_default
            continue
        if old_f is not None:
            old_default = default_state([old_f])[key]
            if _same_state_value(ctrl, cur, old_default):
                out[key] = new_default
                continue
        out[key] = _coerce_state_value(ctrl, cur, new_default)
    return out


def validate_field(field: dict, all_keys: set) -> list:
    """后台配置窗口保存前的字段级校验，返回错误文案列表。"""
    f = normalize_field(field)
    errs = []
    if not f["source"]:
        errs.append("源列名不能为空")
    if not f["key"]:
        errs.append("字段键不能为空")
    if f["parent"] and f["parent"] not in all_keys:
        errs.append(f"上级字段「{f['parent']}」不存在")
    if f["option_mode"] == "custom" and not f["custom_options"]:
        errs.append("选项模式为「自定义」时必须填写候选值")
    if f["control"] == "date_range" and f["option_mode"] == "custom":
        errs.append("日期区间不支持自定义选项")
    return errs


# ---- 导入字段改动检测：保存前提醒「这一列是从当前文件读的」 ----
# 只比较会影响取数/筛选的语义属性；显示位置（order/visible）属于纯展示，
# 调整排列不应反复弹警告。源列名改动同时会改 raw_source，这里只报「源列名」。
IMPORTED_FIELD_ATTR_LABELS = (
    ("source", "源列名"),
    ("key", "内部标识"),
    ("label", "显示名"),
    ("control", "控件类型"),
    ("default", "默认值"),
    ("custom_options", "自定义选项"),
    ("option_mode", "选项模式"),
    ("parent", "联动上级"),
    ("required", "必填"),
    ("fuzzy", "模糊匹配"),
    ("pinyin", "拼音首字母"),
    ("table_visible", "数据表列"),
    ("empty_label", "空值占位"),
)


def header_raw_keys(column_meta: list) -> set:
    """当前导入文件表头可识别的键：原始读取键 + 标准列映射名。

    标准列（如「资产归属」→ owner）在 rows 里用规范键取数，raw_key 只是表头
    文字；两者都收进来，默认字段换别名表头时也能识别为「来自导入文件」。
    """
    keys = set()
    for m in column_meta or []:
        for k in (m.get("raw_key"), m.get("key")):
            if k:
                keys.add(str(k))
    return keys


def is_imported_field(field: dict, header_keys: set) -> bool:
    """字段的真实读取键是否落在当前文件表头里（即该列从导入文件取数）。"""
    f = normalize_field(field)
    if (f.get("raw_source") or f.get("source")) in header_keys:
        return True
    if f["key"] in header_keys:
        return True
    # dept_raw / loc_raw 在 rows 里分别取自标准列 dept / loc
    return STANDARD_SOURCE_KEYS.get(f["key"]) in header_keys


def imported_field_changes(initial_fields, current_fields, column_meta,
                           attrs=IMPORTED_FIELD_ATTR_LABELS) -> list:
    """比较保存前后的字段，列出被改动的导入字段。

    返回 ``[{"key", "label", "changed": ["源列名", ...]}, ...]``，没有改动返回空列表。
    只统计「初始状态就从当前文件表头读数据」的字段：非导入字段、候选池里新加入
    的字段都不计入，避免无关提示。
    """
    header_keys = header_raw_keys(column_meta)
    if not header_keys:
        return []
    current = {}
    for f in current_fields or []:
        nf = normalize_field(f)
        current[nf["key"]] = nf
    changes = []
    for f in initial_fields or []:
        old = normalize_field(f)
        if not is_imported_field(old, header_keys):
            continue
        new = current.get(old["key"])
        if new is None:          # 字段被移除；本功能不负责处理删除
            continue
        changed = [label for attr, label in attrs
                   if old.get(attr) != new.get(attr)]
        if changed:
            changes.append({"key": old["key"], "label": new["label"],
                            "changed": changed})
    return changes
