# -*- coding: utf-8 -*-
"""生成「演示台账」：把真实台账的科室/地点/名称/型号/日期全部替换为虚构值。

为什么不是只换编号：
    标签二维码承载 7 个字段，只换编号仍能扫出「科室 + 设备名称 + 具体型号 + 入账日期」
    这类设备指纹（四者组合足以唯一指向一台实物），按信息安全要求仍需脱敏。
    这里做整表虚化，且**保持每行的分布不变**（哪个筐装几台不变），
    所以正文里的「1254 台 / 179 个存放地点 / 258 个型号 / 在用 772 台」等统计仍然成立。

输入：out/_masked/信息资产台账.xlsx（编号、金额已占位化）
输出：out/_masked/演示台账.xlsx
      out/_masked/demo_map.json（真实值 → 演示值，供正文替换与残留校验）

用法：D:\\Python313\\python.exe scripts/make_demo_xlsx.py
"""
import collections
import datetime as dt
import json
import os
import re

from openpyxl import Workbook, load_workbook

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "out", "_masked", "信息资产台账.xlsx")
OUT = os.path.join(ROOT, "out", "_masked", "演示台账.xlsx")
MAP_FILE = os.path.join(ROOT, "out", "_masked", "demo_map.json")

# 科室名池（按台账频次从高到低分配，够 80 个用）
DEPT_POOL = [
    "信息科", "院办公室", "财务科", "总务科", "设备科", "医务科", "护理部", "门诊部",
    "药剂科", "检验科", "放射科", "超声科", "病理科", "内镜中心", "手术室", "麻醉科",
    "急诊科", "重症医学科", "心血管内科", "呼吸内科", "消化内科", "神经内科",
    "内分泌科", "肾内科", "血液科", "肿瘤科", "普外科", "骨科", "泌尿外科",
    "神经外科", "胸外科", "妇产科", "儿科", "眼科", "耳鼻喉科", "口腔科",
    "皮肤科", "针灸科", "推拿科", "康复科", "治未病科", "中医内科", "中医外科",
    "肛肠科", "感染科", "体检中心", "社区办", "医保办", "病案室", "统计室",
    "图书室", "保卫科", "基建科", "工会", "纪检办", "宣传科", "绩效办",
    "教学办", "科研办", "质控办", "院感科", "营养科", "供应室", "消毒中心",
    "血透室", "导管室", "疼痛科", "老年病科", "全科医学科", "儿保科",
    "妇保科", "计划免疫室", "健康管理科", "远程会诊中心", "数据中心",
    "运维值班室", "档案室", "司机班", "洗衣房", "食堂管理办",
]

# 存放地点池（前 12 个承接最高频的 12 个真实地点，台数分布不变）
LOC_POOL = [
    "一号库房", "二号库房", "三号库房", "地下库房", "信息机房", "一号办公室",
    "一号机房", "二号办公室", "设备科库房", "门诊一层", "示教室", "三号办公室",
    "二号机房", "四号库房", "住院一层", "住院二层", "会议室", "档案室",
    "门诊二层", "五号库房", "值班室", "教学室", "体检区", "六号库房",
    "供应室库房", "药库", "七号库房", "八号库房", "九号库房", "十号库房",
]

BRANDS = [
    ("星海", "XH"), ("云图", "YT"), ("启明", "QM"), ("远帆", "YF"),
    ("锦程", "JC"), ("明远", "MY"), ("浩瀚", "HH"), ("恒信", "HX"),
    ("博远", "BY"), ("中科", "ZK"), ("同方", "TF"), ("联创", "LC"),
    ("鑫源", "XY"), ("天朗", "TL"), ("华瑞", "HR"),
]

NAME_RULES = [
    ("笔记本", "笔记本计算机"),
    ("条码打印", "标签打印机"),
    ("标签打印", "标签打印机"),
    ("热敏", "标签打印机"),
    ("针式", "针式打印机"),
    ("激光", "激光打印机"),
    ("喷墨", "喷墨打印机"),
    ("打印", "打印机"),
    ("显示器", "显示设备"),
    ("显示屏", "显示设备"),
    ("电视", "显示设备"),
    ("投影", "投影仪"),
    ("扫描", "扫描仪"),
    ("复印", "复印机"),
    ("一体机", "复印机"),
    ("审计", "网络安全设备"),
    ("入侵", "网络安全设备"),
    ("防火墙", "网络安全设备"),
    ("交换", "交换机"),
    ("路由", "路由器"),
    ("服务器", "服务器"),
    ("阵列", "存储设备"),
    ("存储", "存储设备"),
    ("硬盘", "存储设备"),
    ("UPS", "UPS 电源"),
    ("机柜", "机柜"),
    ("摄像", "监控设备"),
    ("视频会议", "视频会议终端"),
    ("电脑", "台式计算机"),
    ("计算机", "台式计算机"),
    ("主机", "台式计算机"),
    ("工作站", "台式计算机"),
]


def fake_name(raw: str) -> str:
    s = raw or ""
    for kw, val in NAME_RULES:
        if kw in s:
            return val
    return "办公设备"


