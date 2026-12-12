# -*- coding: utf-8 -*-
"""全量版式审核结果窗口：问题标签列表 + 单张标红预览。"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

from label_renderer import LabelRenderer
from label_audit import issue_region
import frozen_tree as ft
import label_template as lt
from template_dialog import LabelTemplateDialog
from ui_tooltip import attach_interactive_tooltips, attach_tooltip
import ui_theme
import ui_controls

UI_FONT = "微软雅黑"


class LayoutAuditDialog(tk.Toplevel):
    def __init__(self, master, template: dict, results: list,
                 total_rows: int, available_fields=None,
                 get_override=None, save_override=None,
                 clear_override=None):
        super().__init__(master)
        ui_theme.apply_theme(self)
        self.title("标签样式全量审核")
        self.geometry("1120x760")
        self.minsize(980, 680)
        self.template = template
        self.results = list(results or [])
        self.total_rows = int(total_rows or 0)
        self.available_fields = list(available_fields or [])
        self.get_override = get_override
        self.save_override = save_override
        self.clear_override = clear_override
        self._preview_photo = None
        self._current_index = None
        self._build()
        attach_interactive_tooltips(
            self, {
                "关闭": "关闭问题标签列表。关闭后会重新执行一次全量审核，以更新问题状态。",
                "恢复全局模板": "删除当前这一行标签的单独模板，恢复使用全局模板。",
                "单独编辑此标签": "只编辑当前问题标签，不修改全局模板。保存后单独覆盖该 Excel 行。",
            },
            "该操作只影响当前问题标签的预览或单独模板。")
        attach_tooltip(
            self.tree,
            "问题标签列表：显示 Excel 原始行号、资产编号、名称和审核问题。"
            "点击一行可在右侧查看问题位置。")
        attach_tooltip(
            self.canvas,
            "问题位置预览：红色遮罩标出发生版面问题的区域。"
            "遮罩为半透明，不会遮住需要查看的文字。")
        attach_tooltip(
            self.detail,
            "问题详情：逐条列出当前标签的折行、溢出、二维码或安全边距问题。")
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.grab_set()

    def _build(self):
        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        summary = (
            f"审核范围 {self.total_rows} 张标签 · 问题标签 {len(self.results)} 张"
            f" · 当前模板：{self.template['name']}"
        )
        ttk.Label(body, text=summary, font=ui_theme.FONT_TITLE).pack(
            anchor="w", pady=(0, 8))

        pane = ttk.Panedwindow(body, orient="horizontal")
        pane.pack(fill="both", expand=True)

        left = ttk.LabelFrame(pane, text="问题标签", padding=6)
        right = ttk.LabelFrame(pane, text="问题位置预览", padding=6)
        pane.add(left, weight=3)
        pane.add(right, weight=2)

        tree_wrap = ttk.Frame(left)
        tree_wrap.pack(fill="both", expand=True)
        self.tree = ft.FrozenTreeview(
            tree_wrap,
            [ft.Column("rownum", "Excel 行号", 100, "center"),
             ft.Column("code", "资产编号", 150, "w"),
             ft.Column("name", "资产名称", 170, "w"),
             ft.Column("issues", "问题", 340, "w", True)],
            selectmode="browse")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        for index, result in enumerate(self.results):
            row = result["row"]
            self.tree.insert(
                "", "end", iid=str(index),
                values=(row.get("row", ""),
                        row.get("zc") or row.get("cz") or "",
                        row.get("name", ""),
                        result.get("text", "")))

        self.canvas = tk.Canvas(
            right, width=500, height=360, background=ui_theme.SUNKEN,
            highlightthickness=1, highlightbackground=ui_theme.BORDER_STRONG)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>",
                         lambda _event: self.after(20, self._redraw_current))
        self.lbl_row = ttk.Label(right, text="点击左侧问题标签查看",
                                 foreground=ui_theme.INK_MUTED)
        self.lbl_row.pack(anchor="w", pady=(6, 2))
        detail_wrap = ttk.Frame(right)
        detail_wrap.pack(fill="both", expand=False)
        self.detail = tk.Text(
            detail_wrap, height=7, wrap="word", font=ui_theme.FONT_BODY,
            background=ui_theme.SURFACE, foreground=ui_theme.INK,
            relief="solid", borderwidth=1)
        ds = ttk.Scrollbar(detail_wrap, orient="vertical",
                           command=self.detail.yview)
        self.detail.configure(yscrollcommand=ds.set, state="disabled")
        self.detail.pack(side="left", fill="both", expand=True)
        self._detail_scrollbar = ui_controls.AutoHideScrollbarBinder(
            self.detail, ds)

        bottom = ttk.Frame(body)
        bottom.pack(fill="x", pady=(8, 0))
        ttk.Button(bottom, text="关闭", command=self.destroy).pack(
            side="right")
        self.btn_clear_override = ttk.Button(
            bottom, text="恢复全局模板",
            command=self._clear_current_override, state="disabled")
        self.btn_clear_override.pack(side="right", padx=(0, 6))
        self.btn_edit = ttk.Button(
            bottom, text="单独编辑此标签",
            command=self._edit_current, state="disabled")
        self.btn_edit.pack(side="right", padx=(0, 6))
        self.lbl_override = ttk.Label(
            bottom, text="", foreground="#0A7A3D")
        self.lbl_override.pack(side="left")

        if self.results:
            first = "0"
            self.tree.selection_set(first)
            self.tree.focus(first)
            self.after(150, lambda: self._show_index(0))

    def _on_select(self, _event=None):
        selection = self.tree.selection()
        if selection:
            self._show_index(int(selection[0]))

    def _show_index(self, index: int):
        if not 0 <= index < len(self.results):
            return
        self._current_index = index
        if self.canvas.winfo_width() < 100:
            self.after(60, self._redraw_current)
            return
        self._redraw_current()

    def _redraw_current(self):
        index = self._current_index
        if index is None or not 0 <= index < len(self.results):
            return
        if self.canvas.winfo_width() < 100:
            return
        result = self.results[index]
        row = result["row"]
        override = self.get_override(row) if self.get_override else None
        row_template = override or self.template
        renderer = LabelRenderer(template=row_template)
        if row_template.get("sheet", {}).get("enabled"):
            image = renderer.render_sheet([row])
        else:
            image = renderer.render(row)
        boxes = renderer.element_boxes(
            row, include_sheet=bool(
                row_template.get("sheet", {}).get("enabled")))
        regions = list(dict.fromkeys(
            issue_region(problem) for problem in result["problems"]))
        rgba = image.convert("RGBA")
        overlay = Image.new("RGBA", rgba.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        for region in regions:
            key = region
            if region == "qr" and "qr_protected" in boxes:
                key = "qr_protected"
            box = boxes.get(key)
            if not box:
                continue
            draw.rounded_rectangle(
                box, radius=4, fill=(255, 0, 0, 35),
                outline=(200, 0, 0, 255), width=4)
        marked = Image.alpha_composite(rgba, overlay).convert("RGB")
        box_w = max(120, self.canvas.winfo_width() - 16)
        box_h = max(120, self.canvas.winfo_height() - 16)
        scale = min(box_w / marked.width, box_h / marked.height)
        show = marked.resize(
            (max(1, int(marked.width * scale)),
             max(1, int(marked.height * scale))),
            Image.LANCZOS)
        self._preview_photo = ImageTk.PhotoImage(show)
        self.canvas.delete("all")
        x = (self.canvas.winfo_width() - show.width) // 2
        y = (self.canvas.winfo_height() - show.height) // 2
        self.canvas.create_image(x, y, anchor="nw",
                                 image=self._preview_photo)
        self.lbl_row.configure(
            text=(f"Excel 第 {row.get('row', '')} 行 · "
                  f"{row.get('cz') or row.get('zc') or '无编号'} · "
                  f"{len(result['problems'])} 个版式问题"))
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        for number, problem in enumerate(result["problems"], 1):
            reason = "；".join(str(x) for x in problem if x != "")
            self.detail.insert("end", f"{number}. {reason}\n")
        self.detail.configure(state="disabled")
        self.btn_edit.configure(state="normal")
        self.btn_clear_override.configure(
            state="normal" if override else "disabled")
        self.lbl_override.configure(
            text=("当前使用单独保存的标签模板"
                  if override else "当前使用全局模板"))

    def _edit_current(self):
        index = self._current_index
        if index is None or not 0 <= index < len(self.results):
            return
        row = self.results[index]["row"]
        current = (self.get_override(row) if self.get_override else None) \
            or dict(self.template)
        template = dict(current)
        template["id"] = f"single-{row.get('row', 0)}"
        template["name"] = f"单独标签 · 第 {row.get('row', '')} 行"
        config = {
            "version": lt.TEMPLATE_VERSION,
            "active_template_id": template["id"],
            "templates": [template],
        }
        dlg = LabelTemplateDialog(
            self, config, template["id"],
            available_fields=self.available_fields,
            sample_row=row, auto_layout=False)
        self.wait_window(dlg)
        if dlg.result_config is None or self.save_override is None:
            return
        saved = lt.get_template(
            dlg.result_config, dlg.result_config["active_template_id"])
        self.save_override(row, saved)
        self._refresh_result(index, saved)

    def _clear_current_override(self):
        index = self._current_index
        if index is None or self.clear_override is None:
            return
        row = self.results[index]["row"]
        self.clear_override(row)
        self._refresh_result(index, self.template)

    def _refresh_result(self, index: int, template: dict):
        result = self.results[index]
        row = result["row"]
        problems = LabelRenderer(template=template).layout_audit(row)
        result["problems"] = problems
        result["text"] = ("；".join(str(item[0]) for item in problems)
                          if problems else "已单独编辑，当前无版式问题")
        self.tree.item(
            str(index),
            values=(row.get("row", ""),
                    row.get("zc") or row.get("cz") or "",
                    row.get("name", ""), result["text"]))
        self._show_index(index)
