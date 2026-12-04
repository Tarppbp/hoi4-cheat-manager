"""A Chinese faction workspace integrated with the desktop application."""

from dataclasses import asdict
import json
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from .factions import LABELS, Operation, Options, plan
from .model import DATA, atomic_json


class FactionPanel:
    def __init__(self, app, colors):
        self.app = app
        self.game = None
        self.snapshot = None
        self.aliases = {}
        self.options_path = DATA / "faction_options.json"
        self.presets_path = DATA / "faction_presets.json"
        self.options = Options()
        self.presets = {}
        self.window = window = tk.Toplevel(app.root)
        window.title("Faction Manager | 阵营与国际组织管理器")
        window.geometry("1020x735")
        window.minsize(800, 620)
        window.config(background=colors["bg"])
        window.protocol("WM_DELETE_WINDOW", window.withdraw)
        self.status = tk.StringVar(value="从游戏前台按阵营快捷键连接。")
        self.search = tk.StringVar()
        self.picker = tk.StringVar()
        self.selection_info = tk.StringVar(value="等待游戏数据")
        self.data_label = tk.StringVar(value="未连接")
        self.group_labels = {}
        self.btn = {}
        self.load_settings()
        frame = ttk.Frame(window, padding=18)
        frame.pack(fill="both", expand=True)
        head = ttk.Frame(frame)
        head.pack(fill="x")
        ttk.Label(head, text="阵营与国际组织管理器", font=("Microsoft YaHei UI", -27, "bold")).pack(side="left")
        ttk.Button(head, text="刷新游戏数据", style="Accent.TButton", command=self.refresh).pack(side="right")
        ttk.Label(frame, textvariable=self.data_label, style="Muted.TLabel").pack(fill="x", pady=(4, 9))

        search = ttk.Frame(frame)
        search.pack(fill="x")
        ttk.Label(search, text="搜索国家或阵营").pack(side="left", padx=(0, 8))
        ttk.Entry(search, textvariable=self.search).pack(side="left", fill="x", expand=True, padx=(0, 16))
        ttk.Label(search, text="目标阵营").pack(side="left", padx=(0, 8))
        self.faction_field = ttk.Combobox(search, textvariable=self.picker, state="readonly", width=32)
        self.faction_field.pack(side="right")
        self.faction_field.bind("<<ComboboxSelected>>", self.describe)

        table = ttk.Frame(frame)
        table.pack(fill="both", expand=True, pady=(10, 3))
        self.tree = ttk.Treeview(table, columns=("tag", "name", "group", "role", "war"), show="headings",
                                 selectmode="browse", height=9)
        for column, label, size in zip(("tag", "name", "group", "role", "war"),
                                       ("TAG", "国家", "阵营", "身份", "交战"), (61, 200, 220, 112, 75)):
            self.tree.heading(column, text=label, anchor="w")
            self.tree.column(column, width=size, minwidth=50, stretch=column in {"name", "group"})
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.describe)
        self.search.trace_add("write", lambda *_: self.render_rows())
        ttk.Label(frame, textvariable=self.selection_info, style="Muted.TLabel", wraplength=900).pack(fill="x", pady=3)

        toolbar = ttk.Frame(frame)
        toolbar.pack(fill="x", pady=(5, 0))
        actions = ("create", "rename", "lead", "add", "remove", "join", "leave", "transfer", "dissolve")
        for index, key in enumerate(actions):
            self.btn[key] = ttk.Button(toolbar, text=LABELS[key], command=lambda kind=key: self.action(kind))
            self.btn[key].grid(row=index // 5, column=index % 5, padx=(0, 7), pady=(0, 5), sticky="ew")
        for column in range(5):
            toolbar.columnconfigure(column, weight=1)
        self.btn["lock"] = ttk.Button(toolbar, text="设置 AI 退出限制", command=lambda: self.action("lock"))
        self.btn["lock"].grid(row=1, column=4, padx=(0, 7), pady=(0, 5), sticky="ew")

        preferences = ttk.Frame(frame)
        preferences.pack(fill="x", pady=(4, 5))
        self.checks = {}
        for key, label in (("free_create", "允许自由创建阵营"), ("free_join", "允许自由加入阵营"),
                           ("free_exit", "允许自由退出阵营"), ("wartime_exit", "允许战争期间退出阵营")):
            state = tk.BooleanVar(value=getattr(self.options, key))
            self.checks[key] = state
            ttk.Checkbutton(preferences, text=label, variable=state, command=self.save_options).pack(side="left", padx=(0, 13))
        presets = ttk.Frame(frame)
        presets.pack(fill="x")
        ttk.Button(presets, text="保存当前阵营为预设", command=self.save_preset).pack(side="left", padx=(0, 7))
        ttk.Button(presets, text="选择并应用预设", command=self.choose_preset).pack(side="left")
        ttk.Label(frame, textvariable=self.status, wraplength=910).pack(fill="x", pady=(8, 0))
        self.enable_actions()

    def load_settings(self):
        try:
            if self.options_path.is_file():
                values = json.loads(self.options_path.read_text(encoding="utf-8"))
                self.options = Options(**{key: values[key] for key in asdict(Options()) if type(values.get(key)) is bool})
            if self.presets_path.is_file():
                raw = json.loads(self.presets_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    self.presets = {key: value for key, value in raw.items() if isinstance(value, dict)}
        except (ValueError, TypeError, OSError) as error:
            self.status.set(f"阵营设置读取失败，使用默认值。{error}")

    def save_options(self):
        self.options = Options(**{key: value.get() for key, value in self.checks.items()})
        try:
            atomic_json(self.options_path, asdict(self.options))
        except OSError as error:
            self.status.set(f"无法保存选项。{error}")

    def open(self, game=None):
        if game is not None and game != self.game:
            self.game, self.snapshot = game, None
            self.aliases = {}
            self.data_label.set("已连接游戏，点击「刷新游戏数据」读取本局国家。")
            self.status.set("刷新时会短暂切回游戏。请先暂停并关闭控制台。")
            self.render()
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()

    def selected_country(self):
        selection = self.tree.selection()
        return selection[0] if selection else ""

    def selected_faction(self):
        return self.group_labels.get(self.picker.get(), "")

    def refresh(self):
        if self.game is None:
            self.status.set("请在游戏前台按阵营快捷键，建立本局连接。")
            return
        self.app.queue_faction(self, None)

    def finish(self, snapshot, status, aliases=None):
        if snapshot:
            self.snapshot = snapshot
        if aliases is not None:
            self.aliases = aliases
        self.status.set(status)
        self.render()
        if self.window.state() != "withdrawn":
            self.window.lift()
            if snapshot and self.game and self.game.active():
                self.window.focus_force()

    def render(self):
        previous = self.selected_faction()
        self.group_labels = {}
        if self.snapshot:
            ordered = sorted(self.snapshot.factions.values(), key=lambda item: (item.name.casefold(), item.leader))
            self.group_labels = {f"{group.name} · {group.leader}": group.leader for group in ordered}
            rules = "已识别规则子 Mod" if self.snapshot.bridge else "可使用原生阵营操作"
            self.data_label.set(f"{len(self.snapshot.countries)} 个国家  ·  {len(ordered)} 个阵营  ·  "
                                f"玩家 {self.snapshot.player}  ·  {rules}")
        keys = tuple(self.group_labels)
        self.faction_field["values"] = keys
        self.picker.set(next((label for label, code in self.group_labels.items() if code == previous), keys[0] if keys else ""))
        self.render_rows()

    def render_rows(self):
        old = self.selected_country()
        self.tree.delete(*self.tree.get_children())
        if self.snapshot:
            query = self.search.get().strip().casefold()
            for code, nation in sorted(self.snapshot.countries.items()):
                group = self.snapshot.membership.get(code)
                aliases = self.aliases.get(code, "")
                label = nation.name
                if aliases and aliases != label and aliases not in label and not any("\u3400" <= char <= "\u9fff" for char in label):
                    label = f"{aliases} · {label}"
                if query not in f"{code} {nation.name} {aliases} {group.name if group else ''}".casefold():
                    continue
                roles = ["领导国" if group and group.leader == code else "成员" if group else "独立"]
                if nation.player:
                    roles.append("玩家")
                self.tree.insert("", "end", iid=code, values=(code, label, group.name if group else "—",
                                 " · ".join(roles), "是" if nation.war else "否"))
            if self.tree.exists(old):
                self.tree.selection_set(old)
        self.describe()

    def describe(self, _=None):
        if not self.snapshot:
            self.selection_info.set("等待游戏数据")
        else:
            faction = self.snapshot.factions.get(self.selected_faction())
            country = self.selected_country()
            lines = []
            if country:
                selected = self.snapshot.membership.get(country)
                lines.append(f"已选 {country}" + (f" · 所属 {selected.name}" if selected else " · 未加入阵营"))
            if faction:
                lines.append(f"目标 {faction.name} · 领导国 {faction.leader} · {len(faction.members)} 国")
                lines.append("AI 退出限制已启用" if faction.locked else "AI 退出限制关闭")
            self.selection_info.set("    ".join(lines) if lines else "选择一个国家或目标阵营。")
        self.enable_actions()

    def enable_actions(self):
        for key, button in self.btn.items():
            enabled = bool(self.snapshot and (key != "lock" or self.snapshot.bridge))
            button.state(["!disabled" if enabled else "disabled"])

    def action(self, kind):
        if self.snapshot is None:
            return
        country, leader, title, setting = self.selected_country(), self.selected_faction(), "", False
        if kind in {"join", "leave"}:
            country = self.snapshot.player
        if kind == "leave":
            current = self.snapshot.membership.get(country)
            leader = current.leader if current else ""
        if kind == "lock":
            target = self.snapshot.factions.get(leader)
            if target:
                setting = not target.locked
        if kind in {"create", "rename"}:
            initial = self.snapshot.factions[leader].name if kind == "rename" and leader else ""
            title = simpledialog.askstring(LABELS[kind], "输入阵营名称（中文、日文或英文）",
                                          initialvalue=initial, parent=self.window)
            if title is None:
                return
        self.submit(Operation(kind, country, leader, title, enabled=setting))

    def submit(self, operation):
        try:
            preview = plan(self.snapshot, operation, self.options)
        except (ValueError, KeyError) as error:
            self.status.set(str(error))
            return
        identity = " · ".join(filter(None, (operation.country, operation.leader, operation.title)))
        extra = "\n将" + ("启用" if operation.enabled else "关闭") + "所选阵营的 AI 退出限制。" if operation.kind == "lock" else ""
        if messagebox.askokcancel("确认运行中修改", f"{preview.description}\n{identity}{extra}",
                                 parent=self.window):
            self.app.queue_faction(self, (operation, self.options, preview))

    def save_preset(self):
        if not self.snapshot or not (target := self.snapshot.factions.get(self.selected_faction())):
            self.status.set("请先选择要保存的阵营。")
            return
        label = simpledialog.askstring("保存阵营预设", "预设名称", initialvalue=target.name, parent=self.window)
        if not label or not label.strip():
            return
        label = label.strip()
        if label in self.presets and not messagebox.askyesno("替换阵营预设", f"用当前阵营配置替换「{label}」？",
                                                             parent=self.window):
            return
        updated = dict(self.presets)
        updated[label] = {"title": target.name, "leader": target.leader,
                          "members": list(target.members), "locked": target.locked}
        try:
            atomic_json(self.presets_path, updated)
        except OSError as error:
            self.status.set(str(error))
            return
        self.presets = updated
        self.status.set(f"已保存「{label}」，包含领导国及 {len(target.members)} 个成员。")

    def choose_preset(self):
        if not self.presets or not self.snapshot:
            self.status.set("请先连接游戏并保存一个阵营预设。")
            return
        window = tk.Toplevel(self.window)
        window.title("应用阵营预设")
        window.transient(self.window)
        window.resizable(False, False)
        box = ttk.Frame(window, padding=17)
        box.pack(fill="both", expand=True)
        values = sorted(self.presets)
        picker = ttk.Combobox(box, values=values, state="readonly", width=38)
        picker.current(0)
        picker.pack(fill="x")
        ttk.Label(box, text="应用前将预览成员变动及交战风险。", style="Muted.TLabel").pack(anchor="w", pady=8)

        def apply():
            state = self.presets[picker.get()]
            window.destroy()
            try:
                locked = state.get("locked")
                if locked is not None and type(locked) is not bool:
                    raise ValueError("AI 退出限制设置无效。")
                operation = Operation("preset", state["leader"], title=state["title"],
                                      members=tuple(state["members"]), enabled=locked)
                self.submit(operation)
            except (KeyError, TypeError, ValueError) as error:
                self.status.set(f"预设格式有误。{error}")

        ttk.Button(box, text="预览并应用", command=apply, style="Accent.TButton").pack(anchor="e")
        window.grab_set()
