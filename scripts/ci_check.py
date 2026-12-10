# -*- coding: utf-8 -*-
"""CI 自检：不碰界面、不碰真实台账，用合成数据跑通「读表 → 渲染 → 扫码」。

真实资产表不进仓库（见 .gitignore），所以这里现造一张小表，覆盖几种典型行：
正常行、超长型号、只有资产编号没有财政编号，以及一行两个编号全空（应被跳过）。

用法：
    python scripts/ci_check.py            # 全过退出码 0，任一失败退出码 1
环境变量：
    LABEL_FONT 指定字体文件（Linux CI 里没有 simhei.ttf，换成文泉驿/Noto）
"""
from __future__ import annotations

import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "label-kit"))
sys.path.insert(0, os.path.join(ROOT, "label-app"))

from label_renderer import (LabelRenderer, read_any_sheet, verify,   # noqa: E402
                            DEFAULT_FONT, primary_code)
import pinyin                                                        # noqa: E402

FONT = os.environ.get("LABEL_FONT") or DEFAULT_FONT
FAILED = []


def check(name: str, ok: bool, detail: str = ""):
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}{('  ' + detail) if detail else ''}")
    if not ok:
        FAILED.append(name)


def build_sheet(path: str) -> None:
    """造一张只有 4 行的小表，表头故意打乱顺序、夹一列无关的备注。"""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(["备注", "归属", "资产名称", "财政编号", "使用状况", "规格型号",
               "资产编号", "使用部门", "存放地点", "入账日期",
               "管理部门", "资产分类代码"])
    ws.append(["", "信息", "网络审计", "310000E70000000000000001", "在用",
               "天融信：TopAudit", "06-71-1-6-07-0306-0001", "信息科", "机房",
               "2025-11-19", "信息科", "安全审计设备"])
    ws.append(["", "后勤", "针式打印机", "310000E70000000000000002", "暂存",
               "得实：DS320 另附：电源线、数据线", "06-71-1-6-07-0306-0002",
               "财务科", "财务仓库", "2019-03-08", "财务科", "针式打印机"])
    # 只有资产编号（分批盘点表常见），主标识应自动顶成资产编号
    ws.append(["", "后勤", "激光打印机", "", "待报",
               "惠普：HP pro6300 打印服务器附带网线一根用于连接内网交换机端口",
               "06-71-1-6-07-0306-0003", "总务科", "总务仓库", "2021-06-30",
               "总务科", "激光式打印机"])
    # 两个编号全空：出不了标签，必须被跳过而不是当成一台设备
    ws.append(["", "信息", "显示器", "", "在用", "DELL：P2419H", "", "信息科", "机房",
               "2022-01-05", "信息科", "显示器"])
    wb.save(path)


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="label_ci_")
    xlsx = os.path.join(tmp, "sample.xlsx")
    build_sheet(xlsx)

    print("1) 读表")
    rows, meta = read_any_sheet(xlsx)
    check("读到 3 台（两编号全空的那行被跳过）",
          len(rows) == 3 and meta.get("skipped") == 1,
          f"count={len(rows)} skipped={meta.get('skipped')}")
    check("十一个字段全部识别", not meta.get("missing"),
          f"missing={meta.get('missing')}")
    check("备注列没被误当成某个字段", len(set(meta["columns"].values())) ==
          len(meta["columns"]), str(meta["columns"]))
    no_cz = [r for r in rows if not r["cz"]]
    check("缺财政编号的行用资产编号顶主标识",
          len(no_cz) == 1 and primary_code(no_cz[0])[2] is False,
          primary_code(no_cz[0])[0] if no_cz else "无缺号行")

    print("2) 渲染 + 版面体检")
    r = LabelRenderer(dpi=203, font_path=FONT)
    for it in rows:
        probs = r.audit(it)
        check(f"版面无溢出 · {it['cz'] or it['zc']}", not probs, str(probs))
    check("型号里的「另附：」已清掉",
          all("另附" not in (it["model"] or "") for it in rows))

    print("3) 扫码校验（原图 + 热敏劣化模拟）")
    for it in rows:
        v = verify(r.render(it), r.qr_payload(it))
        if v.get("skipped"):
            check("zxing-cpp 已安装", False, "pip install zxing-cpp")
            break
        check(f"7 字段全解出 · {it['cz'] or it['zc']}",
              v.get("ok") is True, f"fields={v.get('fields')}/7 "
              f"raw={bool(v.get('ok_raw'))} degraded={bool(v.get('ok_degraded'))}")

    print("4) 拼音首字母")
    check("信息科（黄）→ xxkh", pinyin.first_letters("信息科（黄）") == "xxkh")
    check("标点空格被跳过", pinyin.first_letters("HP pro6300") == "hppro6300")
    check("标题带括号也能前缀命中", pinyin.hit("信息科（黄）", "xxk"))
    check("首字母只认前缀，不认中间",
          not pinyin.hit("在线存储扩容", "ck"))
    check("中文关键词仍按原文包含", pinyin.hit("票据打印机", "打印"))

    print()
    if FAILED:
        print(f"失败 {len(FAILED)} 项：{'、'.join(FAILED)}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
