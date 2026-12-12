# -*- coding: utf-8 -*-
"""共享视觉主题：C2 纸面色板 + C3「标签工坊 / Label Atelier」语言。

本模块只负责样式（配色、字体、间距、ttk Style），不含任何业务判断、事件
绑定、配置读写或几何布局逻辑。所有窗口在构建控件前调用 :func:`apply_theme`
即可获得一致的视觉；重复调用是幂等的。

设计约束：
- 只使用标准库 tkinter / ttk，不引入第三方 UI 依赖。
- 色值集中在下方常量，业务代码不直接写死颜色。
- 样式名保持兼容：``Big.TButton`` 仍是主操作样式，``Title.TLabel`` /
  ``Hint.TLabel`` / ``Identity.TLabel`` 仍按原有语义使用。
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

# ---------------------------------------------------------------- 色板 ----
# C2 基础色（与回归基线第 7 节一致）
PAPER = "#F4F1EA"            # 暖灰纸面：窗口与 Panel 底色
SURFACE = "#FBF9F4"          # 抬升表面：输入槽、卡片、选中 Tab
SUNKEN = "#EBE7DD"           # 下沉表面：表头、槽底、只读区
INK = "#2E2B26"              # 墨色正文
INK_MUTED = "#625E55"        # 次级文字
BORDER = "#DCD6C8"           # 轻边框
BORDER_STRONG = "#C6BFB0"    # 重边框
BRICK = "#A8412F"            # 砖红强调（主操作）
BRICK_DEEP = "#8E3828"       # 砖红加深（hover / 强调）
BRICK_DARK = "#783022"       # 砖红最暗（pressed）
BRICK_TINT = "#EDD8D2"       # 砖红浅底（冻结图标已冻结状态的窗格底色）

# 主题衍生色（仍在同一纸面/砖红体系内）
WHITE = "#FFFDF9"            # 票据高光，不使用纯白刺眼底
SELECT_BG = "#DCD2C3"        # 纸面选中色
SELECT_ACTIVE = "#E4DBCE"    # 纸面 hover 色
DISABLED_FG = "#9A9488"      # 禁用文字
DANGER = "#7C2D22"           # 停止 / 危险：深砖红
DANGER_HOVER = "#69251C"
DANGER_PRESS = "#561E17"

# ---------------------------------------------------------------- 字体 ----
# 可读性基线（2026-12-12）：正文 11pt、辅助 10pt、标题 14pt 加粗。
FONT_FAMILY = "微软雅黑"
FONT_SMALL = (FONT_FAMILY, 10)
FONT_BODY = (FONT_FAMILY, 11)
FONT_HEADING = (FONT_FAMILY, 11, "bold")
FONT_TITLE = (FONT_FAMILY, 14, "bold")
FONT_BUTTON = (FONT_FAMILY, 11, "bold")

# ---------------------------------------------------------------- 间距 ----
BTN_PAD_X = 12               # 三类按钮共用，保证 34px 模切按钮高度一致
BTN_PAD_Y = 5
FIELD_PAD_X = 6              # 票据输入槽 / 印刷选择键内边距
FIELD_PAD_Y = 6              # 11pt 文字 + 内边距 ≈ 33px，与 34px 外框齐平
CELL_PAD_X = 6
CELL_PAD_Y = 5

# 供 Tk 原生控件（Canvas / Text / Listbox）复用的颜色，避免各处再写色值。
TK_COLORS = {
    "paper": PAPER,
    "surface": SURFACE,
    "sunken": SUNKEN,
    "ink": INK,
    "muted": INK_MUTED,
    "border": BORDER_STRONG,
    "brick": BRICK,
}

# 记录被当前 Tk 版本拒绝的样式项；仅用于诊断，不影响运行。
REJECTED: list[str] = []


def _safe(style: ttk.Style, name: str, **kwargs) -> None:
    """配置样式；当前 Tk 版本不支持的选项静默跳过并记录。"""
    try:
        style.configure(name, **kwargs)
    except tk.TclError as exc:
        REJECTED.append(f"{name}: {exc}")


def _map(style: ttk.Style, name: str, **kwargs) -> None:
    try:
        style.map(name, **kwargs)
    except tk.TclError as exc:
        REJECTED.append(f"{name} (map): {exc}")


def _named_fonts(root) -> None:
    """把 Tk 标准命名字体固定为 11pt，避免同一进程再次建窗时被系统 DPI 放大。

    Tk 只在解释器启动时按当时缩放换算命名字体；后续 ``tk scaling 1.0``
    不会再改已创建的字体。多个窗口/多次截图时会出现搜索框等 ttk 默认字体
    控件被放大，这里显式收敛，保证 1100/1260/1440 三档字号一致。
    """
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont",
                 "TkHeadingFont", "TkCaptionFont", "TkSmallCaptionFont",
                 "TkIconFont", "TkTooltipFont"):
        try:
            tkfont.nametofont(name, root=root).configure(
                family=FONT_FAMILY, size=11)
        except tk.TclError:
            pass


def _base(style: ttk.Style) -> None:
    _safe(style, ".", font=FONT_BODY, background=PAPER, foreground=INK,
          bordercolor=BORDER, disabledforeground=DISABLED_FG,
          insertcolor=BRICK, selectbackground=SELECT_BG,
          selectforeground=INK, troughcolor=SUNKEN)


def _frames_and_labels(style: ttk.Style) -> None:
    _safe(style, "TFrame", background=PAPER, bordercolor=BORDER,
          lightcolor=SURFACE, darkcolor=BORDER, relief="flat")
    _safe(style, "TLabel", background=PAPER, foreground=INK, font=FONT_BODY)
    _safe(style, "Title.TLabel", background=PAPER, foreground=INK,
          font=FONT_TITLE)
    _safe(style, "Hint.TLabel", background=PAPER, foreground=INK_MUTED,
          font=FONT_SMALL)
    _safe(style, "Identity.TLabel", background=PAPER, foreground=BRICK_DEEP,
          font=FONT_SMALL)
    _safe(style, "TSeparator", background=BORDER_STRONG)


def _buttons(style: ttk.Style) -> None:
    # 普通：C3 模切纸标签，浅纸面底、实线纸边、墨字与砖红焦点。
    pad = (BTN_PAD_X, BTN_PAD_Y)
    _safe(style, "TButton", font=FONT_BUTTON, padding=pad,
          borderwidth=1, relief="solid", background=SURFACE,
          foreground=INK, bordercolor=BORDER_STRONG,
          lightcolor=SURFACE, darkcolor=BORDER_STRONG,
          focuscolor=BRICK)
    _map(style, "TButton",
         background=[("disabled", SUNKEN), ("pressed", SELECT_BG),
                     ("active", SELECT_ACTIVE), ("!disabled", SURFACE)],
         foreground=[("disabled", DISABLED_FG), ("!disabled", INK)],
         bordercolor=[("focus", BRICK), ("active", INK_MUTED),
                      ("!disabled", BORDER_STRONG)],
         lightcolor=[("pressed", SUNKEN), ("!disabled", SURFACE)],
         darkcolor=[("pressed", BORDER_STRONG),
                    ("!disabled", BORDER_STRONG)])

    # 主操作：砖红印刷控制键，使用内高光模拟效果图的凸起纸面。
    for name in ("Primary.TButton", "Big.TButton"):
        _safe(style, name, font=FONT_BUTTON, padding=pad,
              borderwidth=1, relief="solid", background=BRICK,
              foreground=WHITE, bordercolor=BRICK_DEEP,
              lightcolor=WHITE, darkcolor=BRICK_DEEP,
              focuscolor=BRICK_DARK)
        _map(style, name,
             background=[("disabled", SUNKEN), ("pressed", BRICK_DARK),
                         ("active", BRICK_DEEP), ("!disabled", BRICK)],
             foreground=[("disabled", DISABLED_FG), ("!disabled", WHITE)],
             bordercolor=[("focus", BRICK_DARK), ("!disabled", BRICK_DEEP)],
             lightcolor=[("pressed", BRICK_DEEP), ("!disabled", WHITE)],
             darkcolor=[("!disabled", BRICK_DEEP)])

    # 停止 / 危险：效果图使用下沉纸面 + 砖红文字和边框，避免与主操作争抢。
    _safe(style, "Danger.TButton", font=FONT_BUTTON, padding=pad,
          borderwidth=1, relief="solid", background=SUNKEN,
          foreground=DANGER, bordercolor=DANGER_PRESS,
          lightcolor=SURFACE, darkcolor=BORDER_STRONG,
          focuscolor=DANGER_PRESS)
    _map(style, "Danger.TButton",
         background=[("disabled", SUNKEN), ("pressed", SELECT_BG),
                     ("active", SELECT_ACTIVE), ("!disabled", SUNKEN)],
         foreground=[("disabled", DISABLED_FG), ("!disabled", DANGER)],
         bordercolor=[("focus", DANGER_PRESS), ("!disabled", DANGER_HOVER)],
         lightcolor=[("pressed", BORDER_STRONG), ("!disabled", SURFACE)],
         darkcolor=[("!disabled", BORDER_STRONG)])


def _fields(style: ttk.Style) -> None:
    # 输入框：票据输入槽 —— 抬升纸面、细边框、聚焦时高光与砖红插入符
    field_pad = (FIELD_PAD_X, FIELD_PAD_Y)
    _safe(style, "TEntry", fieldbackground=SURFACE, foreground=INK,
          bordercolor=BORDER_STRONG, lightcolor=BORDER,
          darkcolor=BORDER_STRONG, insertcolor=BRICK, font=FONT_BODY,
          padding=field_pad, relief="flat")
    _map(style, "TEntry",
         fieldbackground=[("disabled", SUNKEN), ("focus", WHITE),
                          ("!disabled", SURFACE)],
         foreground=[("disabled", DISABLED_FG), ("!disabled", INK)],
         bordercolor=[("focus", BRICK), ("invalid", BRICK),
                      ("!disabled", BORDER_STRONG)])

    # 下拉：印刷选择键 —— 同样的票据槽 + 砖红箭头
    _safe(style, "TCombobox", fieldbackground=SURFACE, foreground=INK,
          bordercolor=BORDER_STRONG, lightcolor=BORDER,
          darkcolor=BORDER_STRONG, arrowcolor=BRICK, insertcolor=BRICK,
          font=FONT_BODY, padding=field_pad, relief="flat")
    _map(style, "TCombobox",
         fieldbackground=[("disabled", SUNKEN), ("focus", WHITE),
                          ("!disabled", SURFACE)],
         foreground=[("disabled", DISABLED_FG), ("!disabled", INK)],
         bordercolor=[("focus", BRICK), ("!disabled", BORDER_STRONG)],
         arrowcolor=[("active", BRICK_DEEP), ("!disabled", BRICK)])
    # 下拉弹层（Tk 8.6.10+ 支持；旧版本由 _safe 跳过）
    _safe(style, "TCombobox.Listbox", background=SURFACE, foreground=INK,
          selectbackground=SELECT_BG, selectforeground=INK,
          bordercolor=BORDER_STRONG, lightcolor=SURFACE,
          darkcolor=BORDER_STRONG, relief="flat")

    # 模切印章：复选框 / 单选框。选中时印章填砖红、勾/点反白。
    for name in ("TCheckbutton", "TRadiobutton"):
        _safe(style, name, background=PAPER, foreground=INK,
              indicatorbackground=SURFACE, indicatorcolor=SURFACE,
              indicatorforeground=BRICK, selectcolor=BRICK,
              bordercolor=BORDER, padding=(4, 3))
        _map(style, name,
             background=[("active", SELECT_ACTIVE), ("!disabled", PAPER)],
             foreground=[("disabled", DISABLED_FG), ("!disabled", INK)],
             indicatorbackground=[("selected", BRICK),
                                  ("!disabled", SURFACE)],
             indicatorcolor=[("selected", WHITE),
                             ("!disabled", BORDER_STRONG)],
             indicatorforeground=[("selected", WHITE),
                                  ("!disabled", BRICK)])

    _safe(style, "TSpinbox", fieldbackground=SURFACE, foreground=INK,
          bordercolor=BORDER_STRONG, lightcolor=BORDER,
          darkcolor=BORDER_STRONG, arrowcolor=BRICK, insertcolor=BRICK,
          font=FONT_BODY, padding=field_pad, relief="flat")
    _map(style, "TSpinbox",
         fieldbackground=[("disabled", SUNKEN), ("focus", WHITE),
                          ("!disabled", SURFACE)],
         foreground=[("disabled", DISABLED_FG), ("!disabled", INK)],
         bordercolor=[("focus", BRICK), ("!disabled", BORDER_STRONG)],
         arrowcolor=[("active", BRICK_DEEP), ("!disabled", BRICK)])


def _data_widgets(style: ttk.Style) -> None:
    # 数据表：保持不透明、高对比；选中行用纸面色而非系统蓝
    _safe(style, "Treeview", background=WHITE, fieldbackground=WHITE,
          foreground=INK, bordercolor=BORDER_STRONG, lightcolor=BORDER,
          darkcolor=BORDER_STRONG, rowheight=30, font=FONT_BODY)
    _map(style, "Treeview",
         background=[("selected", SELECT_BG)],
         fieldbackground=[("selected", SELECT_BG)],
         foreground=[("selected", INK)])
    _safe(style, "Treeview.Heading", background=SUNKEN, foreground=INK,
          bordercolor=BORDER_STRONG, lightcolor=SURFACE,
          darkcolor=BORDER_STRONG, font=FONT_HEADING, relief="flat",
          padding=(CELL_PAD_X, CELL_PAD_Y))
    _map(style, "Treeview.Heading",
         background=[("active", SELECT_ACTIVE), ("!disabled", SUNKEN)],
         foreground=[("!disabled", INK)],
         bordercolor=[("!disabled", BORDER_STRONG)])

    # 冻结表格表头：纸面表头；冻结状态由 18×18 窗格图标自绘，不使用按钮样式。
    _safe(style, "Head.TLabel", background=SUNKEN, foreground=INK,
          font=FONT_HEADING, padding=(0, 0))

    _safe(style, "TNotebook", background=PAPER, bordercolor=BORDER_STRONG,
          lightcolor=SURFACE, darkcolor=BORDER_STRONG)
    _safe(style, "TNotebook.Tab", background=SUNKEN, foreground=INK_MUTED,
          bordercolor=BORDER_STRONG, lightcolor=SUNKEN, darkcolor=BORDER,
          font=FONT_BODY, padding=(12, 6))
    _map(style, "TNotebook.Tab",
         background=[("selected", SURFACE), ("active", SELECT_ACTIVE),
                     ("!disabled", SUNKEN)],
         foreground=[("selected", BRICK_DEEP), ("!disabled", INK_MUTED)],
         bordercolor=[("selected", BRICK), ("!disabled", BORDER)])

    _safe(style, "TLabelframe", background=PAPER, bordercolor=BORDER_STRONG,
          lightcolor=SURFACE, darkcolor=BORDER_STRONG, relief="groove",
          padding=8)
    _safe(style, "TLabelframe.Label", background=PAPER, foreground=INK,
          font=FONT_HEADING)

    for name in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
        _safe(style, name, background=BORDER_STRONG, troughcolor=SUNKEN,
              bordercolor=BORDER, arrowcolor=BRICK, lightcolor=SURFACE,
              darkcolor=BORDER_STRONG, relief="flat")
        _map(style, name,
             background=[("active", BRICK), ("!disabled", BORDER_STRONG)],
             arrowcolor=[("active", WHITE), ("!disabled", BRICK)])

    for name in ("Horizontal.TProgressbar", "Vertical.TProgressbar"):
        _safe(style, name, background=BRICK, troughcolor=SUNKEN,
              bordercolor=BORDER_STRONG, lightcolor=BRICK,
              darkcolor=BRICK_DEEP, relief="flat")


def apply_theme(root) -> ttk.Style:
    """在窗口根节点安装共享主题，返回可用于局部微调的 Style。

    只改样式数据库与根背景，不创建 / 销毁控件，不改任何几何参数。
    """
    style = ttk.Style(root)
    try:
        style.theme_use("clam")      # clam 对纸面配色支持最完整
    except tk.TclError:
        pass                         # 极简 Tk 构建下退回默认主题
    try:
        root.configure(background=PAPER)
    except (tk.TclError, AttributeError):
        pass
    _named_fonts(root)
    _base(style)
    _frames_and_labels(style)
    _buttons(style)
    _fields(style)
    _data_widgets(style)
    return style


def paint_tk(widget, role: str = "surface") -> None:
    """给 Tk 原生控件刷纸面配色；不触碰几何、事件与状态。"""
    colors = {
        "paper": (PAPER, BORDER),
        "surface": (SURFACE, BORDER_STRONG),
        "sunken": (SUNKEN, BORDER_STRONG),
    }
    bg, border = colors.get(role, colors["surface"])
    try:
        widget.configure(background=bg, highlightbackground=border)
    except (tk.TclError, AttributeError):
        pass
