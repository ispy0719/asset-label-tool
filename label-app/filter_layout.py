# -*- coding: utf-8 -*-
"""动态筛选栏的纯布局计算：字段名在上、控件在下的四列网格。

本模块不依赖 Tkinter，主界面只读取这里计算出的列数、行列位置和统一控件
尺寸。窗口变宽维持四列，变窄时按最小单元格宽度自动降列，不压缩字号、
不截断标签、不出现横向滚动。
"""
from __future__ import annotations

CONTROL_HEIGHT_PX = 34      # 输入 / 单选 / 多选 / 日期区间共用外框高度
LABEL_HEIGHT_PX = 23        # 字段名行高度（10pt 微软雅黑标签的实际请求高度）
LABEL_CONTROL_GAP_PX = 3    # 字段名与控件之间的固定垂直间距
CELL_HEIGHT_PX = LABEL_HEIGHT_PX + LABEL_CONTROL_GAP_PX + CONTROL_HEIGHT_PX
CELL_ROW_GAP_PX = 3         # 行与行之间的固定垂直间距
CELL_COL_GAP_PX = 10        # 列与列之间的固定水平间距
MIN_CELL_WIDTH_PX = 180     # 低于此宽度改降列，保证文字不截断
MAX_COLUMNS = 4             # 1440 / 1260 目标宽度下固定四列
MAX_VISIBLE_ROWS = 3        # 筛选区域最多显示 3 行，超出后右侧竖向滚动
BUTTON_GAP_PX = 6           # 顶部“收起筛选 / 筛选配置…”之间的固定小间距


def columns_for_width(available_width, max_columns=MAX_COLUMNS):
    """按可用宽度返回列数（1..max_columns），保证每格不小于最小宽度。"""
    available = max(1, int(available_width or 0))
    limit = max(1, int(max_columns or 1))
    for columns in range(limit, 0, -1):
        needed = columns * MIN_CELL_WIDTH_PX + (columns - 1) * CELL_COL_GAP_PX
        if needed <= available:
            return columns
    return 1


def cell_width(available_width, columns, gap=CELL_COL_GAP_PX,
               min_width=MIN_CELL_WIDTH_PX):
    """返回等宽网格中单个单元格的像素宽度。"""
    available = max(1, int(available_width or 0))
    columns = max(1, int(columns or 1))
    width = (available - gap * (columns - 1)) // columns
    return max(int(min_width), width)


def grid_position(index, columns):
    """第 index 个字段在给定列数下的 (行, 列)。"""
    columns = max(1, int(columns or 1))
    index = max(0, int(index))
    return index // columns, index % columns


def row_count(item_count, columns):
    """给定条目数与列数需要的行数。"""
    columns = max(1, int(columns or 1))
    return (max(0, int(item_count)) + columns - 1) // columns


def visible_rows(total_rows, max_rows=MAX_VISIBLE_ROWS):
    """筛选区域实际显示的行数：不超过 max_rows。"""
    total = max(0, int(total_rows))
    return min(total, max(1, int(max_rows)))


def viewport_height(rows):
    """显示 rows 行筛选字段所需的视口高度（含行间距）。"""
    return max(0, int(rows)) * (CELL_HEIGHT_PX + CELL_ROW_GAP_PX)


def needs_scroll(total_rows, max_rows=MAX_VISIBLE_ROWS):
    """总行数超过可见行数时需要竖向滚动条。"""
    return max(0, int(total_rows)) > max(1, int(max_rows))
