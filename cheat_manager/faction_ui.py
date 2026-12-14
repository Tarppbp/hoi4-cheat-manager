"""A Chinese faction workspace integrated with the desktop application."""

from dataclasses import asdict, dataclass
import json
from unicodedata import normalize
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from .civil_war import CivilWar, checked_civil_war, parse_size
from .country_editing import CountryEdit, autonomy_delta, checked_edit
from .factions import LABELS, Operation, Options, name, plan
from .model import DATA, atomic_json
from .surrender import DEFAULT_SCORE_PERCENT, Surrender, SurrenderQuery, checked_surrender, parse_score_percent
from .target_tools import MAP_ACTIONS, TARGET_ACTIONS, MapChange, MapQuery, TargetCommand, checked_target, map_id
from .territory_ui import TerritoryPicker
from .ui_utils import watch_input

ROLE_ORDER = {"领导国": 0, "成员": 1, "无阵营": 2}
COLUMNS = ("tag", "name", "group", "role", "government", "overlord", "war")
HEADINGS = ("代码", "国家", "阵营", "身份", "政体", "宗主国", "交战")


@dataclass(frozen=True)
class CountryRow:
    values: tuple[str, ...]
    role: str
    search_text: str

    def sort_key(self, column):
        value = ROLE_ORDER[self.role] if column == "role" else self.values[COLUMNS.index(column)].casefold()
        return value, self.values[0]


