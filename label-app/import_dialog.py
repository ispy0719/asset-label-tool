# -*- coding: utf-8 -*-
"""导入校验窗口：选文件后先预览、确认表头、勾选必填字段、扫描空值。

窗口只做交互与展示，读表和校验规则都在 ``import_check.py``。用户点
「继续导入（保留全部行）」后，通过 ``result`` 把工作表、表头行、跳过行数和
校验统计交回主程序；校验发现的问题行不会被排除。

校验在线程里跑、主线程定时取结果，扫描上千行时窗口仍可响应。
"""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import frozen_tree as ft
import import_check as ic
import pinyin as py
import ui_theme
import ui_controls

UI_FONT = "微软雅黑"
FIELD_GAP = 16             # 复选框之间的估算间距

# 窗口尺寸：默认 1160x680，最小 980x620；屏幕更矮时按可用高度收敛，不超出屏幕。
DEFAULT_WIDTH, DEFAULT_HEIGHT = 1160, 680
MIN_WIDTH, MIN_HEIGHT = 980, 620
SCREEN_MARGIN_X, SCREEN_MARGIN_Y = 80, 120

# 三块内容（预览 / 必填字段 / 校验结果）的高度分配：
# 结果表保底 3 行，空间不足时退到 2 行；预览保底 1 行；必填字段区可滚动，
# 因此允许压到 1 行复选框。行高由 Treeview 样式给出，不写死像素。
BODY_RESULT_ROWS = 3
BODY_RESULT_ROWS_SMALL = 2
BODY_PREVIEW_ROWS_FLOOR = 1
BODY_FIELDS_CANVAS_FLOOR = 36       # 必填字段画布至少留一行复选框
BODY_FIELDS_CANVAS_MAX = 180        # 与 _layout_fields 的上限保持一致
BODY_FIELDS_ROW_HEIGHT = 28         # 复选框估算行高，与 _layout_fields 一致
RESULT_TREE_BUILD_ROWS = 7          # _build 里建树时的可视行数，用于推算表头高度
UNVALIDATED_HINT = "尚未校验，请点「开始校验」"


def initial_window_size(screen_w: int, screen_h: int) -> tuple:
    """默认 1160x680，但不超过屏幕可用区域；最小尺寸保持不变。"""
    width = min(DEFAULT_WIDTH, max(MIN_WIDTH, int(screen_w) - SCREEN_MARGIN_X))
    height = min(DEFAULT_HEIGHT, max(MIN_HEIGHT, int(screen_h) - SCREEN_MARGIN_Y))
    return int(width), int(height)


def allocate_body_heights(total: int, fields_need: int, preview_need: int,
                          result_floor: int, preview_floor: int,
                          fields_floor: int) -> tuple:
    """在可用高度内分配 (预览, 必填字段, 校验结果) 三块像素高度。

    优先级：校验结果先拿到保底行数，必填字段区保底一行复选框，预览拿剩下的。
    必填字段区自身可滚动，因此空间不足时优先压它，而不是把结果表压没。
    """
    total = max(0, int(total))
    result_floor = max(0, min(int(result_floor), total))
    room = max(0, total - result_floor)      # 结果表保底之后剩下的高度
    preview_floor = max(0, min(int(preview_floor), room))
    fields_floor = max(0, min(int(fields_floor), room))

    # 必填字段区最多只能占 room：结果表的保底高度不能被它吃掉。
    fields = max(0, min(int(fields_need), room))
    if room:
        fields = max(fields_floor, min(fields, room - preview_floor))
    rest = total - fields
    if rest <= result_floor:
        return 0, fields, rest
    preview = max(0, min(int(preview_need), rest - result_floor))
    return preview, fields, rest - preview


def field_matches(label: str, keyword: str) -> bool:
    """字段名按原文包含或拼音首字母前缀匹配。"""
    kw = str(keyword or "").strip().lower()
    text = str(label or "")
    if not kw:
        return True
    return kw in text.lower() or py.hit(text, kw)


