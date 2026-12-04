"""Chinese Tk desktop application for the World Builder cheat manager."""

from dataclasses import replace
from datetime import datetime
import queue
from pathlib import Path
import threading
import time
import tkinter as tk
from tkinter import font, messagebox, simpledialog, ttk

from .audit import save_audit
from .console import Console, OCR
from .faction_session import FactionSession, chinese_aliases, game_data
from .faction_ui import FactionPanel
from .forces import LABELS as FORCE_LABELS, ForceSession, equipment_catalog
from .model import (ACTIONS, ADJUST, CONSOLE_KEYS, DATA, DEFAULT_PROFILE, KINDS, ONCE, PRESETS, SPECS, SUPPLY_PRESETS, SWITCH,
                    TARGET, UI_SCALES, defaults, entry, execution_plan, filtered_entries, load_config, save_config,
                    supply_quantity, validate_hotkeys)
from .runner import run
from .supply import equipment_command, fuel_command, supply_catalog
from .win32 import (FocusHandoff, GameInput, HotkeyListener, Interrupted, NativeSwitches, controls_released, enable_dpi,
                    find_game, wait_modifiers)

COLORS = {
    True: dict(bg="#12191e", card="#1a242c", input="#222f39", stripe="#1e2a33", ink="#edf3f5", muted="#a8bac3",
               line="#34454f", accent="#8fe2b5", select="#2e4842", accent_ink="#10251c", warning="#f1c17e"),
    False: dict(bg="#eaf0f1", card="#ffffff", input="#f1f5f6", stripe="#f6f9f9", ink="#18292f", muted="#50666e",
                line="#c9d6db", accent="#17694d", select="#d9eee6", accent_ink="#ffffff", warning="#80501b"),
}
FONT = "Microsoft YaHei UI"
CHEAT_BUTTONS = {"all": "执行已选作弊", "off": "关闭持续作弊", "refill": "补充资源与装备", "leader": "增加将领经验"}
ALL_KINDS = "所有类型"
PARAMETERS = {
    "research": "槽位或 all",
    "manpower": "人力数量",
    "cp": "指挥点数",
    "st": "稳定度变化",
    "ws": "战争支持度变化",
    "pp": "政治点数",
    "xp": "陆海空军经验",
    "gain_xp": "将领经验",
    "ale": "每种装备数量",
    "ae": "数量和型号 ID",
    "fuel": "燃油数量",
    "tp": "省份 ID（留空用鼠标）",
}


