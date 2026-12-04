"""A Chinese faction workspace integrated with the desktop application."""

from dataclasses import asdict
import json
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from .country_editing import CountryEdit, autonomy_delta, checked_edit
from .factions import LABELS, Operation, Options, name, plan
from .model import DATA, atomic_json

ROLE_ORDER = {"领导国": 0, "成员": 1, "无阵营": 2}
COLUMNS = ("tag", "name", "group", "role", "government", "overlord", "war")
HEADINGS = ("代码", "国家", "阵营", "身份", "政体", "宗主国", "交战")


class FactionPanel:
    def __init__(self, app, colors):
        self.app = app
        self.tr = app.tr
        self.game = None
        self.snapshot = None
        self.aliases = {}
        self.ideologies, self.autonomy_levels = {}, {}
        self.catalog_ready = False
        self.sort_column = "tag"
        self.sort_descending = False
        self.options_path = DATA / "faction_options.json"
        self.presets_path = DATA / "faction_presets.json"
        self.options = Options()
        self.presets = {}
        self.window = window = tk.Toplevel(app.root)
        window.title(self.tr("Faction Manager | 阵营与国际组织管理器"))
        window.geometry(f"{min(1200, window.winfo_screenwidth() - 36)}x{min(780, window.winfo_screenheight() - 90)}")
        window.minsize(800, 620)
        window.config(background=colors["bg"])
        window.protocol("WM_DELETE_WINDOW", window.withdraw)
        self.status = app.display_text("从游戏前台按阵营快捷键连接。")
        self.search = tk.StringVar()
        self.picker = tk.StringVar()
        self.role_filter = tk.StringVar(value="全部身份")
        self.selection_info = app.display_text("等待游戏数据")
        self.data_label = app.display_text("未连接")
        self.group_labels = {}
        self.btn = {}
        self.load_settings()
        frame = ttk.Frame(window, padding=18)
        frame.pack(fill="both", expand=True)
        head = ttk.Frame(frame)
        head.pack(fill="x")
        ttk.Label(head, text=self.tr("阵营与国际组织管理器"), font=("Microsoft YaHei UI", -27, "bold")).pack(side="left")
        app.language_control(head)
        ttk.Button(head, text=self.tr("刷新游戏数据"), style="Accent.TButton", command=self.refresh).pack(side="right", padx=(0, 10))
        ttk.Label(frame, textvariable=self.data_label, style="Muted.TLabel").pack(fill="x", pady=(4, 9))

        search = ttk.Frame(frame)
        search.pack(fill="x")
        ttk.Label(search, text=self.tr("搜索国家或阵营")).pack(side="left", padx=(0, 8))
        ttk.Entry(search, textvariable=self.search).pack(side="left", fill="x", expand=True, padx=(0, 16))
        ttk.Label(search, text=self.tr("目标阵营")).pack(side="left", padx=(0, 8))
        self.faction_field = ttk.Combobox(search, textvariable=self.picker, state="readonly", width=25)
        self.faction_field.pack(side="right")
        self.faction_field.bind("<<ComboboxSelected>>", self.describe)

        filters = ttk.Frame(frame)
        filters.pack(fill="x", pady=(7, 0))
        ttk.Label(filters, text=self.tr("阵营身份")).pack(side="left", padx=(0, 8))
        roles = {self.tr(role): role for role in ("全部身份", *ROLE_ORDER)}
        self.role_box = role_box = ttk.Combobox(filters, values=tuple(roles), state="readonly", width=11)
        role_box.set(self.tr(self.role_filter.get()))
        role_box.pack(side="left")
        role_box.bind("<<ComboboxSelected>>", lambda _: self.choose_role(roles[role_box.get()]))
        self.btn["country"] = ttk.Button(filters, text=self.tr("编辑国家"), style="Accent.TButton", command=self.edit_country)
        self.btn["country"].pack(side="right")

        table = ttk.Frame(frame)
        table.pack(fill="both", expand=True, pady=(10, 3))
        self.tree = ttk.Treeview(table, columns=COLUMNS, show="headings",
                                 selectmode="browse", height=9)
        for column, size in zip(COLUMNS, (65, 165, 160, 120, 130, 85, 70)):
            self.tree.column(column, width=app.px(size), minwidth=app.px(44),
                             stretch=column in {"name", "group", "government"})
        self.update_headings()
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(table, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        horizontal.pack(side="bottom", fill="x")
        scroll.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.describe)
        self.search.trace_add("write", lambda *_: self.render_rows())
        selection_card = ttk.Frame(frame, style="Panel.TFrame", padding=(10, 5))
        selection_card.pack(fill="x", pady=4)
        ttk.Label(selection_card, textvariable=self.selection_info, style="CardMuted.TLabel",
                  wraplength=850).pack(fill="x")

        self.tabs = tabs = ttk.Notebook(frame)
        tabs.pack(fill="x", pady=(5, 0))
        toolbar = ttk.Frame(tabs, padding=(7, 7))
        rules = ttk.Frame(tabs, padding=(7, 7))
        tabs.add(toolbar, text=self.tr("阵营操作"))
        tabs.add(rules, text=self.tr("规则与预设"))
        actions = ("create", "rename", "lead", "add", "remove", "join", "leave", "transfer", "dissolve")
        for index, key in enumerate(actions):
            self.btn[key] = ttk.Button(toolbar, text=self.tr(LABELS[key]), command=lambda kind=key: self.action(kind))
            self.btn[key].grid(row=index // 5, column=index % 5, padx=(0, 7), pady=(0, 5), sticky="ew")
        for column in range(5):
            toolbar.columnconfigure(column, weight=1)
        self.btn["lock"] = ttk.Button(toolbar, text=self.tr("设置 AI 退出限制"), command=lambda: self.action("lock"))
        self.btn["lock"].grid(row=1, column=4, padx=(0, 7), pady=(0, 5), sticky="ew")

        preferences = ttk.Frame(rules)
        preferences.pack(fill="x", pady=(4, 5))
        self.checks = {}
        for index, (key, label) in enumerate((("free_create", "允许自由创建阵营"), ("free_join", "允许自由加入阵营"),
                                              ("free_exit", "允许自由退出阵营"), ("wartime_exit", "允许战争期间退出阵营"))):
            state = tk.BooleanVar(value=getattr(self.options, key))
            self.checks[key] = state
            ttk.Checkbutton(preferences, text=self.tr(label), variable=state, command=self.save_options).grid(
                row=index // 2, column=index % 2, sticky="w", padx=(0, 15))
        presets = ttk.Frame(rules)
        presets.pack(fill="x")
        ttk.Button(presets, text=self.tr("保存当前阵营为预设"), command=self.save_preset).pack(side="left", padx=(0, 7))
        ttk.Button(presets, text=self.tr("选择并应用预设"), command=self.choose_preset).pack(side="left")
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
            self.ideologies, self.autonomy_levels = {}, {}
            self.catalog_ready = False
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

    def view_state(self):
        return (self.snapshot, self.aliases, self.ideologies, self.autonomy_levels, self.catalog_ready,
                self.search.get(), self.role_filter.get(), self.sort_column, self.sort_descending,
                self.selected_country(), self.selected_faction(), self.status.raw,
                self.window.geometry(), self.tabs.index("current"))

    def restore_view(self, game, view, visible):
        (self.snapshot, self.aliases, self.ideologies, self.autonomy_levels, self.catalog_ready,
         query, role, self.sort_column, self.sort_descending, selected, target, status, geometry, active_tab) = view
        self.game = game
        self.window.geometry(geometry)
        self.search.set(query)
        self.choose_role(role)
        self.update_headings()
        self.render()
        for label, leader in self.group_labels.items():
            if leader == target:
                self.picker.set(label)
                break
        if selected and self.tree.exists(selected):
            self.tree.selection_set(selected)
            self.tree.see(selected)
        self.status.set(status)
        self.tabs.select(active_tab)
        self.describe()
        if not visible:
            self.window.withdraw()

    def choose_role(self, role):
        self.role_filter.set(role)
        self.role_box.set(self.tr(role))
        self.render_rows()

    def refresh(self):
        if self.game is None:
            self.status.set("请在游戏前台按阵营快捷键，建立本局连接。")
            return
        self.app.queue_faction(self, None)

    def finish(self, snapshot, status, aliases=None, catalog=None):
        if snapshot:
            self.snapshot = snapshot
        if aliases is not None:
            self.aliases = aliases
        if catalog is not None:
            self.ideologies, self.autonomy_levels = catalog
            self.catalog_ready = True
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
            rows = []
            for code, nation in self.snapshot.countries.items():
                group = self.snapshot.membership.get(code)
                aliases = self.aliases.get(code, "")
                label = nation.name
                if aliases and aliases != label and aliases not in label and not any("\u3400" <= char <= "\u9fff" for char in label):
                    label = f"{aliases} · {label}"
                role = "领导国" if group and group.leader == code else "成员" if group else "无阵营"
                if self.role_filter.get() not in {"全部身份", role}:
                    continue
                government = self.tr(self.ideologies.get(nation.government, nation.government)) or "—"
                overlord = nation.overlord or (self.tr("待核验") if nation.subject else "—")
                faction = group.name if group else "—"
                if query not in f"{code} {nation.name} {aliases} {faction} {government} {overlord} {role}".casefold():
                    continue
                values = (code, label, faction, self.tr(role) + (" · " + self.tr("玩家") if nation.player else ""),
                          government, overlord, self.tr("是" if nation.war else "否"))
                key = ROLE_ORDER[role] if self.sort_column == "role" else values[COLUMNS.index(self.sort_column)].casefold()
                rows.append((key, code, values))
            for _, code, values in sorted(rows, key=lambda row: (row[0], row[1]), reverse=self.sort_descending):
                self.tree.insert("", "end", iid=code, values=values)
            if self.tree.exists(old):
                self.tree.selection_set(old)
                self.tree.see(old)
        self.describe()

    def update_headings(self):
        for column, label in zip(COLUMNS, HEADINGS):
            indicator = (" ↓" if self.sort_descending else " ↑") if self.sort_column == column else ""
            self.tree.heading(column, text=self.tr(label) + indicator, anchor="w", command=lambda key=column: self.sort_by(key))

    def sort_by(self, column):
        self.sort_descending = not self.sort_descending if column == self.sort_column else False
        self.sort_column = column
        self.update_headings()
        self.render_rows()

    def describe(self, _=None):
        if not self.snapshot:
            self.selection_info.set("等待游戏数据")
        else:
            faction = self.snapshot.factions.get(self.selected_faction())
            country = self.selected_country()
            lines = []
            if country:
                selected = self.snapshot.membership.get(country)
                nation = self.snapshot.countries[country]
                allegiance = f" · 宗主国 {nation.overlord or '待核验'}" if nation.subject else " · 主权独立"
                lines.append(f"已选 {nation.name} ({country})" + (f" · {selected.name}" if selected else " · 无阵营") + allegiance)
            if faction:
                lines.append(f"目标 {faction.name} · 领导国 {faction.leader} · {len(faction.members)} 国")
                lines.append("AI 退出限制已启用" if faction.locked else "AI 退出限制关闭")
            self.selection_info.set("    ".join(lines) if lines else "选择一个国家或目标阵营。")
        self.enable_actions()

    def enable_actions(self):
        country, faction = self.selected_country(), self.selected_faction()
        for key, button in self.btn.items():
            enabled = bool(self.snapshot and (key != "lock" or self.snapshot.bridge))
            if key in {"country", "create", "lead", "add", "remove", "transfer"}:
                enabled = enabled and bool(country)
            if key in {"rename", "lead", "add", "remove", "transfer", "join", "dissolve", "lock"}:
                enabled = enabled and bool(faction)
            if key == "leave":
                enabled = enabled and self.snapshot.player in self.snapshot.membership
            button.state(["!disabled" if enabled else "disabled"])

    def edit_country(self):
        code = self.selected_country()
        if not self.snapshot or code not in self.snapshot.countries:
            return
        nation = self.snapshot.countries[code]
        dialog = tk.Toplevel(self.window)
        dialog.title(self.tr(f"编辑国家 · {nation.name} ({code})"))
        dialog.transient(self.window)
        dialog.resizable(False, False)
        dialog.grab_set()
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        form = ttk.Frame(dialog, padding=18)
        form.pack(fill="both", expand=True)
        form.columnconfigure(1, weight=1)
        ttk.Label(form, text=self.tr(f"{nation.name} ({code})"), font=self.app.face(23, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        choices = {f"{self.tr(label)} · {key}": key for key, label in self.ideologies.items() if key != nation.government}
        current = self.ideologies.get(nation.government, nation.government) or "待核验"
        unchanged = self.tr("保留当前政体")
        government = tk.StringVar(value=unchanged)
        ttk.Label(form, text=self.tr(f"政体 · {current}")).grid(row=1, column=0, sticky="w", padx=(0, 12))
        gov = ttk.Combobox(form, textvariable=government, values=(unchanged, *choices),
                           state="readonly" if nation.government and nation.elections is not None else "disabled", width=26)
        gov.grid(row=1, column=1, sticky="ew")
        delta = tk.StringVar()
        autonomy = f"{nation.autonomy:.1%}" if nation.autonomy is not None else "待核验"
        level = self.autonomy_levels.get(nation.autonomy_level, nation.autonomy_level) or "待核验"
        summary = f"宗主国 {nation.overlord or '待核验'} · {level} · 自治比例 {autonomy}" if nation.subject else "主权独立"
        ttk.Label(form, text=self.tr(summary)).grid(row=2, column=0, columnspan=2, sticky="w", pady=(12, 4))
        ttk.Label(form, text=self.tr("自治点数增减")).grid(row=3, column=0, sticky="w")
        entry_state = "normal" if nation.subject and nation.overlord and nation.autonomy is not None and nation.autonomy_level else "disabled"
        ttk.Entry(form, textvariable=delta, state=entry_state).grid(row=3, column=1, sticky="ew")
        title = tk.StringVar()
        ttk.Label(form, text=self.tr("自定义国名")).grid(row=4, column=0, sticky="w", pady=(10, 0))
        ttk.Entry(form, textvariable=title).grid(row=4, column=1, sticky="ew", pady=(10, 0))
        ttk.Label(form, text=self.tr("空项保留当前值。自定义国名使用独立国名 Mod，首次启用可能需要重开游戏。"),
                  wraplength=self.app.px(480), justify="left").grid(row=5, column=0, columnspan=2, sticky="w", pady=(10, 0))
        buttons = ttk.Frame(form)
        buttons.grid(row=6, column=0, columnspan=2, sticky="e", pady=(12, 0))

        def submit():
            try:
                edit = CountryEdit(nation, choices.get(government.get(), ""),
                                   autonomy_delta(delta.get()) if delta.get().strip() else 0,
                                   name(title.get()) if title.get().strip() else "")
                checked_edit(edit, nation, self.ideologies)
            except ValueError as error:
                messagebox.showerror(self.tr("请核对国家设置"), self.tr(str(error)), parent=dialog)
                return
            steps = []
            if edit.government:
                steps.append(f"政体 {current} → {self.ideologies[edit.government]}")
            if edit.autonomy_delta:
                steps.append(f"自治点数 {edit.autonomy_delta:+d}，接近边界时请核对游戏结果")
            if edit.display_name:
                steps.append(f"国名 → {edit.display_name}")
            if messagebox.askokcancel(self.tr("确认修改国家"), self.tr(f"{nation.name} ({code})\n" + "\n".join(steps)), parent=dialog):
                dialog.destroy()
                self.app.queue_faction(self, edit)

        ttk.Button(buttons, text=self.tr("取消"), command=dialog.destroy).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text=self.tr("应用修改"), style="Accent.TButton", command=submit).pack(side="left")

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
            title = simpledialog.askstring(self.tr(LABELS[kind]), self.tr("输入阵营名称（中文、日文或英文）"),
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
        if messagebox.askokcancel(self.tr("确认运行中修改"), self.tr(f"{preview.description}\n{identity}{extra}"),
                                 parent=self.window):
            self.app.queue_faction(self, (operation, self.options, preview))

    def save_preset(self):
        if not self.snapshot or not (target := self.snapshot.factions.get(self.selected_faction())):
            self.status.set("请先选择要保存的阵营。")
            return
        label = simpledialog.askstring(self.tr("保存阵营预设"), self.tr("预设名称"), initialvalue=target.name, parent=self.window)
        if not label or not label.strip():
            return
        label = label.strip()
        if label in self.presets and not messagebox.askyesno(self.tr("替换阵营预设"), self.tr(f"用当前阵营配置替换「{label}」？"),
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
        window.title(self.tr("应用阵营预设"))
        window.transient(self.window)
        window.resizable(False, False)
        box = ttk.Frame(window, padding=17)
        box.pack(fill="both", expand=True)
        values = sorted(self.presets)
        picker = ttk.Combobox(box, values=values, state="readonly", width=38)
        picker.current(0)
        picker.pack(fill="x")
        ttk.Label(box, text=self.tr("应用前将预览成员变动及交战风险。"), style="Muted.TLabel").pack(anchor="w", pady=8)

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

        ttk.Button(box, text=self.tr("预览并应用"), command=apply, style="Accent.TButton").pack(anchor="e")
        window.grab_set()
