#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
MemoTrace 图形界面导出工具（GUI）

特点：
  - 一个窗口搞定：左侧联系人列表（带搜索框、多选勾选），右侧导出设置，底部一键导出
  - 联系人默认【按最近聊天时间排序】，常用的排在前面
  - 支持实时搜索（输入即过滤，匹配备注/昵称/wxid/微信号）
  - 支持类型过滤标签页：全部 / 好友 / 群聊 / 公众号
  - 格式选择带【一键预设】按钮（看聊天记录 / 全部格式 / 仅文字）
  - 导出进度实时显示，可中止
  - 双击条目也可直接导出

仅依赖 Python 自带 tkinter，无需安装任何第三方 GUI 库。

用法：
    pythonwx example\\gui_exporter.py
    python gui_exporter.py --db-dir "E:\\githubprj\\wcdb-key-tool\\decrypted" --db-version 4
"""

import argparse
import os
import queue
import sys
import threading
import time
import tkinter as tk
from multiprocessing import freeze_support
from tkinter import ttk, messagebox, filedialog

# ---- 确保能 import 项目模块 ----
# 冻结（PyInstaller onefile）时：
#   - 代码资源在 sys._MEIPASS（临时目录，只读）
#   - 可写数据（解密库/导出）应放在 exe 同级目录
if getattr(sys, "frozen", False):
    _RES_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    _PROJECT_ROOT = _RES_DIR
    _DATA_ROOT = os.path.dirname(sys.executable)
else:
    _PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _DATA_ROOT = _PROJECT_ROOT

if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from example.db_helper import ensure_info_json, reload_me, setup_image_key  # 共用媒体路径修复
from exporter.config import FileType
from exporter import (
    HtmlExporter, TxtExporter, AiTxtExporter, DocxExporter,
    MarkdownExporter, ExcelExporter,
)
from wxManager import DatabaseConnection, MessageType


# ===========================================================================
# 常量映射
# ===========================================================================
FORMAT_CHOICES = [
    ("html",     FileType.HTML,     HtmlExporter,     "网页（还原微信界面，含图片/视频/语音）"),
    ("docx",     FileType.DOCX,     DocxExporter,     "Word 文档"),
    ("xlsx",     FileType.XLSX,     ExcelExporter,    "Excel 表格（适合数据分析）"),
    ("txt",      FileType.TXT,      TxtExporter,      "纯文本"),
    ("markdown", FileType.MARKDOWN, MarkdownExporter, "Markdown 笔记"),
    ("ai_txt",   FileType.AI_TXT,   AiTxtExporter,    "AI 训练用文本"),
]
FORMAT_MAP = {c[0]: (c[1], c[2]) for c in FORMAT_CHOICES}

# 格式预设：名称 -> 格式列表
FORMAT_PRESETS = [
    ("看聊天记录 (HTML)",      ["html"]),
    ("全部格式",              ["html", "docx", "xlsx", "txt", "markdown", "ai_txt"]),
    ("仅文字 (TXT+Markdown)", ["txt", "markdown"]),
    ("Office 三件套",         ["docx", "xlsx", "txt"]),
]

MSG_CHOICES = [
    ("text",     MessageType.Text,           "文本"),
    ("image",    MessageType.Image,          "图片"),
    ("audio",    MessageType.Audio,          "语音"),
    ("video",    MessageType.Video,          "视频"),
    ("emoji",    MessageType.Emoji,          "表情包"),
    ("file",     MessageType.File,           "文件"),
    ("link",     MessageType.LinkMessage,    "分享链接"),
    ("quote",    MessageType.Quote,          "引用消息"),
    ("merged",   MessageType.MergedMessages, "合并转发记录"),
    ("transfer", MessageType.Transfer,       "转账"),
    ("system",   MessageType.System,         "系统消息"),
]
MSG_MAP = {c[0]: c[1] for c in MSG_CHOICES}


# ===========================================================================
# 数据辅助
# ===========================================================================
def _is_chatroom(contact):
    attr = getattr(contact, "is_chatroom", None)
    if callable(attr):
        try:
            return bool(attr())
        except Exception:
            pass
    return str(getattr(contact, "wxid", "")).endswith("@chatroom")


def _is_public(contact):
    return str(getattr(contact, "wxid", "")).startswith("gh_")


def contact_kind(contact):
    if _is_chatroom(contact):
        return "群聊"
    if _is_public(contact):
        return "公众号"
    return "好友"


def contact_display(contact):
    """返回主显示名"""
    return (getattr(contact, "remark", "") or
            getattr(contact, "nickname", "") or "").strip() or "(无名)"


def contact_search_blob(contact):
    """搜索用的拼接文本（小写）"""
    return " ".join([
        contact_display(contact),
        str(getattr(contact, "wxid", "")),
        str(getattr(contact, "alias", "") or ""),
        str(getattr(contact, "nickname", "") or ""),
        contact_kind(contact),
    ]).lower()


def detect_db_from_env():
    db_dir = os.environ.get("MT_DB_DIR", "").strip()
    db_version = os.environ.get("MT_DB_VERSION", "").strip()
    if db_dir and db_version:
        try:
            return db_dir, int(db_version)
        except ValueError:
            return db_dir, None
    return db_dir or None, None


def auto_find_db():
    candidates = []
    if os.path.isdir(_PROJECT_ROOT):
        for name in os.listdir(_PROJECT_ROOT):
            if name.startswith("wxid_"):
                base = os.path.join(_PROJECT_ROOT, name)
                candidates.append((os.path.join(base, "db_storage"), 4))
                candidates.append((os.path.join(base, "Msg"), 3))
    wcdb_out = os.path.join(_DATA_ROOT, "decrypted")
    candidates.append((wcdb_out, 4))
    for path, ver in candidates:
        if path and os.path.isdir(path):
            if os.path.isdir(os.path.join(path, "message")) or os.path.basename(path) == "Msg":
                return path, ver
    return None, None


def resolve_db(cli_db, cli_ver):
    db_dir, db_version = cli_db, cli_ver
    if not db_dir:
        env_dir, env_ver = detect_db_from_env()
        if env_dir:
            db_dir, db_version = env_dir, (db_version or env_ver)
    if not db_dir:
        auto_dir, auto_ver = auto_find_db()
        if auto_dir:
            db_dir, db_version = auto_dir, (db_version or auto_ver)
    if db_dir and db_version is None:
        base = os.path.basename(db_dir.rstrip("/\\"))
        db_version = 4 if base == "db_storage" else 3
    return db_dir, db_version


# ===========================================================================
# 主界面
# ===========================================================================
class ExporterApp:
    def __init__(self, root, db_dir, db_version):
        self.root = root
        self.db_dir = db_dir
        self.db_version = db_version
        self.database = None
        self.contacts = []          # 全部联系人
        self.order_map = {}         # wxid -> 最近聊天排序号（越小越近）
        self.filtered = []          # 当前过滤后的列表
        self.display_rows = []      # 当前 Treeview 显示的行 (contact, iid)
        self.msg_queue = queue.Queue()
        self.export_thread = None
        self.stop_flag = False

        self._setup_style()
        self._build_ui()
        self.root.after(100, self._load_data)
        self.root.after(200, self._pump_queue)

    # -------------------------------------------------------------- 样式
    def _setup_style(self):
        style = ttk.Style()
        try:
            style.theme_use("vista")   # Windows 上更原生
        except tk.TclError:
            pass
        style.configure("Treeview", rowheight=26, font=("Microsoft YaHei UI", 10))
        style.configure("Treeview.Heading", font=("Microsoft YaHei UI", 10, "bold"))
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 14, "bold"))
        style.configure("Hint.TLabel", foreground="#666666", font=("Microsoft YaHei UI", 9))
        style.configure("Go.TButton", font=("Microsoft YaHei UI", 11, "bold"))

    # -------------------------------------------------------------- 构建界面
    def _build_ui(self):
        self.root.title("MemoTrace 聊天记录导出工具")

        # ==================================================================
        # 窗口尺寸自适应屏幕（留出任务栏与边框余量），并设合理下限。
        # ==================================================================
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        # 可用宽高（扣掉任务栏/标题栏/边距）
        avail_w = sw - 24
        avail_h = sh - 96
        want_w = min(1180, avail_w)
        want_h = min(760, avail_h)
        want_w = max(want_w, 900)
        want_h = max(want_h, 520)
        # 居中显示
        pos_x = max(0, (sw - want_w) // 2)
        pos_y = max(0, (sh - want_h) // 3)
        self.root.geometry(f"{want_w}x{want_h}+{pos_x}+{pos_y}")
        # 最小尺寸也要受屏幕约束，避免小屏无法满足
        min_w = min(960, avail_w)
        min_h = min(480, avail_h)
        self.root.minsize(min_w, min_h)

        # ==================================================================
        # 布局顺序很重要：先 pack 底部操作条（固定在最下方），
        # 再 pack 顶部与主体（fill+expand），这样底部按钮永远可见。
        # ==================================================================

        # ---------- ③ 底部操作条（先声明，确保占据底部） ----------
        bottom = ttk.Frame(self.root, padding=(12, 6, 12, 12))
        bottom.pack(side="bottom", fill="x")
        ttk.Separator(bottom).pack(fill="x", pady=(0, 8))

        self.prog = ttk.Progressbar(bottom, mode="determinate")
        self.prog.pack(fill="x", pady=(0, 6))

        self.status = ttk.Label(bottom, text="就绪", style="Hint.TLabel")
        self.status.pack(anchor="w", pady=(0, 6))

        btns = ttk.Frame(bottom)
        btns.pack(fill="x")
        self.go_btn = ttk.Button(btns, text="▶  开始导出", style="Go.TButton",
                                 command=self._start_export, state="disabled",
                                 width=18)
        self.go_btn.pack(side="right")
        self.stop_btn = ttk.Button(btns, text="中止", command=self._stop_export,
                                   state="disabled", width=8)
        self.stop_btn.pack(side="right", padx=8)
        ttk.Button(btns, text="打开输出目录", command=self._open_dir).pack(side="left")

        # ---------- ① 顶部标题 ----------
        top = ttk.Frame(self.root, padding=(12, 10, 12, 4))
        top.pack(side="top", fill="x")
        ttk.Label(top, text="MemoTrace 聊天记录导出工具", style="Title.TLabel").pack(side="left")

        # ---------- ② 数据库信息行 ----------
        srow = ttk.Frame(self.root, padding=(12, 0, 12, 8))
        srow.pack(side="top", fill="x")
        self.db_label = ttk.Label(srow, text="正在连接数据库…", style="Hint.TLabel")
        self.db_label.pack(side="left")

        # ---------- 主体：左右分栏（填充剩余空间） ----------
        body = ttk.Frame(self.root, padding=(12, 0, 12, 10))
        body.pack(side="top", fill="both", expand=True)
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        self._build_left(body)
        self._build_right(body)

    def _build_left(self, parent):
        left = ttk.LabelFrame(parent, text=" 1. 选择要导出的聊天对象 ", padding=10)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.rowconfigure(2, weight=1)
        left.columnconfigure(0, weight=1)

        # 搜索行
        srow = ttk.Frame(left)
        srow.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        srow.columnconfigure(0, weight=1)
        ttk.Label(srow, text="搜索：").grid(row=0, column=0, sticky="w")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._apply_filter())
        entry = ttk.Entry(srow, textvariable=self.search_var)
        entry.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        entry.focus_set()
        ttk.Button(srow, text="清空", width=6,
                   command=lambda: self.search_var.set("")).grid(row=0, column=2)

        # 类型过滤
        frow = ttk.Frame(left)
        frow.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(frow, text="类型：").pack(side="left")
        self.kind_var = tk.StringVar(value="全部")
        for k in ("全部", "好友", "群聊", "公众号"):
            ttk.Radiobutton(frow, text=k, value=k, variable=self.kind_var,
                            command=self._apply_filter).pack(side="left", padx=(0, 8))

        # 列表
        wrap = ttk.Frame(left)
        wrap.grid(row=2, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)

        self.tree = ttk.Treeview(wrap, columns=("check", "kind", "name", "id"),
                                 show="headings", selectmode="extended")
        self.tree.heading("check", text="选")
        self.tree.heading("kind", text="类型")
        self.tree.heading("name", text="名称（备注优先）")
        self.tree.heading("id", text="wxid / 微信号")
        self.tree.column("check", width=46, anchor="center", stretch=False)
        self.tree.column("kind", width=64, anchor="center", stretch=False)
        self.tree.column("name", width=280)
        self.tree.column("id", width=220)
        self.tree.grid(row=0, column=0, sticky="nsew")

        vs = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        vs.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=vs.set)

        self.tree.bind("<Button-1>", self._on_click)
        self.tree.bind("<Double-1>", self._on_double)

        # 快捷操作
        qrow = ttk.Frame(left)
        qrow.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(qrow, text="全选当前列表", command=self._select_all_filtered).pack(side="left")
        ttk.Button(qrow, text="取消全选", command=self._clear_selection).pack(side="left", padx=6)
        ttk.Button(qrow, text="反选", command=self._invert_selection).pack(side="left")
        self.sel_label = ttk.Label(qrow, text="已选 0 个", style="Hint.TLabel")
        self.sel_label.pack(side="right")

    def _build_right(self, parent):
        # ==================================================================
        # 右侧设置区内容较多（格式 + 消息类型 + 时间范围 + 输出目录），
        # 用 Canvas + 滚动条包裹，保证小屏也能访问到"时间范围/输出目录"，
        # 无需手动拉高窗口。同时绑定鼠标滚轮。
        # ==================================================================
        outer = ttk.Frame(parent)
        outer.grid(row=0, column=1, sticky="nsew")
        outer.rowconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)

        canvas = tk.Canvas(outer, highlightthickness=0, bd=0)
        canvas.grid(row=0, column=0, sticky="nsew")

        vbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        vbar.grid(row=0, column=1, sticky="ns")
        canvas.configure(yscrollcommand=vbar.set)

        right = ttk.Frame(canvas)
        right_id = canvas.create_window((0, 0), window=right, anchor="nw")

        def _on_right_configure(event):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _on_canvas_configure(event):
            # 让内层 Frame 宽度始终等于 Canvas 可见宽度
            canvas.itemconfigure(right_id, width=event.width)

        right.bind("<Configure>", _on_right_configure)
        canvas.bind("<Configure>", _on_canvas_configure)

        # 鼠标滚轮：仅当指针悬停在右侧面板上时才滚动它
        def _on_wheel(event):
            delta = -1 if event.delta > 0 else 1
            canvas.yview_scroll(delta * 2, "units")

        def _bind_wheel(_):
            canvas.bind_all("<MouseWheel>", _on_wheel)

        def _unbind_wheel(_):
            canvas.unbind_all("<MouseWheel>")

        canvas.bind("<Enter>", _bind_wheel)
        canvas.bind("<Leave>", _unbind_wheel)

        self._right_canvas = canvas
        self._build_right_content(right)

    def _build_right_content(self, right):
        # ---- 格式 ----
        fr = ttk.LabelFrame(right, text=" 2. 选择导出格式 ", padding=10)
        fr.pack(fill="x", padx=(0, 4))
        ttk.Label(fr, text="一键预设：", style="Hint.TLabel").pack(anchor="w")
        pbtn = ttk.Frame(fr)
        pbtn.pack(fill="x", pady=(2, 8))
        # 预设按钮改为两列，纵向更紧凑
        for i, (name, keys) in enumerate(FORMAT_PRESETS):
            b = ttk.Button(pbtn, text=name,
                           command=lambda k=keys: self._apply_preset(k))
            b.grid(row=i // 2, column=i % 2, sticky="ew", padx=2, pady=2)
        pbtn.columnconfigure(0, weight=1)
        pbtn.columnconfigure(1, weight=1)

        ttk.Separator(fr).pack(fill="x", pady=6)
        ttk.Label(fr, text="也可单独勾选：", style="Hint.TLabel").pack(anchor="w")
        self.fmt_vars = {}
        fgrid = ttk.Frame(fr)
        fgrid.pack(fill="x")
        for i, (key, _, _, desc) in enumerate(FORMAT_CHOICES):
            v = tk.BooleanVar(value=(key == "html"))
            self.fmt_vars[key] = v
            ttk.Checkbutton(fgrid, text=key, variable=v).grid(
                row=i // 2, column=(i % 2), sticky="w", padx=(0, 12), pady=1)
        fgrid.columnconfigure(0, weight=1)
        fgrid.columnconfigure(1, weight=1)

        # ---- 消息类型 ----
        mr = ttk.LabelFrame(right, text=" 3. 消息类型（不勾选 = 全部） ", padding=10)
        mr.pack(fill="x", pady=(10, 0), padx=(0, 4))
        self.msg_vars = {}
        grid = ttk.Frame(mr)
        grid.pack(fill="x")
        for i, (key, _, desc) in enumerate(MSG_CHOICES):
            v = tk.BooleanVar(value=False)
            self.msg_vars[key] = v
            ttk.Checkbutton(grid, text=desc, variable=v).grid(
                row=i // 3, column=i % 3, sticky="w", padx=(0, 12), pady=1)
        ttk.Label(mr, text="提示：全部不勾选 = 导出所有类型", style="Hint.TLabel").pack(anchor="w", pady=(6, 0))

        # ---- 时间范围 ----
        tr = ttk.LabelFrame(right, text=" 4. 时间范围（留空 = 全部） ", padding=10)
        tr.pack(fill="x", pady=(10, 0), padx=(0, 4))
        r1 = ttk.Frame(tr)
        r1.pack(fill="x")
        ttk.Label(r1, text="从").pack(side="left")
        self.date_from = ttk.Entry(r1, width=12)
        self.date_from.pack(side="left", padx=4)
        ttk.Label(r1, text="到").pack(side="left")
        self.date_to = ttk.Entry(r1, width=12)
        self.date_to.pack(side="left", padx=4)
        ttk.Label(tr, text="格式：2023-01-01", style="Hint.TLabel").pack(anchor="w", pady=(4, 0))

        # ---- 输出目录 ----
        orow = ttk.LabelFrame(right, text=" 5. 输出目录 ", padding=10)
        orow.pack(fill="x", pady=(10, 4), padx=(0, 4))
        self.out_var = tk.StringVar(value=os.path.join(_DATA_ROOT, "data"))
        f = ttk.Frame(orow)
        f.pack(fill="x")
        e = ttk.Entry(f, textvariable=self.out_var)
        e.pack(side="left", fill="x", expand=True)
        ttk.Button(f, text="浏览…", width=8, command=self._choose_dir).pack(side="left", padx=(6, 0))
        ttk.Button(orow, text="打开输出目录", command=self._open_dir).pack(anchor="w", pady=(6, 0))

    # -------------------------------------------------------------- 数据加载
    def _load_data(self):
        # 完整性校验：避免用"解密到一半"的半成品数据（会读到 0 条消息）
        self._integrity_ok = True
        self._integrity_msg = ""
        try:
            import decrypt_state as DS
            ok_i, why = DS.validate(self.db_dir, strict=True)
            self._integrity_ok = ok_i
            self._integrity_msg = why
            if not ok_i:
                print(f"[!] 数据完整性校验未通过：{why}", flush=True)
        except Exception:
            pass  # 校验模块不可用时不阻断

        # 先确保 info.json 存在（媒体路径依赖它），再连接数据库
        ok, msg = ensure_info_json(self.db_dir)
        if not ok:
            # 不阻断启动，只提示（文字仍可导出）
            self._info_warn = msg
        else:
            self._info_warn = None

        try:
            self.database = DatabaseConnection(self.db_dir, self.db_version).get_interface()
        except Exception as e:
            messagebox.showerror("数据库连接失败", str(e))
            self.root.destroy()
            return
        if self.database is None:
            messagebox.showerror("数据库连接失败",
                                 f"无法打开：{self.db_dir}\n请检查路径与版本。")
            self.root.destroy()
            return

        # 数据库连接后必须重新加载 Me()（wx_dir 等），否则媒体定位失效
        reload_me(self.db_dir)

        # 派生账号级 V2 图片密钥（离线），否则图片会解成 .bin
        ok_key, msg_key = setup_image_key(self.db_dir)
        self._image_key_msg = msg_key

        contacts = self.database.get_contacts()

        # 用 session 顺序做「最近聊天」排序
        order_map = {}
        try:
            sess = self.database.get_session()
            for i, row in enumerate(sess):
                if row and row[0]:
                    order_map.setdefault(str(row[0]), i)
        except Exception:
            pass

        self.contacts = contacts
        self.order_map = order_map

        # 排序：有会话记录的按最近时间在前，其余按名称
        def sort_key(c):
            wx = str(getattr(c, "wxid", ""))
            if wx in order_map:
                return (0, order_map[wx], "")
            return (1, 0, contact_display(c))

        self.contacts.sort(key=sort_key)

        self.db_label.config(text=f"数据库: {self.db_dir}  |  共 {len(contacts)} 个对象")
        self._apply_filter()
        self.go_btn.config(state="normal")

        # 提示媒体路径 / 数据完整性状态（完整性优先级最高）
        if getattr(self, "_integrity_ok", True) is False:
            self.status.config(text=f"[数据不完整] {self._integrity_msg}（建议重新解密）")
        elif getattr(self, "_info_warn", None):
            self.status.config(text=f"[媒体可能缺失] {self._info_warn}")
        else:
            from wxManager import Me
            self.status.config(text=f"就绪  |  媒体目录: {Me().wx_dir or '(未设置)'}")

    # -------------------------------------------------------------- 过滤
    def _ensure_state(self):
        """勾选状态的唯一真相来源：wxid 集合"""
        if not hasattr(self, "_sel_set"):
            self._sel_set = set()
        return self._sel_set

    def _apply_filter(self):
        kw = self.search_var.get().strip().lower()
        kind = self.kind_var.get()

        rows = []
        for c in self.contacts:
            if kind != "全部" and contact_kind(c) != kind:
                continue
            if kw and kw not in contact_search_blob(c):
                continue
            rows.append(c)

        self._fill_tree(rows)

    def _fill_tree(self, rows):
        sel = self._ensure_state()
        self.tree.delete(*self.tree.get_children())
        self.display_rows = []
        for c in rows:
            wx = str(getattr(c, "wxid", ""))
            mark = "☑" if wx in sel else "☐"
            iid = self.tree.insert("", "end", values=(
                mark, contact_kind(c), contact_display(c), wx))
            self.display_rows.append((c, iid, wx))
        self._update_sel_label()

    def _on_click(self, event):
        region = self.tree.identify("region", event.x, event.y)
        if region != "cell":
            return
        col = self.tree.identify_column(event.x)
        iid = self.tree.identify_row(event.y)
        if not iid or col != "#1":
            return
        self._toggle_iid(iid)

    def _on_double(self, event):
        iid = self.tree.identify_row(event.y)
        if iid:
            self._toggle_iid(iid)

    def _row_wxid(self, iid):
        for (c, row_iid, wx) in self.display_rows:
            if row_iid == iid:
                return wx
        return None

    def _toggle_iid(self, iid):
        sel = self._ensure_state()
        wx = self._row_wxid(iid)
        if wx is None:
            return
        if wx in sel:
            sel.discard(wx)
            self.tree.set(iid, "check", "☐")
        else:
            sel.add(wx)
            self.tree.set(iid, "check", "☑")
        self._update_sel_label()

    def _update_sel_label(self):
        self.sel_label.config(text=f"已选 {len(self._ensure_state())} 个")

    def _select_all_filtered(self):
        sel = self._ensure_state()
        for (c, iid, wx) in self.display_rows:
            self.tree.set(iid, "check", "☑")
            sel.add(wx)
        self._update_sel_label()

    def _clear_selection(self):
        self._ensure_state().clear()
        for (c, iid, wx) in self.display_rows:
            self.tree.set(iid, "check", "☐")
        self._update_sel_label()

    def _invert_selection(self):
        sel = self._ensure_state()
        for (c, iid, wx) in self.display_rows:
            if wx in sel:
                sel.discard(wx)
                self.tree.set(iid, "check", "☐")
            else:
                sel.add(wx)
                self.tree.set(iid, "check", "☑")
        self._update_sel_label()

    # -------------------------------------------------------------- 格式预设
    def _apply_preset(self, keys):
        for k, var in self.fmt_vars.items():
            var.set(k in keys)

    def _choose_dir(self):
        d = filedialog.askdirectory(initialdir=self.out_var.get() or _DATA_ROOT)
        if d:
            self.out_var.set(d)

    def _open_dir(self):
        d = self.out_var.get()
        if os.path.isdir(d):
            os.startfile(d)
        else:
            messagebox.showinfo("提示", "输出目录还不存在，先导出一次即可。")

    # -------------------------------------------------------------- 导出
    def _collect_formats(self):
        return [k for k, v in self.fmt_vars.items() if v.get()]

    def _collect_msg_types(self):
        picked = [k for k, v in self.msg_vars.items() if v.get()]
        if not picked:
            return None
        return {MSG_MAP[k] for k in picked}

    def _collect_time_range(self):
        a = self.date_from.get().strip()
        b = self.date_to.get().strip()
        if not a and not b:
            return None
        if not a:
            a = "2000-01-01"
        if not b:
            b = "2035-12-31"
        return [a + " 00:00:00", b + " 23:59:59"]

    def _start_export(self):
        # 导出前校验：数据不完整时拒绝导出，避免产出 0 条的空结果
        if getattr(self, "_integrity_ok", True) is False:
            if not messagebox.askyesno(
                    "数据完整性校验未通过",
                    f"检测到解密数据可能不完整：\n\n  {self._integrity_msg}\n\n"
                    "继续导出可能得到 0 条消息或不完整结果。\n"
                    "建议：删除 decrypted 目录后重新运行程序以完整解密。\n\n"
                    "仍要继续导出吗？"):
                return
        # 导出前再复核一次关键库是否可读
        try:
            import decrypt_state as DS
            for rel in DS.KEY_DBS:
                full = os.path.join(self.db_dir, *rel.split("/"))
                if not os.path.exists(full) or os.path.getsize(full) < 4096:
                    messagebox.showerror(
                        "数据不完整",
                        f"关键数据库缺失或为空：\n  {rel}\n\n"
                        "请重新运行程序以完整解密。")
                    return
        except Exception:
            pass

        wxids = self._ensure_state()
        if not wxids:
            messagebox.showwarning("未选择", "请先在左侧勾选要导出的聊天对象。")
            return
        formats = self._collect_formats()
        if not formats:
            messagebox.showwarning("未选择格式", "请至少选择一种导出格式。")
            return

        out_dir = self.out_var.get().strip() or os.path.join(_DATA_ROOT, "data")
        os.makedirs(out_dir, exist_ok=True)

        targets = [c for c in self.contacts if str(getattr(c, "wxid", "")) in wxids]
        msg_types = self._collect_msg_types()
        trange = self._collect_time_range()

        confirm = (f"即将导出：\n\n"
                   f"  对象：{len(targets)} 个\n"
                   f"  格式：{', '.join(formats)}\n"
                   f"  消息类型：{'全部' if msg_types is None else len(msg_types)} 种\n"
                   f"  时间范围：{trange or '全部'}\n"
                   f"  输出：{out_dir}\n\n开始导出？")
        if not messagebox.askyesno("确认导出", confirm):
            return

        self.stop_flag = False
        self.go_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.prog["maximum"] = len(targets)
        self.prog["value"] = 0

        self.export_thread = threading.Thread(
            target=self._export_worker,
            args=(targets, formats, out_dir, msg_types, trange),
            daemon=True)
        self.export_thread.start()

    def _stop_export(self):
        self.stop_flag = True
        self.status.config(text="正在中止…")

    def _export_worker(self, targets, formats, out_dir, msg_types, trange):
        total = len(targets)
        success = 0
        start = time.time()
        for i, contact in enumerate(targets, 1):
            if self.stop_flag:
                break
            name = contact_display(contact)
            self.msg_queue.put(("status", f"[{i}/{total}] 正在导出 {contact_kind(contact)}：{name}"))
            try:
                for fmt in formats:
                    if self.stop_flag:
                        break
                    file_type, exporter_cls = FORMAT_MAP[fmt]
                    exporter = exporter_cls(
                        self.database, contact,
                        output_dir=out_dir, type_=file_type,
                        message_types=msg_types, time_range=trange,
                        group_members=None)
                    exporter.start()
                success += 1
            except Exception as e:
                self.msg_queue.put(("status", f"[{i}/{total}] 失败：{name} — {e}"))
            self.msg_queue.put(("progress", i))

        elapsed = time.time() - start
        done_msg = f"完成：成功 {success}/{total}，耗时 {elapsed:.1f}s"
        if self.stop_flag:
            done_msg = f"已中止：成功 {success}/{total}"
        self.msg_queue.put(("done", done_msg, out_dir))

    def _pump_queue(self):
        try:
            while True:
                msg = self.msg_queue.get_nowait()
                if msg[0] == "status":
                    self.status.config(text=msg[1])
                elif msg[0] == "progress":
                    self.prog["value"] = msg[1]
                elif msg[0] == "done":
                    self.status.config(text=msg[1])
                    self.go_btn.config(state="normal")
                    self.stop_btn.config(state="disabled")
                    messagebox.showinfo("导出结束", f"{msg[1]}\n\n输出目录：\n{msg[2]}")
        except queue.Empty:
            pass
        self.root.after(200, self._pump_queue)


# ===========================================================================
def main():
    parser = argparse.ArgumentParser(description="MemoTrace 图形界面导出工具")
    parser.add_argument("--db-dir", default=None)
    parser.add_argument("--db-version", type=int, default=None, choices=[3, 4])
    args = parser.parse_args()

    db_dir, db_version = resolve_db(args.db_dir, args.db_version)
    if not db_dir:
        # 弹窗让用户手动选
        root_tmp = tk.Tk()
        root_tmp.withdraw()
        d = filedialog.askdirectory(title="请选择已解密的数据库目录（含 message 子目录）")
        root_tmp.destroy()
        if not d:
            return
        db_dir = d
        db_version = 4 if os.path.basename(d.rstrip("/\\")) == "db_storage" else 4

    root = tk.Tk()
    app = ExporterApp(root, db_dir, db_version)
    root.mainloop()


if __name__ == "__main__":
    # 关键：Windows 下导出会用到 ProcessPoolExecutor（图片解码），
    # 子进程会重新导入本模块，必须加 freeze_support + __main__ 保护，
    # 否则会抛 BrokenProcessPool（进程被突然终止）。
    freeze_support()
    main()