class App:
    def __init__(self, root):
        self.root = root
        root.title("HOI4 Cheat Manager | 作弊管理器")
        root.geometry(f"{min(1360, root.winfo_screenwidth() - 48)}x{min(880, root.winfo_screenheight() - 100)}")
        root.minsize(min(960, root.winfo_screenwidth() - 40), min(660, root.winfo_screenheight() - 90))
        root.state("zoomed")
        self.path = DATA / "presets.json"
        self.events = queue.Queue()
        self.busy = False
        self.exiting = False
        self.faction_panel = None
        self.faction_pending = None
        self.cheat_pending = None
        self.force_pending = None
        self.main_was_maximized = True
        self.ui_game = None
        self.confirmed_game = None
        self.managed = set()
        self.session = None
        self.inventory = None
        self.notes = []
        self.selected = None
        try:
            self.config = load_config(self.path)
            if not self.path.exists():
                save_config(self.path, self.config)
        except (OSError, TypeError, ValueError, KeyError) as error:
            self.config = defaults()
            self.notes.append(f"配置读取失败，文件已保留。修改配置后会保存当前预设。{error}")
        self.listener = HotkeyListener(lambda *event: self.events.put(("dispatch", event)))
        self.listener.bindings = {binding: name for name, binding in validate_hotkeys(self.config.hotkeys).items()}
        self.armed_status = tk.StringVar(value="已停用")
        self.status = tk.StringVar(value="正在读取 Steam 安装信息。")
        self.details = tk.StringVar(value="")
        self.selected_command = tk.StringVar()
        self.selected_label = tk.StringVar()
        self.selected_meta = tk.StringVar()
        self.mode_text = tk.StringVar()
        self.log_visible = False
        self.search = tk.StringVar()
        self.kind_filter = tk.StringVar(value=ALL_KINDS)
        self.checked_filter = tk.BooleanVar(value=False)
        self.profile_name = tk.StringVar(value=self.config.profile)
        self.fuel_amount = tk.StringVar(value=str(self.config.fuel_amount))
        self.build()
        self.search.trace_add("write", lambda *_: self.refresh())
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(45, self.poll)
        threading.Thread(target=self.audit, daemon=True, name="Game inventory").start()

    def px(self, value):
        return round(value * self.config.ui_scale / 100)

    def face(self, size, weight="normal", family=FONT):
        return family, -self.px(size), weight

    def style_widgets(self, p):
        style = ttk.Style()
        style.theme_use("clam")
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            font.nametofont(name, root=self.root).configure(family=FONT, size=-self.px(21))
        style.configure(".", font=self.face(21), background=p["bg"], foreground=p["ink"])
        self.root.option_add("*TCombobox*Listbox.font", self.face(21))
        self.root.option_add("*TCombobox*Listbox.background", p["card"])
        self.root.option_add("*TCombobox*Listbox.foreground", p["ink"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", p["select"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", p["ink"])
        style.configure("Panel.TFrame", background=p["card"], bordercolor=p["line"], relief="solid")
        style.configure("Card.TLabel", background=p["card"])
        style.configure("CardMuted.TLabel", background=p["card"], foreground=p["muted"], font=self.face(18))
        style.configure("Warning.TLabel", background=p["card"], foreground=p["warning"])
        style.configure("TButton", background=p["input"], foreground=p["ink"], bordercolor=p["line"],
                        lightcolor=p["input"], darkcolor=p["input"], focuscolor=p["accent"], padding=(11, 6))
        style.map("TButton", background=[("disabled", p["bg"]), ("active", p["select"])],
                  foreground=[("disabled", p["muted"])])
        style.configure("Accent.TButton", background=p["accent"], foreground=p["accent_ink"], bordercolor=p["accent"],
                        lightcolor=p["accent"], darkcolor=p["accent"], focuscolor=p["accent_ink"])
        style.map("Accent.TButton", background=[("pressed", p["select"]), ("active", p["accent"])],
                  foreground=[("pressed", p["ink"]), ("!disabled", p["accent_ink"])])
        style.configure("Action.TButton", font=self.face(22, "bold"), padding=(8, 12))
        style.configure("Action.Accent.TButton", font=self.face(22, "bold"), padding=(8, 12))
        style.configure("Muted.TLabel", foreground=p["muted"], background=p["bg"])
        for name in ("TEntry", "TCombobox"):
            style.configure(name, fieldbackground=p["input"], background=p["input"], foreground=p["ink"],
                            insertcolor=p["ink"], arrowcolor=p["ink"], bordercolor=p["line"],
                            lightcolor=p["input"], darkcolor=p["input"], padding=(7, 4))
            style.map(name, bordercolor=[("focus", p["accent"])], lightcolor=[("focus", p["input"])],
                      darkcolor=[("focus", p["input"])])
        style.map("TCombobox", fieldbackground=[("readonly", p["input"])],
                  foreground=[("disabled", p["muted"]), ("readonly", p["ink"])], selectforeground=[("readonly", p["ink"])],
                  selectbackground=[("readonly", p["input"])])
        style.configure("TCheckbutton", indicatorbackground=p["input"], indicatorforeground=p["ink"])
        style.map("TCheckbutton", background=[("active", p["bg"])], indicatorbackground=[("selected", p["select"])])
        for orientation in ("Vertical", "Horizontal"):
            style.configure(f"{orientation}.TScrollbar", troughcolor=p["card"], background=p["line"], arrowcolor=p["ink"],
                            lightcolor=p["line"], darkcolor=p["line"], bordercolor=p["card"], arrowsize=self.px(16))
        style.configure("Treeview", background=p["card"], fieldbackground=p["card"], foreground=p["ink"],
                        bordercolor=p["line"], lightcolor=p["card"], darkcolor=p["card"], rowheight=self.px(44), font=self.face(22))
        style.configure("Treeview.Heading", background=p["input"], foreground=p["ink"], padding=(4, 6),
                        bordercolor=p["line"], lightcolor=p["input"], darkcolor=p["input"], font=self.face(19, "bold"))
        style.map("Treeview.Heading", background=[("active", p["input"])])
        style.map("Treeview", background=[("selected", p["select"])], foreground=[("selected", p["ink"])])

    def build(self):
        p = COLORS[self.config.dark]
        for child in self.root.winfo_children():
            child.destroy()
        self.root.configure(bg=p["bg"])
        self.style_widgets(p)
        body = ttk.Frame(self.root, padding=(20, 12, 20, 10))
        body.pack(fill="both", expand=True)
        head = ttk.Frame(body)
        head.pack(fill="x")
        titles = ttk.Frame(head)
        titles.pack(side="left")
        ttk.Label(titles, text="HOI4 作弊管理器", font=self.face(36, "bold")).pack(anchor="w")
        ttk.Label(titles, text=f"游戏内按 {self.config.hotkeys['show']} 打开主界面", style="Muted.TLabel",
                  font=self.face(18)).pack(anchor="w")
        controls = ttk.Frame(head)
        controls.pack(side="right", anchor="n")
        scale = ttk.Combobox(controls, values=tuple(f"{size}%" for size in UI_SCALES), state="readonly", width=5)
        scale.set(f"{self.config.ui_scale}%")
        scale.pack(side="right")
        scale.bind("<<ComboboxSelected>>", lambda _: self.resize_ui(int(scale.get()[:-1])))
        ttk.Label(controls, text="字号").pack(side="right", padx=(8, 4))
        ttk.Button(controls, textvariable=self.mode_text, command=self.theme, width=4).pack(side="right")
        ttk.Button(controls, text="快捷键设置", command=self.settings, width=9).pack(side="right", padx=(0, 7))
        self.mode_text.set("浅色" if self.config.dark else "深色")

        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(10, 10))
        self.cheat_buttons = []
        for index, (name, title) in enumerate(CHEAT_BUTTONS.items()):
            actions.columnconfigure(index, weight=1, uniform="actions")
            button = ttk.Button(actions, text=title, width=1, command=lambda action=name: self.request_cheat(action),
                                style="Action.Accent.TButton" if index == 0 else "Action.TButton")
            button.grid(row=0, column=index, sticky="ew", padx=(0, 8) if index < 3 else 0)
            self.cheat_buttons.append(button)

        force_actions = ttk.Frame(body)
        force_actions.pack(fill="x", pady=(0, 8))
        for index, (service, title) in enumerate(FORCE_LABELS.items()):
            force_actions.columnconfigure(index, weight=1, uniform="forces")
            ttk.Button(force_actions, text=title, width=1,
                       command=lambda key=service: self.request_force(key)).grid(
                           row=0, column=index, sticky="ew", padx=(0, 8 if index < 2 else 0))

        supply = ttk.Frame(body)
        supply.pack(fill="x", pady=(0, 8))
        ttk.Label(supply, text="燃油数量").pack(side="left", padx=(0, 8))
        ttk.Entry(supply, textvariable=self.fuel_amount, width=11).pack(side="left", padx=(0, 8))
        ttk.Button(supply, text="一键补燃油", command=self.request_fuel).pack(side="left", padx=(0, 12))
        ttk.Button(supply, text="指定装备补充", command=self.request_equipment).pack(side="left")

        profiles = ttk.Frame(body)
        profiles.pack(fill="x", pady=(0, 11))
        ttk.Label(profiles, text="当前方案", font=self.face(21, "bold")).pack(side="left", padx=(0, 10))
        self.profile_box = ttk.Combobox(profiles, textvariable=self.profile_name, state="readonly", width=7)
        self.profile_box.pack(side="left", fill="x", expand=True)
        self.profile_box.bind("<<ComboboxSelected>>", self.choose_profile)
        ttk.Button(profiles, text="另存为…", command=self.copy_profile).pack(side="left", padx=(7, 0))
        self.remove_profile_button = ttk.Button(profiles, text="删除方案", command=self.delete_profile)
        self.remove_profile_button.pack(side="left", padx=(7, 0))
        self.refresh_profiles()

        filters = ttk.Frame(body)
        filters.pack(fill="x", pady=(0, 8))
        ttk.Label(filters, text="搜索作弊").pack(side="left", padx=(0, 8))
        search_field = ttk.Entry(filters, textvariable=self.search, width=7)
        search_field.pack(side="left", fill="x", expand=True)
        self.root.bind("<Control-f>", lambda _: search_field.focus_set() if self.root.grab_current() is None else None)
        kind_box = ttk.Combobox(filters, textvariable=self.kind_filter, values=(ALL_KINDS, *KINDS),
                                state="readonly", width=10)
        kind_box.pack(side="left", padx=(8, 0))
        kind_box.bind("<<ComboboxSelected>>", lambda _: self.refresh())
        ttk.Checkbutton(filters, text="仅已勾选", variable=self.checked_filter,
                        command=self.refresh).pack(side="left", padx=(10, 8))
        self.reset_filter_button = ttk.Button(filters, text="清除筛选", command=self.reset_filters)
        self.reset_filter_button.pack(side="left")

        self.build_log(body, p)
        self.build_workspace(body, p)

    def build_workspace(self, body, p):
        workspace = ttk.Frame(body)
        workspace.pack(fill="both", expand=True)
        right = ttk.Frame(workspace)
        right.pack(side="right", fill="y")
        detail_width = self.px(218)
        right.columnconfigure(0, minsize=detail_width + 26, weight=1)
        right.rowconfigure(1, weight=1)
        actions = ttk.Frame(right)
        actions.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        actions.columnconfigure((0, 1, 2), weight=1, uniform="edit")
        self.edit_button = ttk.Button(actions, text="编辑", command=self.edit, width=3)
        self.edit_button.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.delete_button = ttk.Button(actions, text="删除", command=self.delete, width=3)
        self.delete_button.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        ttk.Button(actions, text="添加", command=self.add, width=3, style="Accent.TButton").grid(
            row=0, column=2, sticky="ew")
        left = ttk.Frame(workspace)
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))

        tablebar = ttk.Frame(left)
        tablebar.pack(fill="x", pady=(0, 6))
        self.counter = ttk.Label(tablebar, style="Muted.TLabel", font=self.face(18))
        self.counter.pack(side="left")
        self.clear_matches = ttk.Button(tablebar, text="取消勾选", command=lambda: self.set_matches(False), width=7)
        self.clear_matches.pack(side="right")
        self.check_matches = ttk.Button(tablebar, text="勾选结果", command=lambda: self.set_matches(True), width=7)
        self.check_matches.pack(side="right", padx=6)

        table = ttk.Frame(left)
        table.pack(fill="both", expand=True)
        columns = ("checked", "label", "command", "kind")
        self.tree = ttk.Treeview(table, columns=columns, show="headings", selectmode="browse", height=8)
        headers = ("勾选", "效果", "作弊码 / 参数", "类型")
        widths = (54, 202, 188, 99)
        minimums = (54, 164, 138, 91)
        for column, label, width, minimum in zip(columns, headers, widths, minimums):
            self.tree.heading(column, text=label, anchor="w" if column != "checked" else "center")
            self.tree.column(column, width=self.px(width), minwidth=self.px(minimum), anchor="center" if column == "checked" else "w",
                             stretch=column in {"label", "command"})
        self.tree.tag_configure("stripe", background=p["stripe"])
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(table, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=scrollbar.set, xscrollcommand=horizontal.set)
        horizontal.pack(side="bottom", fill="x")
        scrollbar.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.empty_table = ttk.Label(table, style="CardMuted.TLabel")
        self.tree.bind("<Button-1>", self.click_row)
        self.tree.bind("<Double-1>", self.edit_row)
        self.tree.bind("<Return>", lambda _: self.edit())
        self.tree.bind("<space>", lambda _: self.toggle_checked(self.index()))
        self.tree.bind("<<TreeviewSelect>>", self.select_row)

        inspector = ttk.Frame(right, style="Panel.TFrame", padding=(13, 10))
        inspector.grid(row=1, column=0, sticky="nsew")
        ttk.Label(inspector, text="指令详情", style="Card.TLabel", font=self.face(22, "bold")).pack(anchor="w")
        ttk.Label(inspector, textvariable=self.selected_label, style="Card.TLabel", font=self.face(22, "bold"),
                  wraplength=detail_width).pack(anchor="w", pady=(7, 0))
        ttk.Label(inspector, textvariable=self.details, style="Warning.TLabel", wraplength=detail_width).pack(
            anchor="w", pady=(5, 0))
        ttk.Label(inspector, textvariable=self.selected_command, style="Card.TLabel", font=self.face(20, family="Consolas"),
                  wraplength=detail_width).pack(anchor="w", pady=(4, 0))
        ttk.Label(inspector, textvariable=self.selected_meta, style="CardMuted.TLabel", wraplength=detail_width).pack(
            anchor="w", pady=(4, 0))
        self.refresh()

    def build_log(self, body, p):
        self.footer = ttk.Frame(body)
        self.footer.pack(side="bottom", fill="x", pady=(6, 0))
        self.log_toggle = ttk.Button(self.footer, command=self.toggle_log)
        self.log_toggle.pack(side="left", padx=(0, 7))
        ttk.Button(self.footer, text="阵营管理", command=self.open_factions, width=7).pack(side="left")
        ttk.Button(self.footer, text="返回游戏", command=self.return_to_game, width=7).pack(side="right")
        self.arm_button = ttk.Button(self.footer, textvariable=self.armed_status, command=self.toggle_arm, width=13)
        self.arm_button.pack(side="right", padx=(0, 7))
        self.arm_label()
        self.status_line = ttk.Frame(body)
        self.status_line.pack(side="bottom", fill="x", pady=(5, 0))
        ttk.Label(self.status_line, textvariable=self.status, style="Muted.TLabel", font=self.face(18),
                  anchor="w").pack(side="left", fill="x", expand=True)
        self.log_panel = ttk.Frame(body, style="Panel.TFrame", padding=(10, 6))
        self.log_box = tk.Text(self.log_panel, height=2, wrap="word", relief="flat", background=p["card"],
                               foreground=p["muted"], font=self.face(18), padx=0, pady=0,
                               highlightthickness=1, highlightbackground=p["card"], highlightcolor=p["accent"])
        scroll = ttk.Scrollbar(self.log_panel, orient="vertical", command=self.log_box.yview)
        self.log_box.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log_box.pack(fill="x", expand=True)
        self.show_log()
        self.draw_log()

    def show_log(self):
        self.log_toggle.configure(text="收起记录" if self.log_visible else "执行记录")
        if self.log_visible:
            self.log_panel.pack(after=self.status_line, side="bottom", fill="x", pady=(6, 0))
        else:
            self.log_panel.pack_forget()

    def toggle_log(self):
        self.log_visible = not self.log_visible
        self.show_log()

    def audit(self):
        try:
            result = save_audit(DATA / "installation.json")
        except (OSError, ValueError, KeyError) as error:
            self.events.put(("error", f"未能读到本机 Steam 游戏资料。{error}"))
        else:
            self.events.put(("audit", result))

    def arm_label(self):
        self.armed_status.set("停用执行快捷键" if self.listener.armed else "启用执行快捷键")

    def toggle_arm(self):
        if self.listener.armed:
            self.listener.armed = False
            self.listener.interrupt += 1
            self.status.set("快捷键已停用")
        elif not self.inventory or not getattr(self.listener, "healthy", False):
            messagebox.showinfo("快捷键暂不可用", "请检查本机游戏识别与执行记录。", parent=self.root)
        elif messagebox.askokcancel("确认当前会话", "请确认已进入本地单人非铁人存档。"
                                    "\n建议先暂停。F8 可解锁科技并增加库存，部分效果会影响 AI。",
                                    parent=self.root):
            self.listener.armed = True
            self.status.set("已启用，仅响应前台游戏")
        self.arm_label()

    def commit(self, **changes):
        return self.commit_config(replace(self.config, **changes))

    def commit_config(self, updated):
        try:
            save_config(self.path, updated)
        except OSError as error:
            messagebox.showerror("保存失败", str(error), parent=self.root)
            return False
        self.config = updated
        return True

    def refresh_profiles(self):
        self.profile_name.set(self.config.profile)
        self.profile_box.configure(values=self.config.profile_names)
        self.remove_profile_button.state(["disabled" if self.config.profile == DEFAULT_PROFILE else "!disabled"])

    def apply_profile(self, updated):
        if self.commit_config(updated):
            self.selected = None
            self.refresh()
        self.refresh_profiles()

    def choose_profile(self, _=None):
        self.apply_profile(self.config.choose_profile(self.profile_name.get()))

    def copy_profile(self):
        name = simpledialog.askstring("另存作弊方案", "新方案名称", parent=self.root)
        if name is None:
            return
        try:
            updated = self.config.copy_profile(name)
        except ValueError as error:
            messagebox.showerror("无法保存方案", str(error), parent=self.root)
            return
        self.apply_profile(updated)

    def delete_profile(self):
        if self.config.profile != DEFAULT_PROFILE and messagebox.askyesno(
            "删除作弊方案", f"删除「{self.config.profile}」并切回默认方案？", parent=self.root
        ):
            self.apply_profile(self.config.delete_profile())

    def theme(self):
        self.restyle(dark=not self.config.dark)

    def resize_ui(self, scale):
        self.restyle(ui_scale=scale)

    def restyle(self, **changes):
        previous = self.faction_panel
        connected = previous.game if previous else None
        visible = previous and previous.window.state() != "withdrawn"
        if self.commit(**changes):
            self.faction_panel = None
            self.faction_pending = None
            self.build()
            if visible:
                self.open_factions(connected)

    # ttk uses string item IDs. Keep their mapping to config positions intact.
    def index(self):
        keys = self.tree.selection()
        return int(keys[0]) if keys else None

    def select_row(self, _=None):
        self.selected = self.index()
        state = "disabled" if self.selected is None else "!disabled"
        self.edit_button.state([state])
        self.delete_button.state([state])
        if self.selected is None:
            self.selected_label.set("")
            self.selected_command.set("")
            self.selected_meta.set("选择一条指令以查看效果、参数和适用条件。")
            self.details.set("")
            return
        item = self.config.entries[self.selected]
        spec = SPECS.get(item.code)
        self.selected_label.set(spec.label if spec else "自定义指令")
        self.selected_command.set(item.command)
        self.selected_meta.set(f"{item.kind}  ·  {'已勾选' if item.checked else '未勾选'}")
        self.details.set(spec.risk if spec else "请查看本机游戏文档确认指令效果和限制。")

    def refresh(self):
        prior = self.tree.yview()
        self.tree.delete(*self.tree.get_children())
        visible = list(self.matches())
        for row, (index, item) in enumerate(visible):
            spec = SPECS.get(item.code)
            self.tree.insert("", "end", iid=str(index),
                             tags=("stripe",) if row % 2 else (),
                             values=("☑" if item.checked else "☐", spec.label if spec else "自定义",
                                     item.command, item.kind))
        total = len(self.config.entries)
        checked = sum(item.checked for item in self.config.entries)
        self.counter.configure(text=f"{checked} / {total} 已勾选" + (f" · 显示 {len(visible)} 条" if len(visible) != total else ""))
        if visible:
            self.empty_table.place_forget()
        else:
            self.empty_table.configure(text="没有匹配的指令" if total else "当前方案无指令")
            self.empty_table.place(relx=0.5, rely=0.5, anchor="center")
        self.check_matches.state(["!disabled" if any(not item.checked for _, item in visible) else "disabled"])
        self.clear_matches.state(["!disabled" if any(item.checked for _, item in visible) else "disabled"])
        filtering = self.search.get() or self.kind_filter.get() != ALL_KINDS or self.checked_filter.get()
        self.reset_filter_button.state(["!disabled" if filtering else "disabled"])
        if self.selected is not None and self.tree.exists(str(self.selected)):
            self.tree.selection_set(str(self.selected))
            self.tree.focus(str(self.selected))
        if prior:
            self.tree.yview_moveto(prior[0])
        self.select_row()

    def matches(self):
        kind = self.kind_filter.get()
        return filtered_entries(self.config.entries, self.search.get(),
                                None if kind == ALL_KINDS else kind, self.checked_filter.get())

    def reset_filters(self):
        self.kind_filter.set(ALL_KINDS)
        self.checked_filter.set(False)
        self.search.set("")

    def set_matches(self, checked):
        entries = self.config.entries.copy()
        for index, item in self.matches():
            entries[index] = replace(item, checked=checked)
        if entries != self.config.entries and self.commit(entries=entries):
            self.refresh()

    def click_row(self, event):
        iid = self.tree.identify_row(event.y)
        if iid and self.tree.identify_column(event.x) == "#1":
            self.selected = int(iid)
            self.toggle_checked(self.selected)
            return "break"
        return None

    def edit_row(self, event):
        iid = self.tree.identify_row(event.y)
        if iid and self.tree.identify_column(event.x) != "#1":
            self.edit_entry(int(iid))
        return "break"

    def toggle_checked(self, index):
        if index is not None:
            entries = self.config.entries.copy()
            item = entries[index]
            entries[index] = entry(item.command, item.kind, not item.checked)
            if self.commit(entries=entries):
                self.refresh()
        return "break"

    def add(self):
        self.edit_entry(None)

    def edit(self):
        if (index := self.index()) is not None:
            self.edit_entry(index)

    def delete(self):
        if (index := self.index()) is not None:
            item = self.config.entries[index]
            if not messagebox.askyesno("删除指令", f"从当前方案删除「{item.command}」？", parent=self.root):
                return
            updated = self.config.entries.copy()
            updated.pop(index)
            if self.commit(entries=updated):
                self.selected = min(index, len(updated) - 1) if updated else None
                self.refresh()

    def dialog(self, title):
        window = tk.Toplevel(self.root)
        window.title(title)
        window.configure(bg=COLORS[self.config.dark]["bg"])
        window.transient(self.root)
        window.resizable(False, False)
        window.grab_set()
        window.bind("<Escape>", lambda _: window.destroy())
        form = ttk.Frame(window, padding=20)
        form.pack(fill="both", expand=True)
        form.columnconfigure(1, weight=1)
        return window, form

    def dialog_actions(self, window, form, row, submit, label="保存"):
        buttons = ttk.Frame(form)
        buttons.grid(row=row, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(buttons, text="取消", command=window.destroy).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text=label, command=submit, style="Accent.TButton").pack(side="left")
        window.bind("<Return>", lambda _: submit())

    def edit_entry(self, index):
        item = self.config.entries[index] if index is not None else None
        window, form = self.dialog("编辑作弊码" if item else "添加作弊码")
        code = tk.StringVar(value=item.command.split()[0] if item else "")
        params = tk.StringVar(value=item.params if item else "")
        param_label = tk.StringVar(value="参数")
        description = tk.StringVar()
        kind = tk.StringVar(value=item.kind if item else ONCE)
        checked = tk.BooleanVar(value=item.checked if item else True)
        known = {spec.name.split()[0]: spec.name.partition(" ")[2] for spec in (*PRESETS, *SUPPLY_PRESETS)}
        ttk.Label(form, text="作弊码").grid(row=0, column=0, sticky="w", padx=(0, 12))
        command_field = ttk.Combobox(form, textvariable=code, values=tuple(known), width=42)
        command_field.grid(row=0, column=1, sticky="ew")
        ttk.Label(form, textvariable=param_label).grid(row=1, column=0, sticky="w", pady=(10, 0))
        ttk.Entry(form, textvariable=params).grid(row=1, column=1, pady=(10, 0), sticky="ew")
        ttk.Label(form, text="类型").grid(row=2, column=0, sticky="w", pady=(10, 0))
        category = ttk.Combobox(form, textvariable=kind, values=KINDS, state="readonly")
        category.grid(row=2, column=1, pady=(10, 0), sticky="ew")
        ttk.Checkbutton(form, text="勾选到当前方案", variable=checked).grid(row=3, column=1, sticky="w", pady=(8, 0))
        ttk.Label(form, textvariable=description, wraplength=430,
                  style="Muted.TLabel").grid(row=4, column=0, columnspan=2, sticky="w", pady=(10, 0))

        def describe_code(*_):
            parts = code.get().split(maxsplit=1)
            spec = SPECS.get(parts[0].casefold()) if parts else None
            canonical = spec.name.split()[0].casefold() if spec else ""
            param_label.set(PARAMETERS.get(canonical, "参数"))
            description.set(f"{spec.label} · {spec.risk}" if spec else "从下拉列表选择，或输入自定义作弊码。")
            category.state(["disabled" if spec else "!disabled"])
            if spec:
                using_province = canonical == "tp" and (len(parts) > 1 or bool(params.get().strip()))
                kind.set(TARGET if using_province else spec.kind)

        code.trace_add("write", describe_code)
        params.trace_add("write", describe_code)
        command_field.bind("<<ComboboxSelected>>", lambda _: params.set(known.get(code.get(), "")))
        describe_code()

        def submit():
            try:
                command = code.get().strip()
                if len(command.split()) > 1:
                    if params.get().strip():
                        raise ValueError("请清空下方参数框，或在作弊码框仅保留指令名称。")
                else:
                    command = f"{command} {params.get().strip()}"
                new = entry(command, kind.get(), checked.get())
            except ValueError as error:
                messagebox.showerror("指令格式有误", str(error), parent=window)
                return
            entries = self.config.entries.copy()
            if index is None:
                entries.append(new)
            else:
                entries[index] = new
            if self.commit(entries=entries):
                self.selected = index if index is not None else len(entries) - 1
                selected = str(self.selected)
                self.refresh()
                if self.tree.exists(selected):
                    self.tree.see(selected)
                window.destroy()

        self.dialog_actions(window, form, 5, submit)
        command_field.focus_set()
        command_field.select_range(0, "end")

    def settings(self):
        window, form = self.dialog("快捷键设置")
        values = {name: tk.StringVar(value=self.config.hotkeys[name]) for name in ACTIONS}
        for row, (name, label) in enumerate(ACTIONS.items()):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", padx=(0, 15), pady=4)
            ttk.Entry(form, textvariable=values[name], width=26).grid(row=row, column=1, pady=4, sticky="ew")
        key = tk.StringVar(value=self.config.console_key)
        offset = len(ACTIONS)
        ttk.Label(form, text="游戏控制台键").grid(row=offset, column=0, sticky="w", pady=4)
        ttk.Combobox(form, textvariable=key, values=tuple(CONSOLE_KEYS),
                     state="readonly").grid(row=offset, column=1, sticky="ew")
        ttk.Label(form, text="示例  Ctrl+Shift+F8。支持 F1–F24、字母、数字及方向键。",
                  style="Muted.TLabel").grid(row=offset + 1, column=0, columnspan=2, pady=(10, 0), sticky="w")

        def submit():
            updated = {name: value.get().strip() for name, value in values.items()}
            try:
                bindings = validate_hotkeys(updated)
            except ValueError as error:
                messagebox.showerror("快捷键有误", str(error), parent=window)
                return
            if self.commit(hotkeys=updated, console_key=key.get()):
                self.listener.bindings = {binding: name for name, binding in bindings.items()}
                window.destroy()
                self.build()

        self.dialog_actions(window, form, offset + 2, submit)

    def draw_log(self):
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.insert("end", "\n".join(self.notes[-150:]))
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def record(self, message):
        item = f"{datetime.now():%H:%M:%S}  {message}"
        self.notes.append(item)
        if hasattr(self, "log_box"):
            self.draw_log()
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            with (DATA / "activity.log").open("a", encoding="utf-8") as output:
                output.write(item + "\n")
        except OSError:
            self.status.set("执行记录无法写入磁盘")

    def dispatch(self, action, game, serial):
        if self.exiting or not game.active() or not self.inventory or self.listener.interrupt != serial:
            return
        if action == "show":
            self.ui_game = game
            self.show_main()
            return
        if self.busy or self.cheat_pending or self.faction_pending or self.force_pending or not self.listener.armed:
            return
        if action == "factions":
            self.open_factions(game)
            return
        self.queue_cheat(action, game, self.config)

    def show_main(self):
        if self.root.state() in ("iconic", "withdrawn"):
            self.root.deiconify()
            if self.main_was_maximized:
                self.root.state("zoomed")
        self.root.lift()
        grab = self.root.grab_current()
        if grab:
            grab.winfo_toplevel().lift()
            grab.focus_force()
        else:
            self.root.focus_force()

    def game_for_ui(self):
        if not self.inventory:
            return None
        if not self.ui_game or not self.ui_game.valid():
            self.ui_game = find_game(self.listener.allowed)
        return self.ui_game

    def return_to_game(self):
        game = self.game_for_ui()
        if not game or not game.activate():
            self.status.set("请从 Windows 任务栏切回游戏。")

    def request_cheat(self, action):
        if self.busy or self.cheat_pending or self.faction_pending or self.force_pending:
            self.status.set("请等待当前操作完成。")
            return
        game = self.game_for_ui()
        if not game or not getattr(self.listener, "healthy", False):
            self.status.set(f"请先进入本地单人非铁人地图，按 {self.config.hotkeys['show']} 连接游戏。")
            return
        config = self.config
        managed = self.managed if self.session == (game.pid, game.hwnd) else set()
        plan = execution_plan(config.entries, action, managed)
        count = len(plan)
        if not count:
            self.status.set("当前方案没有符合此操作的已选指令。")
            return

        title = CHEAT_BUTTONS[action]
        window, form = self.dialog(title)
        ttk.Label(form, text=f"{title} · {count} 条指令", font=self.face(24, "bold")).grid(row=0, sticky="w")
        notes = {"leader": "请在游戏中先选中一名有效的陆军将领。\n",
                 "all": "部分指令会影响 AI，也可能产生无法撤销的效果。\n"}
        note = notes.get(action, "")
        if action == "all" and any(item.canonical == "tp" and item.kind == SWITCH for item in plan):
            note += "鼠标传送安排在最后。请在控制台关闭后点选目的地。\n"
        ttk.Label(form, text=note + "请确认已进入本地单人非铁人存档，游戏已暂停。确认后会切回游戏执行。",
                  wraplength=self.px(500), justify="left").grid(row=1, sticky="w", pady=(8, 0))

        def begin():
            if self.exiting or self.busy or self.cheat_pending or self.faction_pending or self.force_pending or not game.valid():
                self.status.set("当前游戏会话已变更，或有操作正在执行。")
                window.destroy()
                return
            self.confirmed_game = game
            window.destroy()
            self.queue_cheat(action, game, config, from_panel=True)

        self.dialog_actions(window, form, 2, begin, label="确认执行")

    def queue_cheat(self, action, game, config, *, from_panel=False):
        self.cheat_pending = (action, game, config, FocusHandoff(time.monotonic() + 8))
        self.status.set("等待游戏回到前台并松开键鼠…")
        if from_panel:
            self.handoff_to_game(game)

    def handoff_to_game(self, game):
        self.main_was_maximized = self.root.state() == "zoomed"
        game.activate()
        self.root.iconify()
        if not game.active():
            game.activate()

    def supply_game(self):
        if self.busy or self.cheat_pending or self.faction_pending or self.force_pending:
            self.status.set("请等待当前操作完成。")
            return None
        game = self.game_for_ui()
        if not game or not getattr(self.listener, "healthy", False):
            self.status.set("请先进入本地单人非铁人局并暂停，然后从游戏打开管理器。")
            return None
        if self.confirmed_game != game:
            if not messagebox.askokcancel("连接游戏", "请确认已进入本地单人非铁人地图，且游戏已暂停。", parent=self.root):
                return None
            self.confirmed_game = game
        return game

    def request_fuel(self):
        try:
            amount = supply_quantity(self.fuel_amount.get())
        except ValueError as error:
            self.status.set(str(error))
            return
        game = self.supply_game()
        if game and (amount == self.config.fuel_amount or self.commit(fuel_amount=amount)):
            self.queue_supplies(game, fuel_command(amount))

    def queue_supplies(self, game, command):
        self.queue_cheat("refill", game, replace(self.config, entries=[entry(command, ADJUST)]), from_panel=True)

    def request_equipment(self):
        game = self.supply_game()
        if not game:
            return
        window, form = self.dialog("指定装备补充")
        progress = ttk.Label(form, text="正在读取本局启用模组的装备和中文名称…")
        progress.grid(row=0, column=0, columnspan=2, sticky="w")
        inventory = self.inventory

        def load_catalog():
            try:
                models = supply_catalog(Path(inventory["game"]), game_data(game, inventory))
                self.events.put(("equipment_catalog", (window, form, progress, game, models, "")))
            except (OSError, ValueError, TypeError) as error:
                self.events.put(("equipment_catalog", (window, form, progress, game, (), str(error))))

        threading.Thread(target=load_catalog, daemon=True, name="HOI4 equipment catalog").start()

    def show_equipment(self, window, form, progress, game, models, error):
        if not window.winfo_exists():
            return
        if not models:
            progress.configure(text=error or "未读取到可选装备型号。", wraplength=self.px(540))
            ttk.Button(form, text="关闭", command=window.destroy).grid(row=1, column=1, sticky="e", pady=(10, 0))
            return
        progress.configure(text="搜索中文名称或型号 ID，选中装备后填写补充数量。")
        search = tk.StringVar()
        amount = tk.StringVar(value="1000")
        field = ttk.Entry(form, textvariable=search)
        field.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 8))
        table = ttk.Treeview(form, show="headings", columns=("name", "model", "year"), selectmode="browse", height=10)
        for key, title, width in (("name", "中文型号", 205), ("model", "型号 ID", 245), ("year", "年代", 62)):
            table.heading(key, text=title)
            table.column(key, width=self.px(width), anchor="center" if key == "year" else "w")
        table.grid(row=2, column=0, columnspan=2, sticky="ew")
        bar = ttk.Scrollbar(form, orient="vertical", command=table.yview)
        bar.grid(row=2, column=2, sticky="ns")
        table.configure(yscrollcommand=bar.set)
        ttk.Label(form, text="补充数量").grid(row=3, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(form, textvariable=amount).grid(row=3, column=1, sticky="ew", pady=(8, 0))
        choices = {model.model: model for model in models}

        def filter_models(*_):
            old = table.selection()
            table.delete(*table.get_children())
            for model in models:
                if model.matches(search.get()):
                    table.insert("", "end", iid=model.model, values=(model.label, model.model, model.year or "—"))
            if old and table.exists(old[0]):
                table.selection_set(old[0])
                table.see(old[0])

        def submit():
            try:
                selection = table.selection()
                if not selection:
                    raise ValueError("请先选中一种装备型号。")
                command = equipment_command(choices[selection[0]], amount.get())
            except ValueError as failure:
                messagebox.showerror("补充装备", str(failure), parent=window)
                return
            if self.busy or self.cheat_pending or self.faction_pending or self.force_pending or not game.valid():
                self.status.set("游戏会话已变更，或有操作正在执行。")
                window.destroy()
                return
            window.destroy()
            self.queue_supplies(game, command)

        search.trace_add("write", filter_models)
        filter_models()
        self.dialog_actions(window, form, 4, submit, label="补充所选装备")
        field.focus_set()

    def request_force(self, service):
        if self.busy or self.cheat_pending or self.faction_pending or self.force_pending:
            self.status.set("请等待当前操作完成。")
            return
        game = self.game_for_ui()
        if not game or not getattr(self.listener, "healthy", False):
            self.status.set("请先进入本地单人非铁人局并暂停，然后从游戏打开管理器。")
            return
        if self.confirmed_game != game:
            if not messagebox.askokcancel("读取当前军备", "请确认已进入本地单人非铁人地图，且游戏已暂停。", parent=self.root):
                return
            self.confirmed_game = game
        self.queue_force(service, game)

    def queue_force(self, service, game, approved=None):
        self.force_pending = (service, game, approved, FocusHandoff(time.monotonic() + 8))
        self.status.set("等待游戏回到前台，准备" + FORCE_LABELS[service] + "…")
        self.handoff_to_game(game)

    def start_force(self, service, game, approved, serial):
        self.busy = True
        self.status.set("正在读取或核对三军装备…")
        inventory, config = self.inventory, self.config

        def work():
            plan, status, receipts = None, "", []
            try:
                profile = game_data(game, inventory)
                source = Path(inventory["game"])
                catalog, modules = equipment_catalog(source, profile, service)
                keyboard = GameInput(game, lambda: serial != self.listener.interrupt)
                wait_modifiers(keyboard)
                ocr = OCR()
                try:
                    asset = source / "gfx/interface/console_win_bg.dds"
                    with Console(keyboard, asset, ocr, CONSOLE_KEYS[config.console_key], inventory["version"]) as console:
                        session = ForceSession(console, profile)
                        current = session.preview(service, catalog, modules)
                        if approved is None:
                            plan, status = current, "已读取本局军备。"
                        elif current != approved:
                            plan, status = current, "军备状态已变化，请重新确认。"
                        else:
                            receipts = session.apply(current)
                            status = f"本次收到 {len(receipts)} 项结果，请查看执行记录。"
                finally:
                    ocr.close()
            except Exception as error:
                status = str(error) or type(error).__name__
            self.events.put(("force_result", (game, plan, status, receipts)))

        threading.Thread(target=work, daemon=True, name="HOI4 force modernization").start()

    def show_force_plan(self, game, plan):
        window, form = self.dialog(f"{FORCE_LABELS[plan.service]} · {plan.country}")
        ttk.Label(form, text=plan.note, wraplength=self.px(575), justify="left").grid(
            row=0, column=0, columnspan=2, sticky="w")
        if plan.rows:
            table = ttk.Treeview(form, show="headings", columns=("model", "demand", "stock", "amount"),
                                 height=min(len(plan.rows), 7))
            labels = ("型号", "现役" if plan.service == "navy" else "目标库存",
                      "库存", "排产" if plan.service == "navy" else "补入")
            for key, text, width in zip(table["columns"], labels, (290, 78, 78, 78)):
                table.heading(key, text=text)
                table.column(key, width=self.px(width), anchor="w" if key == "model" else "center")
            for row in plan.rows:
                table.insert("", "end", values=(f"{row.item.label} · {row.item.model}", row.deployed,
                                                "—" if plan.service == "navy" else row.before, row.amount))
            bar = ttk.Scrollbar(form, orient="vertical", command=table.yview)
            table.configure(yscrollcommand=bar.set)
            table.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
            bar.grid(row=1, column=2, sticky="ns", pady=(10, 0))
            if plan.service == "navy":
                ttk.Label(form, text="\n".join(
                    row.item.label + " · " + "、".join(name for _, name in row.item.modules)
                    for row in plan.rows), wraplength=self.px(575)).grid(row=2, column=0, columnspan=2, sticky="w")
        if any(row.amount for row in plan.rows):
            def submit():
                window.destroy()
                if not (self.busy or self.cheat_pending or self.faction_pending or self.force_pending):
                    self.queue_force(plan.service, game, plan)
            self.dialog_actions(window, form, 3, submit, label="一键应用")
        else:
            ttk.Label(form, text="本次没有需要提交的项目。").grid(row=3, column=0, sticky="w", pady=(8, 0))
            ttk.Button(form, text="关闭", command=window.destroy).grid(row=3, column=1, sticky="e")

    def start_cheat(self, action, game, serial, config):
        if self.session != (game.pid, game.hwnd):
            self.session = (game.pid, game.hwnd)
            self.managed.clear()
        self.busy = True
        self.status.set(f"正在执行 · {ACTIONS[action]}")
        inventory = self.inventory

        def work():
            def log(message):
                self.events.put(("log", message))
            outcome = "执行中断 · 可查看执行记录"
            try:
                source = Path(inventory["game"]) / "gfx/interface/console_win_bg.dds"
                try:
                    profile = game_data(game, inventory)
                except (OSError, ValueError):
                    profile = None
                keyboard = GameInput(game, lambda: serial != self.listener.interrupt)
                wait_modifiers(keyboard)
                ocr = OCR()
                try:
                    with Console(keyboard, source, ocr, CONSOLE_KEYS[config.console_key], inventory["version"],
                                 NativeSwitches(game), profile) as console:
                        outcome = run(console, config.entries, action, self.managed, inventory["commands"], log)
                finally:
                    ocr.close()
            except (Interrupted, OSError, RuntimeError, ValueError) as error:
                outcome = str(error)
                log(str(error))
            except Exception as error:
                log(f"执行中断（{type(error).__name__}）：{error}")
            finally:
                self.events.put(("idle", outcome))

        threading.Thread(target=work, daemon=True, name="HOI4 command dispatch").start()

    def open_factions(self, game=None):
        if game is None:
            game = self.game_for_ui()
        if game is not None:
            self.ui_game = game
        if self.faction_panel is None or not self.faction_panel.window.winfo_exists():
            self.faction_panel = FactionPanel(self, COLORS[self.config.dark])
        self.faction_panel.open(game)

    def queue_faction(self, panel, request):
        if self.busy or self.faction_pending or self.cheat_pending or self.force_pending:
            panel.status.set("已有操作正在执行。")
            return
        if not getattr(self.listener, "healthy", False) or not self.inventory or not panel.game or not panel.game.valid():
            panel.status.set("请进入本地单人游戏，再从主界面重新打开阵营管理。")
            return
        if not self.listener.armed and self.confirmed_game != panel.game:
            if not messagebox.askokcancel("确认当前会话", "请确认已进入本地单人非铁人存档，并先暂停游戏。",
                                         parent=panel.window):
                return
            self.confirmed_game = panel.game
        panel.status.set("即将切回游戏。若 Windows 阻止切换，请在 15 秒内手动返回游戏。")
        self.faction_pending = (panel, request, time.monotonic() + 15)
        panel.game.activate()

    def start_faction(self, panel, request):
        game = panel.game
        serial = self.listener.interrupt
        self.busy = True
        inventory, config = self.inventory, self.config
        has_aliases = bool(panel.aliases)
        panel.status.set("正在等待游戏回执。")

        def work():
            current, aliases = None, None
            try:
                profile = game_data(game, inventory)
                asset = Path(inventory["game"]) / "gfx/interface/console_win_bg.dds"
                keyboard = GameInput(game, lambda: serial != self.listener.interrupt)
                wait_modifiers(keyboard)
                ocr = OCR()
                try:
                    with Console(keyboard, asset, ocr, CONSOLE_KEYS[config.console_key], inventory["version"]) as console:
                        session = FactionSession(console, profile)
                        if request is None:
                            current, status = session.snapshot(), "已刷新本局国家、阵营和成员。"
                        else:
                            current, status = session.apply(request)
                finally:
                    ocr.close()
                if not has_aliases:
                    aliases = chinese_aliases(inventory["game"], profile)
            except Exception as error:
                status = str(error) or type(error).__name__
            self.events.put(("faction_result", (panel, current, status, aliases)))

        threading.Thread(target=work, daemon=True, name="HOI4 faction dispatch").start()

    def poll(self):
        try:
            while True:
                kind, data = self.events.get_nowait()
                if kind == "dispatch" and not self.exiting:
                    self.dispatch(*data)
                elif kind == "audit":
                    self.inventory = data
                    self.listener.allowed = frozenset(path.casefold() for path in data["paths"])
                    mod = " · 56 之路已安装" if data["mods"] else ""
                    self.status.set(f"游戏 {data['version']} · 本地单人非铁人{mod}")
                    self.record(f"已从本机文档识别 {sum(row['documented'] for row in data['presets'])} / 19 条预设。游戏效果待实测。")
                    if not getattr(self.listener, "healthy", False):
                        self.status.set("Windows 快捷键监听未启动")
                        self.record("无法建立键盘或鼠标监听。")
                elif kind in ("log", "error"):
                    self.record(data)
                    if kind == "error":
                        self.status.set("未识别到游戏安装")
                elif kind == "idle":
                    self.busy = False
                    self.status.set(data)
                elif kind == "equipment_catalog":
                    self.show_equipment(*data)
                elif kind == "faction_result":
                    self.busy = False
                    panel, current, status, aliases = data
                    if panel.window.winfo_exists():
                        panel.finish(current, status, aliases)
                    self.record("阵营管理 · " + status)
                elif kind == "force_result":
                    self.busy = False
                    game, plan, status, receipts = data
                    self.status.set(status)
                    self.record("军备优化 · " + status)
                    for receipt in receipts:
                        self.record(receipt)
                    if not self.exiting and (plan is not None or not receipts):
                        self.show_main()
                        if plan is not None:
                            self.show_force_plan(game, plan)
        except queue.Empty:
            pass
        if self.force_pending:
            service, game, approved, handoff = self.force_pending
            now = time.monotonic()
            if self.exiting or not game.valid() or now >= handoff.deadline:
                self.force_pending = None
                if not self.exiting:
                    self.status.set("未发送：游戏窗口未能稳定回到前台。")
                    self.show_main()
            elif not self.busy and handoff.observe(now, game.active(), controls_released(), self.listener.interrupt):
                self.force_pending = None
                self.start_force(service, game, approved, handoff.serial)
        if self.cheat_pending:
            action, game, config, handoff = self.cheat_pending
            now = time.monotonic()
            valid = game.valid()
            if self.exiting or not valid or now >= handoff.deadline:
                self.cheat_pending = None
                if not self.exiting:
                    if not valid:
                        note = "未发送：游戏窗口已经关闭。"
                    elif game.active() and not controls_released():
                        note = "未发送：等待松开键鼠超时。"
                    else:
                        note = "未发送：游戏窗口未能稳定回到前台。"
                    self.status.set(note)
                    self.record(note)
                    if self.root.state() == "iconic":
                        self.show_main()
            elif not self.busy and handoff.observe(now, game.active(), controls_released(), self.listener.interrupt):
                self.cheat_pending = None
                self.start_cheat(action, game, handoff.serial, config)
        if self.faction_pending:
            panel, request, deadline = self.faction_pending
            if self.exiting or not panel.window.winfo_exists():
                self.faction_pending = None
            elif not panel.game.valid() or time.monotonic() >= deadline:
                self.faction_pending = None
                panel.status.set("连接超时，未发送命令。请从游戏前台重新连接。")
            elif panel.game.active() and not self.busy:
                self.faction_pending = None
                self.start_faction(panel, request)
        if self.exiting and not self.busy:
            self.root.destroy()
            return
        self.root.after(45, self.poll)

    def close(self):
        self.listener.close()
        self.exiting = True


def main():
    enable_dpi()
    root = tk.Tk()
    App(root)
    root.mainloop()
