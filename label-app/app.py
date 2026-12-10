# -*- coding: utf-8 -*-
"""资产标签打印工具 —— 60×40mm 固定资产标签，分批盘点用。

用法：双击「启动标签打印工具.bat」，或在命令行 python app.py

流程：选择 Excel → 自动识别表头 → 左侧列表 → 右侧预览 → 打印选中 / 打印全部
打印前会逐张校验二维码（原始解码 + 热敏劣化模拟），任何一张不过就整批中止，
不会打出一半才发现坏标签。

依赖 label-kit（同项目上层的 label-kit 目录），版式规则见 label-kit/DESIGN.md。
"""
import os
import sys
import json
import threading
import queue
import traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(os.path.dirname(HERE), "label-kit")

# 打包成 exe 后（PyInstaller）：__file__ 在临时解包目录里，源码位置不可用。
# 依赖已经随包打进 exe 内部，label-kit 目录只是「源码方式运行」时才需要。
FROZEN = getattr(sys, "frozen", False)
if not FROZEN:
    sys.path.insert(0, KIT)

from PIL import Image, ImageTk                                    # noqa: E402
from label_renderer import (LabelRenderer, read_any_sheet,         # noqa: E402
                           verify, display_width, LOC_EMPTY)
from zpl_printer import print_labels, list_printers, DEFAULT_PRINTER  # noqa: E402
import pinyin as py                                                  # noqa: E402

# 配置文件落在可写的地方：源码运行时在程序目录，装成 exe 后放 %APPDATA%
# （否则装在 Program Files 里普通用户没权限写，保存打印机设置会静默失败）
if FROZEN:
    CFG_DIR = os.path.join(os.environ.get("APPDATA")
                           or os.path.expanduser("~"), "AssetLabel")
else:
    CFG_DIR = HERE
try:
    os.makedirs(CFG_DIR, exist_ok=True)
except OSError:
    CFG_DIR = HERE
CONFIG_PATH = os.path.join(CFG_DIR, "config.json")
UI_FONT = "微软雅黑"
PREVIEW_W, PREVIEW_H = 340, 227          # 预览区尺寸（60:40 比例）
PRINT_GAP = 2.0                          # 每张之间的间隔秒数

# 筛选维度：(字段键, 框前的字样, 空着时的占位, 框宽)
# 占位统一写「全部」，框前字样已经说明了是什么，写全「全部管理部门」反而挤掉真实值
FILTERS = [
    ("owner",    "归属", "全部", 10),
    ("mgmt",     "管理部门", "全部", 11),
    ("dept_raw", "使用部门", "全部", 14),
    ("loc_raw",  "存放地点", "全部", 13),
    ("status",   "使用状况", "全部", 8),
    ("cat",      "资产分类代码", "全部", 13),
    ("model",    "规格型号", "全部", 14),
]
NO_LOC = "（未填地点）"
NO_OWNER = "（未填归属）"
NO_DEPT = "（未填使用部门）"
NO_MGMT = "（未填管理部门）"
NO_STATUS = "（未填使用状况）"
NO_CAT = "（未填资产分类）"
NO_MODEL = "（未填规格型号）"
EMPTY_LABEL = {"owner": NO_OWNER, "mgmt": NO_MGMT, "dept_raw": NO_DEPT,
               "loc_raw": NO_LOC, "status": NO_STATUS, "cat": NO_CAT,
               "model": NO_MODEL}

# 上下级关系：上级一变，下级里不可能的值自动退回「全部」
CHILDREN = {
    # 归属是全院最顶层分类（信息 / 后勤 / 其它…），一变下面全都收窄
    "owner": {"mgmt", "dept_raw", "loc_raw", "status", "cat", "model"},
    "mgmt": {"dept_raw", "loc_raw"},   # 管理部门 管着 使用部门，使用部门 管着 存放地点
    "dept_raw": {"loc_raw"},
    "cat": {"model"},                  # 资产分类 收窄 规格型号
}

# 取值少、含义固定的维度：面板里始终列出全部取值，当前范围没有的标 0 台。
# 不然选了「挂号收费处」再点「使用状况」只剩「在用」一项，会以为是程序坏了。
ALWAYS_ALL = {"status"}

# 搜索联想选中某条时，如果它属于某个筛选维度，就落到那个筛选框里（结果精确）
SUG_TO_FILTER = {
    "归属": "owner", "管理部门": "mgmt", "使用部门": "dept_raw",
    "存放地点": "loc_raw", "使用状况": "status", "资产分类": "cat",
    "规格型号": "model",
}


def loc_of(it: dict) -> str:
    """取存放地点做筛选用；「无」「/」这类占位值归到（未填地点）。"""
    loc = (it.get("loc_raw") or "").strip()
    return NO_LOC if loc in LOC_EMPTY else loc


def dept_of(it: dict) -> str:
    """取使用部门做筛选用（不含存放地点那一段）。"""
    return (it.get("dept_raw") or "").strip() or NO_DEPT


def cat_of(it: dict) -> str:
    """资产分类代码：去掉前缀的星号，让「*[711104]台式机」和「[711104]台式机」算同一种。"""
    s = (it.get("cat") or "").strip().lstrip("*").strip()
    return s or NO_CAT


def field_of(it: dict, key: str) -> str:
    if key == "loc_raw":
        return loc_of(it)
    if key == "dept_raw":
        return dept_of(it)
    if key == "cat":
        return cat_of(it)
    v = (it.get(key) or "").strip()
    return v or EMPTY_LABEL.get(key, "")


