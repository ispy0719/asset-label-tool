"""拼音首字母，零依赖。

GB2312 一级汉字（区位 1601~5590）就是按拼音顺序排的，所以只要知道每个
拼音首字母那一组的**首字**，拿区位码一比就能定出任意一级汉字属于哪一组。
这样不用装 pypinyin，换台电脑也能跑。

「信息科（黄）」→ "xxkh"，「地下室」→ "dxs"，「HP pro6300」→ "hppro6300"。
标点、括号、空格一律跳过，免得打 "xxkh" 却因为中间的括号匹配不上。
"""

# 各拼音首字母组的首字（GB2312 一级汉字按拼音排序的组界）
_BOUNDARY = [
    ("a", "啊"), ("b", "八"), ("c", "擦"), ("d", "搭"), ("e", "蛾"),
    ("f", "发"), ("g", "噶"), ("h", "哈"), ("j", "击"), ("k", "喀"),
    ("l", "垃"), ("m", "妈"), ("n", "拿"), ("o", "哦"), ("p", "啪"),
    ("q", "期"), ("r", "然"), ("s", "撒"), ("t", "塌"), ("w", "挖"),
    ("x", "昔"), ("y", "压"), ("z", "匝"),
]

# 多音字按常用读音钉死（GB2312 的排序只认字典里的那一个音）
_OVERRIDE = {
    "长": "c", "重": "c", "行": "x", "地": "d", "调": "d", "都": "d",
    "分": "f", "干": "g", "和": "h", "会": "h", "角": "j", "结": "j",
    "看": "k", "量": "l", "区": "q", "少": "s", "为": "w", "系": "x",
    "校": "x", "药": "y", "应": "y", "脏": "z", "只": "z", "种": "z",
}


def _quwei(ch: str) -> int:
    """汉字的 GB2312 区位码（区号×100+位号）。"""
    b = ch.encode("gb2312")
    return (b[0] - 0xA0) * 100 + (b[1] - 0xA0)


def _build_tables():
    table, starts = {}, []
    for letter, ch in _BOUNDARY:
        q = _quwei(ch)
        starts.append((q, letter))
        # 同一组里的字，从首字到下一组首字之前，区间里有多少个位置不知道，
        # 但查表时只要找「不大于它的最大组界」即可，不需要知道区间长度
    for hi in range(0xB0, 0xD8):            # 一级汉字：16~55 区
        for lo in range(0xA1, 0xFF):
            try:
                ch = bytes([hi, lo]).decode("gb2312")
            except UnicodeDecodeError:
                continue
            q = (hi - 0xA0) * 100 + (lo - 0xA0)
            letter = "?"
            for qq, L in starts:
                if q >= qq:
                    letter = L
                else:
                    break
            table[ch] = _OVERRIDE.get(ch, letter)
    return table


_TABLE = _build_tables()
_CACHE = {}


def first_letters(text: str) -> str:
    """取文本的拼音首字母串：汉字取首字母，字母数字保留（转小写），其余丢掉。"""
    if not text:
        return ""
    hit = _CACHE.get(text)
    if hit is not None:
        return hit
    out = []
    for ch in text:
        if ch.isascii():
            if ch.isalnum():
                out.append(ch.lower())
        elif ch in _OVERRIDE:
            out.append(_OVERRIDE[ch])
        else:
            L = _TABLE.get(ch)
            if L:
                out.append(L)
    res = "".join(out)
    if len(_CACHE) < 20000:
        _CACHE[text] = res
    return res


def hit(text: str, kw: str) -> bool:
    """关键词是否命中文本。

    两条路：原文包含（中文、英文、编号都能打），或拼音首字母**从头匹配**。
    首字母只认前缀，不认中间：不然打 "ck" 会命中「在线存储扩容」(zx**ck**r)
    这种，噪声比命中还多。要打中间的字就按中文打。
    """
    if not kw:
        return True
    if kw in text.lower():
        return True
    if kw.isascii() and kw.isalnum():
        return first_letters(text).startswith(kw)
    return False