class HoverTip:
    """导入校验窗口的轻量悬停说明，外观与筛选配置窗口一致。"""

    DELAY_MS = 420
    _active = None
    _scheduled_owner = None

    def __init__(self, widget, text, wraplength=340):
        self.widget = widget
        self.text = text
        self.wraplength = wraplength
        self._tip = None
        self._after = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")
        widget.bind("<KeyPress>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    def _schedule(self, _event=None):
        self._cancel()
        HoverTip._scheduled_owner = self
        self._after = self.widget.after(self.DELAY_MS, self._show)

    def _cancel(self):
        if self._after is not None:
            try:
                self.widget.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None

    def _show(self):
        self._after = None
        if HoverTip._scheduled_owner is not self:
            return
        HoverTip._scheduled_owner = None
        if self._tip is not None or not self.text:
            return
        if HoverTip._active is not None \
                and HoverTip._active is not self:
            HoverTip._active._hide()
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            tip = tk.Toplevel(self.widget)
        except tk.TclError:
            return
        tip.wm_overrideredirect(True)
        tip.wm_attributes("-topmost", True)
        tk.Label(tip, text=self.text, justify="left",
                 background=ui_theme.SURFACE, foreground=ui_theme.INK,
                 relief="solid", borderwidth=1, wraplength=self.wraplength,
                 font=ui_theme.FONT_SMALL).pack(ipadx=4, ipady=3)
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
        if HoverTip._scheduled_owner is self:
            HoverTip._scheduled_owner = None
        if self._tip is not None:
            try:
                self._tip.destroy()
            except tk.TclError:
                pass
            self._tip = None
        if HoverTip._active is self:
            HoverTip._active = None


def field_columns_for_width(widths: list, available: int) -> int:
    """按实际控件宽度计算最大可排列数，尽量减少右侧空白。"""
    if not widths:
        return 1
    widths = [max(40, int(w)) for w in widths]
    available = max(1, int(available))
    upper = min(len(widths), max(1, available // 40))
    for columns in range(upper, 0, -1):
        # 网格中每一列的宽度取该列最宽控件。
        grid_widths = [max(widths[i::columns])
                       for i in range(columns)]
        needed = sum(grid_widths) + FIELD_GAP * columns
        if needed <= available:
            return columns
    return 1


class ImportCheckDialog(tk.Toplevel):
    """模态窗口；关闭后 ``result`` 为 None 表示取消，否则为导入参数。"""

    def __init__(self, master, path: str, sheets: list, defaults: dict):
        super().__init__(master)
        ui_theme.apply_theme(self)
        self.title("导入校验")
        width, height = initial_window_size(self.winfo_screenwidth(),
                                            self.winfo_screenheight())
        self.geometry(f"{width}x{height}")
        self.minsize(MIN_WIDTH, MIN_HEIGHT)
        # 标准顶层窗口保留最小化、最大化和关闭按钮；
        # 模态性继续由 grab_set 保证，不依赖 transient（后者会隐藏按钮）。
        self.resizable(True, True)
        self.path = path
        self.sheets = sheets
        self.defaults = defaults or {}
        self.skip_rows = max(0, int(self.defaults.get("skip_rows") or 0))
        self.header_scan = max(1, int(self.defaults.get("header_scan") or 15))
        self.result = None
        self._q = queue.Queue()
        self._busy = False
        self._then_continue = None
        self._refreshing = False
        self._result = None
        self._result_issues = []
        self.result_page = 1
        self._columns = []
        self._checked_columns = []
        self._field_vars = {}
        self._field_widgets = []
        self._visible_field_widgets = []
        self._search_popup = None
        self._search_popup_inner = None
        self._search_popup_canvas = None
        self._search_popup_checks = []
        self._tips = []
        self._header_row = 1
        self.preview_page = 1
        self._picked_preview_row = 0
        self._metrics = None          # 首次布局时量出的固定高度（表头、统计行等）
        self._relayout_busy = False
        self._last_layout = None

        self.ws = self._initial_sheet()
        self._build()
        self.bind("<Button-1>", self._search_outside_click, add="+")
        self._reset_for_sheet(self.ws, initial=True)
        # 先把控件请求高度算出来再量固定高度，避免窗口出现前拿到 1px 的假值。
        self.update_idletasks()
        self._ensure_metrics()
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.grab_set()

    # ------------------------------------------------------------ 界面 ----
    def _initial_sheet(self):
        """优先配置里的工作表；否则挑第一张能认出编号列的表，最后才退回第一张。"""
        want = (self.defaults.get("sheet") or "").strip()
        if want:
            for ws in self.sheets:
                if ws.title == want:
                    return ws
        for ws in self.sheets:
            if ic.guess_header_row(ws, self.header_scan):
                return ws
        return self.sheets[0]

    def _tip(self, widget, text, wraplength=340):
        """给控件或区域挂悬停说明。"""
        tip = HoverTip(widget, text, wraplength)
        self._tips.append(tip)
        try:
            widget._hover_tip = tip
        except Exception:
            pass
        return widget

    def _build(self):
        st = ttk.Style(self)
        st.configure("Hint.TLabel", font=ui_theme.FONT_SMALL,
                     foreground=ui_theme.INK_MUTED)

        top = ttk.Frame(self, padding=(12, 10, 12, 2))
        top.pack(fill="x")
        lbl_file_key = ttk.Label(top, text="文件：",
                                 font=ui_theme.FONT_HEADING)
        lbl_file_key.pack(side="left")
        lbl_file = ttk.Label(top, text=os.path.basename(self.path))
        lbl_file.pack(side="left")
        lbl_intro = ttk.Label(
            top, text="核对表头与必填字段后再导入；问题行只提示，不删除。",
            style="Hint.TLabel")
        lbl_intro.pack(side="left", padx=10)
        file_tip = ("当前要导入的文件。程序只读取，不会修改原文件。"
                    "先核对格式、工作表和表头，再继续导入。")
        self._tip(lbl_file_key, file_tip)
        self._tip(lbl_file, file_tip)
        self._tip(lbl_intro, "导入校验只做提示，不会自动删除问题行；"
                             "确认后仍保留现有读取和筛选规则。")

        cfg = ttk.Frame(self, padding=(12, 4, 12, 2))
        cfg.pack(fill="x")
        lbl_sheet = ttk.Label(cfg, text="工作表")
        lbl_sheet.pack(side="left")
        self.var_sheet = tk.StringVar(value=self.ws.title)
        self.cb_sheet = ttk.Combobox(cfg, textvariable=self.var_sheet, width=22,
                                     state="readonly",
                                     values=ic.sheet_names(self.sheets))
        self.cb_sheet.pack(side="left", padx=(4, 16))
        self.cb_sheet.bind("<<ComboboxSelected>>", self._on_sheet)
        sheet_tip = ("工作表：选择资产台账所在的工作表。"
                     "一个文件有多张表时，必须选到真正包含表头和数据的那一张。")
        self._tip(lbl_sheet, sheet_tip)
        self._tip(self.cb_sheet, sheet_tip)
        lbl_header = ttk.Label(cfg, text="表头行")
        lbl_header.pack(side="left")
        self.var_header = tk.StringVar(value="1")
        self.sp_header = ttk.Spinbox(cfg, from_=1, to=max(1, self.ws.max_row),
                                     width=6, textvariable=self.var_header,
                                     command=self._on_header_typed)
        self.sp_header.pack(side="left", padx=(4, 6))
        self.sp_header.bind("<KeyRelease>", self._on_header_typed)
        self.sp_header.bind("<Return>", self._on_header_typed)
        self.sp_header.bind("<FocusOut>", self._on_header_typed)
        header_tip = ("表头行：真正列名所在的行号。表头行决定字段名称、必填字段候选和"
                      "后续数据从哪里开始。选错会导致列名和校验字段全部错位。")
        self._tip(lbl_header, header_tip)
        self._tip(self.sp_header, header_tip)
        self.btn_pick_header = ttk.Button(
            cfg, text="设为表头", width=8,
            command=self._set_header_from_selection)
        self.btn_pick_header.pack(side="left", padx=(0, 8))
        self._tip(self.btn_pick_header,
                  "先点击预览中的一行，再点这里，才会把该行设为表头。"
                  "普通点击预览行不会自动修改表头行数字。")
        self.lbl_header_pick = ttk.Label(
            cfg, text="（选中预览行后点「设为表头」）", style="Hint.TLabel")
        self.lbl_header_pick.pack(side="left", padx=(0, 16))
        self._tip(self.lbl_header_pick,
                  "预览行只用于选择和查看；要修改表头，请点「设为表头」按钮。")
        lbl_skip = ttk.Label(
            cfg, text=f"表头后跳过 {self.skip_rows} 行（沿用筛选配置）",
            style="Hint.TLabel")
        lbl_skip.pack(side="left")
        self._tip(lbl_skip, "表头下紧接着要忽略的行数，例如小计或说明行。"
                            "这个值沿用当前筛选配置，本次校验窗口不修改它。")

        self.lbl_warn = ttk.Label(self, text="", foreground="#b00020",
                                  padding=(12, 2))
        self.lbl_warn.pack(fill="x")
        self._tip(self.lbl_warn, "这里显示表头、工作表或导入条件中的错误提示。")

        # ---- 原始数据预览：第一列是 Excel 行号，列名取当前表头行 ----
        pf = ttk.LabelFrame(self, text="原始数据预览（前 30 行，只读）", padding=6)
        # 三块内容（预览 / 必填字段 / 校验结果）的高度由窗口高度统一分配，
        # 见 _relayout_height；这里只负责占位，不再让某一块独占请求高度。
        pf.pack(fill="both", expand=False, padx=12)
        self.pf = pf
        self._tip(pf, "原始数据预览区域：第一列是 Excel 行号。"
                      "可以分页查看，也可以选择「全部」显示整张表。")
        pbar = ttk.Frame(pf)
        pbar.pack(fill="x", pady=(0, 2))
        ttk.Label(pbar, text="每页").pack(side="left")
        self.var_preview_size = tk.StringVar(value="30")
        self.cb_preview_size = ttk.Combobox(
            pbar, textvariable=self.var_preview_size, width=8,
            state="readonly",
            values=[str(n) for n in ic.PREVIEW_PAGE_SIZES] + ["全部"])
        self.cb_preview_size.pack(side="left", padx=(4, 12))
        self.cb_preview_size.bind("<<ComboboxSelected>>",
                                  self._on_preview_size)
        self._tip(self.cb_preview_size, "每页条数：选择一页显示多少行；"
                                        "选择「全部」可一次显示整张表。")
        self.btn_prev_page = ttk.Button(
            pbar, text="上一页", width=7,
            command=lambda: self._change_preview_page(-1))
        self.btn_prev_page.pack(side="left")
        self.lbl_preview_page = ttk.Label(pbar, text="1/1")
        self.lbl_preview_page.pack(side="left", padx=6)
        self.btn_next_page = ttk.Button(
            pbar, text="下一页", width=7,
            command=lambda: self._change_preview_page(1))
        self.btn_next_page.pack(side="left")
        self._tip(self.btn_prev_page, "上一页：查看前一页原始数据。")
        self._tip(self.lbl_preview_page, "当前预览页 / 总页数。")
        self._tip(self.btn_next_page, "下一页：查看后一页原始数据。")
        wrap = ttk.Frame(pf)
        wrap.pack(fill="both", expand=True)
        self.tree = ft.FrozenTreeview(wrap, height=5, selectmode="browse")
        self.tree.pack(fill="both", expand=True)
        self.tree.tag_configure("hdr", background="#fff3c4")
        self.tree.bind("<<TreeviewSelect>>", self._on_pick)
        self._tip(self.tree, "每行第一列是 Excel 真实行号。单击某一行，"
                             "就会把该行设为表头行；黄色行表示当前表头。")

        # ---- 必填字段复选框：列多时可滚动 ----
        rf = ttk.LabelFrame(
            self, text="必填字段（勾选后只校验空值；一个都不勾也可以继续）",
            padding=6)
        rf.pack(fill="both", expand=False, padx=12)
        self.rf = rf
        self._tip(rf, "必填字段区域：勾选一个或几个列后，开始校验会检查这些列是否为空。"
                      "一个都不勾也可以继续导入。")
        search_bar = ttk.Frame(rf)
        search_bar.pack(fill="x", pady=(0, 2))
        ttk.Label(search_bar, text="搜索字段").pack(side="left")
        self.var_field_search = tk.StringVar()
        self.var_field_search.trace_add("write", self._on_field_search)
        self.ent_field_search = ttk.Entry(
            search_bar, textvariable=self.var_field_search)
        self.ent_field_search.pack(side="left", fill="x", expand=True,
                                   padx=(6, 6))
        self.ent_field_search.bind(
            "<Escape>", lambda e: (self._hide_search_popup(), "break")[1])
        self._tip(self.ent_field_search,
                  "输入表头中文片段或拼音首字母过滤字段。"
                  "例如「zcbh」可找到「资产编号」；下方弹出框可多选，"
                  "点击搜索框和弹出框以外的位置会自动收起。")
        self.btn_clear_field_search = ttk.Button(
            search_bar, text="清空", width=6,
            command=lambda: self.var_field_search.set(""))
        self.btn_clear_field_search.pack(side="right")
        self._tip(self.btn_clear_field_search, "清空搜索词，恢复显示全部字段。")
        self._cv = tk.Canvas(rf, height=74, highlightthickness=0)
        vs = ttk.Scrollbar(rf, orient="vertical", command=self._cv.yview)
        self._cv.configure(yscrollcommand=vs.set)
        self._cv.pack(side="left", fill="x", expand=True)
        self._fields_scrollbar = ui_controls.AutoHideScrollbarBinder(
            self._cv, vs)
        self._fields_inner = ttk.Frame(self._cv)
        self._field_win = self._cv.create_window((0, 0), anchor="nw",
                                                 window=self._fields_inner)
        self._fields_inner.bind(
            "<Configure>",
            lambda e: self._cv.configure(scrollregion=self._cv.bbox("all")))
        self._cv.bind("<Configure>", self._on_fields_width)
        self._cv.bind("<MouseWheel>", self._on_wheel)
        self._tip(self._cv, "这里按窗口宽度自动排列所有表头字段。"
                            "勾选表示该字段必须填写。")

        bar = ttk.Frame(self, padding=(12, 8, 12, 4))
        bar.pack(fill="x")
        self.btn_check = ttk.Button(bar, text="开始校验", command=self._start_check)
        self.btn_check.pack(side="left")
        self._tip(self.btn_check, "开始校验：扫描当前表头后的全部数据，"
                                  "只检查已勾选字段是否为空，不修改文件。")
        self.lbl_progress = ttk.Label(bar, text="", foreground="#0a7a3d")
        self.lbl_progress.pack(side="left", padx=10)
        self._tip(self.lbl_progress, "这里显示正在校验、完成或错误状态。")
        self.btn_ok = ttk.Button(bar, text="继续导入（保留全部行）",
                                 command=self._continue, state="disabled",
                                 style="Primary.TButton")
        self.btn_ok.pack(side="right")
        self._tip(self.btn_ok, "继续导入：保留全部原始数据，问题行只作提示，"
                               "不会自动删除。若还没校验，会先执行校验。")
        self.btn_valid = ttk.Button(
            bar, text="只导入合格数据",
            command=self._continue_valid, state="disabled")
        self.btn_valid.pack(side="right", padx=8)
        self._tip(self.btn_valid,
                  "只导入合格数据：排除校验结果中的问题行，"
                  "合格行继续进入筛选、预览和打印。若还没校验，会先执行校验。")
        btn_cancel = ttk.Button(bar, text="取消", command=self._cancel)
        btn_cancel.pack(side="right", padx=8)
        self.btn_cancel = btn_cancel
        self._tip(btn_cancel, "取消导入：关闭校验窗口，不加载当前文件，"
                              "主界面数据保持不变。")

        # ---- 校验结果 ----
        res = ttk.LabelFrame(self, text="校验结果", padding=6)
        res.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        self.res = res
        self._tip(res, "校验结果区域：按 Excel 行号列出每个空值问题。")
        self.lbl_stats = ttk.Label(res, text=UNVALIDATED_HINT)
        self.lbl_stats.pack(anchor="w")
        self._tip(self.lbl_stats, "校验统计：显示扫描数据行数、问题行数和问题条数。")
        issue_bar = ttk.Frame(res)
        issue_bar.pack(fill="x", pady=(2, 2))
        ttk.Label(issue_bar, text="每页").pack(side="left")
        self.var_issue_size = tk.StringVar(
            value=str(ic.ISSUE_PAGE_SIZES[0]))
        self.cb_issue_size = ttk.Combobox(
            issue_bar, textvariable=self.var_issue_size, width=8,
            state="readonly",
            values=[str(n) for n in ic.ISSUE_PAGE_SIZES] + ["全部"])
        self.cb_issue_size.pack(side="left", padx=(4, 10))
        self.cb_issue_size.bind("<<ComboboxSelected>>",
                                self._on_issue_size)
        self._tip(self.cb_issue_size, "问题数据每页显示多少条。")
        self.btn_issue_prev = ttk.Button(
            issue_bar, text="上一页", width=7,
            command=lambda: self._change_issue_page(-1))
        self.btn_issue_prev.pack(side="left")
        self.lbl_issue_page = ttk.Label(issue_bar, text="1/1")
        self.lbl_issue_page.pack(side="left", padx=6)
        self.btn_issue_next = ttk.Button(
            issue_bar, text="下一页", width=7,
            command=lambda: self._change_issue_page(1))
        self.btn_issue_next.pack(side="left")
        self._tip(self.btn_issue_prev, "上一页问题数据。")
        self._tip(self.lbl_issue_page, "当前问题页 / 总页数。")
        self._tip(self.btn_issue_next, "下一页问题数据。")
        self.btn_issue_export = ttk.Button(
            issue_bar, text="导出问题数据…", command=self._export_issue_data,
            state="disabled")
        self.btn_issue_export.pack(side="right")
        self._tip(self.btn_issue_export,
                  "导出问题数据工作簿：第一个工作表为说明，"
                  "其余工作表只保留问题行并附带原始 Excel 行号。")
        rwrap = ttk.Frame(res)
        rwrap.pack(fill="both", expand=True)
        self.result_tree = ft.FrozenTreeview(
            rwrap, [ft.Column("row", "Excel 行号", 110, "center"),
                    ft.Column("field", "字段名", 280, "w"),
                    ft.Column("value", "当前值", 520, "w", True),
                    ft.Column("reason", "原因", 240, "w")],
            height=7)
        self.result_tree.pack(fill="both", expand=True)
        self._tip(self.result_tree, "每个问题单独一行，显示 Excel 行号、字段名、"
                                    "当前值和原因。问题行不会被自动删除。")

        # 窗口高度变化时重新分配三块内容的高度，保证结果表不被挤没。
        self.bind("<Configure>", self._relayout_height, add="+")
        self.after_idle(self._relayout_height)

    # -------------------------------------------------------- 高度分配 ----
    def _ensure_metrics(self) -> dict:
        """量出与数据行无关的固定高度，缓存起来后续反复使用。"""
        if self._metrics is not None:
            return self._metrics
        if self.pf.winfo_reqheight() <= 1:
            self.update_idletasks()
        try:
            row_h = int(float(ttk.Style(self).lookup("Treeview", "rowheight")
                              or 20))
        except (TypeError, ValueError):
            row_h = 20
        row_h = max(12, row_h)
        self._metrics = {
            "row": row_h,
            # 表头 + 横向滚动条：树请求高度减去数据行
            "tree_chrome": max(0, self.result_tree.winfo_reqheight()
                               - RESULT_TREE_BUILD_ROWS * row_h),
            "preview_chrome": max(0, self.pf.winfo_reqheight()
                                  - self.tree.winfo_reqheight()),
            "fields_chrome": max(0, self.rf.winfo_reqheight()
                                 - self._field_canvas_height()),
            "result_chrome": max(0, self.res.winfo_reqheight()
                                 - self.result_tree.winfo_reqheight()),
            "preview_need": max(0, self.pf.winfo_reqheight()),
        }
        return self._metrics

    def _field_canvas_height(self) -> int:
        try:
            return int(self._cv.cget("height"))
        except (TypeError, ValueError, tk.TclError):
            return 0

    def _fixed_height(self) -> int:
        """顶部说明、配置行、警告行、底部按钮行，以及三块之间的外边距。"""
        body = (self.pf, self.rf, self.res)
        fixed = sum(w.winfo_reqheight() for w in self.pack_slaves()
                    if w not in body)
        pads = 0
        for widget in body:
            try:
                pady = self.tk.splitlist(widget.pack_info().get("pady") or "0")
            except (KeyError, tk.TclError):
                continue
            for value in pady:
                try:
                    pads += int(float(value))
                except (TypeError, ValueError):
                    pass
        return fixed + pads

    def _relayout_height(self, _event=None):
        """按当前窗口高度重新分配预览 / 必填字段 / 校验结果三块的高度。

        结果表优先拿到保底行数，必填字段区保底一行复选框（自身可滚动），
        预览拿剩下的高度；窗口变高时三块按请求高度自然放大。
        """
        if self._relayout_busy or not self.winfo_exists():
            return
        if _event is not None and getattr(_event, "widget", None) is not self:
            # Toplevel 的 <Configure> 绑定也会收到子控件的同族事件，只处理自身尺寸。
            return
        total_height = self.winfo_height()
        if total_height < 120 or self.pf.winfo_reqheight() < 40:
            # 窗口还没显示出来，几何尺寸尚未确定；等下一次 Configure。
            return
        metrics = self._ensure_metrics()
        total = total_height - self._fixed_height()
        if total < 120:
            return
        tree_chrome = metrics["tree_chrome"]
        row_h = metrics["row"]
        result_chrome = metrics["result_chrome"] + tree_chrome
        preview_floor = (metrics["preview_chrome"] + tree_chrome
                         + BODY_PREVIEW_ROWS_FLOOR * row_h)
        fields_floor = (metrics["fields_chrome"]
                        + BODY_FIELDS_CANVAS_FLOOR)
        # 默认争取 3 行且预览仍有一行；放不下就退 2 行（把高度让给预览），再不够才 1 行。
        if total >= (result_chrome + BODY_RESULT_ROWS * row_h
                     + fields_floor + preview_floor):
            rows = BODY_RESULT_ROWS
        elif total >= (result_chrome + BODY_RESULT_ROWS_SMALL * row_h
                       + fields_floor):
            rows = BODY_RESULT_ROWS_SMALL
        else:
            rows = 1
        result_floor = result_chrome + rows * row_h
        _preview, fields, _result = allocate_body_heights(
            total,
            metrics["fields_chrome"] + self._field_canvas_height(),
            metrics["preview_need"], result_floor, preview_floor, fields_floor)
        # 必填字段区高度对齐到整数行，避免只露出半行复选框。
        canvas_rows = max(1, (fields - metrics["fields_chrome"]
                              - 8) // BODY_FIELDS_ROW_HEIGHT)
        canvas_rows = min(canvas_rows,
                          (BODY_FIELDS_CANVAS_MAX - 8) // BODY_FIELDS_ROW_HEIGHT)
        fields = metrics["fields_chrome"] + canvas_rows * BODY_FIELDS_ROW_HEIGHT + 8
        # 对齐后仍然不能侵占结果表的保底高度。
        fields = min(fields, max(0, total - result_floor))
        rest = max(0, total - fields)
        preview = min(int(metrics["preview_need"]), max(0, rest - result_floor))
        result = rest - preview
        layout = (preview, fields, result)
        if layout == self._last_layout:
            return
        self._last_layout = layout
        self._relayout_busy = True
        try:
            for frame, value in ((self.pf, preview), (self.rf, fields),
                                 (self.res, result)):
                frame.pack_propagate(False)
                frame.configure(height=max(1, value))
        finally:
            self._relayout_busy = False

    # ------------------------------------------------------------ 刷新 ----
    def _reset_for_sheet(self, ws, initial: bool):
        """切换工作表/首次打开：确定表头行，失败时保留窗口让用户手选。"""
        self.ws = ws
        self.preview_page = 1
        self.sp_header.configure(to=max(1, ws.max_row))
        configured = (int(self.defaults.get("header_row") or 0)
                      if initial else 0)
        row, fell_back = (ic.resolve_initial_header_row(
            ws, configured, self.header_scan)
            if initial else (ic.guess_header_row(ws, self.header_scan) or 0, False))
        if not 1 <= row <= ws.max_row:
            row = ic.guess_header_row(ws, self.header_scan) or 0
        if row:
            self.var_header.set(str(row))
            self._header_row = row
        else:
            self.var_header.set("1")
            self._header_row = 1
        self._refresh()
        if fell_back:
            self.lbl_warn.configure(
                text=f"筛选配置中的表头行 {configured} 看起来不是当前文件的表头，"
                     f"已自动识别为第 {row} 行。请确认黄色行是否为真正表头。")
        elif not row:
            self.lbl_warn.configure(
                text="未能自动识别表头，请在下方预览里点击真正的表头行。")

    def _refresh(self):
        try:
            row = int(self.var_header.get())
        except ValueError:
            self._mark_dirty()
            return
        if not 1 <= row <= self.ws.max_row:
            self._mark_dirty()
            return
        try:
            cols = ic.header_columns(self.ws, row)
        except ValueError as e:
            self.lbl_warn.configure(text=str(e))
            self._mark_dirty()
            return
        self._header_row = row
        self._columns = cols
        if ic.has_code_column(self.ws, row):
            self.lbl_warn.configure(text="")
        else:
            self.lbl_warn.configure(
                text=f"第 {row} 行看起来不是表头：没有「财政编号」或"
                     f"「资产编号」列名，读到的只是该行数据。请选择真正包含列名的行。")
        self._rebuild_preview()
        self._rebuild_fields()
        self._mark_dirty()

    def _rebuild_preview(self):
        self._refreshing = True
        try:
            self.tree.delete(*self.tree.get_children())
            self._picked_preview_row = 0
            self.lbl_header_pick.configure(text="（选中预览行后点「设为表头」）")
            size_text = self.var_preview_size.get()
            size = None if size_text == "全部" else int(size_text or 30)
            grid = ic.preview_page(self.ws, self.preview_page, size)
            self.preview_page = grid["page"]
            n = grid["max_column"]
            self.pf.configure(text=(
                f"原始数据预览（共 {grid['total_rows']} 行，只读；"
                f"当前 {grid['start_row']}–{grid['end_row']} 行）"
                + ("；列过多，仅显示前 80 列" if grid.get("clipped") else "")))
            labels = {c["index"]: c["label"] for c in self._columns}
            columns = [ft.Column("row", "行", 52, "center")]
            for i in range(1, n + 1):
                cid = f"c{i}"
                columns.append(ft.Column(
                    cid, labels.get(i, f"列{i}"), 110, "w", False))
            self.tree.set_columns(columns)
            for r, values in grid["rows"]:
                tags = ("hdr",) if r == self._header_row else ()
                self.tree.insert("", "end", iid=str(r),
                                 values=[r] + values, tags=tags)
            if self.tree.exists(str(self._header_row)):
                self.tree.see(str(self._header_row))
            self.lbl_preview_page.configure(
                text=f"{grid['page']}/{grid['pages']}")
            self.btn_prev_page.configure(
                state="normal" if grid["page"] > 1 else "disabled")
            self.btn_next_page.configure(
                state="normal" if grid["page"] < grid["pages"] else "disabled")
        finally:
            self._refreshing = False

    def _on_preview_size(self, _evt=None):
        if self._busy:
            return
        self.preview_page = 1
        self._rebuild_preview()

    def _change_preview_page(self, delta):
        if self._busy:
            return
        self.preview_page += delta
        self._rebuild_preview()

    def _rebuild_fields(self):
        keep = {lbl for lbl, var in self._field_vars.items() if var.get()}
        for w in self._fields_inner.winfo_children():
            w.destroy()
        self._field_vars = {}
        self._field_widgets = []
        self._visible_field_widgets = []
        self.lbl_no_field = ttk.Label(
            self._fields_inner, text="没有匹配的字段", style="Hint.TLabel")
        for i, col in enumerate(self._columns):
            var = tk.BooleanVar(value=col["label"] in keep)
            cb = ttk.Checkbutton(self._fields_inner, text=col["label"],
                                 variable=var, command=self._mark_dirty)
            cb.bind("<MouseWheel>", self._on_wheel)
            self._field_vars[col["label"]] = var
            self._field_widgets.append(cb)
            self._tip(cb, f"勾选「{col['label']}」后，如果该字段为空，"
                          "会在校验结果中列出对应的 Excel 行号。")
        self._layout_fields()
        self.after_idle(self._layout_fields)
        self._update_search_popup()

    def _on_fields_width(self, event):
        self._cv.itemconfigure(self._field_win, width=event.width)
        self._layout_fields()
        self.after_idle(self._layout_fields)

    def _set_fields_canvas_height(self, height: int):
        """必填字段画布改高后重新分配三块内容的高度，避免留下空白或被截断。"""
        height = max(0, int(height))
        if self._field_canvas_height() == height:
            return
        self._cv.configure(height=height)
        self.after_idle(self._relayout_height)

    def _layout_fields(self):
        """尽量塞满当前一行；宽度变化时自动重排并调整区域高度。"""
        if not getattr(self, "_field_widgets", None):
            self._set_fields_canvas_height(42)
            return
        keyword = self.var_field_search.get()
        self._visible_field_widgets = [
            w for w in self._field_widgets
            if field_matches(str(w.cget("text")), keyword)]
        for widget in self._field_widgets:
            widget.grid_forget()
        self.lbl_no_field.grid_forget()
        if not self._visible_field_widgets:
            self.lbl_no_field.grid(row=0, column=0, sticky="w",
                                   padx=6, pady=4)
            self._set_fields_canvas_height(42)
            return
        available = self._cv.winfo_width() - 20
        if available < 200:
            available = max(600, self.winfo_width() - 100)
        widths = [w.winfo_reqwidth() for w in self._visible_field_widgets]
        columns = field_columns_for_width(widths, available)
        for i, widget in enumerate(self._visible_field_widgets):
            widget.grid(row=i // columns, column=i % columns,
                        sticky="w", padx=(6, 6), pady=2)
        rows = (len(self._visible_field_widgets) + columns - 1) // columns
        self._set_fields_canvas_height(min(180, max(42, rows * 28 + 8)))

    def _on_field_search(self, *_args):
        self._layout_fields()
        self._update_search_popup()

    def _ensure_search_popup(self):
        if self._search_popup is not None:
            return
        box = tk.Frame(self, background=ui_theme.BORDER_STRONG, bd=0)
        canvas = tk.Canvas(box, background=ui_theme.SURFACE,
                           highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(box, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        win = canvas.create_window((0, 0), anchor="nw", window=inner)
        canvas.configure(yscrollcommand=sb.set)
        inner.bind("<Configure>",
                   lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfigure(win, width=e.width))
        canvas.bind("<MouseWheel>", self._on_search_popup_wheel)
        inner.bind("<MouseWheel>", self._on_search_popup_wheel)
        canvas.pack(side="left", fill="both", expand=True, padx=1, pady=1)
        self._search_popup_scrollbar = ui_controls.AutoHideScrollbarBinder(
            canvas, sb)
        self._search_popup = box
        self._search_popup_canvas = canvas
        self._search_popup_inner = inner

    def _update_search_popup(self):
        keyword = self.var_field_search.get().strip()
        if not keyword or not self._field_vars:
            self._hide_search_popup()
            return
        self._ensure_search_popup()
        for w in self._search_popup_inner.winfo_children():
            w.destroy()
        self._search_popup_checks = []
        matches = [c for c in self._columns
                   if field_matches(c["label"], keyword)]
        if not matches:
            ttk.Label(self._search_popup_inner, text="没有匹配的字段",
                      style="Hint.TLabel").pack(anchor="w", padx=8, pady=8)
        else:
            for col in matches:
                cb = ttk.Checkbutton(
                    self._search_popup_inner, text=col["label"],
                    variable=self._field_vars[col["label"]],
                    command=self._mark_dirty)
                cb.pack(anchor="w", padx=8, pady=2)
                self._tip(
                    cb,
                    f"勾选「{col['label']}」后，该字段为空会在校验结果中列出。"
                    "搜索弹出框支持直接多选，点击框外会收起。")
                self._search_popup_checks.append(cb)
        try:
            x = self.ent_field_search.winfo_rootx() - self.winfo_rootx()
            y = (self.ent_field_search.winfo_rooty() - self.winfo_rooty()
                 + self.ent_field_search.winfo_height() + 2)
            width = max(260, self.ent_field_search.winfo_width())
        except tk.TclError:
            return
        height = min(260, max(44, len(matches) * 30 + 8))
        self._search_popup.place(x=x, y=y, width=width, height=height)
        self._search_popup.lift()

    def _hide_search_popup(self):
        if self._search_popup is not None:
            self._search_popup.place_forget()

    def _on_search_popup_wheel(self, ev):
        self._search_popup_canvas.yview_scroll(
            -1 if ev.delta > 0 else 1, "units")
        return "break"

    def _search_outside_click(self, event):
        if self._search_popup is None or not self._search_popup.winfo_ismapped():
            return
        w = event.widget
        while w is not None:
            if w is self._search_popup or w is self.ent_field_search:
                return
            w = getattr(w, "master", None)
        self._hide_search_popup()

    def _selected_columns(self) -> list:
        return [c for c in self._columns
                if self._field_vars.get(c["label"]) is not None
                and self._field_vars[c["label"]].get()]

    def _mark_dirty(self):
        """表头或必填字段变了，旧结果不再可信；保留窗口，等用户重新校验。"""
        if self._busy:
            return
        self._result = None
        self.btn_ok.configure(state="disabled")
        self.btn_valid.configure(state="disabled")
        self._clear_results()
        self.lbl_stats.configure(text=UNVALIDATED_HINT)

    def _clear_results(self):
        self._result_issues = []
        self.result_page = 1
        self.result_tree.delete(*self.result_tree.get_children())
        self.lbl_issue_page.configure(text="1/1 · 共 0 条")
        self.btn_issue_prev.configure(state="disabled")
        self.btn_issue_next.configure(state="disabled")
        self.btn_issue_export.configure(state="disabled")

    def _on_wheel(self, ev):
        self._cv.yview_scroll(-1 if ev.delta > 0 else 1, "units")

    def _set_fields_state(self, state: str):
        """校验期间锁住必填勾选，避免结果与界面勾选不一致。"""
        for w in self._fields_inner.winfo_children():
            w.configure(state=state)

    # ------------------------------------------------------------ 交互 ----
    def _on_sheet(self, _evt=None):
        if self._busy:
            self.var_sheet.set(self.ws.title)
            return
        ws = ic.find_sheet(self.sheets, self.var_sheet.get())
        if ws is None or ws is self.ws:
            return
        self._reset_for_sheet(ws, initial=False)

    def _on_header_typed(self, _evt=None):
        if self._busy:
            return
        try:
            row = int(self.var_header.get())
        except ValueError:
            self._mark_dirty()
            return
        if not 1 <= row <= self.ws.max_row or row == self._header_row:
            self._mark_dirty()
            return
        self._refresh()

    def _on_pick(self, _evt=None):
        """点预览只选择/查看一行，不修改表头行数字。"""
        if self._busy or self._refreshing:
            return
        sel = self.tree.selection()
        if not sel:
            return
        self._picked_preview_row = int(sel[0])
        self.lbl_header_pick.configure(
            text=f"已选第 {self._picked_preview_row} 行，点「设为表头」生效")

    def _set_header_from_selection(self):
        """把当前预览选中行显式设为表头。"""
        if self._busy:
            return
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("先选择行", "请先在预览表中选择一行，"
                                "再点「设为表头」。", parent=self)
            return
        row = int(sel[0])
        self.var_header.set(str(row))
        self._refresh()

    # ------------------------------------------------------------ 校验 ----
    def _start_check(self):
        self._check(then_continue=None)

    def _check(self, then_continue: bool):
        if self._busy:
            return
        try:
            row = int(self.var_header.get())
        except ValueError:
            messagebox.showerror("表头行无效", "表头行必须是数字。", parent=self)
            return
        if not 1 <= row <= self.ws.max_row:
            messagebox.showerror(
                "表头行无效", f"表头行必须在 1 到 {self.ws.max_row} 之间。",
                parent=self)
            return
        if row != self._header_row:
            # 输入框里的行号还没生效（例如直接敲数字后立刻点按钮），先同步列名与候选
            self._refresh()
            if row != self._header_row:
                messagebox.showerror("表头不可用",
                                     self.lbl_warn.cget("text") or "表头行不可用。",
                                     parent=self)
                return
        if not ic.has_code_column(self.ws, row):
            messagebox.showerror(
                "表头不可用",
                f"第 {row} 行没有「财政编号」或「资产编号」列，无法导入。\n"
                "请在预览里点击真正的表头行。", parent=self)
            return

        self._header_row = row
        self._result = None
        self._clear_results()
        self._busy = True
        self._then_continue = then_continue
        self.lbl_progress.configure(text="正在校验…")
        self.btn_check.configure(state="disabled")
        self.btn_ok.configure(state="disabled")
        self.btn_valid.configure(state="disabled")
        self.cb_sheet.configure(state="disabled")
        self.sp_header.configure(state="disabled")
        self._set_fields_state("disabled")
        selected = [dict(c) for c in self._selected_columns()]
        self._checked_columns = selected
        ws, skip = self.ws, self.skip_rows

        def work():
            try:
                res = ic.validate_required(ws, row, skip, selected)
            except Exception as e:                  # 读表异常交回主线程提示
                self._q.put(("error", str(e)))
            else:
                self._q.put(("done", res))

        threading.Thread(target=work, daemon=True).start()
        self.after(60, self._poll)

    def _poll(self):
        try:
            kind, payload = self._q.get_nowait()
        except queue.Empty:
            self.after(60, self._poll)
            return
        self._busy = False
        self.lbl_progress.configure(text="")
        self.btn_check.configure(state="normal")
        self.cb_sheet.configure(state="readonly")
        self.sp_header.configure(state="normal")
        self._set_fields_state("normal")
        if kind == "error":
            messagebox.showerror("校验失败", payload, parent=self)
            return
        self._result = payload
        self._render_result(payload)
        self.btn_ok.configure(state="normal")
        self.btn_valid.configure(state="normal")
        if self._then_continue:
            mode = self._then_continue
            self._then_continue = None
            self._finish(mode)

    def _render_result(self, res: dict):
        self._result_issues = list(res["issues"])
        self.result_page = 1
        self._render_issue_page()
        text = (f"数据行数 {res['data_rows']} · 问题行数 {res['issue_rows']} · "
                f"问题条数 {res['issue_count']}")
        if res["start_row"] <= res["end_row"]:
            text += f" · 扫描第 {res['start_row']}–{res['end_row']} 行"
        if res.get("footer_rows"):
            text += f" · 表尾/说明行 {res['footer_rows']} 行未参与校验"
        if not res["issue_count"]:
            text += " · 未发现空值问题"
        self.lbl_stats.configure(text=text)

    def _on_issue_size(self, _evt=None):
        """切换问题数据每页条数后回到第一页。"""
        if self._busy:
            return
        self.result_page = 1
        self._render_issue_page()

    def _change_issue_page(self, delta):
        """只加载目标页的问题数据，避免一次向表格插入全部记录。"""
        if self._busy:
            return
        self.result_page += delta
        self._render_issue_page()

    def _render_issue_page(self):
        """按当前页码和每页条数刷新问题表格及分页按钮。"""
        size_text = self.var_issue_size.get().strip()
        try:
            size = (None if size_text == "全部"
                    else int(size_text or ic.ISSUE_PAGE_SIZES[0]))
        except ValueError:
            size = ic.ISSUE_PAGE_SIZES[0]
            self.var_issue_size.set(str(size))
        pager = ic.paginate_issues(self._result_issues, self.result_page, size)
        self.result_page = pager["page"]
        self.result_tree.delete(*self.result_tree.get_children())
        for i, it in enumerate(pager["items"], 1):
            self.result_tree.insert(
                "", "end", iid=f"issue_{pager['page']}_{i}",
                values=(it["row"], it["field"], it["value"] or "（空）",
                        it["reason"]))
        self.lbl_issue_page.configure(
            text=f"{pager['page']}/{pager['pages']} · 共 {pager['total']} 条")
        self.btn_issue_prev.configure(
            state="normal" if pager["page"] > 1 else "disabled")
        self.btn_issue_next.configure(
            state="normal" if pager["page"] < pager["pages"] else "disabled")
        self.btn_issue_export.configure(
            state="normal" if pager["total"] else "disabled")

    def _export_issue_data(self):
        """导出问题数据工作簿，原文件保持不变。"""
        issues = list(self._result_issues)
        if not issues:
            messagebox.showinfo("没有可导出的数据",
                                "当前校验结果没有发现问题数据。", parent=self)
            return
        stem = os.path.splitext(os.path.basename(self.path))[0]
        path = filedialog.asksaveasfilename(
            parent=self,
            title="导出问题数据",
            initialdir=os.path.dirname(os.path.abspath(self.path)),
            initialfile=f"{stem}_问题数据.xlsx",
            defaultextension=".xlsx",
            filetypes=(("Excel 工作簿", "*.xlsx"),))
        if not path:
            return
        if os.path.splitext(path)[1].lower() != ".xlsx":
            path += ".xlsx"
        try:
            count = ic.export_issue_workbook(
                path, self.path, self.ws.title, self._header_row, issues,
                summary=self._result,
                required_fields=[c["label"] for c in self._checked_columns])
        except Exception as e:
            messagebox.showerror("导出失败", f"无法导出问题数据：\n{e}",
                                 parent=self)
            return
        messagebox.showinfo(
            "导出完成", f"已导出 {count} 个问题行：\n{path}", parent=self)

    # ------------------------------------------------------------ 收尾 ----
    def _continue(self):
        """没校验过（或刚改过表头/字段）就先校验，再带回主程序。"""
        if self._busy:
            return
        if self._result is None:
            self._check(then_continue="all")
            return
        self._finish("all")

    def _continue_valid(self):
        """只把没有必填问题的合格行带入下一步。"""
        if self._busy:
            return
        if self._result is None:
            self._check(then_continue="valid")
            return
        self._finish("valid")

    def _finish(self, mode="all"):
        exclude_rows = []
        if mode == "valid":
            exclude_rows = sorted({it["row"] for it in self._result["issues"]})
        self.result = {
            "sheet": self.ws.title,
            "header_row": self._header_row,
            "skip_rows": self.skip_rows,
            "summary": self._result,
            "mode": mode,
            "exclude_rows": exclude_rows,
            "required_fields": list(self._checked_columns),
        }
        self.destroy()

    def _cancel(self):
        self.result = None
        self.destroy()