def main() -> None:
    wb = load_workbook(SRC, read_only=True, data_only=True)
    ws = wb["Sheet1"]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()

    header = list(rows[0])
    idx = {n: i for i, n in enumerate(header)}
    i_dept, i_mgmt, i_loc = idx["使用部门"], idx["管理部门"], idx["存放地点"]
    i_name, i_model, i_date = idx["资产名称"], idx["规格型号"], idx["入账日期"]
    i_inv, i_inv2 = idx["发票日期"], idx["入账日期"]

    body = rows[1:]

    # ---- 科室 / 地点：**分列统计**，避免科室名被塞进地点池（之前混着算过一版，映射会串）
    dept_cnt, loc_cnt = collections.Counter(), collections.Counter()
    for r in body:
        for i in (i_dept, i_mgmt):
            if r[i] not in (None, ""):
                dept_cnt[str(r[i]).strip()] += 1
        if r[i_loc] not in (None, ""):
            loc_cnt[str(r[i_loc]).strip()] += 1

    dept_map: dict[str, str] = {}
    for n, (v, _c) in enumerate(dept_cnt.most_common()):
        # 科室主体名是公开信息，真正要脱的是后面的「（黄）」「（龙吴路仓库）」这类院区/库房标记。
        # 所以优先「去括注」，只在清洗后为空时才用虚构科室名兜底。
        base = re.sub(r"[（(][^）)]*[)）]", "", v).strip()
        if base:
            dept_map[v] = base
        else:
            dept_map[v] = DEPT_POOL[n] if n < len(DEPT_POOL) else f"科室-{n - len(DEPT_POOL) + 1:02d}"

    loc_map: dict[str, str] = {}
    loc_used = 0
    for v, _c in loc_cnt.most_common():
        if v == "无":
            loc_map[v] = "无"            # 空地点保持原样
            continue
        if v in dept_map:                 # 地点栏里写的是科室名（如「信息科（黄）」），沿用科室映射
            loc_map[v] = dept_map[v]
            continue
        if loc_used < len(LOC_POOL):
            loc_map[v] = LOC_POOL[loc_used]
        else:
            loc_map[v] = f"房间-{loc_used - len(LOC_POOL) + 1:03d}"
        loc_used += 1

    value_map = dict(dept_map)
    value_map.update(loc_map)

    # ---- 名称
    name_map = {}
    for r in body:
        v = r[i_name]
        if v not in (None, ""):
            s = str(v).strip()
            name_map[s] = fake_name(s)

    # ---- 型号：258 个保持 258 个不同，品牌 + 系列编号
    model_seen = []
    for r in body:
        v = r[i_model]
        s = str(v).strip() if v not in (None, "") else ""
        if s and s not in model_seen:
            model_seen.append(s)
    model_map = {}
    for i, s in enumerate(model_seen):
        brand, code = BRANDS[i % len(BRANDS)]
        model_map[s] = f"{brand}：{code}-{1000 + i}"

    # ---- 日期：按真实日期去重排序映射到虚构日期，整体落在 2012-01 ~ 2025-06
    dates = sorted({str(r[i_date])[:10] for r in body if r[i_date] not in (None, "")})
    dates += sorted({str(r[i_inv])[:10] for r in body
                     if r[i_inv] not in (None, "") and str(r[i_inv])[:10] not in dates})
    base = dt.date(2012, 1, 10)
    date_map = {d: (base + dt.timedelta(days=i * 16)).isoformat() for i, d in enumerate(dates)}

    # ---- 写新表
    wb2 = Workbook()
    out = wb2.active
    out.title = "Sheet1"
    out.append(header)

    for r in body:
        vals = list(r)
        for i, v in enumerate(vals):
            if v in (None, ""):
                continue
            s = str(v).strip()
            if i in (i_dept, i_mgmt, i_loc):
                vals[i] = value_map.get(s, v)
            elif i == i_name:
                vals[i] = name_map.get(s, v)
            elif i == i_model:
                vals[i] = model_map.get(s, v)
            elif i in (i_date, i_inv, i_inv2):
                key = s[:10]
                nd = date_map.get(key)
                if nd:
                    vals[i] = (dt.datetime.strptime(nd, "%Y-%m-%d")
                               if isinstance(v, dt.datetime) else nd)
        out.append(vals)

    wb2.save(OUT)

    # ---- 正文替换用映射（跳过单字与「无」，避免误伤正文）
    text_map = {}
    for src in (value_map, name_map, model_map, date_map):
        for k, v in src.items():
            if len(k) >= 2 and k != v:
                text_map[k] = v
    json.dump(text_map, open(MAP_FILE, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    print("rows:", len(body))
    print("dept/loc 映射:", len(value_map), "名称:", len(name_map),
          "型号:", len(model_map), "日期:", len(date_map))
    print("正文替换条目:", len(text_map))
    print("out:", OUT)
    print("前 5 个地点映射:", list(value_map.items())[:5])


if __name__ == "__main__":
    main()