class FilterBox(ttk.Frame):
    """一个多选的筛选框。

    - 点框或右边的 ▾ 弹出勾选面板，可以同时勾多个值（例如「机房」「二机房」）
    - 面板里只列「当前其他条件筛完之后还剩的取值」，所以联动还在
    - 勾过的值如果因为别的条件变化不可能存在了，会被自动剔除，不会把人卡在 0 台
    - 一个都不勾 = 不加这个条件（显示「全部」）
    """

    def __init__(self, master, label, all_label, width, on_change, app):
        super().__init__(master)
        self.app = app
        self.all_label = all_label
        self.on_change = on_change
        self.vals = set()        # 已勾选的值，空集 = 全部
        self._all = set()        # 全表出现过的取值
        self._avail = {}         # 联动之后可选的取值 → 台数（按台数降序）
        self._panel = None       # 勾选面板，第一次打开时才建

        ttk.Label(self, text=label).pack(side="left")
        self.var = tk.StringVar(value=all_label)
        self.ent = ttk.Entry(self, textvariable=self.var, width=width,
                             state="readonly", cursor="hand2")
        self.ent.pack(side="left", padx=(4, 2))
        self.ent.bind("<Button-1>", lambda e: self.open_panel())
        self.ent.bind("<Down>", lambda e: self.open_panel())
        self.ent.bind("<Return>", lambda e: self.open_panel())
        self.btn = ttk.Button(self, text="▼", width=2, command=self.open_panel)
        self.btn.pack(side="left", padx=(0, 9))

    # -- 当前筛选值 --
    def want(self) -> set:
        return set(self.vals)

    def matches(self, value: str) -> bool:
        return True if not self.vals else value in self.vals

    # -- 选项维护 --
    def set_all(self, names):
        self._all = set(names)

    def set_available(self, table):
        self._avail = table if isinstance(table, dict) else {v: None for v in table}
        self._repaint()

    def _repaint(self):
        """框里只显示摘要：全部 / 单个值 / 「机房 等3项」。"""
        if not self.vals:
            text = self.all_label
        else:
            order = [v for v in self._avail if v in self.vals]
            if not order:                  # 还没联动过（_avail 为空）时的兜底
                order = sorted(self.vals)[:1]
            text = order[0] if len(order) == 1 else f"{order[0]} 等{len(order)}项"
        if self.var.get() != text:
            self.var.set(text)

    def auto_clear(self, names) -> bool:
        """勾过的值在联动后不存在了 → 从选择里剔掉。"""
        if not self.vals or not names:
            return False
        keep = {v for v in self.vals if v in names}
        if keep != self.vals:
            self.vals = keep
            self._repaint()
            return True
        return False

    # -- 改值 --
    def toggle(self, v):
        self.vals.symmetric_difference_update({v})
        self.commit()

    def set_single(self, v):
        self.vals = {v}
        self.commit()

    def set_many(self, vs):
        self.vals = set(vs)
        self.commit()

    def commit(self):
        self._repaint()
        self.on_change()

    def reset(self):
        if self.vals:
            self.vals = set()
            self._repaint()

    # -- 面板 --
    def open_panel(self):
        if self.panel_open():
            self.close_panel()
            return "break"
        for p in self.app._panels:      # 同时只开一个
            p.close()
        if self._panel is None:
            self._panel = MultiPanel(self.app, self)
            self.app._panels.append(self._panel)
        self._panel.open()
        return "break"

    def close_panel(self):
        if self._panel is not None:
            self._panel.close()

    def panel_open(self) -> bool:
        return self._panel is not None and self._panel.is_open()


class MultiPanel:
    """多选面板：顶部过滤框 + 勾选列表 + 全选/清空/关闭。

    面板一打开就把当时的可选取值拍个快照，勾选过程中列表不跟着联动变化，
    这样点一个不会导致其它行跳位置。
    """

    CHECKED, UNCHECKED = "■", "□"

    def __init__(self, app, fb):
        self.app, self.fb = app, fb
        self.snapshot = {}       # {值: 台数}，打开时固定
        self.rows = []           # 当前显示的行 [(值, 台数)]
        self.box = None
        self._build()

    def _build(self):
        box = tk.Frame(self.app._left, background="#9aa0aa", bd=0)
        inner = tk.Frame(box, background="#ffffff")
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        self.var = tk.StringVar()
        self.var.trace_add("write", lambda *a: self.refresh())
        self.ent = ttk.Entry(inner, textvariable=self.var, width=16)
        self.ent.pack(fill="x", padx=6, pady=(6, 4))
        self.ent.bind("<Escape>", lambda e: (self.close(), "break")[1])
        self.ent.bind("<Down>", lambda e: self._move(1))
        self.ent.bind("<Up>", lambda e: self._move(-1))

        wrap = tk.Frame(inner, background="#ffffff")
        wrap.pack(fill="both", expand=True, padx=6)
        self.lb = tk.Listbox(wrap, activestyle="none", exportselection=False,
                             font=(UI_FONT, 9), borderwidth=0, takefocus=1,
                             highlightthickness=0, selectbackground="#e7eef9",
                             selectforeground="#111111")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.lb.yview)
        self.lb.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.lb.pack(side="left", fill="both", expand=True)
        self.lb.bind("<ButtonPress-1>", self._click)
        self.lb.bind("<space>", lambda e: self._toggle_cur())
        self.lb.bind("<Escape>", lambda e: (self.close(), "break")[1])

        bar = tk.Frame(inner, background="#ffffff")
        bar.pack(fill="x", padx=6, pady=6)
        ttk.Button(bar, text="全选", width=6,
                   command=self.pick_all).pack(side="left")
        ttk.Button(bar, text="清空", width=6,
                   command=self.pick_none).pack(side="left", padx=4)
        ttk.Button(bar, text="关闭", width=6,
                   command=self.close).pack(side="right")
        self.box = box

    # -- 开关 --
    def is_open(self) -> bool:
        return self.box is not None and self.box.winfo_ismapped()

    def contains(self, widget) -> bool:
        w = widget
        while w is not None:
            if w is self.box:
                return True
            w = getattr(w, "master", None)
        return False

    def open(self):
        self.snapshot = dict(self.fb._avail)
        self.var.set("")
        self.refresh()
        e = self.fb.ent
        x = self.fb.master.winfo_x() + self.fb.winfo_x() + e.winfo_x()
        y = (self.fb.master.winfo_y() + self.fb.winfo_y()
             + e.winfo_y() + e.winfo_height() + 1)
        wid, hgt = 300, 300
        if self.app._left.winfo_height() - y < 200:   # 位置不够就往上翻
            y = max(2, y - e.winfo_height() - hgt - 2)
        self.box.place(x=x, y=y, width=wid, height=hgt)
        self.box.lift()
        self.ent.focus_set()

    def close(self):
        if self.box is not None:
            self.box.place_forget()

    # -- 列表 --
    def refresh(self, keep=None):
        kw = self.var.get().strip().lower()
        # 面板顶部的过滤框也认拼音首字母：打 jf 能找到「机房」
        self.rows = [(v, c) for v, c in self.snapshot.items()
                     if py.hit(v, kw)]
        self.lb.delete(0, "end")
        for v, c in self.rows:
            if c == 0:                       # 当前其它条件下没有这类设备
                self.lb.insert("end", f" · {v}   0 台")
                continue
            mark = self.CHECKED if v in self.fb.vals else self.UNCHECKED
            tail = f"   {c} 台" if c else ""
            self.lb.insert("end", f" {mark} {v}{tail}")
        if self.rows:
            i = keep if keep is not None and 0 <= keep < len(self.rows) else 0
            self.lb.selection_clear(0, "end")
            self.lb.selection_set(i)
            self.lb.activate(i)
            self.lb.see(i)

    def _hit(self, y) -> int:
        i = self.lb.nearest(y)
        if i < 0 or i >= len(self.rows):
            return -1
        bb = self.lb.bbox(i)
        if bb and bb[1] <= y <= bb[1] + bb[3]:
            return i
        return -1

    def _click(self, ev):
        i = self._hit(ev.y)
        if i >= 0 and self.rows[i][1] != 0:
            self.fb.toggle(self.rows[i][0])
            self.refresh(keep=i)
        return "break"

    def _move(self, step):
        if not self.rows:
            return "break"
        cur = self.lb.curselection()
        i = (cur[0] + step) % len(self.rows) if cur else 0
        self.lb.selection_clear(0, "end")
        self.lb.selection_set(i)
        self.lb.activate(i)
        self.lb.see(i)
        return "break"

    def _toggle_cur(self):
        cur = self.lb.curselection()
        if cur and cur[0] < len(self.rows) and self.rows[cur[0]][1] != 0:
            self.fb.toggle(self.rows[cur[0]][0])
            self.refresh(keep=cur[0])
        return "break"

    # -- 批量 --
    def pick_all(self):
        self.fb.set_many({v for v, c in self.snapshot.items() if c != 0})
        self.refresh()

    def pick_none(self):
        self.fb.set_many(set())
        self.refresh()