class FactionPanel:
    def __init__(self, app, colors):
        self.app = app
        self.tr = app.tr
        self.game = None
        self.snapshot = None
        self.aliases = {}
        self.ideologies, self.autonomy_levels = {}, {}
        self.civil_ideologies = ()
        self.catalog_ready = False
        self.surrender_result = None
        self.surrender_dialog = None
        self.map_picker = None
        self.sort_column = "tag"
        self.sort_descending = False
        self.country_rows = {}
        self.country_order = []
        self.map_labels = ()
        self.options_path = DATA / "faction_options.json"
        self.presets_path = DATA / "faction_presets.json"
        self.options = Options()
        self.presets = {}
        self.window = window = tk.Toplevel(app.root)
        window.title(self.tr("Faction Manager | 阵营与国际组织管理器"))
        window.geometry(f"{min(app.px(1100), window.winfo_screenwidth() - 36)}x{min(app.px(760), window.winfo_screenheight() - 90)}")
        window.minsize(min(max(800, app.px(640)), window.winfo_screenwidth() - 36),
                       min(660, window.winfo_screenheight() - 90))
        window.config(background=colors["bg"])
        window.protocol("WM_DELETE_WINDOW", window.withdraw)
        self.status = app.display_text("进入游戏后，从主界面打开阵营管理。")
        self.search = tk.StringVar()
        self.picker = tk.StringVar()
        self.role_filter = tk.StringVar(value="全部身份")
        self.selection_info = tk.StringVar(value=self.tr("等待游戏数据"))
        self.data_label = app.display_text("未连接")
        self.group_labels = {}
        self.btn = {}
        self.load_settings()
        frame = ttk.Frame(window, padding=(14, 8))
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(5, weight=1)
        head = ttk.Frame(frame)
        head.grid(row=0, column=0, sticky="ew")
        heading = ttk.Label(head, text=self.tr("阵营管理器"), font=app.face(24, "bold"))
        heading.pack(side="left")
        self.compact_data = tk.StringVar(value=self.tr("阵营管理器"))
        compact_heading = ttk.Label(head, textvariable=self.compact_data, style="Toolbar.TLabel")
        app.language_control(head, caption=False)
        ttk.Button(head, text=self.tr("刷新游戏数据"), width=0, style="Accent.TButton", command=self.refresh).pack(side="right", padx=(0, 10))
        data_line = ttk.Label(frame, textvariable=self.data_label, style="Status.TLabel")
        data_line.grid(row=1, column=0, sticky="ew", pady=(2, 3))

        search = ttk.Frame(frame)
        search.grid(row=3, column=0, sticky="ew", pady=(4, 0))
        ttk.Label(search, text=self.tr("搜索国家或阵营"), style="Toolbar.TLabel").pack(side="left", padx=(0, 8))
        self.search_field = field = ttk.Entry(search, textvariable=self.search, width=9, style="Toolbar.TEntry")
        field.pack(side="left", fill="x", expand=True)
        field.bind("<Escape>", lambda _: self.clear_country_filters())
        field.bind("<Down>", self.focus_first_match)
        window.bind("<Control-f>", self.focus_search)
        self.reset_search = ttk.Button(search, text=self.tr("清除筛选"), command=self.clear_country_filters,
                                       width=0, style="Toolbar.TButton")
        self.reset_search.pack(side="left", padx=(5, 14))
        ttk.Label(search, text=self.tr("目标阵营"), style="Toolbar.TLabel").pack(side="left", padx=(0, 8))
        self.faction_field = ttk.Combobox(search, textvariable=self.picker, state="readonly", width=17,
                                          style="Toolbar.TCombobox")
        self.faction_field.pack(side="right")
        self.faction_field.bind("<<ComboboxSelected>>", self.describe)

        filters = ttk.Frame(frame)
        filters.grid(row=4, column=0, sticky="ew", pady=(4, 0))
        ttk.Label(filters, text=self.tr("阵营身份"), style="Toolbar.TLabel").pack(side="left", padx=(0, 8))
        roles = {self.tr(role): role for role in ("全部身份", *ROLE_ORDER)}
        self.role_box = role_box = ttk.Combobox(filters, values=tuple(roles), state="readonly", width=9,
                                                  style="Toolbar.TCombobox")
        role_box.set(self.tr(self.role_filter.get()))
        role_box.pack(side="left")
        role_box.bind("<<ComboboxSelected>>", lambda _: self.choose_role(roles[role_box.get()]))
        self.btn["country"] = ttk.Button(filters, text=self.tr("编辑国家"), width=0, style="Toolbar.Tint.TButton", command=self.edit_country)
        self.btn["country"].pack(side="right")
        self.btn["civil_war"] = ttk.Button(filters, text=self.tr("发起内战"), width=0, style="Toolbar.TButton", command=self.civil_war_dialog)
        self.btn["civil_war"].pack(side="right", padx=(0, 8))
        self.btn["surrender"] = ttk.Button(filters, text=self.tr("定向投降"), width=0, style="Toolbar.TButton", command=self.open_surrender)
        self.btn["surrender"].pack(side="right", padx=(0, 8))

        table = ttk.Frame(frame, style="Panel.TFrame", padding=5)
        table.grid(row=5, column=0, sticky="nsew", pady=(5, 1))
        self.tree = ttk.Treeview(table, columns=COLUMNS, show="headings",
                                 selectmode="browse", height=9, style="Preset.Treeview")
        widths = (68, 178, 150, 165, 150, 106, 88) if app.config.language == "en" else (65, 165, 160, 120, 130, 85, 70)
        for column, size in zip(COLUMNS, widths):
            self.tree.column(column, width=app.px(size), minwidth=app.px(min(88, size)),
                             stretch=column in {"name", "group", "government"})
        for column in COLUMNS:
            self.tree.heading(column, anchor="w", command=lambda key=column: self.sort_by(key))
        self.update_headings()
        self.reset_search.state(["disabled"])
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(table, orient="horizontal", command=self.tree.xview)
        def scroll_columns(first, last):
            horizontal.set(first, last)
            if float(first) > 0 or float(last) < 1:
                if not horizontal.winfo_manager():
                    horizontal.pack(side="bottom", fill="x", before=self.tree)
            else:
                horizontal.pack_forget()

        self.tree.configure(yscrollcommand=scroll.set, xscrollcommand=scroll_columns)
        scroll.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.empty_table = ttk.Label(table, style="CardMuted.TLabel", justify="center")
        self.tree.bind("<<TreeviewSelect>>", self.describe)
        watch_input(window, self.search, lambda *_: self.render_rows())
        selection_card = ttk.Frame(frame, style="Panel.TFrame", padding=(10, 5))
        selection_card.grid(row=6, column=0, sticky="ew", pady=4)
        self.surrender_result_button = ttk.Button(selection_card, text=self.tr("上次和谈结果"),
                                                  command=self.open_surrender_result)
        info = ttk.Label(selection_card, textvariable=self.selection_info, style="CardMuted.TLabel", width=1)
        info.pack(side="left", fill="x", expand=True)
        info.bind("<Configure>", lambda event: info.configure(wraplength=max(200, event.width - 4)))

        self.tabs = tabs = ttk.Notebook(frame)
        tabs.grid(row=2, column=0, sticky="ew", pady=(5, 0))
        toolbar = ttk.Frame(tabs, padding=(4, 3))
        rules = ttk.Frame(tabs, padding=(4, 3))
        tabs.add(toolbar, text=self.tr("阵营操作"))
        tabs.add(rules, text=self.tr("规则与预设"))
        self.tool_pages = {name: ttk.Frame(tabs, padding=8) for name in ("territory", "target")}
        tabs.add(self.tool_pages["territory"], text=self.tr("领土与控制"))
        tabs.add(self.tool_pages["target"], text=self.tr("指定目标指令"))
        self.build_territory(self.tool_pages["territory"])
        self.build_target_commands(self.tool_pages["target"])
        actions = {"create": "新建", "rename": "更名所选阵营", "lead": "指定领导国"}
        for key, label in actions.items():
            self.btn[key] = ttk.Button(toolbar, text=self.tr(label), width=0, style="Toolbar.TButton",
                                       command=lambda kind=key: self.action(kind))
            self.btn[key].pack(side="left", padx=(0, 6))
        self.menu_actions = {}
        for label, items in (("成员管理", (("add", "添加成员"), ("remove", "移除成员"), ("transfer", "转移成员"))),
                             ("玩家", (("join", "玩家加入"), ("leave", "玩家退出"))),
                             ("更多", (("lock", "AI 退出规则"), ("dissolve", "解散阵营")))):
            menu = app.menu_button(toolbar, label, side="left")
            for index, (key, caption) in enumerate(items):
                menu.add_command(label=self.tr(caption), command=lambda kind=key: self.action(kind))
                self.menu_actions[key] = (menu, index)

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
        footer = ttk.Label(frame, textvariable=self.status, style="Status.TLabel", wraplength=750)
        footer.grid(row=7, column=0, sticky="ew", pady=(8, 0))
        def fit_workspace(event):
            footer.configure(wraplength=max(380, event.width - 30))
            short = event.height < app.px(510)
            if short and heading.winfo_manager():
                heading.pack_forget()
                compact_heading.pack(side="left")
                data_line.grid_remove()
            elif not short and compact_heading.winfo_manager():
                compact_heading.pack_forget()
                heading.pack(side="left")
                data_line.grid()
            brief = event.width < app.px(760)
            labels = {"lead": "领导国", "rename": "改名", "surrender": "投降", "civil_war": "内战"}
            for key, label in labels.items():
                full = actions.get(key, "定向投降" if key == "surrender" else "发起内战")
                value = self.tr(label if brief else full)
                if value != self.btn[key].cget("text"):
                    self.btn[key].configure(text=value)

        frame.bind("<Configure>", fit_workspace)
        country_workspace = (search, filters, table, selection_card)

        def layout_tabs(_=None):
            selected = tabs.select()
            if selected:
                page = tabs.nametowidget(selected)
                territory = page is self.tool_pages["territory"]
                for section in country_workspace:
                    if territory:
                        section.grid_remove()
                    else:
                        section.grid()
                tabs.configure(height=0 if territory else page.winfo_reqheight())

        tabs.bind("<<NotebookTabChanged>>", layout_tabs)
        for page in (toolbar, rules, *self.tool_pages.values()):
            page.bind("<Configure>", layout_tabs, add="+")
        self.render_rows()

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
            self.civil_ideologies = ()
            self.catalog_ready = False
            self.surrender_result = None
            self.surrender_result_button.pack_forget()
            if self.surrender_dialog and self.surrender_dialog.winfo_exists():
                self.surrender_dialog.destroy()
            if self.map_picker and self.map_picker.window.winfo_exists():
                self.map_picker.window.destroy()
            self.map_recipient.set("")
            self.map_number.set("")
            self.map_result.set("")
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
        return (self.snapshot, self.aliases, self.ideologies, self.autonomy_levels, self.civil_ideologies, self.catalog_ready,
                self.search.get(), self.role_filter.get(), self.sort_column, self.sort_descending,
                self.selected_country(), self.selected_faction(), self.status.raw,
                self.window.geometry(), self.tabs.index("current"))

    def restore_view(self, game, view, visible):
        (self.snapshot, self.aliases, self.ideologies, self.autonomy_levels, self.civil_ideologies, self.catalog_ready,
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
        if selected and selected in self.tree.get_children():
            self.tree.selection_set(selected)
            self.tree.see(selected)
        self.status.set(status)
        self.tabs.select(active_tab)
        self.describe()
        if not visible:
            self.window.withdraw()

    def focus_search(self, _):
        if self.search_field.winfo_ismapped() and not self.window.grab_current():
            self.search_field.focus_set()
            self.search_field.select_range(0, "end")
            return "break"

    def focus_first_match(self, _):
        matches = self.tree.get_children()
        if matches:
            code = matches[0]
            self.tree.focus_set()
            self.tree.selection_set(code)
            self.tree.focus(code)
            self.tree.see(code)
        return "break"

    def clear_country_filters(self):
        self.role_filter.set("全部身份")
        self.role_box.set(self.tr("全部身份"))
        self.search.set("")

    def choose_role(self, role):
        self.role_filter.set(role)
        self.role_box.set(self.tr(role))
        self.render_rows()

    def refresh(self):
        if self.game is None:
            self.status.set("请进入本地单人游戏，再从主界面重新打开阵营管理。")
            return
        self.app.queue_faction(self, None)

    def finish(self, snapshot, status, aliases=None, catalog=None):
        if snapshot:
            self.snapshot = snapshot
        if aliases is not None:
            self.aliases = aliases
        if catalog is not None:
            self.ideologies, self.autonomy_levels, self.civil_ideologies = catalog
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
            self.compact_data.set(self.tr("{0} 国 · {1} 阵营 · {2}").format(
                len(self.snapshot.countries), len(ordered), self.snapshot.player))
            self.data_label.set(f"{len(self.snapshot.countries)} 个国家  ·  {len(ordered)} 个阵营  ·  "
                                f"玩家 {self.snapshot.player}  ·  {rules}")
        else:
            self.compact_data.set(self.tr("阵营管理器"))
        keys = tuple(self.group_labels)
        placeholder = self.tr("选择目标阵营")
        self.faction_field["values"] = (placeholder, *keys)
        self.faction_field.state(["!disabled" if keys else "disabled"])
        self.picker.set(next((label for label, code in self.group_labels.items() if code == previous), placeholder))
        labels = tuple(sorted(self.country_label(nation) for nation in self.snapshot.countries.values())) if self.snapshot else ()
        for picker in (self.target_country, self.target_opponent):
            picker.configure(values=labels)
        self.map_labels = tuple(sorted(self.map_country_label(nation)
                                       for nation in self.snapshot.countries.values())) if self.snapshot else ()
        self.filter_map_countries()
        self.rebuild_countries()

    @staticmethod
    def country_label(nation):
        return f"{nation.name} ({nation.tag})"

    def resolve_country(self, value):
        value = value.strip().casefold()
        if not self.snapshot:
            raise ValueError("请先刷新游戏数据。")
        matches = [nation for nation in self.snapshot.countries.values()
                   if value in (nation.tag.casefold(), nation.name.casefold(), self.country_label(nation).casefold())]
        if len(matches) != 1:
            raise ValueError("请选择唯一国家，或输入国家 TAG。")
        return matches[0]

    def build_territory(self, page):
        page.columnconfigure(1, weight=1)
        page.columnconfigure(2, weight=1)
        choices = {self.tr(label): key for key, label in MAP_ACTIONS.items()}
        self.map_kind = "owner"
        self.map_request = self.map_preview = None
        self.map_number, self.map_country = tk.StringVar(), tk.StringVar()
        self.map_place = self.app.display_text()
        self.map_details = self.app.display_text("选择地点及接收国，再读取当前归属与控制权。")
        self.map_result = self.app.display_text()
        ttk.Label(page, text=self.tr("操作")).grid(row=0, column=0, sticky="w")
        ttk.Label(page, text=self.tr("接收国")).grid(row=0, column=2, columnspan=2, sticky="w", padx=(10, 0))
        self.map_mode = mode = ttk.Combobox(page, values=tuple(choices), state="readonly", width=20)
        mode.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        mode.current(0)
        ttk.Button(page, text=self.tr("搜索地图"), command=self.open_map_picker).grid(row=1, column=1, sticky="w")
        self.map_recipient = ttk.Combobox(page, textvariable=self.map_country, width=18,
                                         postcommand=self.filter_map_countries)
        self.map_recipient.grid(row=1, column=2, columnspan=2, sticky="ew", padx=(10, 0))
        id_row = ttk.Frame(page)
        id_row.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(6, 0))
        id_title = ttk.Label(id_row, text=self.tr("州 ID"))
        id_title.pack(side="left", padx=(0, 6))
        self.map_id_entry = ttk.Entry(id_row, textvariable=self.map_number, width=8)
        self.map_id_entry.pack(side="left")
        ttk.Label(id_row, textvariable=self.map_place, style="Muted.TLabel", wraplength=400).pack(
            side="left", fill="x", expand=True, padx=8)
        ttk.Button(id_row, text=self.tr("读取并预览"), command=self.preview_map).pack(side="right")
        card = ttk.Frame(page, style="Panel.TFrame", padding=(10, 6))
        card.grid(row=3, column=0, columnspan=4, sticky="ew", pady=(7, 0))
        self.map_confirm = ttk.Button(card, text=self.tr("确认执行"),
                                      command=self.confirm_map, state="disabled")
        self.map_confirm.pack(side="right", padx=(6, 0))
        self.map_detail_label = ttk.Label(card, textvariable=self.map_details, style="Card.TLabel", justify="left")
        self.map_detail_label.pack(side="left", fill="x", expand=True)
        card.bind("<Configure>", lambda _: self.wrap_map_details())
        self.map_result_label = ttk.Label(page, textvariable=self.map_result, justify="left")
        page.bind("<Configure>", lambda event: self.map_result_label.configure(wraplength=max(240, event.width - 20)))
        self.map_result_label.grid(row=4, column=0, columnspan=4, sticky="ew", pady=(4, 0))
        self.map_result_label.grid_remove()

        def change_mode(_):
            self.map_kind = choices[mode.get()]
            id_title.configure(text=self.tr("州 ID" if self.map_kind == "owner" else "省份 ID"))
            self.map_number.set("")

        def edit_number(*_):
            self.map_place.set("")
            self.invalidate_map_preview()

        def edit_country(*_):
            self.filter_map_countries()
            self.invalidate_map_preview()

        mode.bind("<<ComboboxSelected>>", change_mode)
        watch_input(self.window, self.map_number, edit_number)
        watch_input(self.window, self.map_country, edit_country)

    def filter_map_countries(self):
        query = self.map_country.get().strip().casefold()
        labels = self.map_labels
        if query and not any(query == label.casefold() for label in labels):
            labels = [label for label in labels if query in label.casefold()]
        self.map_recipient.configure(values=labels)

    def map_country_label(self, nation):
        alias = self.aliases.get(nation.tag, "")
        label = self.country_label(nation)
        return f"{alias} · {label}" if alias and alias not in nation.name else label

    def open_map_picker(self):
        if self.map_picker and self.map_picker.window.winfo_exists():
            self.map_picker.window.lift()
            return
        kind = self.map_kind

        def choose(number, name):
            if kind == self.map_kind:
                self.map_number.set(str(number))
                self.map_place.set(name)
                self.map_id_entry.focus_set()

        self.map_picker = TerritoryPicker(self, kind, choose)
        self.app.load_territory_catalog(self.map_picker)

    def invalidate_map_preview(self):
        self.map_request = self.map_preview = None
        self.map_details.set("选择地点及接收国，再读取当前归属与控制权。")
        self.map_confirm.configure(state="disabled", style="TButton")
        if not self.map_confirm.winfo_manager():
            self.map_confirm.pack(side="right", padx=(6, 0), before=self.map_detail_label)
        self.wrap_map_details()
        self.map_result_label.grid_remove()

    def wrap_map_details(self):
        available = self.map_detail_label.master.winfo_width() - 30
        if self.map_confirm.winfo_manager():
            available -= self.map_confirm.winfo_reqwidth()
        self.map_detail_label.configure(wraplength=max(180, available))

    def preview_map(self):
        self.invalidate_map_preview()
        try:
            value = self.map_country.get().strip().casefold()
            countries = [item for item in self.snapshot.countries.values() if value and value in
                         (self.map_country_label(item).casefold(), self.aliases.get(item.tag, "").casefold())
                         ] if self.snapshot else []
            country = countries[0] if len(countries) == 1 else self.resolve_country(self.map_country.get())
            query = MapQuery(self.map_kind, map_id(self.map_number.get()),
                             country)
        except ValueError as error:
            self.status.set(str(error))
            return
        if self.app.queue_faction(self, query):
            self.map_request = query
            self.map_details.set("正在读取当前归属与控制权…")

    def map_name(self, code):
        nation = self.snapshot.countries.get(code) if self.snapshot else None
        return self.map_country_label(nation) if nation else code

    def map_title(self, preview):
        state = self.tr("州 ID {0}").format(preview.state_id)
        fields = [self.tr(MAP_ACTIONS[preview.query.kind]), f"{preview.name} ({state})"]
        if preview.query.kind == "control":
            fields.append(self.tr("省份 ID {0}").format(preview.query.number))
        return "  ·  ".join(fields)

    def show_map_preview(self, preview):
        query = preview.query
        if query is not self.map_request:
            return
        self.map_request = None
        lines = [self.map_title(preview),
                 self.tr("州归属 {0}   ｜   控制方 {1}").format(self.map_name(preview.owner), self.map_name(preview.controller)),
                 self.tr("计划变更 {0} → {1}").format(self.map_name(preview.current), self.map_country_label(query.recipient))]
        if preview.current == query.recipient.tag:
            self.status.set("所选国家已经拥有这一归属或控制权。")
        else:
            self.map_preview = preview
            self.map_confirm.configure(state="normal", style="Accent.TButton")
        self.map_details.set("\n".join(lines))

    def map_failed(self, request, message):
        if request is self.map_request:
            self.invalidate_map_preview()
            self.map_details.set(message)

    def confirm_map(self):
        if self.map_preview and self.app.queue_faction(self, MapChange(self.map_preview)):
            self.invalidate_map_preview()
            self.map_details.set("正在核对变更结果…")

    def show_map_result(self, report):
        self.invalidate_map_preview()
        self.map_confirm.pack_forget()
        self.wrap_map_details()
        observed = self.map_name(report.after.current) if report.after else self.tr("未读取")
        if report.status == "已确认":
            comparison = self.tr("改前 {0} → 改后 {1}")
        elif report.status == "待核验":
            comparison = self.tr("改前 {0} → 执行后读数 {1}")
        else:
            comparison = self.tr("预览时 {0}   ｜   最新读数 {1}")
        self.map_details.set(f"{self.tr(report.status)}  ·  {self.map_title(report.before)}\n"
                             + comparison.format(self.map_name(report.before.current), observed))
        self.map_result.set(self.tr("接收国 {0}").format(self.map_country_label(report.before.query.recipient)))
        self.map_result_label.grid()

    def build_target_commands(self, page):
        page.columnconfigure(1, weight=1)
        page.columnconfigure(3, weight=1)
        labels = {self.tr(label): key for key, label in TARGET_ACTIONS.items()}
        mode = ttk.Combobox(page, values=tuple(labels), state="readonly", width=24)
        mode.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 5))
        mode.current(0)
        first_label = ttk.Label(page, text=self.tr("目标国家"))
        first_label.grid(row=1, column=0, sticky="w")
        self.target_country = ttk.Combobox(page, width=17)
        self.target_country.grid(row=1, column=1, sticky="ew", padx=(6, 9))
        second_label = ttk.Label(page)
        second_label.grid(row=1, column=2, sticky="w")
        self.target_opponent = ttk.Combobox(page, width=16)
        self.target_opponent.grid(row=1, column=3, sticky="ew", padx=(6, 0))
        id_field = ttk.Entry(page, width=28)
        id_field.grid(row=1, column=3, sticky="ew", padx=(6, 0))

        def show_fields(_=None):
            action = labels[mode.get()]
            if action == "finish_decision":
                first_label.configure(text=self.tr("当前玩家国"))
                first_label.grid()
                self.target_country.grid_remove()
            else:
                first_label.configure(text=self.tr("目标国家"))
                self.target_country.grid()
            self.target_opponent.grid_remove()
            id_field.grid_remove()
            second_label.grid_remove()
            if action == "whitepeace":
                second_label.configure(text=self.tr("交战对手"))
                second_label.grid()
                self.target_opponent.grid()
            elif action != "debug_force_capitulate":
                second_label.configure(text=self.tr("决议 ID" if action == "finish_decision" else "理念 ID"))
                second_label.grid()
                id_field.grid()

        def submit():
            code = labels[mode.get()]
            try:
                if not self.snapshot:
                    raise ValueError("请先刷新游戏数据。")
                country = (self.snapshot.countries.get(self.snapshot.player) if code == "finish_decision"
                           else self.resolve_country(self.target_country.get()))
                opponent = self.resolve_country(self.target_opponent.get()) if code == "whitepeace" else None
                script_id = id_field.get().strip() if code in {"finish_decision", "add_ideas", "remove_ideas"} else ""
                request = TargetCommand(code, country, opponent, script_id)
                checked_target(request, self.snapshot)
            except ValueError as error:
                self.status.set(str(error))
                return
            details = [self.tr(TARGET_ACTIONS[code]), self.country_label(country)]
            if opponent:
                details[-1] += " ↔ " + self.country_label(opponent)
            if script_id:
                details.append(script_id)
            if code == "debug_force_capitulate":
                details.append(self.tr("游戏在下一次每日结算时处理。"))
            if messagebox.askokcancel(self.tr("确认运行中修改"), "\n".join(details), default=messagebox.CANCEL, parent=self.window):
                self.app.queue_faction(self, request)

        mode.bind("<<ComboboxSelected>>", show_fields)
        ttk.Button(page, text=self.tr("确认所选操作"), style="Accent.TButton", command=submit).grid(
            row=1, column=4, padx=(8, 0))
        show_fields()

    def country_row(self, nation):
        code = nation.tag
        group = self.snapshot.membership.get(code)
        alias = self.aliases.get(code, "")
        label = nation.name
        if alias and alias not in label and not any("\u3400" <= char <= "\u9fff" for char in label):
            label = f"{alias} · {label}"
        role = ("领导国" if group.leader == code else "成员") if group else "无阵营"
        government = self.tr(self.ideologies.get(nation.government, nation.government)) or "—"
        overlord = nation.overlord or (self.tr("待核验") if nation.subject else "—")
        faction = group.name if group else "—"
        title = self.tr(role) + (" · " + self.tr("玩家") if nation.player else "")
        war = self.tr("内战" if nation.civil_war else "是" if nation.war else "否")
        values = (code, label, faction, title, government, overlord, war)
        labels = " ".join((code, nation.name, alias, faction, government, overlord, role, title))
        search_text = normalize("NFKC", labels).casefold()
        return CountryRow(values, role, search_text)

    def rebuild_countries(self):
        # Only a new snapshot or language change needs to rebuild translated cells.
        countries = self.snapshot.countries if self.snapshot else {}
        removed = self.country_rows.keys() - countries.keys()
        if removed:
            self.tree.delete(*removed)
        rows = {}
        for code, nation in countries.items():
            row = self.country_row(nation)
            rows[code] = row
            if code not in self.country_rows:
                self.tree.insert("", "end", iid=code, values=row.values)
            elif row != self.country_rows[code]:
                self.tree.item(code, values=row.values)
        self.country_rows = rows
        self.sort_rows()

    def sort_rows(self):
        self.country_order = sorted(self.country_rows,
                                    key=lambda code: self.country_rows[code].sort_key(self.sort_column),
                                    reverse=self.sort_descending)
        self.render_rows()

    def render_rows(self):
        selected = self.selected_country()
        query = normalize("NFKC", self.search.get()).strip().casefold()
        role = self.role_filter.get()
        visible = [code for code in self.country_order
                   if (role == "全部身份" or self.country_rows[code].role == role)
                   and query in self.country_rows[code].search_text]
        # Detached Treeview items still exist. Never allow a hidden row to remain a target.
        if selected and selected not in visible:
            self.tree.selection_remove(selected)
            self.tree.focus("")
        self.tree.set_children("", *visible)
        if visible:
            self.empty_table.place_forget()
        else:
            hint = "没有匹配的国家，请重置筛选。" if self.snapshot else "请先刷新游戏数据，读取本局国家和阵营。"
            self.empty_table.configure(text=self.tr(hint))
            self.empty_table.place(relx=.5, rely=.62, anchor="center")
        if selected in visible:
            self.tree.see(selected)
        else:
            self.tree.yview_moveto(0)
        self.reset_search.state(["!disabled" if query or role != "全部身份" else "disabled"])
        self.describe()

    def update_headings(self):
        for column, label in zip(COLUMNS, HEADINGS):
            indicator = (" ↓" if self.sort_descending else " ↑") if self.sort_column == column else ""
            self.tree.heading(column, text=self.tr(label) + indicator)

    def sort_by(self, column):
        self.sort_descending = not self.sort_descending if column == self.sort_column else False
        self.sort_column = column
        self.update_headings()
        self.sort_rows()

    def describe(self, _=None):
        if not self.snapshot:
            self.selection_info.set(self.tr("等待游戏数据"))
        else:
            faction = self.snapshot.factions.get(self.selected_faction())
            country = self.selected_country()
            lines = []
            if country:
                selected = self.snapshot.membership.get(country)
                nation = self.snapshot.countries[country]
                allegiance = (self.tr("宗主国 {0}").format(nation.overlord or self.tr("待核验"))
                              if nation.subject else self.tr("主权独立"))
                lines.append(" · ".join((self.tr("已选 {0}").format(f"{nation.name} ({country})"),
                                         selected.name if selected else self.tr("无阵营"), allegiance)))
            if faction:
                target = self.tr("目标 {0} · 领导国 {1} · {2} 国").format(
                    faction.name, faction.leader, len(faction.members))
                lines.append(target + " · " + self.tr("AI 退出限制已启用" if faction.locked else "AI 退出限制关闭"))
            self.selection_info.set("\n".join(lines) if lines else self.tr("选择一个国家或目标阵营。"))
        self.enable_actions()

    def enable_actions(self):
        country, faction = self.selected_country(), self.selected_faction()
        for key in (*self.btn, *self.menu_actions):
            enabled = bool(self.snapshot and (key != "lock" or self.snapshot.bridge))
            if key in {"country", "create", "lead", "add", "remove", "transfer"}:
                enabled = enabled and bool(country)
            if key in {"lead", "add", "remove", "transfer", "join", "dissolve", "lock"}:
                enabled = enabled and bool(faction)
            if key == "rename":
                enabled = enabled and country in self.snapshot.membership
            if key == "civil_war":
                nation = self.snapshot.countries.get(country) if enabled else None
                enabled = bool(nation and nation.government and not nation.civil_war and self.civil_ideologies)
            if key == "surrender":
                enabled = enabled and country in self.snapshot.countries and self.snapshot.countries[country].war
            if key == "leave":
                enabled = enabled and self.snapshot.player in self.snapshot.membership
            if key in self.menu_actions:
                menu, position = self.menu_actions[key]
                menu.entryconfigure(position, state="normal" if enabled else "disabled")
            else:
                self.btn[key].state(["!disabled" if enabled else "disabled"])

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
            if messagebox.askokcancel(self.tr("确认修改国家"), self.tr(f"{nation.name} ({code})\n" + "\n".join(steps)), default=messagebox.CANCEL, parent=dialog):
                dialog.destroy()
                self.app.queue_faction(self, edit)

        ttk.Button(buttons, text=self.tr("取消"), command=dialog.destroy).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text=self.tr("应用修改"), style="Accent.TButton", command=submit).pack(side="left")

    def civil_war_dialog(self):
        nation = self.snapshot.countries.get(self.selected_country()) if self.snapshot else None
        if not nation or nation.civil_war or not self.civil_ideologies:
            self.status.set("请选择政体已读到且当前没有内战的国家。")
            return
        dialog = tk.Toplevel(self.window)
        dialog.title(self.tr("发起内战"))
        dialog.transient(self.window)
        dialog.resizable(False, False)
        dialog.grab_set()
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        form = ttk.Frame(dialog, padding=18)
        form.pack(fill="both", expand=True)
        target = f"{nation.name} ({nation.tag})"
        ttk.Label(form, text=target, font=self.app.face(23, "bold")).pack(anchor="w", pady=(0, 8))
        government = self.ideologies.get(nation.government, nation.government)
        ttk.Label(form, text=self.tr(f"当前政体：{government}")).pack(anchor="w", pady=(0, 8))
        ttk.Label(form, text=self.tr("叛军意识形态")).pack(anchor="w")
        choices = {choice.label(self.app.config.language): choice for choice in self.civil_ideologies}
        picker = ttk.Combobox(form, state="readonly", values=tuple(choices), width=39)
        picker.pack(fill="x", pady=(3, 8))
        ttk.Label(form, text=self.tr("叛军规模（%）")).pack(anchor="w")
        size = tk.StringVar(value="50")
        ttk.Spinbox(form, textvariable=size, from_=1, to=99, width=8).pack(anchor="w", pady=(3, 8))
        note = "游戏会划分领土和兵力。开战后可通过重载之前的存档恢复。"
        ttk.Label(form, text=self.tr(note), wraplength=self.app.px(480), justify="left").pack(anchor="w")
        buttons = ttk.Frame(form)
        buttons.pack(anchor="e", pady=(12, 0))

        def submit():
            choice = choices.get(picker.get())
            if choice is None:
                messagebox.showerror(self.tr("发起内战"), self.tr("请选择叛军意识形态。"), parent=dialog)
                return
            try:
                request = CivilWar(nation, choice, parse_size(size.get()))
                checked_civil_war(request, nation, self.civil_ideologies)
            except ValueError as error:
                messagebox.showerror(self.tr("发起内战"), self.tr(str(error)), parent=dialog)
                return
            preview = self.tr(f"将在 {target} 发起内战。\n叛军意识形态：{picker.get()}\n叛军规模：{request.size}%")
            if messagebox.askokcancel(self.tr("确认发起内战"), preview, default=messagebox.CANCEL, parent=dialog):
                dialog.destroy()
                self.app.queue_faction(self, request)

        ttk.Button(buttons, text=self.tr("取消"), command=dialog.destroy).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text=self.tr("发起内战"), style="Accent.TButton", command=submit).pack(side="left")
        picker.focus_set()

    def open_surrender(self):
        country = self.selected_country()
        if self.snapshot and (nation := self.snapshot.countries.get(country)) and nation.war:
            self.app.queue_faction(self, SurrenderQuery(country))

    def show_surrender_result(self, report):
        self.surrender_result = report
        self.surrender_result_button.pack(side="right", padx=(8, 0))
        if self.window.state() != "withdrawn":
            self.open_surrender_result()

    def open_surrender_result(self):
        report = self.surrender_result
        if report is None:
            return
        if self.surrender_dialog and self.surrender_dialog.winfo_exists():
            self.surrender_dialog.destroy()
        self.surrender_dialog = dialog = tk.Toplevel(self.window)
        dialog.title(self.tr("上次和谈结果"))
        dialog.transient(self.window)
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        frame = ttk.Frame(dialog, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=self.tr(report.status), font=self.app.face(26, "bold")).pack(anchor="w", pady=(0, 10))
        card = ttk.Frame(frame, style="Panel.TFrame", padding=12)
        card.pack(fill="x")
        request = report.request
        points = (f"{report.score:,}" if report.score is not None else
                  self.tr("白和平 · 不适用" if request.score_percent == 0 else "未返回"))
        for index, (title, value) in enumerate((
            ("投降国", self.map_country_label(request.loser)),
            ("接收国", self.map_country_label(request.winner)),
            ("请求和谈点数比例", f"{request.score_percent}%"),
            ("游戏返回的和谈总点数", points),
        )):
            ttk.Label(card, text=self.tr(title), style="CardMuted.TLabel").grid(
                row=index, column=0, sticky="w", padx=(0, 14), pady=3)
            ttk.Label(card, text=value, style="Card.TLabel", wraplength=300, justify="left").grid(
                row=index, column=1, sticky="w", pady=3)
        ttk.Label(frame, text=self.tr(report.message), wraplength=520, justify="left").pack(fill="x", pady=10)
        ttk.Button(frame, text=self.tr("关闭"), style="Accent.TButton", command=dialog.destroy).pack(anchor="e")

    def show_surrender(self, snapshot, state):
        loser = snapshot.countries.get(state.loser)
        if not loser or state.capitulated:
            self.status.set("目标国已不存在或已投降，请核对本局战争状态。")
            return
        if state.in_conference:
            self.status.set("目标国已在和平会议中。")
            return
        enemies = [snapshot.countries[code] for code in state.enemies if code in snapshot.countries]
        choices = {self.map_country_label(country): country for country in sorted(enemies, key=lambda row: (row.name, row.tag))}
        if not choices:
            self.status.set("所选国家没有可接收投降的交战对手。")
            return
        dialog = tk.Toplevel(self.window)
        dialog.title(self.tr("定向投降"))
        dialog.transient(self.window)
        dialog.resizable(False, False)
        dialog.grab_set()
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        form = ttk.Frame(dialog, padding=18)
        form.pack(fill="both", expand=True)
        title = self.map_country_label(loser)
        ttk.Label(form, text=self.tr("定向投降"), font=self.app.face(26, "bold")).pack(anchor="w", pady=(0, 10))
        sides = ttk.Frame(form, style="Panel.TFrame", padding=12)
        sides.pack(fill="x", pady=(0, 10))
        sides.columnconfigure((0, 1), weight=1, uniform="side")
        ttk.Label(sides, text=self.tr("投降国"), style="CardMuted.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(sides, text=self.tr("接收国（当前交战对手）"), style="CardMuted.TLabel").grid(row=0, column=1, sticky="w")
        ttk.Label(sides, text=title, style="Card.TLabel", wraplength=260, justify="left").grid(
            row=1, column=0, padx=(0, 10), sticky="w")
        picker = ttk.Combobox(sides, state="readonly", width=18, values=tuple(choices))
        picker.grid(row=1, column=1, sticky="ew")
        progress = f"{state.progress:.1%}" if state.progress is not None else self.tr("未知")
        ttk.Label(sides, text=self.tr("当前投降进度 {0}").format(progress), style="CardMuted.TLabel").grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))
        if state.progress is not None:
            ttk.Progressbar(sides, maximum=100, value=float(state.progress * 100)).grid(
                row=3, column=0, columnspan=2, sticky="ew", pady=(3, 0))
        if len(choices) == 1:
            picker.current(0)
        amount = ttk.Frame(form)
        amount.pack(fill="x")
        ttk.Label(amount, text=self.tr("胜方和谈点数比例（%）")).pack(side="left", padx=(0, 8))
        score_percent = tk.StringVar(value=str(DEFAULT_SCORE_PERCENT))
        ttk.Spinbox(amount, textvariable=score_percent, from_=0, to=100, width=5).pack(side="left")
        note = self.app.display_text()
        ttk.Label(form, textvariable=note, wraplength=520, justify="left").pack(anchor="w", pady=(6, 0))

        def describe_share(*_):
            note.set("点数比例为 0%，游戏将执行白和平。" if score_percent.get().strip() == "0" else
                     "按游戏计算的和谈点数分配给胜方。100% 为全额，0% 为白和平。")

        watch_input(dialog, score_percent, describe_share)
        describe_share()
        buttons = ttk.Frame(form)
        buttons.pack(anchor="e", pady=(12, 0))

        def submit():
            winner = choices.get(picker.get())
            if winner is None:
                messagebox.showerror(self.tr("定向投降"), self.tr("请选择接收投降的国家。"), parent=dialog)
                return
            try:
                request = Surrender(loser, winner, parse_score_percent(score_percent.get()))
                checked_surrender(request, state, snapshot.countries)
            except ValueError as error:
                messagebox.showerror(self.tr("定向投降"), self.tr(str(error)), parent=dialog)
                return
            lines = [f"{title} 向 {picker.get()} 投降。", f"胜方和谈点数比例：{request.score_percent}%"]
            lines.append("点数比例为 0%，游戏将执行白和平。" if request.score_percent == 0 else
                         "游戏将尝试开启有限和平会议，可能纳入双方的附属国。")
            if loser.player:
                lines.append("投降国是当前玩家国。此次操作可能结束当前战役。")
            if messagebox.askokcancel(self.tr("确认定向投降"), self.tr("\n".join(lines)), default=messagebox.CANCEL, parent=dialog):
                dialog.destroy()
                self.app.queue_faction(self, request)

        ttk.Button(buttons, text=self.tr("取消"), command=dialog.destroy).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text=self.tr("提交投降"), style="Accent.TButton", command=submit).pack(side="left")
        picker.focus_set()

    def action(self, kind):
        if self.snapshot is None:
            return
        country, leader, title, setting = self.selected_country(), self.selected_faction(), "", False
        if kind in {"join", "leave"}:
            country = self.snapshot.player
        if kind == "leave":
            current = self.snapshot.membership.get(country)
            leader = current.leader if current else ""
        if kind == "rename":
            current = self.snapshot.membership.get(country)
            if current is None:
                self.status.set("请在国家列表选择所属阵营的成员或领导国。")
                return
            leader = current.leader
        if kind == "lock":
            target = self.snapshot.factions.get(leader)
            if target:
                setting = not target.locked
        if kind in {"create", "rename"}:
            initial = self.snapshot.factions[leader].name if kind == "rename" and leader else ""
            prompt = self.tr("输入阵营名称（中文、日文或英文）")
            if kind == "rename":
                prompt = self.tr("更名对象 {0} · 领导国 {1}").format(initial, leader) + "\n" + prompt
            title = simpledialog.askstring(self.tr(LABELS[kind]), prompt, initialvalue=initial, parent=self.window)
            if title is None:
                return
        self.submit(Operation(kind, country, leader, title, enabled=setting))

    def submit(self, operation):
        try:
            preview = plan(self.snapshot, operation, self.options)
        except (ValueError, KeyError) as error:
            self.status.set(str(error))
            return
        identity = " · ".join(filter(None, (operation.country, operation.leader, operation.title))) if operation.kind != "rename" else ""
        extra = "\n将" + ("启用" if operation.enabled else "关闭") + "所选阵营的 AI 退出限制。" if operation.kind == "lock" else ""
        details = "\n".join(filter(None, (preview.description, identity + extra)))
        if messagebox.askokcancel(self.tr("确认运行中修改"), self.tr(details),
                                  default=messagebox.CANCEL, parent=self.window):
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
                                                             default=messagebox.NO, parent=self.window):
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
