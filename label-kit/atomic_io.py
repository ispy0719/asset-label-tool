# -*- coding: utf-8 -*-
"""配置类 JSON 的原子写：同目录临时文件 + fsync + os.replace。

为什么必须原子写：配置保存过程中断电、崩溃、磁盘满或被占用时，直接
``open(path, "w")`` 会把原文件截断，留下半截 JSON；下次启动解析失败就
回退默认值，用户的模板/覆盖/设置全部丢失且没有任何提示。

约定：
- 写入失败一律向上抛异常（由调用方弹窗告知），绝不静默吞掉；
- 目标文件在成功替换前保持不变；临时文件在失败时清理。
"""
from __future__ import annotations

import json
import os
import tempfile


def atomic_write_json(path: str, data, *, indent: int = 2) -> None:
    """把 ``data`` 以 UTF-8 JSON 原子写入 ``path``；失败抛异常。"""
    target = os.path.abspath(path)
    folder = os.path.dirname(target) or "."
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-json-", suffix=".json", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, target)
    finally:
        # 成功时 tmp 已被 replace 移走；失败时删除半截临时文件。
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
