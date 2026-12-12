# -*- coding: utf-8 -*-
"""全局单例悬停说明，供主窗口和各配置窗口共用。"""
from __future__ import annotations

import tkinter as tk

import ui_theme

UI_FONT = "微软雅黑"


class HoverTip:
    DELAY_MS = 420
    _request_seq = 0
    _scheduled_owner = None
    _active = None

    def __init__(self, widget, text: str, wraplength: int = 360):
        self.widget = widget
        self.text = str(text or "").strip()
        self.wraplength = wraplength
        self._tip = None
        self._after = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")
        widget.bind("<KeyPress>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    @classmethod
    def _close_current(cls):
        if cls._scheduled_owner is not None:
            owner = cls._scheduled_owner[1]
            owner._cancel()
            cls._scheduled_owner = None
        if cls._active is not None:
            cls._active._hide()
            cls._active = None

    def _schedule(self, _event=None):
        if not self.text:
            return
        HoverTip._close_current()
        HoverTip._request_seq += 1
        token = HoverTip._request_seq
        HoverTip._scheduled_owner = (token, self)
        self._after = self.widget.after(HoverTip.DELAY_MS, self._show, token)

    def _cancel(self):
        if self._after is not None:
            try:
                self.widget.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None

    def _show(self, token):
        scheduled = HoverTip._scheduled_owner
        if not scheduled or scheduled[0] != token or scheduled[1] is not self:
            return
        HoverTip._scheduled_owner = None
        self._after = None
        HoverTip._close_current()
        if self._tip is not None or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            tip = tk.Toplevel(self.widget)
        except tk.TclError:
            return
        tip.wm_overrideredirect(True)
        tip.wm_attributes("-topmost", True)
        tk.Label(
            tip, text=self.text, justify="left", background=ui_theme.SURFACE,
            foreground=ui_theme.INK, relief="solid", borderwidth=1,
            wraplength=self.wraplength, font=ui_theme.FONT_SMALL).pack(
                ipadx=4, ipady=3)
        tip.update_idletasks()
        tw, th = tip.winfo_reqwidth(), tip.winfo_reqheight()
        sw, sh = tip.winfo_screenwidth(), tip.winfo_screenheight()
        if y + th > sh - 4:
            y = self.widget.winfo_rooty() - th - 6
        x = max(4, min(x, sw - tw - 4))
        tip.wm_geometry(f"+{x}+{max(4, y)}")
        self._tip = tip
        HoverTip._active = self

    def _hide(self, _event=None):
        self._cancel()
        if HoverTip._scheduled_owner and HoverTip._scheduled_owner[1] is self:
            HoverTip._scheduled_owner = None
        if self._tip is not None:
            try:
                self._tip.destroy()
            except tk.TclError:
                pass
            self._tip = None
        if HoverTip._active is self:
            HoverTip._active = None


def attach_tooltip(widget, text: str, wraplength: int = 360):
    if not text:
        return
    # 复合控件（如冻结表格）用 tooltip_targets 声明真正需要提示的子控件：
    # 指针进入内部子控件时父容器会收到 Leave，挂在容器上会立刻消失。
    targets = getattr(widget, "tooltip_targets", None) or [widget]
    for target in targets:
        if getattr(target, "_hover_tip", None) is not None:
            continue
        try:
            target._hover_tip = HoverTip(target, text, wraplength)
        except tk.TclError:
            pass


def _widget_text(widget) -> str:
    try:
        text = str(widget.cget("text") or "").strip()
    except (tk.TclError, TypeError):
        text = ""
    return text


def _grid_label(widget) -> str:
    try:
        info = widget.grid_info()
        if not info:
            return ""
        row = int(info.get("row", -1))
        column = int(info.get("column", -1))
    except (tk.TclError, TypeError, ValueError):
        return ""
    current = widget.master
    for _depth in range(3):
        if current is None:
            break
        labels = []
        try:
            children = current.winfo_children()
        except tk.TclError:
            break
        for child in children:
            if child is widget:
                continue
            if child.winfo_class() not in ("TLabel", "Label"):
                continue
            try:
                child_info = child.grid_info()
                if int(child_info.get("row", -2)) != row:
                    continue
                child_column = int(child_info.get("column", -2))
            except (tk.TclError, TypeError, ValueError):
                continue
            if child_column < column:
                labels.append((child_column, _widget_text(child)))
        if labels:
            return sorted(labels)[-1][1]
        try:
            info = current.grid_info()
            if not info:
                break
            row = int(info.get("row", -1))
            column = int(info.get("column", -1))
            current = current.master
        except (tk.TclError, TypeError, ValueError):
            break
    return ""


def _packed_label(widget) -> str:
    try:
        siblings = widget.master.winfo_children()
        index = siblings.index(widget)
    except (tk.TclError, ValueError):
        return ""
    for child in reversed(siblings[:index]):
        if child.winfo_class() in ("TLabel", "Label"):
            text = _widget_text(child)
            if text:
                return text
    return ""


def _nearest_label(widget) -> str:
    text = _grid_label(widget)
    return text or _packed_label(widget)


def attach_interactive_tooltips(root, tips: dict,
                                fallback: str = "") -> int:
    """递归覆盖按钮、勾选、输入、下拉、数值和文本控件。"""
    classes = {
        "TButton", "Button", "TCheckbutton", "Checkbutton",
        "TEntry", "Entry", "TCombobox", "TSpinbox",
        "Text", "Listbox",
    }
    attached = 0

    def walk(widget):
        nonlocal attached
        try:
            children = widget.winfo_children()
            widget_class = widget.winfo_class()
        except tk.TclError:
            return
        if widget_class in classes:
            if getattr(widget, "_hover_tip", None) is None:
                text = _widget_text(widget)
                label = _nearest_label(widget)
                detail = tips.get(text) or tips.get(label)
                if detail is None and (text or label or fallback):
                    subject = text or label or "当前控件"
                    detail = f"「{subject}」：{fallback}" if fallback \
                        else f"「{subject}」：修改后请观察预览，并保存配置生效。"
                if detail:
                    attach_tooltip(widget, detail)
                    attached += 1
        for child in children:
            walk(child)

    walk(root)
    return attached
