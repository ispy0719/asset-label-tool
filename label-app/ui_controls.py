# -*- coding: utf-8 -*-
"""C3 模切表单控件：票据输入槽、印刷选择键、日期区间槽与 Canvas 模切按钮。

本模块只负责外观与基础交互（悬停、聚焦、按下、禁用），不含筛选、配置、
打印等业务判断。主界面动态筛选栏的四类控件和主界面命令按钮共用这里，
从而保证：同一外框宽高、同一基线、同一砖红细节。

设计对齐 ``C3-表单控件优化版`` / ``C3-按钮优化版``：
- 外框 34px 高、1px 实线纸边、左侧内嵌砖红定位线；
- 输入/下拉/日期/多选共用同一 ``FieldSlot`` 外框；
- 按钮用 Canvas 自绘模切纸标签：浅纸面、实线纸边、右侧齿孔、
  悬停上浮 1px、按下下沉 1px、主操作砖红凸起、停止下沉砖红字。
"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import ui_theme

CONTROL_HEIGHT = 34          # 四类筛选控件统一外框高度
BUTTON_HEIGHT = 34           # 三类按钮统一高度
ICON_SIZE = 30               # 紧凑图标按钮边长（模板预览工具栏前进/撤回）
FIELD_FONT = (ui_theme.FONT_FAMILY, 11)
BUTTON_FONT = (ui_theme.FONT_FAMILY, 11, "bold")

_ENTRY_BG_OPTIONS = ("background", "readonlybackground", "disabledbackground")


def _rounded_rect(canvas, x1, y1, x2, y2, radius=3, **kwargs):
    """Canvas 没有圆角矩形，用平滑多边形近似 C3 的 3px 小圆角。"""
    r = max(0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=16, **kwargs)


class FieldSlot(tk.Frame):
    """票据输入槽外框：统一 34px 高、实线纸边、左侧砖红定位线。

    子类只需要把可编辑控件放进 ``self.content``，并用 :meth:`track`
    登记背景色，即可共享 hover / focus / disabled 三态绘制。
    """

    def __init__(self, master, height=CONTROL_HEIGHT, accent=True,
                 disabled=False, width=None):
        options = dict(bd=0, highlightthickness=1,
                       highlightbackground=ui_theme.BORDER_STRONG,
                       background=ui_theme.SURFACE, height=height)
        if width is not None:
            options["width"] = int(width)
        super().__init__(master, **options)
        self.pack_propagate(False)
        self._height = int(height)
        self._disabled = bool(disabled)
        self._hover = False
        self._focus = False
        self._tracked = []

        self.accent = None
        if accent:
            self.accent = tk.Frame(self, width=2, background=ui_theme.BRICK,
                                   bd=0, highlightthickness=0)
            self.accent.pack(side="left", fill="y", padx=(3, 0), pady=4)
        self.content = tk.Frame(self, background=ui_theme.SURFACE, bd=0,
                                highlightthickness=0)
        self.content.pack(side="left", fill="both", expand=True,
                          padx=((5 if accent else 6), 4))
        self.bind("<Enter>", self._on_enter, add="+")
        self.bind("<Leave>", self._on_leave, add="+")
        self._paint()

    # -- 三态跟踪 --
    def track(self, widget, *bg_options):
        """登记子控件：悬停 / 聚焦时一起变色，保持外框统一。"""
        self._tracked.append((widget, bg_options or _ENTRY_BG_OPTIONS))
        widget.bind("<Enter>", self._on_enter, add="+")
        widget.bind("<Leave>", self._on_leave, add="+")
        widget.bind("<FocusIn>", self._on_focus_in, add="+")
        widget.bind("<FocusOut>", self._on_focus_out, add="+")
        return widget

    def _on_enter(self, _event=None):
        if self._hover:
            return
        self._hover = True
        self._paint()

    def _on_leave(self, event=None):
        # 指针进入子控件时父外框也会收到 Leave；下一次 Enter 会立即恢复，
        # 这里保持简单，避免额外的 after 轮询。
        if not self._hover:
            return
        self._hover = False
        self._paint()

    def _on_focus_in(self, _event=None):
        if self._focus:
            return
        self._focus = True
        self._paint()

    def _on_focus_out(self, event=None):
        if event is not None and event.widget is not self:
            # 同一外框内从开始日期跳到结束日期时，焦点仍在槽内。
            try:
                focused = self.focus_get()
            except (tk.TclError, KeyError):
                focused = None
            if focused is not None and self._is_inside(focused):
                return
        self._focus = False
        self._paint()

    def _is_inside(self, widget) -> bool:
        current = widget
        while current is not None:
            if current is self:
                return True
            current = getattr(current, "master", None)
        return False

    def set_disabled(self, flag=True):
        self._disabled = bool(flag)
        self._paint()

    def _paint(self):
        if self._disabled:
            bg, border = ui_theme.SUNKEN, ui_theme.BORDER
            accent, fg = ui_theme.BORDER_STRONG, ui_theme.DISABLED_FG
        elif self._focus:
            bg, border = ui_theme.SURFACE, ui_theme.BRICK
            accent, fg = ui_theme.BRICK, ui_theme.INK
        elif self._hover:
            bg, border = ui_theme.WHITE, ui_theme.INK_MUTED
            accent, fg = ui_theme.BRICK_DEEP, ui_theme.INK
        else:
            bg, border = ui_theme.SURFACE, ui_theme.BORDER_STRONG
            accent, fg = ui_theme.BRICK, ui_theme.INK
        self.configure(highlightbackground=border, background=bg)
        if self.accent is not None:
            self.accent.configure(background=accent)
        self.content.configure(background=bg)
        for widget, options in self._tracked:
            for option in options:
                try:
                    widget.configure(**{option: bg})
                except tk.TclError:
                    pass
            if isinstance(widget, tk.Entry):
                try:
                    widget.configure(foreground=fg)
                except tk.TclError:
                    pass

    # -- 印刷选择键的箭头 --
    def add_arrow(self):
        arrow = tk.Canvas(self.content, width=16, height=20, bd=0,
                          highlightthickness=0, background=ui_theme.SURFACE,
                          cursor="hand2", takefocus=0)
        arrow.pack(side="right", padx=(2, 0))
        self._paint_chevron(arrow)
        self.track(arrow, "background")
        return arrow

    @staticmethod
    def _paint_chevron(arrow, color=None):
        color = color or ui_theme.BRICK
        arrow.delete("all")
        arrow.create_line(3, 8, 8, 13, 13, 8, fill=color, width=1.4,
                          capstyle="round", joinstyle="round")
        arrow.create_line(3, 15, 13, 15, fill=color, width=1)


class InputField(FieldSlot):
    """票据输入槽：浅纸面底、可编辑，聚焦时砖红边框。"""

    def __init__(self, master, textvariable=None, state="normal", font=None,
                 **kwargs):
        super().__init__(master, disabled=(state == "disabled"), **kwargs)
        self.var = textvariable if textvariable is not None \
            else tk.StringVar()
        self.entry = tk.Entry(
            self.content, textvariable=self.var, bd=0, relief="flat",
            highlightthickness=0, background=ui_theme.SURFACE,
            foreground=ui_theme.INK, disabledbackground=ui_theme.SUNKEN,
            disabledforeground=ui_theme.DISABLED_FG,
            readonlybackground=ui_theme.SURFACE,
            insertbackground=ui_theme.BRICK, font=font or FIELD_FONT,
            state=state)
        self.entry.pack(side="left", fill="both", expand=True)
        self.track(self.entry)


class SelectField(FieldSlot):
    """印刷选择键：与输入框同外框，右侧砖红箭头，弹层选择单选值。

    保留 ``<<ComboboxSelected>>`` 虚拟事件和 ``configure(values=...)``
    接口，调用方无需感知底层由 ttk.Combobox 换成自绘控件。
    """

    def __init__(self, master, values=None, textvariable=None, font=None,
                 **kwargs):
        super().__init__(master, **kwargs)
        self.var = textvariable if textvariable is not None \
            else tk.StringVar()
        self._values = list(values or [])
        self._menu = None
        self.entry = tk.Entry(
            self.content, textvariable=self.var, bd=0, relief="flat",
            highlightthickness=0, background=ui_theme.SURFACE,
            foreground=ui_theme.INK, readonlybackground=ui_theme.SURFACE,
            disabledbackground=ui_theme.SUNKEN,
            disabledforeground=ui_theme.DISABLED_FG,
            insertbackground=ui_theme.BRICK, font=font or FIELD_FONT,
            state="readonly", cursor="hand2", takefocus=1)
        self.entry.pack(side="left", fill="both", expand=True)
        self.arrow = self.add_arrow()
        self.track(self.entry)
        for widget in (self.entry, self.arrow):
            widget.bind("<Button-1>", self._open_menu, add="+")
            widget.bind("<Down>", self._open_menu, add="+")
            widget.bind("<Return>", self._open_menu, add="+")
            widget.bind("<space>", self._open_menu, add="+")
            widget.bind("<Escape>", self._close_menu, add="+")

    # -- 兼容 ttk.Combobox 的最小接口 --
    def configure(self, **kwargs):
        values = kwargs.pop("values", None)
        if values is not None:
            self._values = list(values)
        if kwargs:
            return super().configure(**kwargs)
        return None

    config = configure

    def set_values(self, values):
        self._values = list(values)

    def _open_menu(self, _event=None):
        if self._disabled:
            return "break"
        self._close_menu()
        menu = tk.Menu(self, tearoff=0, font=FIELD_FONT,
                       background=ui_theme.SURFACE, foreground=ui_theme.INK,
                       activebackground=ui_theme.SELECT_BG,
                       activeforeground=ui_theme.INK, bd=1, relief="solid",
                       activeborderwidth=0)
        if self._values:
            for value in self._values:
                menu.add_command(label=value,
                                 command=lambda v=value: self._choose(v))
        else:
            menu.add_command(label="（无选项）", state="disabled")
        self._menu = menu
        try:
            menu.tk_popup(self.winfo_rootx(),
                          self.winfo_rooty() + self.winfo_height())
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass
        return "break"

    def _choose(self, value):
        self.var.set(value)
        self.event_generate("<<ComboboxSelected>>")

    def _close_menu(self, _event=None):
        if self._menu is not None:
            try:
                self._menu.unpost()
            except tk.TclError:
                pass
            self._menu = None
        return "break"


class DateRangeField(FieldSlot):
    """日期区间槽：两个等宽日期框共用同一外框，中间用短横线连接。"""

    def __init__(self, master, vars=None, font=None, **kwargs):
        super().__init__(master, **kwargs)
        self.vars = vars or (tk.StringVar(), tk.StringVar())
        family = font or FIELD_FONT
        slot = tk.Frame(self.content, background=ui_theme.SURFACE, bd=0,
                        highlightthickness=0)
        slot.pack(fill="both", expand=True)
        slot.columnconfigure(0, weight=1, uniform="date")
        slot.columnconfigure(2, weight=1, uniform="date")
        self.entry_from = tk.Entry(
            slot, textvariable=self.vars[0], bd=0, relief="flat",
            highlightthickness=0, background=ui_theme.SURFACE,
            foreground=ui_theme.INK, disabledbackground=ui_theme.SUNKEN,
            disabledforeground=ui_theme.DISABLED_FG,
            readonlybackground=ui_theme.SURFACE,
            insertbackground=ui_theme.BRICK, font=family)
        self.entry_from.grid(row=0, column=0, sticky="nsew")
        self.separator = tk.Label(slot, text="-", background=ui_theme.SURFACE,
                                  foreground=ui_theme.INK_MUTED, font=family)
        self.separator.grid(row=0, column=1, padx=3)
        self.entry_to = tk.Entry(
            slot, textvariable=self.vars[1], bd=0, relief="flat",
            highlightthickness=0, background=ui_theme.SURFACE,
            foreground=ui_theme.INK, disabledbackground=ui_theme.SUNKEN,
            disabledforeground=ui_theme.DISABLED_FG,
            readonlybackground=ui_theme.SURFACE,
            insertbackground=ui_theme.BRICK, font=family)
        self.entry_to.grid(row=0, column=2, sticky="nsew")
        self.slot_frame = slot
        self.track(self.entry_from)
        self.track(self.entry_to)
        self.track(self.separator, "background")


class DieCutButton(tk.Canvas):
    """C3 模切纸标签按钮（Canvas 自绘）。

    kind: ``normal`` 普通纸标签 / ``primary`` 砖红主操作 / ``danger`` 停止。
    glyph: ``undo`` / ``redo`` 时画紧凑曲箭头，不显示任何文字。
    支持 ``invoke()``、``configure(text=/state=/command=)`` 和 ``cget``，
    以便替换 ttk.Button 后原有调用保持不变。
    """

    KINDS = ("normal", "primary", "danger")
    GLYPHS = ("undo", "redo")

    def __init__(self, master, text="", command=None, kind="normal",
                 width=None, height=BUTTON_HEIGHT, state="normal",
                 font=None, min_width=None, glyph=None, size=None):
        self._text = str(text or "")
        self._command = command
        self._kind = kind if kind in self.KINDS else "normal"
        self._state = state
        self._glyph = glyph if glyph in self.GLYPHS else None
        self._min_width = int(min_width or 0)
        self._hover = False
        self._pressed = False
        self._focus = False
        if self._glyph:
            self._height = int(size or ICON_SIZE)
        else:
            self._height = int(height)
        self._font = tkfont.Font(root=master, font=font or BUTTON_FONT)
        px = self._measure_width(width)
        super().__init__(master, width=px, height=self._height, bd=0,
                         highlightthickness=0, background=ui_theme.PAPER,
                         takefocus=1, cursor="hand2")
        self.bind("<Enter>", self._on_enter, add="+")
        self.bind("<Leave>", self._on_leave, add="+")
        self.bind("<ButtonPress-1>", self._on_press, add="+")
        self.bind("<ButtonRelease-1>", self._on_release, add="+")
        self.bind("<FocusIn>", self._on_focus_in, add="+")
        self.bind("<FocusOut>", self._on_focus_out, add="+")
        self.bind("<Return>", lambda _e: self.invoke(), add="+")
        self.bind("<space>", lambda _e: self.invoke(), add="+")
        self.bind("<Configure>", lambda _e: self._draw(), add="+")
        self._draw()

    # -- 尺寸 --
    def _measure_width(self, width=None):
        if self._glyph:
            return int(self._height)
        need = self._font.measure(self._text) + 32
        if width is None:
            return max(need, self._min_width, 64)
        char_w = max(1, self._font.measure("0"))
        return max(need, self._min_width, int(width) * char_w + 18)

    # -- 兼容 ttk.Button 的最小接口 --
    def cget(self, key):
        if key == "text":
            return self._text
        if key == "state":
            return self._state
        if key == "command":
            return self._command
        return super().cget(key)

    def configure(self, **kwargs):
        redraw = False
        if "text" in kwargs:
            self._text = str(kwargs.pop("text"))
            redraw = True
        if "state" in kwargs:
            self._state = kwargs.pop("state")
            redraw = True
        if "command" in kwargs:
            self._command = kwargs.pop("command")
        if kwargs:
            super().configure(**kwargs)
        if redraw:
            need = self._measure_width()
            try:
                current = int(self.cget("width"))
            except (tk.TclError, ValueError):
                current = 0
            if need > current:
                super().configure(width=need)
            self.configure(cursor="arrow" if self._state == "disabled"
                           else "hand2")
            self._draw()
        return None

    config = configure

    def invoke(self):
        if self._state == "disabled":
            return None
        if callable(self._command):
            return self._command()
        return None

    # -- 状态 --
    def _on_enter(self, _event=None):
        if self._state == "disabled":
            return
        self._hover = True
        self._draw()

    def _on_leave(self, _event=None):
        self._hover = False
        self._pressed = False
        self._draw()

    def _on_press(self, _event=None):
        if self._state == "disabled":
            return
        self._pressed = True
        self.focus_set()
        self._draw()

    def _on_release(self, _event=None):
        if self._state == "disabled":
            return
        was_pressed = self._pressed
        self._pressed = False
        self._draw()
        if was_pressed and self._hover:
            self.invoke()

    def _on_focus_in(self, _event=None):
        self._focus = True
        self._draw()

    def _on_focus_out(self, _event=None):
        self._focus = False
        self._draw()

    # -- 绘制 --
    def _palette(self):
        if self._state == "disabled":
            return dict(bg=ui_theme.SUNKEN, border=ui_theme.BORDER,
                        fg=ui_theme.DISABLED_FG, accent=ui_theme.BORDER_STRONG,
                        highlight=ui_theme.WHITE)
        if self._kind == "primary":
            bg = ui_theme.BRICK_DEEP if (self._hover or self._pressed) \
                else ui_theme.BRICK
            return dict(bg=bg, border=ui_theme.BRICK_DEEP,
                        fg=ui_theme.WHITE, accent=ui_theme.WHITE,
                        highlight="#C97A69")
        if self._kind == "danger":
            return dict(bg=ui_theme.SUNKEN, border=ui_theme.DANGER,
                        fg=ui_theme.DANGER, accent=ui_theme.DANGER,
                        highlight=ui_theme.WHITE)
        bg = ui_theme.SELECT_BG if self._pressed \
            else (ui_theme.SELECT_ACTIVE if self._hover else ui_theme.SURFACE)
        border = ui_theme.INK_MUTED if (self._hover or self._pressed) \
            else ui_theme.BORDER_STRONG
        return dict(bg=bg, border=border, fg=ui_theme.INK,
                    accent=ui_theme.BRICK, highlight=ui_theme.WHITE)

    def _draw(self):
        self.delete("all")
        width = max(int(self.winfo_width()), int(self.cget("width") or 0),
                    self._measure_width())
        height = self._height
        style = self._palette()
        lift = 0
        if self._state != "disabled":
            if self._pressed:
                lift = 1
            elif self._hover:
                lift = -1
        x1, y1 = 0, 1 + lift
        x2, y2 = width - 1, height - 1 + lift

        _rounded_rect(self, x1, y1, x2, y2, 3, fill=style["bg"],
                      outline=style["border"])
        # 顶部内高光：模拟凸起纸面
        self.create_line(x1 + 3, y1 + 1, x2 - 3, y1 + 1,
                         fill=style["highlight"])
        if not self._glyph:
            # 左侧砖红印刷定位线（模切定位细节）；图标按钮宽度只有 30px，
            # 这条线会压到箭头，因此只给文字按钮保留。
            self.create_line(x1 + 4, y1 + 5, x1 + 4, y2 - 5,
                             fill=style["accent"], width=2)
            # 右侧双齿孔：模切标签撕边
            notch = ui_theme.SUNKEN if self._kind != "primary" \
                else ui_theme.BRICK_DARK
            for ny in (y1 + 4, y2 - 4):
                self.create_oval(x2 - 9, ny - 1.5, x2 - 6, ny + 1.5,
                                 fill=notch, outline=style["border"])
        # 停止键：叠加斜纹表示不可用/危险
        if self._kind == "danger" and self._state != "disabled":
            step = 7
            for offset in range(-height, width, step):
                self.create_line(offset, y2, offset + height, y1,
                                 fill=ui_theme.BORDER, width=1)
        # 焦点环
        if self._focus and self._state != "disabled":
            ring = ui_theme.BRICK_DARK if self._kind != "primary" \
                else ui_theme.INK
            self.create_rectangle(x1 + 3, y1 + 3, x2 - 3, y2 - 3,
                                  outline=ring)
        if self._glyph:
            self._draw_glyph(style, x1, y1, x2, y2)
        else:
            self.create_text((x1 + x2) / 2, (y1 + y2) / 2, text=self._text,
                             fill=style["fg"], font=self._font)

    # -- 图标 --
    def _glyph_color(self, style):
        if self._state == "disabled":
            return ui_theme.DISABLED_FG
        if self._hover or self._pressed:
            return ui_theme.BRICK_DEEP
        return style["fg"]

    def _draw_glyph(self, style, x1, y1, x2, y2):
        """画「左弯 / 右弯」箭头：圆弧回环 + 顶部箭头，不含文字。

        撤回箭头缺口在左上、箭头指左；前进箭头缺口在右上、箭头指右。
        """
        color = self._glyph_color(style)
        cx = (x1 + x2) / 2.0
        cy = (y1 + y2) / 2.0
        r = 6.4
        box = (cx - r, cy - r, cx + r, cy + r)
        if self._glyph == "undo":
            self.create_arc(*box, start=205, extent=310, style="arc",
                            outline=color, width=1.7)
            head = [(cx - 5.4, cy - 6.0), (cx - 1.2, cy - 9.4),
                    (cx - 1.2, cy - 2.6)]
        else:
            self.create_arc(*box, start=335, extent=-310, style="arc",
                            outline=color, width=1.7)
            head = [(cx + 5.4, cy - 6.0), (cx + 1.2, cy - 9.4),
                    (cx + 1.2, cy - 2.6)]
        self.create_polygon(head, fill=color, outline=color)


def wheel_steps(event) -> int:
    """把 Windows 滚轮 / X11 Button-4、5 统一成「向上 -1 / 向下 +1」。"""
    if getattr(event, "num", None) == 4:
        return -1
    if getattr(event, "num", None) == 5:
        return 1
    return -1 if getattr(event, "delta", 0) > 0 else 1


# ------------------------------------------------------------ 全局显隐协调 ----
# 同一时刻只允许一个滚动目标显示滚动条；同一目标的两个方向可以同时显示。
_bar_owners = []          # [(owner, target)]，最近激活的排在最后


def _activate_bar(owner, target):
    """登记 owner 为当前活动滚动条所有者，并收起其它目标的滚动条。"""
    global _bar_owners
    for other, other_target in list(_bar_owners):
        if other is owner or other_target is target:
            continue
        try:
            other.hide_scrollbars()
        except (tk.TclError, AttributeError):
            pass
    _bar_owners = [(o, t) for o, t in _bar_owners if o is not owner]
    _bar_owners.append((owner, target))


def _deactivate_bar(owner):
    """owner 隐藏后从活动列表移除。"""
    global _bar_owners
    _bar_owners = [(o, t) for o, t in _bar_owners if o is not owner]


def active_bar_targets():
    """当前显示滚动条的目标控件列表（同一目标只计一次，测试与诊断用）。"""
    targets = []
    for _owner, target in _bar_owners:
        if target not in targets:
            targets.append(target)
    return targets


def reset_autohide_state():
    """收起所有滚动条并清空全局显隐登记，供测试隔离与解释器退出使用。"""
    for binder in list(AutoHideScrollbarBinder._live):
        try:
            binder.hide()
        except (tk.TclError, AttributeError):
            pass
    AutoHideScrollbarBinder._live.clear()
    _bar_owners.clear()


class AutoHideScrollbarBinder:
    """把已有 ``ttk.Scrollbar`` 改成「默认隐藏、悬停才显示」的覆盖式滚动条。

    只在保留原 ``command`` / ``yscrollcommand`` / ``xscrollcommand`` 的前提下
    管理滚动条的显示位置与显隐，不接管滚动逻辑，因此滚轮、分页、冻结列同步
    和表格列宽拖动都与改动前一致。

    用法::

        sb = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        AutoHideScrollbarBinder(canvas, sb)

    参数 ``anchor`` 用于表格这类「滚动条要贴在右子树边缘」的场景，默认与
    ``target`` 相同。滚动条会被 ``place`` 覆盖在 anchor 的右 / 下边缘，
    不再参与 grid / pack，因此显示或隐藏不会让页面重排。
    """

    HIDE_DELAY_MS = 160          # 指针离开后多久隐藏
    THICKNESS = 12               # 覆盖式滚动条厚度
    POLL_MS = 400                # 重新判断溢出与位置的轮询间隔

    _live = set()                # 所有存活的 binder（指针归属判断用）

    def __init__(self, target, bar, *, anchor=None, hide_delay=None,
                 thickness=None, poll_ms=None, hover=None):
        self.target = target
        self.bar = bar
        self.anchor = anchor if anchor is not None else target
        # hover 用于「滚动目标只是一部分、但整块区域都算悬停」的组件，
        # 例如冻结表格的左侧冻结区与表头。
        self.hover_widgets = tuple(hover or ())
        self.orient = str(bar.cget("orient"))
        self.hide_delay = (self.HIDE_DELAY_MS if hide_delay is None
                           else max(0, int(hide_delay)))
        self.thickness = (self.THICKNESS if thickness is None
                          else max(1, int(thickness)))
        self.poll_ms = self.POLL_MS if poll_ms is None else int(poll_ms)
        self.pointer_probe = None      # 测试可注入：返回指针是否在此目标内
        self.needs_scroll = False      # 当前方向是否真的溢出
        self.visible = False           # 滚动条当前是否显示
        self._hide_job = None
        self._poll_job = None
        self._refresh_job = None
        self._destroyed = False

        # 初始化立即隐藏，并彻底退出原布局，避免持续挤占 12px 空间。
        self._forget_layout()
        for widget in (target, bar) + self.hover_widgets:
            widget.bind("<Enter>", self._on_enter, add="+")
            widget.bind("<Leave>", self._on_leave, add="+")
        target.bind("<Configure>", self._schedule_refresh, add="+")
        self.anchor.bind("<Configure>", self._schedule_refresh, add="+")
        target.bind("<Destroy>", self._on_destroy, add="+")
        bar.bind("<Destroy>", self._on_destroy, add="+")
        AutoHideScrollbarBinder._live.add(self)
        bar._autohide_binder = self
        self._schedule_refresh()
        self._schedule_poll()

    # -- 对外状态 --
    @property
    def bars_visible(self) -> bool:
        return self.visible

    def is_overflowing(self) -> bool:
        """目标在当前方向是否真的滚不完。"""
        try:
            first, last = (self.target.yview() if self.orient == "vertical"
                           else self.target.xview())
        except (tk.TclError, ValueError):
            return False
        return (float(last) - float(first)) < 0.999

    def owns(self, widget) -> bool:
        """该控件是否算「指针在这个滚动目标内」（供延迟隐藏复查）。"""
        return (widget is self.bar or widget is self.target
                or widget is self.anchor or widget in self.hover_widgets)

    def notify_enter(self):
        """指针进入目标或滚动条：显示需要的滚动条（测试可直接调用）。"""
        self.show()

    def notify_leave(self):
        """指针离开：延迟复查，仍在目标或滚动条上则不隐藏。"""
        self._schedule_hide()

    def hide_scrollbars(self):
        """立即隐藏滚动条（协调器与测试调用）。"""
        self.hide()

    # -- 显隐 --
    def show(self):
        if self._destroyed or not self._alive():
            return
        if not self.needs_scroll:
            self.refresh()
            if not self.needs_scroll:
                return
        _activate_bar(self, self.target)
        self._cancel_hide()
        self.visible = True
        self._place()
        sibling = self._sibling()
        if sibling is not None:       # 两个方向同时出现时缩短彼此，别压住角落
            sibling._place()
        # 即使 Enter 是布局变化「合成」出来的，也要在延迟后复核真实指针：
        # 指针已经不在目标或滚动条上时自动收起，避免滚动条一直挂着。
        self._schedule_hide()

    def hide(self):
        if self._destroyed:
            return
        self._cancel_hide()
        sibling = self._sibling()
        self.visible = False
        try:
            self.bar.place_forget()
        except tk.TclError:
            pass
        _deactivate_bar(self)
        if sibling is not None:
            sibling._place()

    # -- 尺寸 / 溢出重算 --
    def refresh(self):
        """重新判断溢出：溢出消失时把滚动位置归零并隐藏。"""
        if self._destroyed or not self._alive():
            self.needs_scroll = False
            self.hide()
            return
        overflow = self.is_overflowing()
        self.needs_scroll = overflow
        if not overflow:
            try:
                if self.orient == "vertical":
                    self.target.yview_moveto(0.0)
                else:
                    self.target.xview_moveto(0.0)
            except tk.TclError:
                pass
            if self.visible:
                self.hide()
            return
        if self.visible:
            self._place()

    def _schedule_refresh(self, _event=None):
        if self._destroyed or self._refresh_job is not None:
            return
        try:
            self._refresh_job = self.bar.after_idle(self._run_refresh)
        except tk.TclError:
            self._refresh_job = None

    def _run_refresh(self):
        self._refresh_job = None
        self.refresh()

    def _schedule_poll(self):
        if self._destroyed or self.poll_ms <= 0:
            return
        try:
            self._poll_job = self.bar.after(self.poll_ms, self._poll)
        except tk.TclError:
            self._poll_job = None

    def _poll(self):
        """低频轮询：行数、列数或 scrollregion 变化没有 Configure 事件。"""
        self._poll_job = None
        if self._destroyed:
            return
        self.refresh()
        self._schedule_poll()

    # -- 放置 --
    def _place(self):
        """把滚动条覆盖在 anchor 的右 / 下边缘，不参与布局。"""
        if self._destroyed or not self.visible:
            return
        try:
            if not self.anchor.winfo_ismapped():
                self.hide()
                return
            if self.bar.master is self.anchor.master:
                x = int(self.anchor.winfo_x())
                y = int(self.anchor.winfo_y())
            else:
                # 预留复用：滚动条与目标不在同一容器时按根坐标换算。
                x = int(self.anchor.winfo_rootx()
                        - self.bar.master.winfo_rootx())
                y = int(self.anchor.winfo_rooty()
                        - self.bar.master.winfo_rooty())
            width = int(self.anchor.winfo_width())
            height = int(self.anchor.winfo_height())
        except tk.TclError:
            return
        if width <= 1 or height <= 1:
            return
        shorten = self._sibling() is not None
        thickness = self.thickness
        if self.orient == "vertical":
            if shorten:
                height = max(1, height - thickness)
            self.bar.place(x=x + width - thickness, y=y,
                           width=thickness, height=height)
        else:
            if shorten:
                width = max(1, width - thickness)
            self.bar.place(x=x, y=y + height - thickness,
                           width=width, height=thickness)
        self.bar.lift()

    def _forget_layout(self):
        for method in (self.bar.grid_forget, self.bar.pack_forget):
            try:
                method()
            except tk.TclError:
                pass

    def _sibling(self):
        """同一目标、相反方向的另一个已显示 binder。"""
        for other in AutoHideScrollbarBinder._live:
            if (other is not self and other.visible
                    and other.target is self.target
                    and other.orient != self.orient):
                return other
        return None

    # -- 悬停 --
    def _on_enter(self, _event=None):
        self.notify_enter()

    def _on_leave(self, _event=None):
        self.notify_leave()

    def _schedule_hide(self):
        self._cancel_hide()
        try:
            self._hide_job = self.bar.after(max(1, self.hide_delay),
                                            self._check_hide)
        except tk.TclError:
            self._hide_job = None

    def _cancel_hide(self):
        if self._hide_job is not None:
            try:
                self.bar.after_cancel(self._hide_job)
            except (tk.TclError, ValueError):
                pass
            self._hide_job = None

    def _check_hide(self):
        self._hide_job = None
        if self._destroyed or not self.visible:
            return
        if self.pointer_probe is not None:
            if self.pointer_probe():
                self._schedule_hide()
            else:
                self.hide()
            return
        owner = _owner_at_pointer()
        if owner is self:
            # 指针仍在目标或滚动条上（例如从内容移到了滚动条）：继续保留。
            self._schedule_hide()
        elif owner is not None:
            # 指针移到同页另一个可滚区域：把显示权交给那个目标。
            owner.notify_enter()
        else:
            self.hide()

    def _alive(self) -> bool:
        try:
            return bool(self.target.winfo_exists()
                        and self.bar.winfo_exists()
                        and self.target.winfo_ismapped())
        except tk.TclError:
            return False

    def _on_destroy(self, event=None):
        if event is not None and event.widget not in (self.bar, self.target):
            return
        if self._destroyed:
            return
        self._destroyed = True
        for job in (self._hide_job, self._poll_job, self._refresh_job):
            if job is not None:
                try:
                    self.bar.after_cancel(job)
                except (tk.TclError, ValueError):
                    pass
        self._hide_job = self._poll_job = self._refresh_job = None
        self.visible = False
        AutoHideScrollbarBinder._live.discard(self)
        _deactivate_bar(self)


def _owner_at_pointer():
    """返回当前指针下最内层的滚动条所有者（binder 或滚动容器）。"""
    try:
        root = tk._default_root
        if root is None:
            return None
        x, y = root.winfo_pointerxy()
        widget = root.winfo_containing(x, y)
    except (tk.TclError, KeyError, AttributeError):
        return None
    current = widget
    while current is not None:
        for binder in AutoHideScrollbarBinder._live:
            if binder.owns(current):
                if binder.needs_scroll and binder.visible:
                    return binder
        if isinstance(current, AutoHideScrollFrame):
            if current.needs_vertical or current.needs_horizontal:
                return current
        current = getattr(current, "master", None)
    return None


class AutoHideScrollFrame(tk.Frame):
    """通用「自动隐藏滚动条」容器：内容溢出才可滚，鼠标进来才显示滚动条。

    结构：``self.canvas`` 里放一个 ``self.content`` 窗口，滚动条用 ``place``
    覆盖在右侧 / 底部，不占固定布局空间。用法::

        scroll = AutoHideScrollFrame(parent)
        scroll.pack(fill="both", expand=True)
        page = ttk.Frame(scroll.content, padding=12)
        page.pack(fill="both", expand=True)
        ...在 page 里建控件...
        scroll.bind_wheel_tree()        # 全部控件建完后调用一次

    行为约定：
    - 内容宽 / 高超过视口才有对应方向的滚动能力，否则滚动条不出现、
      也不会留下虚假滚动位置；
    - 滚动条默认隐藏，鼠标进入容器才显示需要的方向，离开后延迟隐藏；
    - 指针从内容移到滚动条上时不会立刻消失（延时 + 指针位置复查）；
    - 内容或窗口尺寸变化后自动重算 scrollregion、溢出方向和显隐；
    - 支持滚轮纵向、Shift+滚轮横向、Windows Button-4/5；
    - 内层已有滚动区时可调用 :meth:`register_wheel_sink`，滚轮交给内层。
    """

    HIDE_DELAY_MS = 260          # 指针离开后多久隐藏滚动条
    SCROLLBAR_WIDTH = 12         # 覆盖式滚动条厚度

    _active = None               # 当前显示滚动条的实例（全局唯一）

    def __init__(self, master, background=None, hide_delay=None,
                 scrollbar_width=None):
        bg = background or ui_theme.PAPER
        super().__init__(master, bd=0, highlightthickness=0, background=bg)
        self.hide_delay = (self.HIDE_DELAY_MS if hide_delay is None
                           else max(0, int(hide_delay)))
        self.bar_width = (self.SCROLLBAR_WIDTH if scrollbar_width is None
                          else int(scrollbar_width))

        self.canvas = tk.Canvas(self, bd=0, highlightthickness=0,
                                background=bg, takefocus=0)
        self.canvas.pack(fill="both", expand=True)
        self.content = tk.Frame(self.canvas, bd=0, highlightthickness=0,
                                background=bg)
        self._window = self.canvas.create_window(
            (0, 0), anchor="nw", window=self.content)

        self.vbar = ttk.Scrollbar(self, orient="vertical",
                                  command=self.canvas.yview)
        self.hbar = ttk.Scrollbar(self, orient="horizontal",
                                  command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self.vbar.set,
                              xscrollcommand=self.hbar.set)

        self.needs_vertical = False      # 内容是否真的超出视口
        self.needs_horizontal = False
        self.vbar_visible = False        # 滚动条当前是否显示
        self.hbar_visible = False
        self.pointer_probe = None        # 测试可注入：返回指针是否在容器内
        self._hide_job = None
        self._refresh_job = None
        self._refreshing = False
        self._last_inside = 0.0
        self._wheel_bound = set()
        self._wheel_sinks = set()
        self._sink_pairs = {}
        self._sink_bound = set()

        self.content.bind("<Configure>", self._on_content_configure, add="+")
        self.canvas.bind("<Configure>", self._on_canvas_configure, add="+")
        for widget in (self, self.canvas, self.content, self.vbar, self.hbar):
            widget.bind("<Enter>", self._on_pointer_enter, add="+")
            widget.bind("<Leave>", self._on_pointer_leave, add="+")
        self.bind("<Destroy>", self._on_destroy, add="+")

    # -- 对外状态 --
    @property
    def bars_visible(self) -> bool:
        return self.vbar_visible or self.hbar_visible

    def content_size(self) -> tuple[int, int]:
        return int(self.content.winfo_reqwidth()), \
            int(self.content.winfo_reqheight())

    def viewport_size(self) -> tuple[int, int]:
        return int(self.canvas.winfo_width()), int(self.canvas.winfo_height())

    # -- 尺寸 / 显隐重算 --
    def _on_content_configure(self, _event=None):
        self._schedule_refresh()

    def _on_canvas_configure(self, _event=None):
        self._schedule_refresh()

    def _schedule_refresh(self):
        """合并同一轮内的多次 Configure，避免反复重排。"""
        if self._refresh_job is not None:
            return
        self._refresh_job = self.after_idle(self._run_refresh)

    def _run_refresh(self):
        self._refresh_job = None
        self.refresh()

    def refresh(self):
        """重新计算 scrollregion、溢出方向和滚动条显隐。"""
        if self._refreshing:
            return
        try:
            if not self.canvas.winfo_exists():
                return
        except tk.TclError:
            return
        view_w, view_h = self.viewport_size()
        if view_w <= 1 or view_h <= 1:      # 还没完成布局
            return
        self._refreshing = True
        try:
            req_w, req_h = self.content_size()
            need_x = req_w > view_w + 1
            need_y = req_h > view_h + 1
            # 不溢出时把内容窗口撑满视口，保持原有 fill/expand 布局；
            # 溢出时按内容真实尺寸，让 scrollregion 覆盖全部内容。
            win_w = req_w if need_x else view_w
            win_h = req_h if need_y else view_h
            self.canvas.itemconfigure(self._window, width=win_w, height=win_h)
            self.canvas.configure(scrollregion=(0, 0, win_w, win_h))
            self.needs_vertical = need_y
            self.needs_horizontal = need_x
            if not need_y:
                self.canvas.yview_moveto(0.0)
            if not need_x:
                self.canvas.xview_moveto(0.0)
            if not self.bars_visible:
                return
            if not (need_y or need_x):
                self.hide_scrollbars()
            else:
                self._place_bars()
        finally:
            self._refreshing = False

    def _place_bars(self):
        """把滚动条覆盖在视口右 / 下边缘（不占固定空间）。"""
        view_w, view_h = self.viewport_size()
        bar = self.bar_width
        if not self.needs_horizontal:
            self.hbar.place_forget()
        if not self.needs_vertical:
            self.vbar.place_forget()
        if self.needs_horizontal:
            self.hbar.place(x=0, y=view_h - bar,
                            width=view_w - (bar if self.needs_vertical else 0),
                            height=bar)
            self.hbar.lift()
        if self.needs_vertical:
            self.vbar.place(x=view_w - bar, y=0, width=bar,
                            height=view_h - (bar if self.needs_horizontal else 0))
            self.vbar.lift()
        self.vbar_visible = self.needs_vertical
        self.hbar_visible = self.needs_horizontal

    def show_scrollbars(self):
        """显示当前方向需要的滚动条；没有溢出时什么都不显示。"""
        if not (self.needs_vertical or self.needs_horizontal):
            self.hide_scrollbars()
            return
        other = AutoHideScrollFrame._active
        if other is not None and other is not self:
            try:
                other.hide_scrollbars()
            except tk.TclError:
                pass
        AutoHideScrollFrame._active = self
        _activate_bar(self, self.canvas)
        self._last_inside = time.monotonic()
        self._place_bars()
        self._schedule_hide_check()

    def hide_scrollbars(self):
        """立即隐藏两个方向的滚动条。"""
        self._cancel_hide_job()
        try:
            self.vbar.place_forget()
            self.hbar.place_forget()
        except tk.TclError:
            pass
        self.vbar_visible = False
        self.hbar_visible = False
        if AutoHideScrollFrame._active is self:
            AutoHideScrollFrame._active = None
        _deactivate_bar(self)

    # -- 悬停显隐 --
    def notify_enter(self):
        """指针进入容器：显示需要的滚动条（供事件绑定与测试调用）。"""
        self.show_scrollbars()

    def notify_leave(self):
        """指针离开容器：延迟复查后隐藏（供事件绑定与测试调用）。"""
        self._schedule_hide_check()

    def _on_pointer_enter(self, _event=None):
        self.notify_enter()

    def _on_pointer_leave(self, _event=None):
        self.notify_leave()

    def _schedule_hide_check(self):
        self._cancel_hide_job()
        self._hide_job = self.after(max(1, self.hide_delay),
                                    self._check_hide)

    def _cancel_hide_job(self):
        if self._hide_job is not None:
            try:
                self.after_cancel(self._hide_job)
            except (tk.TclError, ValueError):
                pass
            self._hide_job = None

    def _check_hide(self):
        """延迟复查：指针还在容器（含滚动条）里就不隐藏。"""
        self._hide_job = None
        if not self.bars_visible:
            return
        if self._pointer_in_frame():
            self._last_inside = time.monotonic()
            # 指针仍在容器内：低频复查，兼顾「移到滚动条上」与「从子控件
            # 直接移出窗口」两种没有 Leave 事件的情况。
            self._hide_job = self.after(max(80, self.hide_delay),
                                        self._check_hide)
            return
        waited = (time.monotonic() - self._last_inside) * 1000.0
        if waited >= self.hide_delay:
            self.hide_scrollbars()
        else:
            self._hide_job = self.after(
                max(1, int(self.hide_delay - waited)), self._check_hide)

    def _pointer_in_frame(self) -> bool:
        if self.pointer_probe is not None:
            return bool(self.pointer_probe())
        try:
            x, y = self.winfo_pointerxy()
            widget = self.winfo_containing(x, y)
        except (tk.TclError, KeyError):
            return False
        current = widget
        while current is not None:
            if current is self:
                return True
            current = getattr(current, "master", None)
        return False

    def _on_destroy(self, event=None):
        if event is not None and event.widget is not self:
            return
        self._cancel_hide_job()
        if self._refresh_job is not None:
            try:
                self.after_cancel(self._refresh_job)
            except (tk.TclError, ValueError):
                pass
            self._refresh_job = None
        if AutoHideScrollFrame._active is self:
            AutoHideScrollFrame._active = None
        _deactivate_bar(self)

    # -- 滚轮 --
    def bind_wheel_tree(self):
        """给内容区现有控件挂上滚轮处理（控件建完后调用一次即可）。"""
        for widget in self._walk(self.content):
            if self._is_wheel_sink(widget) or widget in self._wheel_bound:
                continue
            try:
                widget.bind("<MouseWheel>", self._on_mousewheel, add="+")
                widget.bind("<Button-4>", self._on_mousewheel, add="+")
                widget.bind("<Button-5>", self._on_mousewheel, add="+")
            except tk.TclError:
                continue
            self._wheel_bound.add(widget)

    def register_wheel_sink(self, widget, scroller=None):
        """登记内层滚动区：滚轮在这里交给内层，外层不抢。

        ``scroller`` 传内层 Canvas / Text 的 ``yview_scroll`` 时，其全部子控件
        都获得同样行为（例如二维码内容列表里的勾选框）。内层列表重建出新
        控件后，调用 :meth:`refresh_wheel_sinks` 重新挂一遍即可。
        """
        self._wheel_sinks.add(widget)
        if scroller is None:
            return
        self._sink_pairs[widget] = scroller
        self._bind_sink_tree(widget, scroller)

    def refresh_wheel_sinks(self):
        """内层列表重建子控件后重新挂滚轮处理（已挂过的控件会跳过）。"""
        for widget, scroller in list(self._sink_pairs.items()):
            try:
                if not widget.winfo_exists():
                    continue
            except tk.TclError:
                continue
            self._bind_sink_tree(widget, scroller)

    def _bind_sink_tree(self, widget, scroller):
        def handler(event):
            scroller(wheel_steps(event), "units")
            return "break"

        for child in self._walk(widget):
            if child in self._sink_bound:
                continue
            try:
                # 控件自己已有滚轮处理（如内层 Canvas）时保留原样，
                # 避免同一格滚轮被处理两次。
                if not child.bind("<MouseWheel>"):
                    child.bind("<MouseWheel>", handler, add="+")
                child.bind("<Button-4>", handler, add="+")
                child.bind("<Button-5>", handler, add="+")
            except tk.TclError:
                continue
            self._sink_bound.add(child)

    def _is_wheel_sink(self, widget) -> bool:
        current = widget
        while current is not None:
            if current in self._wheel_sinks:
                return True
            if current is self.content:
                return False
            current = getattr(current, "master", None)
        return False

    def _on_mousewheel(self, event):
        if event.widget is not None and self._is_wheel_sink(event.widget):
            return None
        step = wheel_steps(event)
        if getattr(event, "state", 0) & 0x0001:      # Shift → 横向
            if not self.needs_horizontal:
                return None
            self.canvas.xview_scroll(step, "units")
        else:
            if not self.needs_vertical:
                return None
            self.canvas.yview_scroll(step, "units")
        return "break"

    @staticmethod
    def _walk(widget):
        yield widget
        for child in widget.winfo_children():
            yield from AutoHideScrollFrame._walk(child)


def button(parent, text, command=None, kind="normal", width=None,
           state="normal"):
    """快捷构造模切按钮，供主窗口与截图脚本复用。"""
    return DieCutButton(parent, text, command, kind=kind, width=width,
                        state=state)


def icon_button(parent, glyph, command=None, state="normal",
                size=ICON_SIZE):
    """紧凑图标按钮：约 30x30、无文字，用于前进 / 撤回一类单步操作。"""
    return DieCutButton(parent, "", command, glyph=glyph, size=size,
                        state=state)