def load_config() -> dict:
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg: dict):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("资产标签打印工具 · 60×40mm")
        self.geometry("1260x770")
        self.minsize(1100, 680)

        self.cfg = load_config()
        self.rows = []                   # 全量数据
        self.view = []                   # 当前筛选后展示的
        self._in_filter = False          # 防止筛选内部改值又把筛选递归调一遍
        self.meta = {}
        self.file_path = ""
        self._preview_cache = {}         # row -> PhotoImage
        self._preview_img = None
        self._print_thread = None
        self._stop_flag = threading.Event()
        self._ui_q = queue.Queue()
        # 搜索联想
        self._sug = None                 # 候选列表（主窗口内 place，建一次反复用）
        self._sug_lb = None
        self._sug_items = []             # 当前候选 [(值, 类型)]
        self._sug_sel = 0
        self._sug_pool = []              # 候选池，随筛选联动重建
        self._panels = []                # 多选面板，点别处一起收起

        self._build_ui()
        self.bind_all("<Button-1>", self._sug_global_click, add="+")
        self._refresh_printers()
        self.after(80, self._poll_ui)

    # ------------------------------------------------------------ 界面 ----
    def _build_ui(self):
        st = ttk.Style(self)
        try:
            st.theme_use("vista")
        except tk.TclError:
            pass
        st.configure(".", font=(UI_FONT, 9))
        st.configure("Treeview", rowheight=24, font=(UI_FONT, 9))
        st.configure("Treeview.Heading", font=(UI_FONT, 9, "bold"))
        st.configure("Title.TLabel", font=(UI_FONT, 11, "bold"))
        st.configure("Hint.TLabel", font=(UI_FONT, 8), foreground="#666666")
        st.configure("Big.TButton", font=(UI_FONT, 10, "bold"), padding=(12, 6))

        # ---- 顶部：选文件 ----
        top = ttk.Frame(self, padding=(12, 10, 12, 6))
        top.pack(fill="x")
        ttk.Button(top, text="选择 Excel 文件…", command=self.choose_file,
                   style="Big.TButton").pack(side="left")
        self.lbl_file = ttk.Label(top, text="未选择文件", style="Title.TLabel")
        self.lbl_file.pack(side="left", padx=12)
        self.lbl_meta = ttk.Label(top, text="", style="Hint.TLabel")
        self.lbl_meta.pack(side="left", padx=4)

        # ---- 中部：列表 + 预览 ----
        mid = ttk.Frame(self, padding=(12, 0, 12, 0))
        mid.pack(fill="both", expand=True)

        left = ttk.Frame(mid)
        left.pack(side="left", fill="both", expand=True)

        # 两行筛选：上一行是「在哪」，下一行是「是什么」，都能打字联想、互相联动
        self.fbox = {}
        self._left = left
        bar1 = ttk.Frame(left)
        bar1.pack(fill="x", pady=(0, 3))
        self._bar1 = bar1
        ttk.Label(bar1, text="搜索").pack(side="left")
        self.var_search = tk.StringVar()
        self.var_search.trace_add("write", lambda *a: self.apply_filter())
        self.ent_search = ttk.Entry(bar1, textvariable=self.var_search, width=14)
        self.ent_search.pack(side="left", padx=(4, 12))
        ttk.Label(bar1, text="拼音首字母也行：xxk = 信息科", style="Hint.TLabel"
                  ).pack(side="right", padx=(0, 6))
        self.ent_search.bind("<KeyRelease>", self._sug_on_key)
        self.ent_search.bind("<Down>", lambda e: self._sug_move(1))
        self.ent_search.bind("<Up>", lambda e: self._sug_move(-1))
        self.ent_search.bind("<Return>", self._sug_on_return)
        self.ent_search.bind("<Escape>", lambda e: (self._sug_hide(), "break")[1])
        self.ent_search.bind("<FocusOut>", lambda e: self.after(140, self._sug_maybe_hide))
        for key, label, all_label, width in FILTERS[:3]:
            fb = FilterBox(bar1, label, all_label, width, self.apply_filter, self)
            fb.pack(side="left")
            self.fbox[key] = fb

        bar2 = ttk.Frame(left)
        bar2.pack(fill="x", pady=(0, 4))
        for key, label, all_label, width in FILTERS[3:]:
            fb = FilterBox(bar2, label, all_label, width, self.apply_filter, self)
            fb.pack(side="left")
            self.fbox[key] = fb
        ttk.Button(bar2, text="清空", width=6,
                   command=self.clear_filters).pack(side="left", padx=(2, 4))
        ttk.Button(bar2, text="全选", width=6,
                   command=self.select_all).pack(side="left")
        ttk.Button(bar2, text="反选", width=6,
                   command=self.invert_select).pack(side="left", padx=(4, 0))
        self.lbl_count = ttk.Label(bar2, text="", style="Hint.TLabel")
        self.lbl_count.pack(side="right")

        # 列宽按「必须看清」的优先级分配（微软雅黑 9pt 实测）：
        #   财政编号最长 24 位需 180px、资产编号需 154px，这两个是核对凭据，必须完整
        #   科室最长需 228px、名称需 192px，个别超长的会略裁，右侧详情面板可看全文
        #   总宽 854px < 可用 866px（窗口 1260，预览占 340）
        cols = ("no", "cz", "zc", "name", "dept", "tip")
        heads = ("#", "财政编号", "资产编号", "资产名称", "科室", "提示")
        widths = (36, 178, 152, 188, 224, 76)
        wrap = ttk.Frame(left)
        wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings",
                                 selectmode="extended")
        for c, h, w in zip(cols, heads, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, minwidth=36,
                             anchor="w" if c in ("cz", "zc", "name", "dept", "tip") else "center",
                             stretch=(c in ("name", "dept")))
        vs = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        hs = ttk.Scrollbar(wrap, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.tree.tag_configure("warn", foreground="#b00020")
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        # 右侧预览
        right = ttk.Frame(mid, padding=(12, 0, 0, 0))
        right.pack(side="right", fill="y")
        ttk.Label(right, text="标签预览", style="Title.TLabel").pack(anchor="w")
        self.cv = tk.Canvas(right, width=PREVIEW_W, height=PREVIEW_H,
                            bg="#f2f2f2", highlightthickness=1,
                            highlightbackground="#cccccc")
        self.cv.pack(pady=(6, 6))
        self.lbl_qr = ttk.Label(right, text="—", style="Hint.TLabel")
        self.lbl_qr.pack(anchor="w")

        det = ttk.LabelFrame(right, text="字段", padding=8)
        det.pack(fill="both", expand=True, pady=(8, 0))
        self.det = {}
        for i, key in enumerate(("科室", "名称", "型号", "入账日期", "财政编号", "资产编号")):
            ttk.Label(det, text=key, style="Hint.TLabel").grid(
                row=i, column=0, sticky="nw", padx=(0, 6), pady=1)
            v = ttk.Label(det, text="", wraplength=250, justify="left",
                          font=(UI_FONT, 9))
            v.grid(row=i, column=1, sticky="w", pady=1)
            self.det[key] = v
        ttk.Label(right, text="型号过长会自动折行；编号超宽会拆两行，均为版式内置规则。",
                  style="Hint.TLabel", wraplength=PREVIEW_W,
                  justify="left").pack(anchor="w", pady=(8, 0))

        # ---- 底部：打印 ----
        bot = ttk.Frame(self, padding=(12, 8, 12, 12))
        bot.pack(fill="x")
        row1 = ttk.Frame(bot)
        row1.pack(fill="x")
        ttk.Label(row1, text="打印机").pack(side="left")
        self.var_printer = tk.StringVar(value=self.cfg.get("printer", DEFAULT_PRINTER))
        self.cb_printer = ttk.Combobox(row1, textvariable=self.var_printer,
                                       width=28, state="readonly")
        self.cb_printer.pack(side="left", padx=(4, 4))
        ttk.Button(row1, text="刷新", width=6,
                   command=self._refresh_printers).pack(side="left")

        self.var_guard = tk.BooleanVar(value=True)
        ttk.Checkbutton(row1, text="打印前校验二维码（推荐）",
                        variable=self.var_guard).pack(side="left", padx=16)

        self.btn_stop = ttk.Button(row1, text="停止", width=8,
                                   command=self.stop_print, state="disabled")
        self.btn_stop.pack(side="right", padx=(6, 0))
        self.btn_all = ttk.Button(row1, text="打印全部（当前列表）",
                                  command=lambda: self.start_print(False),
                                  style="Big.TButton")
        self.btn_all.pack(side="right", padx=(6, 0))
        self.btn_sel = ttk.Button(row1, text="打印选中",
                                  command=lambda: self.start_print(True),
                                  style="Big.TButton")
        self.btn_sel.pack(side="right", padx=(6, 0))
        self.btn_png = ttk.Button(row1, text="导出 PNG…", command=self.export_png)
        self.btn_png.pack(side="right", padx=(6, 0))

        row2 = ttk.Frame(bot)
        row2.pack(fill="x", pady=(8, 0))
        self.pb = ttk.Progressbar(row2, mode="determinate", length=380)
        self.pb.pack(side="left")
        self.lbl_status = ttk.Label(row2, text="就绪", style="Hint.TLabel")
        self.lbl_status.pack(side="left", padx=10)

        # 日志
        self.txt = tk.Text(self, height=4, font=(UI_FONT, 8), wrap="word",
                           bg="#fafafa", relief="flat", highlightthickness=1,
                           highlightbackground="#dddddd")
        self.txt.pack(fill="x", padx=12, pady=(0, 10))
        self.txt.configure(state="disabled")

    # ------------------------------------------------------------ 日志 ----
    def log(self, msg):
        self.txt.configure(state="normal")
        self.txt.insert("end", msg + "\n")
        self.txt.see("end")
        self.txt.configure(state="disabled")

    def status(self, msg):
        self.lbl_status.configure(text=msg)

    # -------------------------------------------------------- 文件读取 ----
    def choose_file(self):
        init = self.cfg.get("last_dir") or os.path.expanduser("~\\Desktop")
        p = filedialog.askopenfilename(
            title="选择这一批要打印的资产表",
            initialdir=init,
            filetypes=[("Excel / CSV", "*.xlsx *.xlsm *.csv"),
                       ("Excel 文件", "*.xlsx *.xlsm"),
                       ("CSV 文件", "*.csv"),
                       ("所有文件", "*.*")])
        if not p:
            return
        self.load_file(p)

    def load_file(self, path):
        try:
            rows, meta = read_any_sheet(path)
        except Exception as e:
            messagebox.showerror("读取失败", f"{e}")
            self.log(f"[失败] {os.path.basename(path)}：{e}")
            return
        if not rows:
            messagebox.showwarning(
                "没有数据",
                f"表里没读到带编号的行。共 {meta['skipped']} 行既没有「财政编号」"
                "也没有「资产编号」，这种行没法出标签。")
            return
        self.file_path = path
        self.cfg["last_dir"] = os.path.dirname(path)
        save_config(self.cfg)
        self.rows, self.meta = rows, meta
        self._preview_cache.clear()

        miss = [{"cz": "财政编号", "zc": "资产编号", "name": "资产名称",
                 "dept": "使用部门", "loc": "存放地点", "model": "规格型号",
                 "date": "入账日期", "mgmt": "管理部门", "status": "使用状况",
                 "cat": "资产分类代码"}[k] for k in meta["missing"]]
        self.lbl_file.configure(text=os.path.basename(path))
        info = (f"{meta['count']} 台 · sheet「{meta['sheet']}」· 表头第 {meta['header_row']} 行")
        if meta.get("no_cz"):
            info += f" · {meta['no_cz']} 台无财政编号"
        if meta.get("skipped"):
            info += f" · 跳过 {meta['skipped']} 行"
        if miss:
            info += f" · 缺列：{'、'.join(miss)}"
        self.lbl_meta.configure(text=info)

        self._sug_hide()
        for p in self._panels:
            p.close()
        self.var_search.set("")
        for fb in self.fbox.values():
            fb.reset()                    # 换批次表时筛选全部复位，免得看到空列表
        for key, fb in self.fbox.items():
            fb.set_all(field_of(r, key) for r in self.rows)
        self.apply_filter()
        self.log(f"[读取] {os.path.basename(path)} → {meta['count']} 台"
                 + (f"，缺列 {'、'.join(miss)}" if miss else ""))
        if meta.get("no_cz"):
            self.log(f"       {meta['no_cz']} 台没有财政编号，标签上会改用资产编号"
                     "当主编号，二维码里财政编号为空。")
        if meta.get("skipped"):
            self.log(f"       跳过 {meta['skipped']} 行：财政编号和资产编号都是空的"
                     "（通常是显示器、主机这类没单独建卡的附件），无法出标签。")
        if miss:
            self.log(f"       缺的列在标签上会留空，核对一下是不是选错表了。")
        # 拼音首字母表是懒算的，先把它捂热：不然第一次按键盘会卡 200 多毫秒
        self.after(150, self._warm_pinyin)

    def _warm_pinyin(self):
        rows = self.rows
        if not rows:
            return
        for r in rows:
            for k in ("name", "dept", "loc_raw", "model"):
                py.first_letters(r.get(k) or "")

    # -------------------------------------------------------- 搜索联想 ----
    # 候选来源与标签上能看到的字段一致：编号、名称、型号、部门、地点、分类。
    # 只从「当前筛选条件下还有的」里出，所以联想出来的每一条点进去都真的有结果。
    SUG_KINDS = [("zc", "资产编号"), ("cz", "财政编号"), ("name", "资产名称"),
                 ("model", "规格型号"), ("owner", "归属"),
                 ("mgmt", "管理部门"), ("dept_raw", "使用部门"),
                 ("loc_raw", "存放地点"), ("cat", "资产分类")]
    _SUG_SKIP = ("Up", "Down", "Left", "Right", "Home", "End", "Return",
                 "Escape", "Tab", "Shift_L", "Shift_R", "Control_L",
                 "Control_R", "Alt_L", "Alt_R", "ISO_Level3_Shift")

    def _build_sug_pool(self, pool):
        """去重保序地攒候选，同一条值只出一次。"""
        out, seen = [], set()
        for key, kind in self.SUG_KINDS:
            empty = EMPTY_LABEL.get(key)
            for r in pool:
                v = field_of(r, key)
                if not v or v == empty:
                    continue
                k = (kind, v)
                if k in seen:
                    continue
                seen.add(k)
                out.append((v, kind))
        return out

    def _sug_on_key(self, ev):
        if ev.keysym in self._SUG_SKIP:
            return
        self._sug_update()

    def _sug_update(self):
        kw = self.var_search.get().strip().lower()
        if not kw:
            self._sug_hide()
            return
        # 短值排前面：打「打印」先出「打印机」，再出「票据打印机」这种长的
        # 拼音首字母也认：打 xxk 能出「信息科（黄）」，打 jf 能出「机房」
        hits = sorted(((v, k) for v, k in self._sug_pool if py.hit(v, kw)),
                      key=lambda x: (len(x[0]), x[0]))[:9]
        if not hits:
            self._sug_hide()
            return
        self._sug_items, self._sug_sel = hits, 0
        self._sug_paint()

    def _sug_paint(self):
        if self._sug is None:
            # 放在主窗口里 place，不用 Toplevel：跨 DPI 下坐标最稳，也不会跑到窗口外
            box = tk.Frame(self._left, background="#a0a4ad", bd=0,
                           highlightthickness=0)
            lb = tk.Listbox(box, activestyle="none", exportselection=False,
                            font=(UI_FONT, 9), borderwidth=0, relief="flat",
                            highlightthickness=0, takefocus=0,
                            selectbackground="#cfe0ff",
                            selectforeground="#111111")
            lb.pack(fill="both", expand=True, padx=1, pady=1)
            lb.bind("<ButtonPress-1>", self._sug_click)
            lb.bind("<Motion>", self._sug_hover)
            self._sug, self._sug_lb = box, lb
        lb = self._sug_lb
        lb.delete(0, "end")
        for v, kind in self._sug_items:
            lb.insert("end", f"  {v}    · {kind}")
        lb.configure(height=len(self._sug_items))
        lb.selection_clear(0, "end")
        lb.selection_set(self._sug_sel)
        lb.activate(self._sug_sel)
        lb.see(self._sug_sel)

        e = self.ent_search
        x = self._bar1.winfo_x() + e.winfo_x()
        y = self._bar1.winfo_y() + e.winfo_y() + e.winfo_height() + 1
        wid = max(316, e.winfo_width() + 226)
        hgt = len(self._sug_items) * 22 + 6
        self._sug.place(x=x, y=y, width=wid, height=hgt)
        self._sug.lift()

    def _sug_at(self, y):
        try:
            return self._sug_lb.nearest(y)
        except tk.TclError:
            return -1

    def _sug_hover(self, ev):
        i = self._sug_at(ev.y)
        if 0 <= i < len(self._sug_items):
            self._sug_sel = i
            self._sug_lb.selection_clear(0, "end")
            self._sug_lb.selection_set(i)

    def _sug_click(self, ev):
        return self._sug_take(self._sug_at(ev.y))

    def _sug_move(self, step):
        if not self._sug_items:
            return "break"
        self._sug_sel = (self._sug_sel + step) % len(self._sug_items)
        self._sug_lb.selection_clear(0, "end")
        self._sug_lb.selection_set(self._sug_sel)
        self._sug_lb.activate(self._sug_sel)
        self._sug_lb.see(self._sug_sel)
        return "break"

    def _sug_on_return(self, ev):
        if self._sug_items:
            return self._sug_take(self._sug_sel)
        return None

    def _sug_take(self, i):
        if not (0 <= i < len(self._sug_items)):
            self._sug_hide()
            return "break"
        v, kind = self._sug_items[i]
        self._sug_hide()
        # 选的是某个筛选维度的完整取值（地点、部门、分类…）→ 直接落到那个筛选框里，
        # 得到的是精确结果；编号、名称这类没有对应框的，才填进搜索框。
        key = SUG_TO_FILTER.get(kind)
        if key and key in self.fbox:
            fb = self.fbox[key]
            if v in fb._avail:
                self.var_search.set("")     # 先撤搜索，免得和筛选条件互相干扰
                fb.set_single(v)            # 只留这一个值（原本勾的其它值会被替换）
                fb.ent.focus_set()
                return "break"
        self.var_search.set(v)
        self.ent_search.icursor("end")
        self.ent_search.focus_set()
        return "break"

    def _sug_hide(self):
        if self._sug is not None:
            self._sug.place_forget()
        self._sug_items = []

    def _sug_maybe_hide(self):
        try:
            if self.focus_get() is self._sug_lb:
                return
        except (KeyError, tk.TclError):
            pass
        self._sug_hide()

    def _sug_global_click(self, ev):
        """点到别处就收起来：搜索联想、多选面板都收（点击它们自己不算）。"""
        w = ev.widget

        # 点的是筛选框本身（框或 ▼）→ 由它自己决定开还是关，这里不动
        x = w
        while x is not None:
            if isinstance(x, FilterBox):
                if self._sug_items:
                    self._sug_hide()
                return
            x = getattr(x, "master", None)

        hit = None
        for p in self._panels:
            if p.is_open() and p.contains(w):
                hit = p
                break
        for p in self._panels:
            if p is not hit:
                p.close()

        if not self._sug_items:
            return
        x = w
        while x is not None:
            if x is self._sug or x is self.ent_search:
                return
            x = getattr(x, "master", None)
        self._sug_hide()

    # ------------------------------------------------------------ 列表 ----
    def clear_filters(self):
        self._sug_hide()
        for p in self._panels:
            p.close()
        self.var_search.set("")
        for fb in self.fbox.values():
            fb.reset()
        self.apply_filter()

    def _kw_ok(self, r) -> bool:
        kw = self.var_search.get().strip().lower()
        if not kw:
            return True
        if (kw in r["cz"].lower() or kw in r["zc"].lower()):
            return True
        # 存放地点也算：打 jf 想找「机房」里那批设备时，名称里往往没有「机房」两个字
        return any(py.hit(r.get(k) or "", kw)
                   for k in ("name", "dept", "loc_raw", "model", "owner", "mgmt"))

    def _row_ok_nonkw(self, r) -> bool:
        """六个筛选框都满足、但不看搜索词 —— 联想的候选只从这里出。"""
        for key, fb in self.fbox.items():
            if not fb.matches(field_of(r, key)):
                return False
        return True

    def _row_ok(self, r, skip=()) -> bool:
        if not self._kw_ok(r):
            return False
        for key, fb in self.fbox.items():
            if key in skip:
                continue
            if not fb.matches(field_of(r, key)):
                return False
        return True

    def _available(self, key, fb) -> dict:
        """某个筛选框的可选值 = 除它自己和它下级之外的条件筛完还剩的取值。

        跳过下级是必须的：不然「使用部门」会被当前选的「存放地点」反向限制，
        一换部门就被判成「这个部门没有了」而自动退回全部，联动就断了。
        返回 {取值: 台数}，按台数降序 —— 多选面板里要显示台数。
        """
        from collections import Counter
        skip = {key} | CHILDREN.get(key, set())
        cnt = Counter(field_of(r, key) for r in self.rows
                      if self._row_ok(r, skip=skip))
        table = dict(sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0])))
        if key in ALWAYS_ALL:
            for v in sorted(fb._all):
                table.setdefault(v, 0)   # 当前范围没有也留着，标 0 台
        return table

    def apply_filter(self):
        if self._in_filter:
            return
        self._in_filter = True
        try:
            pool = []
            for _ in range(len(self.fbox) + 2):
                pool = [r for r in self.rows if self._row_ok(r)]
                cleared = False
                for key, fb in self.fbox.items():
                    names = self._available(key, fb)
                    fb.set_available(names)
                    # 面板里列出的 0 台取值不参与选择，勾着的也要随范围变化剔掉
                    live = ({v for v, c in names.items() if c != 0}
                            if key in ALWAYS_ALL else names)
                    if fb.auto_clear(live):
                        cleared = True
                if not cleared:
                    break
            self.view = pool
            # 搜索联想的候选跟着筛选一起收窄，保证点进去有结果
            self._sug_pool = self._build_sug_pool(
                [r for r in self.rows if self._row_ok_nonkw(r)])
        finally:
            self._in_filter = False
        self._fill_tree()

    def _fill_tree(self):
        # 批内重复编号 / 缺编号 标记
        from collections import Counter
        cnt = Counter(r["cz"] for r in self.rows if r["cz"])
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.view, 1):
            tips = []
            if not r["cz"]:
                tips.append("无财政编号")
            if not r["zc"]:
                tips.append("资产编号空")
            if r["cz"] and cnt[r["cz"]] > 1:
                tips.append(f"编号重复×{cnt[r['cz']]}")
            tag = ("warn",) if tips else ()
            self.tree.insert("", "end", iid=str(i - 1),
                             values=(i, r["cz"] or "—", r["zc"] or "—",
                                     r["name"], r["dept"],
                                     "；".join(tips)),
                             tags=tag)
        if not self.rows:
            self.lbl_count.configure(text="先点左上角「选择 Excel 文件…」")
            return
        # 每个框里已经写着当前选了哪几项，这里只报总数，免得挤不下
        txt = (f"筛选出 {len(self.view)} 台（共 {len(self.rows)} 台）"
               if len(self.view) != len(self.rows) else f"共 {len(self.rows)} 台")
        self.lbl_count.configure(text=txt)

    def select_all(self):
        self.tree.selection_set(self.tree.get_children())

    def invert_select(self):
        cur = set(self.tree.selection())
        self.tree.selection_set([i for i in self.tree.get_children() if i not in cur])

    def _selected_rows(self):
        out = []
        for iid in self.tree.selection():
            if iid.isdigit() and int(iid) < len(self.view):
                out.append(self.view[int(iid)])
        return out

    # ------------------------------------------------------------ 预览 ----
    def on_select(self, _evt=None):
        sel = self._selected_rows()
        if not sel:
            self.cv.delete("all")
            self._preview_img = None
            self.lbl_qr.configure(text="—")
            for v in self.det.values():
                v.configure(text="")
            return
        r = sel[0]
        key = (r["row"], r["cz"], r["zc"])
        photo = self._preview_cache.get(key)
        if photo is None:
            img = LabelRenderer(dpi=300).render(r)
            v = verify(img, LabelRenderer(dpi=300).qr_payload(r))
            photo = ImageTk.PhotoImage(
                img.resize((PREVIEW_W, PREVIEW_H), Image.LANCZOS))
            # 缓存上限，避免翻很多行后内存涨
            if len(self._preview_cache) > 60:
                self._preview_cache.clear()
            self._preview_cache[key] = (photo, v)
        else:
            photo, v = photo
        self._preview_img = photo
        self.cv.delete("all")
        self.cv.create_image(0, 0, anchor="nw", image=photo)
        if v.get("skipped"):
            self.lbl_qr.configure(text="未装 zxing-cpp，跳过扫码校验")
        elif v.get("ok"):
            self.lbl_qr.configure(text="二维码校验 ✓  7/7 字段可解")
        else:
            self.lbl_qr.configure(text="二维码校验 ✗ 请检查该行数据")

        for k, lab in (("科室", r["dept"]), ("名称", r["name"]),
                       ("型号", r["model"] or "（空）"), ("入账日期", r["date"]),
                       ("财政编号", r["cz"]), ("资产编号", r["zc"] or "（空）")):
            self.det[k].configure(text=lab)
        if len(sel) > 1:
            self.lbl_qr.configure(
                text=self.lbl_qr.cget("text") + f"　（已选 {len(sel)} 台）")

    # -------------------------------------------------------- 打印机 ----
    def _refresh_printers(self):
        ps = list_printers()
        self.cb_printer.configure(values=ps)
        cur = self.var_printer.get()
        if ps and cur not in ps:
            prefer = [p for p in ps if "DASCOM" in p.upper() or "DL-210" in p.upper()]
            self.var_printer.set(prefer[0] if prefer else ps[0])
        elif not ps:
            self.var_printer.set("")

    # ------------------------------------------------------------ 打印 ----
    def _set_busy(self, busy):
        st = "disabled" if busy else "normal"
        for b in (self.btn_sel, self.btn_all, self.btn_png):
            b.configure(state=st)
        self.btn_stop.configure(state="normal" if busy else "disabled")

    def start_print(self, only_selected: bool):
        if self._print_thread and self._print_thread.is_alive():
            return
        items = self._selected_rows() if only_selected else list(self.view)
        if not items:
            messagebox.showinfo("没有要打印的", "请先在左侧选中要打印的行。"
                                if only_selected else "当前列表是空的。")
            return
        printer = self.var_printer.get().strip()
        if not printer:
            messagebox.showerror("没有打印机", "没选到打印机，请点「刷新」。")
            return
        self.cfg["printer"] = printer
        save_config(self.cfg)

        no_zc = [it for it in items if not (it.get("zc") or "").strip()]
        warn = ""
        if no_zc:
            head = "、".join(x["cz"] for x in no_zc[:5])
            warn = (f"\n\n⚠ 其中 {len(no_zc)} 台没有资产编号（{head}"
                    f"{' 等' if len(no_zc) > 5 else ''}），"
                    f"照片索引会缺一半键，标签上这一行会是空的。")

        if not messagebox.askyesno(
                "确认打印",
                f"将向【{printer}】发送 {len(items)} 张 60×40mm 标签。\n\n"
                f"打印前会逐张校验二维码，任一张不通过就整批中止。{warn}\n\n"
                f"确认开始？"):
            return

        self._stop_flag.clear()
        self._set_busy(True)
        self.pb.configure(maximum=len(items), value=0)
        self.status(f"准备打印 {len(items)} 张…")
        self.log(f"[打印] {len(items)} 张 -> {printer}")

        guard = self.var_guard.get()
        self._print_thread = threading.Thread(
            target=self._print_worker, args=(items, printer, guard), daemon=True)
        self._print_thread.start()

    def _print_worker(self, items, printer, guard):
        try:
            total = len(items)
            r203 = LabelRenderer(dpi=203)      # 复用同一个渲染器，省去重复构造
            # ---- 第一遍：预校验。任一张不过就整批中止，避免「打了一半才发现坏标签」
            stopped = False
            for i, it in enumerate(items, 1):
                if self._stop_flag.is_set():
                    self._ui_q.put(("log", f"[停止] 已取消，{total - i + 1} 张未发送"))
                    stopped = True
                    break
                self._ui_q.put(("status", f"校验中 {i}/{total} · {it['cz'] or it['zc']}"))
                if guard:
                    v = verify(r203.render(it), r203.qr_payload(it))
                    if not v.get("skipped") and not v.get("ok"):
                        self._ui_q.put(("error",
                                        f"第 {i} 张校验失败：{it['cz'] or it['zc']}\n"
                                        f"7 个字段未能全部解出，整批已中止，一张都没打。"))
                        return
                self._ui_q.put(("progress", i))
            if stopped:
                self._ui_q.put(("done", (0, total)))
                return

            # ---- 第二遍：逐张发送（校验已在上面过完，这里关掉以免重复开销）
            def progress(done, tot, it, rec):
                self._ui_q.put(("status", f"打印中 {done}/{tot} · {it['cz'] or it['zc']}"))
                self._ui_q.put(("progress_sent", done))

            res = print_labels(items, printer=printer, guard=False,
                               gap_s=PRINT_GAP, on_progress=progress,
                               should_stop=self._stop_flag.is_set)
            self._ui_q.put(("done", (len(res), total)))
        except Exception as e:
            self._ui_q.put(("error", f"{e}\n\n{traceback.format_exc(limit=2)}"))

    def stop_print(self):
        self._stop_flag.set()
        self.status("正在停止…")
        self.log("[停止] 已请求中止，当前这张发完就停")

    def _poll_ui(self):
        try:
            while True:
                kind, payload = self._ui_q.get_nowait()
                if kind == "status":
                    self.status(payload)
                elif kind == "log":
                    self.log(payload)
                elif kind == "progress":
                    self.pb.configure(value=payload)
                elif kind == "progress_sent":
                    self.pb.configure(value=payload)
                elif kind == "done":
                    sent, total = payload
                    self.status(f"完成：已发送 {sent} 张")
                    self.log(f"[完成] 已发送 {sent}/{total} 张，队列已交给打印机")
                    if sent < total:
                        self.log("        有未发送的，检查是否点了停止。")
                    self._set_busy(False)
                elif kind == "error":
                    self.status("出错，已中止")
                    self.log("[出错] " + str(payload).splitlines()[0])
                    self._set_busy(False)
                    messagebox.showerror("打印中止", payload)
        except queue.Empty:
            pass
        self.after(100, self._poll_ui)

    # -------------------------------------------------------- 导出 PNG ----
    def export_png(self):
        items = self._selected_rows() or list(self.view)
        if not items:
            messagebox.showinfo("没有内容", "当前列表是空的。")
            return
        d = filedialog.askdirectory(title=f"选择保存目录（将导出 {len(items)} 张 PNG）")
        if not d:
            return
        r = LabelRenderer(dpi=300)
        ok = 0
        for i, it in enumerate(items, 1):
            try:
                safe = "".join(c for c in it["cz"] if c not in '\\/:*?"<>|')
                name = f"{safe}_{it['zc']}.png" if it["zc"] else f"{safe}.png"
                r.render(it).save(os.path.join(d, name), dpi=(300, 300))
                ok += 1
            except Exception as e:
                self.log(f"[导出失败] {it['cz'] or it['zc']}: {e}")
            if i % 50 == 0:
                self.status(f"导出中 {i}/{len(items)}")
                self.update_idletasks()
        self.status(f"导出完成：{ok} 张")
        self.log(f"[导出] {ok}/{len(items)} 张 -> {d}")
        messagebox.showinfo("导出完成", f"已导出 {ok} 张 PNG 到：\n{d}")


if __name__ == "__main__":
    app = App()
    if "--selftest" in sys.argv:
        # 无界面自检：读表 + 渲染 + 扫码解码，确认核心链路通
        # 用法：python app.py --selftest [某个 Excel]
        # 打包成 exe 后没有控制台，把结果写到 %TEMP%\assetlabel_selftest.txt，
        # 现场排查「打不出来」时先看这个文件
        if FROZEN:
            log_path = os.path.join(os.environ.get("TEMP", "."),
                                    "assetlabel_selftest.txt")
            sys.stdout = sys.stderr = open(log_path, "w",
                                           encoding="utf-8", buffering=1)
        i = sys.argv.index("--selftest")
        p = (sys.argv[i + 1] if len(sys.argv) > i + 1
             else r"C:\Users\ASUS\Desktop\信息资产（新）xlsx(1).xlsx")
        rows, meta = read_any_sheet(p)
        print(f"文件: {os.path.basename(p)}")
        print(f"读取 {meta['count']} 台 | sheet={meta['sheet']} 表头行={meta['header_row']}")
        print(f"识别列: {meta['columns']}")
        print(f"缺失字段: {meta['missing']}")
        print(f"无财政编号: {meta.get('no_cz')} | 跳过无编号行: {meta.get('skipped')}")
        r203 = LabelRenderer(dpi=203)
        bad = 0
        for it in rows:
            probs = r203.audit(it)
            if probs:
                bad += 1
                print(f"  [版面] {it['cz'] or it['zc']}: {probs}")
        print(f"版面体检: {len(rows)} 台，问题 {bad} 台")
        for it in rows[:3]:
            v = verify(r203.render(it), r203.qr_payload(it))
            print(f"  {it['cz'] or it['zc']} 科室={it['dept']!r} 校验={'OK' if v.get('ok') else 'FAIL'}")
        app.destroy()
    else:
        # 支持「把 Excel 拖到启动器上」直接打开
        for a in sys.argv[1:]:
            if a.lower().endswith((".xlsx", ".xlsm", ".csv")) and os.path.isfile(a):
                app.load_file(a)
                break
        app.mainloop()
