"""Chinese Tk desktop application for the World Builder cheat manager."""

from collections import Counter, deque
from dataclasses import replace
from datetime import datetime
import queue
from pathlib import Path
import threading
import time
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from . import __version__
from .appearance import Appearance, COLORS, FONT
from .audit import save_audit
from .civil_war import CivilWar
from .console import Console, OCR
from .country_editing import CountryEdit, catalog as country_catalog
from .faction_session import FactionSession, chinese_aliases, game_data
from .faction_ui import FactionPanel
from .feedback import result_recovery, run_recovery
from .forces import LABELS as FORCE_LABELS, ForceSession, equipment_catalog
from .i18n import LANGUAGES, translate
from .model import (ADJUST, CONSOLE_KEYS, DATA, DEDICATED_CODES, DEFAULT_PROFILE, KINDS, ONCE, PRESETS,
                    RECOMMENDED_PRESETS, SPECS, SUPPLY_PRESETS, SWITCH,
                    TARGET, UI_SCALES, NATIVE_SWITCHES, defaults, entry, execution_plan, filtered_entries, load_config, save_config,
                    parse_hotkey, supply_quantity)
from .navigation import SearchBox, Sidebar
from .progress_ui import ExecutionOverlay
from .runner import CommandResult, execution_rows, run
from .supply import equipment_command, fuel_command, supply_catalog
from .surrender import Surrender, SurrenderQuery, SurrenderResult
from .target_tools import MapChange, MapQuery, MapResult, TargetCommand, check_country, territory_catalog
from .win32 import (FocusHandoff, GameInput, HotkeyListener, Interrupted, NativeSwitches, controls_released, enable_dpi,
                    find_game, supports_switch, wait_modifiers)
from .ui_utils import watch_input

CHEAT_BUTTONS = {"all": "执行已选作弊", "off": "关闭持续作弊", "refill": "补充资源与装备", "leader": "增加将领经验"}
RESULT_ORDER = ("游戏报错", "未执行", "已发送待核验", "已回读无变化", "已跳过", "已确认")
RESULT_SHORT = ("报错", "未执行", "待核验", "无变化", "跳过", "确认")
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
    "mastery": "熟练度和可选路线 ID",
    "sp_breakthrough": "突破点数和可选专业 ID",
}


class DisplayText(tk.StringVar):
    def __init__(self, app, value=""):
        self.app = app
        self.raw = value
        super().__init__(master=app.root, value=app.tr(value))

    def set(self, value):
        self.raw = value
        super().set(self.app.tr(value))


class App:
    def __init__(self, root, background=False):
        self.root = root
        root.geometry(f"{min(1360, root.winfo_screenwidth() - 48)}x{min(880, root.winfo_screenheight() - 100)}")
        root.minsize(min(960, root.winfo_screenwidth() - 40), min(660, root.winfo_screenheight() - 90))
        if not background:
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
        self.next_connection_poll = 0.0
        self.confirmed_game = None
        self.managed = set()
        self.session = None
        self.inventory = None
        self.notes = deque(maxlen=150)
        self.pending_log = []
        self.log_flush = None
        self.latest_results = {}
        self.results_outcome = ""
        self.results_title = ""
        self.selected = None
        self.previous_checks = None
        try:
            self.config = load_config(self.path)
            if not self.path.exists():
                save_config(self.path, self.config)
        except (OSError, TypeError, ValueError, KeyError) as error:
            self.config = defaults()
            self.notes.append(f"配置读取失败，文件已保留。修改配置后会保存当前预设。{error}")
        self.listener = HotkeyListener(lambda *event: self.events.put(("open_manager", event)))
        self.listener.open_key = parse_hotkey(self.config.hotkeys["show"])
        self.status = DisplayText(self, "正在读取 Steam 安装信息。")
        self.connection = DisplayText(self)
        self.details = DisplayText(self)
        self.selected_command = tk.StringVar()
        self.selected_label = DisplayText(self)
        self.selected_meta = DisplayText(self)
        self.mode_text = DisplayText(self)
        self.log_visible = False
        self.search = tk.StringVar()
        self.kind_filter = tk.StringVar(value=ALL_KINDS)
        self.checked_filter = tk.BooleanVar(value=False)
        self.profile_name = tk.StringVar(value=self.config.profile)
        self.fuel_amount = tk.StringVar(value=str(self.config.fuel_amount))
        self.appearance = Appearance(root)
        self.icons = self.appearance.icons
        self.overlay = ExecutionOverlay(self)
        self.build()
        self.root.bind("<Control-f>", self.focus_search)
        watch_input(self.root, self.search, lambda *_: self.refresh())
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(45, self.poll)
        threading.Thread(target=self.audit, daemon=True, name="Game inventory").start()

    def tr(self, message):
        return translate(message, self.config.language)

    def display_text(self, message=""):
        return DisplayText(self, message)

    def px(self, value):
        return round(value * self.config.ui_scale / 100)

    def face(self, size, weight="normal", family=FONT):
        return family, -self.px(size), weight

    def style_widgets(self, p):
        self.appearance.apply(self, p)

    def build_header(self, body):
        head = ttk.Frame(body)
        head.pack(fill="x")
        head.columnconfigure(1, weight=1)
        self.brand = brand = ttk.Frame(head)
        self.page_title = ttk.Label(head, font=self.face(25, "bold"))
        brand.grid(row=0, column=0, sticky="w")
        ttk.Label(brand, image=self.icons["app"]).pack(side="left", padx=(0, self.px(8)))
        name = ttk.Label(brand, text=self.tr("HOI4 作弊管理器"), font=self.face(25, "bold"))
        name.pack(side="left")
        ttk.Label(brand, text=f"v{__version__}", style="Version.TLabel").pack(side="left", padx=10)
        language = ttk.Frame(head)
        language.grid(row=0, column=3, sticky="e")
        self.language_control(language, caption=False)
        connection = ttk.Frame(head)
        self.connection_dot = ttk.Label(connection, text="●")
        self.connection_dot.pack(side="left", padx=(0, 6))
        self.connection.set("")
        self.connection_label = None
        self.refresh_connection_label()
        self.connection_label = ttk.Label(connection, style="Status.TLabel")
        self.connection_label.pack(side="left")
        connection.bind("<Configure>", lambda event: self.fit_connection(event.width))
        self.fit_connection(0)
        options = ttk.Frame(head)
        self.key_button = ttk.Button(options, text=self.tr("快捷键设置"), command=self.settings, width=0,
                                     style="Toolbar.Quiet.TButton")
        self.key_button.pack(side="left", padx=(0, 7))
        self.mode_text.set("浅色" if self.config.dark else "深色")
        self.theme_button = ttk.Button(options, textvariable=self.mode_text, command=self.theme, width=0,
                   style="Toolbar.TButton")
        self.theme_button.pack(side="left")
        ttk.Label(options, text=self.tr("字号"), style="Toolbar.TLabel").pack(side="left", padx=(10, 4))
        scale = ttk.Combobox(options, values=tuple(f"{size}%" for size in UI_SCALES), state="readonly",
                             width=5, style="Toolbar.TCombobox")
        scale.set(f"{self.config.ui_scale}%")
        scale.pack(side="left")

        def resize(_):
            if not self.resize_ui(int(scale.get()[:-1])) and scale.winfo_exists():
                scale.set(f"{self.config.ui_scale}%")

        scale.bind("<<ComboboxSelected>>", resize)
        connection.grid(row=0, column=1, sticky="ew")
        compact = ttk.Frame(head)
        self.display_menu = menu = self.menu_button(compact, "设置")
        menu.add_command(label=self.mode_text.get(), command=self.theme)
        menu.add_command(label=self.tr("快捷键设置"), command=self.settings)
        menu.add_separator()
        for size in UI_SCALES:
            label = f"{self.tr('字号')}   {size}%"
            menu.add_command(label=label, command=lambda value=size: self.resize_ui(value),
                             state="disabled" if size == self.config.ui_scale else "normal")

        def arrange(_=None):
            full = self.tr("HOI4 作弊管理器")
            short = not self.wide and head.winfo_width() < self.px(755)
            name.configure(text="HOI4" if short else full)
            if not self.wide and head.winfo_width() < self.px(975):
                options.grid_remove()
                compact.grid(row=0, column=2, sticky="e", padx=(0, 8))
            else:
                compact.grid_remove()
                options.grid(row=0, column=2, sticky="e", padx=(0, 9))

        self.arrange_header = arrange
        head.bind("<Configure>", arrange)

    def build(self):
        p = COLORS[self.config.dark]
        page = self.pages.index("current") if hasattr(self, "pages") and self.pages.winfo_exists() else 0
        for child in self.root.winfo_children():
            child.destroy()
        self.root.configure(bg=p["bg"])
        title = f"HOI4 Cheat Manager v{__version__}"
        self.root.title(title if self.config.language == "en" else f"{title} | 作弊管理器")
        self.style_widgets(p)
        shell = ttk.Frame(self.root)
        shell.pack(fill="both", expand=True)
        body = ttk.Frame(shell, padding=(16, 12, 16, 9))
        body.pack(side="right", fill="both", expand=True)
        self.build_header(body)

        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(10, 12))
        buttons = [ttk.Button(actions, command=lambda key=key: self.request_cheat(key),
                              text=self.tr(label), width=0, style="Action.TButton")
                   for key, label in CHEAT_BUTTONS.items()]
        self.run_selected = buttons[0]
        self.run_selected.configure(style="Action.Accent.TButton")
        buttons.append(ttk.Button(actions, text=self.tr("阵营管理"), width=0,
                                  style="Action.Tint.TButton", command=self.open_factions))
        compact = None
        self.wide = False

        def fit_actions(event=None):
            nonlocal compact
            width = event.width if event else actions.winfo_width()
            if width <= 1:
                return
            small = width < self.px(810)
            if (small, self.wide) == compact:
                return
            compact = small, self.wide
            buttons[0].configure(image="" if small else self.icons["run"], compound="left")
            buttons[2].configure(text=self.tr("补给" if small else CHEAT_BUTTONS["refill"]))
            buttons[-1].configure(image="" if small else self.icons["flag"], compound="left")
            if self.wide:
                buttons[-1].grid_remove()
            for i, button in enumerate(buttons[:4] if self.wide else buttons):
                style = ("Accent." if i == 0 else "Tint." if i == 4 else "")
                button.configure(style=("Toolbar." if small else "Action.") + style + "TButton")
                button.grid(row=0, column=i, sticky="ew", padx=(0, 5 if small else 10) if i < 4 else 0)
                actions.columnconfigure(i, weight=1 if small else (1 if i == 0 else 0))
            if not small:
                actions.columnconfigure(3, weight=1)
                buttons[3].grid_configure(sticky="w")
                buttons[0].grid_configure(sticky="w", padx=(0, 18))
                actions.columnconfigure(0, weight=0)

        self.fit_actions = fit_actions
        actions.bind("<Configure>", fit_actions)
        fit_actions()
        self.build_log(body)
        self.pages = pages = ttk.Notebook(body)
        pages.pack(fill="both", expand=True)
        cheats = ttk.Frame(pages, padding=(0, 10, 0, 0))
        gear = ttk.Frame(pages, padding=(0, 10, 0, 0))
        pages.add(cheats, text=self.tr("作弊列表"))
        pages.add(gear, text=self.tr("补给与军备"))
        recommended = ttk.Frame(pages, padding=(0, 10, 0, 0))
        pages.add(recommended, text=self.tr("推荐指令"))
        self.build_recommended(recommended)

        self.build_supplies(gear)

        self.profiles = profiles = ttk.Frame(shell)
        profile_title = ttk.Label(profiles, text=self.tr("当前方案"), style="Toolbar.TLabel")
        profile_title.pack(side="left", padx=(0, 8))
        self.profile_box = ttk.Combobox(profiles, textvariable=self.profile_name, state="readonly", width=11,
                                        style="Toolbar.TCombobox")
        self.profile_box.pack(side="left", fill="x", expand=True)
        self.profile_box.bind("<<ComboboxSelected>>", self.choose_profile)
        self.profile_menu = self.menu_button(profiles, "管理方案")
        self.profile_menu.add_command(label=self.tr("另存为…"), command=self.copy_profile)
        self.profile_menu.add_command(label=self.tr("删除方案"), command=self.delete_profile)
        self.refresh_profiles()

        tools = ttk.Frame(cheats)
        tools.pack(fill="x", pady=(0, 9))
        filters = ttk.Frame(tools)
        self.search_box = SearchBox(filters, self, self.search, "搜索效果或指令",
                                    self.reset_filters, self.focus_first_match)
        self.search_box.pack(side="left", fill="x", expand=True)
        self.search_field = self.search_box.entry

        choices = {self.tr(kind): kind for kind in (ALL_KINDS, *KINDS)}
        self.kind_box = kind_box = ttk.Combobox(filters, values=tuple(choices), state="readonly", width=9,
                                               style="Toolbar.TCombobox")
        kind_box.set(self.tr(self.kind_filter.get()))
        kind_box.pack(side="left", padx=(8, 0))
        kind_box.bind("<<ComboboxSelected>>", lambda _: self.choose_kind(choices[kind_box.get()]))
        ttk.Checkbutton(filters, text=self.tr("仅已勾选"), variable=self.checked_filter,
                        command=self.refresh, style="Toolbar.TCheckbutton").pack(side="left", padx=(8, 5))
        self.reset_filter_button = ttk.Button(filters, text=self.tr("重置"), command=self.reset_filters,
                                              width=0, style="Toolbar.TButton")
        self.reset_filter_button.pack(side="left")

        tools.columnconfigure(0, weight=1)
        filters.grid(row=0, column=0, sticky="ew")
        tools_right = self.build_list_actions(tools)
        tools_right.grid(row=0, column=1, sticky="e", padx=(10, 0))

        def arrange_tools(_):
            wide = tools.winfo_width() >= filters.winfo_reqwidth() + tools_right.winfo_reqwidth() + 24
            if wide != (tools_right.grid_info()["row"] == 0):
                filters.grid_configure(columnspan=1 if wide else 2)
                tools_right.grid_configure(row=0 if wide else 1, column=int(wide), columnspan=1 if wide else 2,
                                           sticky="e" if wide else "ew", padx=(10, 0) if wide else 0,
                                           pady=0 if wide else (5, 0))

        self.sidebar = sidebar = Sidebar(shell, self)
        divider = ttk.Frame(shell, style="Hairline.TFrame", width=1)

        def place_profile(_=None):
            if self.wide:
                return
            if pages.index("current") != 0:
                profiles.place_forget()
                return
            # Keep profile controls beside the tabs whenever the measured tab text fits.
            left = pages.winfo_width() - profiles.winfo_reqwidth() - self.px(12)
            if left > 0 and not pages.identify(left, self.px(10)):
                profiles.pack_forget()
                profiles.place(in_=pages, relx=1, anchor="ne", x=-1, y=0)
            elif profiles.winfo_manager() != "pack":
                profiles.place_forget()
                profiles.pack(in_=cheats, before=tools, fill="x", pady=(0, 6))

        def page_changed(_=None):
            index = pages.index("current")
            if self.wide:
                sidebar.select(index)
                if index:
                    actions.pack_forget()
                elif not actions.winfo_manager():
                    actions.pack(before=self.footer, fill="x", pady=(10, 12))
            else:
                place_profile()

        def layout(event):
            wide = event.width >= self.px(1050) and event.height >= self.px(535)
            if wide == self.wide:
                return
            self.wide = wide
            profiles.pack_forget()
            profiles.place_forget()
            manage = self.profile_menu.master
            if wide:
                sidebar.pack(side="left", fill="y", before=body)
                divider.pack(side="left", fill="y", before=body)
                self.brand.grid_remove()
                self.page_title.grid(row=0, column=0, sticky="w", padx=(0, self.px(10)))
                self.key_button.pack_forget()
                pages.configure(style="Side.TNotebook")
                profile_title.configure(style="Status.TLabel")
                profile_title.pack_configure(side="top", anchor="w", padx=0, pady=(0, 6))
                self.profile_box.pack_configure(side="top")
                manage.pack_configure(side="top", fill="x", padx=0, pady=(8, 0))
                profiles.pack(in_=sidebar.profile_slot, fill="x")
                profiles.lift()
            else:
                sidebar.pack_forget()
                divider.pack_forget()
                self.page_title.grid_remove()
                self.brand.grid(row=0, column=0, sticky="w")
                self.key_button.pack(side="left", before=self.theme_button, padx=(0, 7))
                pages.configure(style="TNotebook")
                profile_title.configure(style="Toolbar.TLabel")
                profile_title.pack_configure(side="left", anchor="center", padx=(0, 8), pady=0)
                self.profile_box.pack_configure(side="left")
                manage.pack_configure(side="right", fill="none", padx=(7, 0), pady=0)
                if not actions.winfo_manager():
                    actions.pack(before=self.footer, fill="x", pady=(10, 12))
            self.arrange_header()
            self.fit_actions()
            page_changed()

        tools.bind("<Configure>", arrange_tools)
        tools_right.bind("<Configure>", arrange_tools)
        pages.bind("<<NotebookTabChanged>>", page_changed)
        pages.bind("<Configure>", place_profile)
        shell.bind("<Configure>", layout)
        self.build_workspace(cheats, p)
        pages.select(page)

    def menu_button(self, parent, title, side="right"):
        button = ttk.Menubutton(parent, text=self.tr(title), takefocus=True, width=0)
        menu = tk.Menu(button, tearoff=False, font=self.face(17))
        button.configure(menu=menu)
        button.pack(side=side, padx=(7, 0) if side == "right" else (0, 6))
        return menu

    def build_list_actions(self, tools):
        actions = ttk.Frame(tools)
        self.counter = ttk.Label(actions, style="Status.TLabel")
        self.counter.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.list_menu = menu = self.menu_button(actions, "更多")
        for label, command in (("编辑", self.edit), ("删除", self.delete), (None, None),
                               ("勾选筛选结果", lambda: self.set_matches(True)),
                               ("取消筛选结果的勾选", lambda: self.set_matches(False))):
            if label:
                menu.add_command(label=self.tr(label), command=command)
            else:
                menu.add_separator()
        ttk.Button(actions, text=self.tr("添加"), image=self.icons["plus"], compound="left",
                   command=self.add, style="Toolbar.TButton", width=0).pack(side="right")
        self.detail_button = ttk.Button(actions, text=self.tr("详情与执行"), command=self.show_entry_details,
                                        width=0, style="Toolbar.Tint.TButton")
        menu.add_command(label=self.tr("撤销上次勾选更改"), command=self.undo_checks, state="disabled")
        return actions

    def row_menu(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        self.tree.focus_set()
        self.tree.focus(iid)
        self.tree.selection_set(iid)
        self.select_row()
        self.list_menu.tk_popup(event.x_root, event.y_root)
        return "break"

    def build_supplies(self, page):
        px = self.px
        top = ttk.Frame(page)
        top.pack(fill="x")
        top.columnconfigure(0, weight=3, uniform="cards")
        top.columnconfigure(1, weight=2, uniform="cards")
        pad = (px(13), px(10))
        fuel = ttk.Frame(top, style="Panel.TFrame", padding=pad)
        fuel.grid(row=0, column=0, padx=(0, px(9)), sticky="nsew")
        fuel.columnconfigure(0, weight=1)
        fuel.columnconfigure(1, weight=0)
        ttk.Label(fuel, text=" " + self.tr("燃油数量"), image=self.icons["drop"], compound="left",
                  style="Card.TLabel", font=self.face(19, "bold")).grid(row=0, columnspan=2, sticky="w")
        self.fuel_field = ttk.Entry(fuel, textvariable=self.fuel_amount, width=8,
                                    style="Card.Toolbar.TEntry", font=self.face(19))
        self.fuel_field.grid(row=1, column=0, sticky="ew", padx=(0, 8), pady=(px(7),0))
        self.refuel_button = ttk.Button(fuel, text=self.tr("一键补燃油"), command=self.request_fuel, width=0,
                                        style="Card.Toolbar.Tint.TButton")
        self.refuel_button.grid(row=1, column=1, sticky="e", pady=(px(7), 0))
        amounts = ttk.Frame(fuel, style="CardBody.TFrame")
        amounts.grid(row=2, columnspan=2, sticky="ew", pady=(px(6),0))
        self.amount_choices = []
        for i, value in enumerate((10000, 100000, 500000)):
            amounts.columnconfigure(i, weight=1, uniform="steps")
            button = ttk.Button(amounts, text=f"{value:,}", width=0, style="Toolbar.Card.TButton",
                                command=lambda qty=value: self.fuel_amount.set(str(qty)))
            button.grid(row=0, column=i, padx=(0 if not i else 6, 0), sticky="ew")
            self.amount_choices.append(button)
        self.fuel_note = ttk.Label(fuel, style="CardMuted.TLabel", width=1)
        self.fuel_note.grid(row=3, columnspan=2, sticky="ew", pady=(px(7), 0))
        gear = ttk.Frame(top, style="Panel.TFrame", padding=pad)
        gear.grid(row=0, column=1, sticky="nsew")
        gear.columnconfigure(0, weight=1)
        gear.rowconfigure(1, weight=1)
        ttk.Label(gear, text=" " + self.tr("按型号补充"), image=self.icons["supply"], compound="left",
                  style="Card.TLabel", font=self.face(19, "bold")).grid(row=0, sticky="w")
        self.gear_tip = ttk.Label(gear, style="CardMuted.TLabel", width=1, justify="left",
                                  text=self.tr("搜索中文名或型号，选中后填数量。"))
        self.gear_tip.grid(row=1, sticky="new", pady=px(6))
        ttk.Button(gear, text=self.tr("指定装备补充"), command=self.request_equipment, width=0,
                   style="Card.Toolbar.Tint.TButton").grid(row=2, sticky="ew")

        def validate_amount(*_):
            try:
                amount = supply_quantity(self.fuel_amount.get())
            except ValueError as error:
                self.fuel_note.configure(text=self.tr(str(error)), style="Warning.TLabel")
                self.refuel_button.state(["disabled"])
            else:
                label = self.tr("本次补充 {0} 单位燃油").format(f"{amount:,}")
                self.fuel_note.configure(text=label, style="CardMuted.TLabel")
                self.refuel_button.state(["!disabled"])

        watch_input(page, self.fuel_amount, validate_amount)
        validate_amount()
        heading = ttk.Label(page, text=self.tr("军备升级预览"), font=self.face(19, "bold"))
        heading.pack(anchor="w", pady=(px(16), px(8)))
        forces = ttk.Frame(page)
        forces.pack(fill="x")
        tips = {"land": "按缺口补充已解锁的陆军装备。",
                "navy": "查看新舰设计与生产队列。",
                "air": "补充已解锁的常规飞机。"}
        details = []
        for index, (service, title) in enumerate(FORCE_LABELS.items()):
            forces.columnconfigure(index, weight=1, uniform="forces")
            card = ttk.Frame(forces, style="Panel.TFrame", padding=(px(9), px(11)))
            card.grid(row=0, column=index, sticky="nsew", padx=(0, px(9) if index < 2 else 0))
            icon = ttk.Label(card, image=self.icons[service], style="Card.TLabel")
            icon.pack(pady=(0,px(6)))
            tip = ttk.Label(card, text=self.tr(tips[service]), style="CardMuted.TLabel",
                            justify="center", anchor="center", width=1)
            tip.pack(fill="x", pady=(0,px(9)))
            run = ttk.Button(card, text=self.tr(title), width=1, style="Toolbar.Card.TButton",
                             command=lambda key=service: self.request_force(key))
            run.pack(side="bottom", fill="x")
            details.append((icon,tip,run))

        def layout(event):
            height, width = event.height, event.width
            self.fuel_note.configure(wraplength=max(110, int(width*.6)-px(43)))
            self.gear_tip.configure(wraplength=max(100, int(width*.4)-px(32)))
            compact = height < px(380)
            if height < px(310):
                amounts.grid_remove()
                self.gear_tip.grid_remove()
                heading.pack_forget()
                forces.pack_configure(pady=(px(7),0))
            else:
                amounts.grid()
                self.gear_tip.grid()
                heading.pack(before=forces, anchor="w", pady=(px(12), px(6)))
                forces.pack_configure(pady=0)
            for icon, tip, run in details:
                if compact:
                    tip.pack_forget()
                    icon.pack_forget()
                else:
                    icon.pack(before=run, pady=(0,px(6)))
                    tip.configure(wraplength=max(110, width//3-px(34)))
                    tip.pack(before=run, fill="x", pady=(0,px(9)))
        page.bind("<Configure>", layout)

    def build_recommended(self, parent):
        links = ttk.Frame(parent)
        links.pack(fill="x", pady=(0, 8))
        for title, page in (("领土与控制", "territory"), ("指定目标指令", "target")):
            ttk.Button(links, text=self.tr(title), command=lambda key=page: self.open_factions(page=key)).pack(
                side="left", padx=(0, 8))
        area = ttk.Frame(parent, style="Panel.TFrame", padding=6)
        area.pack(fill="both", expand=True)
        table = ttk.Treeview(area, columns=("command", "effect"), show="headings", height=8, selectmode="extended",
                             style="Preset.Treeview")
        for key, title, width in (("command", "指令", 210), ("effect", "作用", 320)):
            table.heading(key, text=self.tr(title))
            table.column(key, width=self.px(width), minwidth=100)
        scrollbar = ttk.Scrollbar(area, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        for index, spec in enumerate(RECOMMENDED_PRESETS):
            table.insert("", "end", iid=str(index), values=(spec.name, self.tr(spec.label)))

        def selection():
            return [RECOMMENDED_PRESETS[int(index)] for index in table.selection()]

        def add_selected():
            known = {item.canonical for item in self.config.entries}
            added = [item for spec in selection() if (item := entry(spec.name, spec.kind, False)).canonical not in known]
            if not added:
                self.status.set("没有新的推荐指令可加入。")
            elif self.commit(entries=[*self.config.entries, *added]):
                self.refresh()
                self.status.set(f"已添加 {len(added)} 条推荐指令。可在作弊列表勾选。")

        def execute():
            rows = [entry(spec.name, spec.kind) for spec in selection()]
            if rows:
                self.request_cheat("all", replace(self.config, entries=rows))

        bar = ttk.Frame(parent)
        bar.pack(side="bottom", fill="x", pady=(8, 0), before=area)
        add_button = ttk.Button(bar, text=self.tr("加入当前方案"), command=add_selected)
        add_button.pack(side="left")
        run_button = ttk.Button(bar, text=self.tr("执行所选"), style="Tint.TButton", command=execute)
        run_button.pack(side="right")

        def update_actions(_=None):
            state = "!disabled" if table.selection() else "disabled"
            add_button.state([state])
            run_button.state([state])

        table.bind("<<TreeviewSelect>>", update_actions)
        update_actions()

    def build_workspace(self, body, p):
        workspace = ttk.Frame(body)
        workspace.pack(fill="both", expand=True)
        content = ttk.Frame(workspace)
        content.pack(fill="both", expand=True)
        detail_width = self.px(241)
        right = ttk.Frame(content, width=detail_width + 36)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)
        left = ttk.Frame(content)
        left.pack(side="left", fill="both", expand=True)

        def resize(event):
            show_inspector = event.width >= self.px(808) and event.height >= self.px(317)
            if not show_inspector and right.winfo_manager():
                right.pack_forget()
                self.detail_button.pack(side="right", padx=(0, 5))
            elif show_inspector and not right.winfo_manager():
                self.detail_button.pack_forget()
                right.pack(side="right", fill="y", before=left)

        content.bind("<Configure>", resize)

        table = ttk.Frame(left, style="Panel.TFrame", padding=(5, 5))
        table.pack(fill="both", expand=True)
        columns = ("label", "command", "kind")
        self.tree = tree = ttk.Treeview(table, columns=columns, show="tree headings", selectmode="browse",
                                        height=8, style="Command.Preset.Treeview")
        self.displayed_rows = ()
        self.counted_entries = None
        self.detail_key = None
        self.tree.heading("#0", text=self.tr("勾选"))
        self.tree.column("#0", width=self.px(50), minwidth=self.px(50), stretch=False, anchor="center")
        for column, label, width, minimum in zip(columns, ("效果", "作弊码 / 参数", "类型"),
                                                 (208, 165, 108), (140, 108, 87)):
            self.tree.heading(column, text=self.tr(label), anchor="w")
            self.tree.column(column, width=self.px(width), minwidth=self.px(minimum), anchor="w",
                             stretch=column in {"label", "command"})
        self.tree.tag_configure("stripe", background=p["stripe"])
        self.tree.tag_configure("unchecked", foreground=p["muted"])
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(table, orient="horizontal", command=self.tree.xview)

        def scroll_horizontal(first, last):
            horizontal.set(first, last)
            overflow = float(first) > 0 or float(last) < 1
            if overflow and not horizontal.winfo_manager():
                horizontal.pack(side="bottom", fill="x", before=tree)
            elif not overflow and horizontal.winfo_manager():
                horizontal.pack_forget()

        self.tree.configure(yscrollcommand=scrollbar.set, xscrollcommand=scroll_horizontal)
        scrollbar.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.empty_table = ttk.Frame(table, style="CardBody.TFrame")
        self.empty_title = ttk.Label(self.empty_table, style="CardMuted.TLabel")
        self.empty_title.pack()
        self.empty_reset = ttk.Button(self.empty_table, text=self.tr("重置筛选"), command=self.reset_filters,
                                      style="Label.TButton", width=0)
        self.empty_reset.pack(pady=(3,0))
        self.tree.bind("<Button-1>", self.click_row)
        self.tree.bind("<Button-3>", self.row_menu)
        self.tree.bind("<Double-1>", self.edit_row)
        self.tree.bind("<Return>", lambda _: self.edit())
        self.tree.bind("<Escape>", self.show_overview)
        self.tree.bind("<space>", lambda _: self.toggle_checked(self.index()))
        self.tree.bind("<<TreeviewSelect>>", self.select_row)

        inspector = ttk.Frame(right, style="Panel.TFrame", padding=(self.px(12), self.px(10)))
        inspector.pack(fill="both", expand=True, padx=(12, 0))
        self.inspector_hint = ttk.Frame(inspector, style="CardBody.TFrame")
        ttk.Label(self.inspector_hint, text=self.tr("方案概览"), style="Card.TLabel",
                  font=self.face(21, "bold")).pack(anchor="w", pady=(0, 9))
        self.kind_counts = {}
        self.kind_links = {}
        for kind in KINDS:
            row = ttk.Frame(self.inspector_hint, style="CardBody.TFrame")
            row.pack(fill="x", pady=3)
            self.kind_links[kind] = link = ttk.Button(row, text=self.tr(kind), style="Label.TButton",
                                                     width=0, command=lambda k=kind: self.filter_kind(k))
            link.pack(side="left")
            self.kind_counts[kind] = ttk.Label(row, style="Card.TLabel", font=self.face(18,"bold"))
            self.kind_counts[kind].pack(side="right")
        ttk.Separator(self.inspector_hint).pack(fill="x", pady=12)
        ttk.Label(self.inspector_hint, text=self.tr("选择一行查看详情，或单独执行这条指令。"),
                  style="CardMuted.TLabel", wraplength=detail_width-6).pack(anchor="w")
        self.inspector_body = ttk.Frame(inspector, style="CardBody.TFrame")
        self._connected_label = None
        self.run_one = ttk.Button(self.inspector_body, width=0,
                                  command=self.request_one, style="Single.Tint.TButton")
        self.run_one.pack(side="bottom", fill="x", pady=(8, 0))
        edit_bar = ttk.Frame(self.inspector_body, style="CardBody.TFrame")
        edit_bar.pack(side="bottom", fill="x", pady=(5, 0))
        ttk.Button(edit_bar, text=self.tr("编辑"), image=self.icons["edit"], compound="left",
                   command=self.edit, style="Toolbar.Card.TButton", width=0).pack(side="left", padx=(0,6))
        self.inspector_toggle = ttk.Button(edit_bar, width=0, style="Toolbar.Card.TButton",
                                           command=lambda: self.toggle_checked(self.index()))
        self.inspector_toggle.pack(side="left", fill="x", expand=True)
        self.overview_button = ttk.Button(self.inspector_body, image=self.icons["back"], compound="left",
                                          text=self.tr("方案概览"), command=self.show_overview,
                                          style="Label.TButton", width=0)
        self.overview_button.pack(anchor="w", pady=(0, self.px(4)))
        ttk.Label(self.inspector_body, textvariable=self.selected_label, style="Card.TLabel", font=self.face(22,"bold"),
                  wraplength=detail_width-5).pack(anchor="w")
        ttk.Label(self.inspector_body, textvariable=self.selected_meta, style="CardMuted.TLabel",
                  wraplength=detail_width-5).pack(anchor="w", pady=(3, 8))
        ttk.Label(self.inspector_body, textvariable=self.selected_command, style="Code.TLabel", width=1,
                  wraplength=detail_width-self.px(18)).pack(fill="x")
        self.detail_text = tk.Text(self.inspector_body, wrap="word", height=2, width=1, relief="flat",
                                   font=self.face(18), bg=p["card"], fg=p["ink"], highlightthickness=0,
                                   state="disabled", cursor="arrow")
        self.detail_text.pack(fill="both", expand=True, pady=(8, 0))
        self.detail_text.tag_configure("warning", foreground=p["warning"])
        self.detail_scroll = ttk.Scrollbar(self.inspector_body, command=self.detail_text.yview)

        def scroll_details(first, last):
            self.detail_scroll.set(first, last)
            if float(first) > 0 or float(last) < 1:
                if not self.detail_scroll.winfo_manager():
                    self.detail_scroll.pack(side="right", fill="y", before=self.detail_text)
            else:
                self.detail_scroll.pack_forget()

        self.detail_text.configure(yscrollcommand=scroll_details)
        self.refresh()

    def show_overview(self, _=None):
        self.tree.selection_remove(*self.tree.selection())
        self.tree.focus("")
        self.select_row()
        self.tree.focus_set()
        return "break"

    def request_one(self):
        index = self.index()
        if index is None or index not in self.displayed_rows:
            return
        item = replace(self.config.entries[index], checked=True)
        self.request_cheat("all", replace(self.config, entries=[item]))

    def show_entry_details(self):
        if self.selected is None:
            return
        window, form = self.dialog("指令详情")
        width = min(self.px(490), self.root.winfo_screenwidth() - 100)
        text = "\n".join(filter(None, (self.selected_label.get(), self.selected_command.get(),
                                       self.selected_meta.get(), self.details.get())))
        ttk.Label(form, text=text, justify="left", wraplength=width).grid(row=0, columnspan=2, sticky="w")

        def run_one():
            window.destroy()
            self.request_one()

        self.dialog_actions(window, form, 1, run_one, label="仅执行此条" if self.ui_game else "仅预览此条",
                            enter_anywhere=False)
        window.update_idletasks()
        self.center_dialog(window)

    def unsupported_switch(self, item):
        digest = self.inventory.get("executable_sha256") if self.inventory else None
        return (digest is not None and item.kind == SWITCH and item.canonical in NATIVE_SWITCHES
                and not supports_switch(digest, item.canonical))

    def build_log(self, body):
        self.footer = ttk.Frame(body)
        self.footer.pack(side="bottom", fill="x", pady=(6, 0))
        self.log_toggle = ttk.Button(self.footer, command=self.toggle_log, width=0, style="Toolbar.Quiet.TButton",
                                     image=self.icons["clock"], compound="left")
        self.log_toggle.pack(side="left", padx=(0, 7))
        self.undo_button = ttk.Button(self.footer, text=self.tr("撤销勾选"), image=self.icons["undo"],
                                      compound="left", width=0, command=self.undo_checks, style="Toolbar.Tint.TButton")
        self.return_button = ttk.Button(self.footer, text=self.tr("返回游戏"), command=self.return_to_game,
                                        width=0, style="Toolbar.TButton")
        self.return_button.pack(side="right", padx=(8, 0))
        self.return_button.state(["!disabled" if self.ui_game else "disabled"])
        self.result_button = ttk.Button(self.footer, command=self.show_results, width=0)
        self.footer_status = ttk.Label(self.footer, textvariable=self.status, style="Status.TLabel",
                                       justify="left", width=1)
        self.footer_status.pack(side="left", fill="x", expand=True)
        self.footer_status.bind("<Configure>", lambda event: self.footer_status.configure(
            wraplength=max(120, event.width - 4)))
        self.footer.bind("<Configure>", self.fit_footer)
        self.refresh_result_card()
        self.log_panel = None
        self.show_log()

    def fit_footer(self, event):
        compact = self.px(875) > event.width and self.latest_results
        text = "" if compact else self.tr("撤销勾选")
        if self.undo_button.cget("text") != text:
            self.undo_button.configure(text=text)

    def create_log_window(self):
        p = COLORS[self.config.dark]
        self.log_panel = tk.Toplevel(self.root)
        self.log_panel.withdraw()
        self.log_panel.title(self.tr("执行记录"))
        self.log_panel.transient(self.root)
        self.log_panel.protocol("WM_DELETE_WINDOW", self.toggle_log)
        self.log_panel.bind("<Escape>", lambda _: self.toggle_log())
        self.log_panel.geometry(f"{min(self.px(760), self.root.winfo_screenwidth() - 80)}x"
                                f"{min(self.px(390), self.root.winfo_screenheight() - 120)}")
        self.log_box = tk.Text(self.log_panel, wrap="word", relief="flat", background=p["card"],
                               foreground=p["ink"], font=self.face(18), padx=14, pady=12,
                               highlightthickness=0, spacing3=4, state="disabled")
        scroll = ttk.Scrollbar(self.log_panel, orient="vertical", command=self.log_box.yview)
        self.log_box.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log_box.pack(fill="both", expand=True)

    def refresh_result_card(self):
        if not self.latest_results:
            self.result_button.pack_forget()
            return
        running = self.results_outcome == "正在执行…"
        attention = sum(row.status != "已确认" for row in self.latest_results.values())
        text = self.tr("查看结果")
        if attention and not running:
            text += f" · {attention}"
        self.result_button.configure(text=text, style="Review.TButton" if attention else "Toolbar.TButton")
        self.result_button.state(["disabled" if running else "!disabled"])
        if not self.result_button.winfo_manager():
            self.result_button.pack(before=self.footer_status, side="right", padx=(6, 0))

    def result_summary(self):
        total = len(self.latest_results)
        confirmed = sum(row.status == "已确认" for row in self.latest_results.values())
        summary = f"已确认 {confirmed}/{total}"
        if total > confirmed:
            summary += f"  ·  需查看 {total - confirmed} 项"
        return summary

    def show_results(self):
        if self.results_outcome == "正在执行…" or not self.latest_results:
            return
        window, form = self.dialog("本次执行结果")
        window.resizable(True, True)
        order = {status: index for index, status in enumerate(RESULT_ORDER)}
        rows = sorted(self.latest_results.values(), key=lambda item: order.get(item.status, len(order)))
        counts = Counter(item.status for item in rows)
        attention = any(item.status != "已确认" for item in rows)
        only_attention = tk.BooleanVar(master=window, value=attention)
        form.columnconfigure(0, weight=1)
        form.columnconfigure(1, weight=0)
        form.rowconfigure(3, weight=1)
        width = self.dialog_table_width()
        ttk.Label(form, text=self.tr(self.results_title), font=self.face(24, "bold")).grid(
            row=0, columnspan=2, sticky="w")
        summary = "  ·  ".join(f"{self.tr(status)} {counts[status]}" for status in RESULT_ORDER if counts[status])
        ttk.Label(form, text=summary, style="Status.TLabel", wraplength=width, justify="left").grid(
            row=1, columnspan=2, sticky="w", pady=(3, 2))
        recovery = run_recovery(self.results_outcome)
        # The runner may append the same counts in a different order after a map hint.
        counted = {f"{status} {value}" for status, value in counts.items()}
        notes = [part for part in self.results_outcome.split(" · ") if part and part not in counted]
        if recovery:
            notes.append(recovery)
        if notes:
            ttk.Label(form, text=" · ".join(map(self.tr, notes)), justify="left", style="Status.TLabel",
                      wraplength=width).grid(row=2, columnspan=2, sticky="w", pady=(0, 8))
        filters = ttk.Frame(form)
        filters.grid(row=4, columnspan=2, sticky="ew", pady=(6, 0))
        table = ttk.Treeview(form, columns=("effect", "command", "status"), show="headings", height=min(6, len(rows)),
                             selectmode="browse", style="Preset.Treeview")
        for column, title, size in (("effect", "效果", .39), ("command", "指令", .31), ("status", "结果", .30)):
            table.heading(column, text=self.tr(title), anchor="w")
            table.column(column, width=int(width * size), anchor="w")
        table.grid(row=3, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(form, command=table.yview)
        scroll.grid(row=3, column=1, sticky="ns")
        table.configure(yscrollcommand=scroll.set)
        palette = COLORS[self.config.dark]
        for status in RESULT_ORDER[:-1]:
            table.tag_configure(status, foreground=palette["warning"])
        report_area = ttk.Frame(form)
        report_area.grid(row=5, columnspan=2, sticky="ew", pady=(4, 0))
        details = tk.Text(report_area, height=4, width=1, wrap="word", relief="flat", background=palette["card"],
                          foreground=palette["ink"], font=self.face(18), padx=8, pady=6, state="disabled")
        detail_scroll = ttk.Scrollbar(report_area, command=details.yview)
        details.configure(yscrollcommand=detail_scroll.set)
        detail_scroll.pack(side="right", fill="y")
        details.pack(side="left", fill="both", expand=True)
        buttons = ttk.Frame(form)
        buttons.grid(row=6, columnspan=2, sticky="ew", pady=(8, 0))
        feedback = tk.StringVar(master=window)

        def copy_result():
            if not table.selection():
                return
            try:
                self.root.clipboard_clear()
                self.root.clipboard_append(details.get("1.0", "end-1c"))
            except tk.TclError:
                feedback.set(self.tr("复制失败，请重试。"))
            else:
                feedback.set(self.tr("已复制该条结果。"))

        copy_button = ttk.Button(buttons, text=self.tr("复制本条结果"), command=copy_result,
                                 width=0, style="Toolbar.TButton")
        copy_button.pack(side="left")
        ttk.Label(buttons, textvariable=feedback, style="Muted.TLabel", font=self.face(16)).pack(
            side="left", padx=(8, 0))
        ttk.Button(buttons, text=self.tr("关闭"), command=window.destroy, width=0,
                   style="Toolbar.TButton").pack(side="right")

        def select(_=None):
            selection = table.selection()
            detail = ""
            if selection:
                row = rows[int(selection[0])]
                effect = table.set(selection[0], "effect")
                lines = [f"{effect}  ·  {row.command}  ·  {self.tr(row.status)}", self.tr(row.detail)]
                if row.status == "未执行" and (recovery or self.results_outcome.startswith(("未发送", "执行中断"))):
                    lines.append(self.tr(self.results_outcome))
                hint = result_recovery(row, self.results_outcome)
                if hint:
                    lines.append(self.tr(hint))
                detail = "\n".join(lines)
            copy_button.state(["!disabled" if selection else "disabled"])
            feedback.set("")
            details.configure(state="normal")
            details.delete("1.0", "end")
            details.insert("1.0", detail)
            details.configure(state="disabled")

        for index, item in enumerate(rows):
            spec = SPECS.get(item.command.split(maxsplit=1)[0].casefold())
            effect = self.tr(spec.label if spec else "自定义指令")
            table.insert("", "end", iid=str(index), values=(effect, item.command, self.tr(item.status)),
                         tags=(item.status,))
        all_rows = table.get_children()
        review_rows = tuple(i for i in all_rows if rows[int(i)].status != "已确认")

        def populate():
            previous = table.selection()
            choices = review_rows if only_attention.get() else all_rows
            table.set_children("", *choices)
            if choices:
                first = previous[0] if previous and previous[0] in choices else choices[0]
                table.selection_set(first)
                table.focus(first)
                table.see(first)
            select()

        table.bind("<<TreeviewSelect>>", select)
        if attention:
            ttk.Checkbutton(filters, text=self.tr("仅显示需查看"), variable=only_attention, command=populate).pack(side="left")
        populate()
        self.fit_table_dialog(window)
        table.focus_set()

    def show_log(self):
        self.log_toggle.configure(text=self.tr("收起记录" if self.log_visible else "执行记录"))
        if self.log_visible:
            if self.log_panel is None:
                self.create_log_window()
            self.draw_log()
            self.log_panel.deiconify()
            self.log_panel.lift()
        elif self.log_panel:
            self.log_panel.withdraw()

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

    def commit(self, **changes):
        return self.commit_config(replace(self.config, **changes))

    def commit_config(self, updated):
        try:
            save_config(self.path, updated)
        except OSError as error:
            messagebox.showerror(self.tr("保存失败"), self.tr(str(error)), parent=self.root)
            return False
        if updated.entries is not self.config.entries or updated.profile != self.config.profile:
            self.previous_checks = None
        self.config = updated
        return True

    def refresh_profiles(self):
        self.profile_choices = {name: name for name in self.config.profile_names if name != DEFAULT_PROFILE}
        default_label = self.tr(DEFAULT_PROFILE)
        if default_label in self.profile_choices:
            default_label = DEFAULT_PROFILE
        self.profile_choices = {default_label: DEFAULT_PROFILE, **self.profile_choices}
        self.profile_name.set(next(label for label, profile in self.profile_choices.items() if profile == self.config.profile))
        self.profile_box.configure(values=tuple(self.profile_choices))
        self.profile_menu.entryconfigure(1, state="disabled" if self.config.profile == DEFAULT_PROFILE else "normal")

    def apply_profile(self, updated):
        if self.commit_config(updated):
            self.selected = None
            self.tree.selection_remove(*self.tree.selection())
            self.refresh()
        self.refresh_profiles()

    def choose_profile(self, _=None):
        self.apply_profile(self.config.choose_profile(self.profile_choices[self.profile_name.get()]))

    def copy_profile(self):
        name = simpledialog.askstring(self.tr("另存作弊方案"), self.tr("新方案名称"), parent=self.root)
        if name is None:
            return
        try:
            updated = self.config.copy_profile(name)
        except ValueError as error:
            messagebox.showerror(self.tr("无法保存方案"), self.tr(str(error)), parent=self.root)
            return
        self.apply_profile(updated)

    def delete_profile(self):
        if self.config.profile != DEFAULT_PROFILE and messagebox.askyesno(
            self.tr("删除作弊方案"), self.tr(f"删除「{self.config.profile}」并切回默认方案？"), default=messagebox.NO, parent=self.root
        ):
            self.apply_profile(self.config.delete_profile())

    def theme(self):
        self.restyle(dark=not self.config.dark)

    def resize_ui(self, scale):
        return scale == self.config.ui_scale or self.restyle(ui_scale=scale)

    def language_control(self, parent, *, caption=True):
        selector = ttk.Combobox(parent, values=tuple(LANGUAGES.values()), state="readonly", width=8,
                                style="Toolbar.TCombobox")
        selector.set(LANGUAGES[self.config.language])
        selector.pack(side="right")
        selector.bind("<<ComboboxSelected>>", lambda _: self.choose_language(selector))
        if caption:
            ttk.Label(parent, text=self.tr("语言"), style="Toolbar.TLabel").pack(side="right", padx=(0, 7))
        return selector

    def choose_language(self, selector):
        language = next(key for key, label in LANGUAGES.items() if label == selector.get())
        if language == self.config.language:
            return
        if not self.restyle(language=language):
            selector.set(LANGUAGES[self.config.language])

    def restyle(self, **changes):
        if self.busy or self.cheat_pending or self.faction_pending or self.force_pending:
            return False
        if changes.keys() == {"dark"} and not self.faction_panel:
            if not self.commit(**changes):
                return False
            palette = COLORS[self.config.dark]
            self.root.configure(bg=palette["bg"])
            self.style_widgets(palette)
            self.mode_text.set("浅色" if self.config.dark else "深色")
            self.display_menu.entryconfigure(0, label=self.mode_text.get())
            self.tree.tag_configure("stripe", background=palette["stripe"])
            self.tree.tag_configure("unchecked", foreground=palette["muted"])
            self.detail_text.configure(bg=palette["card"], fg=palette["ink"])
            self.detail_text.tag_configure("warning", foreground=palette["warning"])
            if self.log_panel:
                self.log_box.configure(background=palette["card"], foreground=palette["ink"])
            self.overlay.dirty = True
            return True
        previous = self.faction_panel
        connected = previous.game if previous else None
        visible = previous and previous.window.state() != "withdrawn"
        view = previous.view_state() if previous else None
        if not changes or self.commit(**changes):
            self.faction_panel = None
            self.status.set(self.status.raw)
            focused = self.root.focus_get()
            search_focus = focused is self.search_field
            list_focus = focused is self.tree
            scroll = self.tree.yview()[0]
            self.build()
            if search_focus:
                self.search_field.focus_set()
                self.search_field.icursor("end")
            elif list_focus:
                self.tree.focus_set()
            self.tree.yview_moveto(scroll)
            if self.selected is not None:
                self.tree.see(str(self.selected))
            if previous:
                self.faction_panel = FactionPanel(self, COLORS[self.config.dark])
                self.faction_panel.restore_view(connected, view, visible)
            return True
        return False

    # ttk uses string item IDs. Keep their mapping to config positions intact.
    def index(self):
        keys = self.tree.selection()
        return int(keys[0]) if keys else None

    def select_row(self, _=None):
        self.selected = self.index()
        item = self.config.entries[self.selected] if self.selected is not None else None
        last = self.latest_results.get(item.command) if item else None
        unsupported = self.unsupported_switch(item) if item else False
        key = (self.selected, item, last, unsupported)
        if self.detail_key == key:
            return
        self.detail_key = key
        state = "disabled" if self.selected is None else "!disabled"
        self.detail_button.state([state])
        for i in (0, 1):
            self.list_menu.entryconfigure(i, state="disabled" if self.selected is None else "normal")
        if self.selected is None:
            self.inspector_body.pack_forget()
            self.inspector_hint.pack(fill="x", anchor="n")
            return
        self.inspector_hint.pack_forget()
        self.inspector_body.pack(fill="both", expand=True)
        spec = SPECS.get(item.code)
        self.selected_label.set(spec.label if spec else "自定义指令")
        self.selected_command.set(item.command)
        self.inspector_toggle.configure(text=self.tr("取消勾选" if item.checked else "勾选"))
        self.selected_meta.set(f"{item.kind}  ·  {'已勾选' if item.checked else '未勾选'}")
        lines = []
        if unsupported:
            lines.append(self.tr("当前版本未适配此开关，执行时会跳过。"))
        if last:
            lines.append(self.tr("上次结果 · {0}").format(self.tr(last.status)) + "\n" + self.tr(last.detail))
        risk = spec.risk if spec else "请查看本机游戏文档确认指令效果和限制。"
        if risk:
            lines.append(self.tr(risk))
        self.details.set("\n\n".join(lines))
        self.detail_text.configure(state="normal")
        self.detail_text.delete("1.0", "end")
        self.detail_text.insert("end", self.details.get())
        if unsupported:
            self.detail_text.tag_add("warning", "1.0", "1.end")
        self.detail_text.configure(state="disabled")
        self.detail_text.yview_moveto(0)

    def sync_entries(self, entries):
        # Keep filtered items detached so clearing the input doesn't recreate the table.
        previous = self.counted_entries or ()
        if len(previous) > len(entries):
            self.tree.delete(*map(str, range(len(entries), len(previous))))
        for index, item in enumerate(entries):
            if index < len(previous) and previous[index] == item:
                continue
            spec = SPECS.get(item.code)
            image = self.icons["check" if item.checked else "empty"]
            values = (self.tr(spec.label if spec else "自定义"),
                      item.command, self.tr(item.kind))
            tags = ("stripe",) if index % 2 else ()
            if not item.checked:
                tags += ("unchecked",)
            if index < len(previous):
                self.tree.item(str(index), values=values, image=image, tags=tags)
            else:
                self.tree.insert("", "end", iid=str(index), values=values, image=image, tags=tags)
        self.counted_entries = entries
        totals = Counter(item.kind for item in entries)
        selected = Counter(item.kind for item in entries if item.checked)
        for kind, widget in self.kind_counts.items():
            widget.configure(text=f"{selected[kind]} / {totals[kind]}")
        self.checked_count = sum(selected.values())
        self.plan_count = len({item.identity for item in entries if item.checked})
        self.run_selected.state(["!disabled" if self.plan_count else "disabled"])

    def refresh(self):
        entries = tuple(self.config.entries)
        changed = self.counted_entries != entries
        if changed:
            self.sync_entries(entries)
        total = len(entries)
        filtering = bool(self.search.get() or self.kind_filter.get() != ALL_KINDS or self.checked_filter.get())
        if filtering:
            visible = tuple(i for i, _ in self.matches())
            checked = sum(entries[i].checked for i in visible)
        else:
            visible = tuple(range(total))
            checked = self.checked_count
        if visible != self.displayed_rows or changed:
            if self.selected not in visible:
                selected = self.tree.selection()
                if selected:
                    self.tree.selection_remove(*selected)
                    self.tree.focus("")
            if visible != self.displayed_rows or len(visible) < total:
                self.tree.set_children("", *map(str, visible))
            if visible != self.displayed_rows and filtering:
                self.tree.yview_moveto(0)
            self.displayed_rows = visible
        if self.search.get().strip() and len(visible) == 1:
            self.selected = visible[0]
        if self.selected in visible and self.index() != self.selected:
            self.tree.selection_set(str(self.selected))
            self.tree.focus(str(self.selected))
        self.select_row()
        hidden = self.checked_count - checked
        self.update_run_labels(hidden)
        counter = (self.tr("另有 {0} 条已勾选").format(hidden) if hidden else
                   self.tr("{0} / {1} 已勾选").format(checked, len(visible)))
        self.counter.configure(text=counter, style="Hidden.TLabel" if hidden else "Status.TLabel")
        if visible:
            self.empty_table.place_forget()
        else:
            self.empty_title.configure(text=self.tr("没有匹配的指令" if total else "当前方案无指令"))
            self.empty_reset.configure(text=self.tr("重置筛选" if total else "添加"),
                                       command=self.reset_filters if total else self.add)
            self.empty_table.place(relx=0.5, rely=0.5, y=self.px(13), anchor="center")
        self.list_menu.entryconfigure(3, state="normal" if checked < len(visible) else "disabled")
        self.list_menu.entryconfigure(4, state="normal" if checked else "disabled")
        self.list_menu.entryconfigure(5, state="normal" if self.previous_checks is not None else "disabled")
        self.reset_filter_button.state(["!disabled" if filtering else "disabled"])
        if self.previous_checks is None:
            self.undo_button.pack_forget()
        elif not self.undo_button.winfo_manager():
            self.undo_button.pack(side="left", after=self.log_toggle, padx=(0, 8))

    def matches(self):
        kind = self.kind_filter.get()
        return filtered_entries(self.config.entries, self.search.get(),
                                None if kind == ALL_KINDS else kind, self.checked_filter.get(), self.config.language)

    def update_run_labels(self, hidden):
        connected = self.ui_game is not None
        if connected:
            label = "执行全部勾选 · {0}" if hidden else "执行已选作弊 · {0}"
        else:
            label = "预览全部勾选 · {0}" if hidden else "预览已选 · {0}"
        text = self.tr(label).format(self.plan_count)
        if self.run_selected.cget("text") != text:
            self.run_selected.configure(text=text)
            self.fit_actions()
        if self._connected_label != connected:
            self._connected_label = connected
            self.run_one.configure(text=self.tr("仅执行此条" if connected else "仅预览此条"))

    def focus_search(self, _):
        if self.root.grab_current() is None:
            self.pages.select(0)
            self.search_field.focus_set()
            self.search_field.select_range(0, "end")
            return "break"

    def focus_first_match(self, _):
        first = next(iter(self.displayed_rows), None)
        if first is not None:
            self.tree.focus_set()
            self.tree.selection_set(str(first))
            self.tree.focus(str(first))
            self.tree.see(str(first))
        return "break"

    def filter_kind(self, kind):
        # A category link is a filter, never a change to the preset.
        selected = ALL_KINDS if self.kind_filter.get() == kind else kind
        self.kind_box.set(self.tr(selected))
        self.choose_kind(selected)

    def choose_kind(self, kind):
        self.kind_filter.set(kind)
        self.refresh()

    def reset_filters(self):
        self.kind_box.set(self.tr(ALL_KINDS))
        self.kind_filter.set(ALL_KINDS)
        self.checked_filter.set(False)
        self.search.set("")

    def set_matches(self, checked):
        entries = self.config.entries.copy()
        for index, item in self.matches():
            entries[index] = replace(item, checked=checked)
        self.save_checks(entries)

    def save_checks(self, entries):
        previous = self.config.entries
        if entries != previous and self.commit(entries=entries):
            self.previous_checks = previous
            self.refresh()

    def undo_checks(self):
        if self.previous_checks is not None and self.commit(entries=self.previous_checks):
            self.refresh()

    def click_row(self, event):
        iid = self.tree.identify_row(event.y)
        if iid and self.tree.identify_column(event.x) == "#0":
            self.tree.focus_set()
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self.select_row()
            self.toggle_checked(self.selected)
            return "break"
        return None

    def edit_row(self, event):
        iid = self.tree.identify_row(event.y)
        if iid and self.tree.identify_column(event.x) != "#0":
            self.edit_entry(int(iid))
        return "break"

    def toggle_checked(self, index):
        if index is not None:
            entries = self.config.entries.copy()
            item = entries[index]
            entries[index] = replace(item, checked=not item.checked)
            self.save_checks(entries)
        return "break"

    def add(self):
        self.edit_entry(None)

    def edit(self):
        if (index := self.index()) is not None:
            self.edit_entry(index)

    def delete(self):
        if (index := self.index()) is not None:
            item = self.config.entries[index]
            if not messagebox.askyesno(self.tr("删除指令"), self.tr(f"从当前方案删除「{item.command}」？"), default=messagebox.NO, parent=self.root):
                return
            updated = self.config.entries.copy()
            updated.pop(index)
            if self.commit(entries=updated):
                self.selected = min(index, len(updated) - 1) if updated else None
                self.refresh()

    def dialog_table_width(self):
        parent = self.root.winfo_width()
        available = self.root.winfo_screenwidth() - 100
        if parent > 640:
            available = min(available, parent - 76)
        return min(self.px(760), available)

    def fit_table_dialog(self, window):
        # Make the table scroll first; keep the confirmation and cancel buttons visible.
        window.update_idletasks()
        limit = self.root.winfo_screenheight() - 96
        if self.root.winfo_height() >= 600:
            limit = min(limit, self.root.winfo_height() - 28)
        if window.winfo_reqheight() > limit:
            window.geometry(f"{window.winfo_reqwidth()}x{limit}")
        self.center_dialog(window, min(limit, window.winfo_reqheight()))

    def center_dialog(self, window, height=None):
        # Keep the OS placement for a window on a secondary display.
        x, y = self.root.winfo_rootx(), self.root.winfo_rooty()
        if not self.root.winfo_ismapped() or not (-20 <= x < self.root.winfo_screenwidth()
                                                 and -20 <= y < self.root.winfo_screenheight()):
            return
        width = window.winfo_reqwidth()
        height = height or window.winfo_reqheight()
        left = min(self.root.winfo_screenwidth()-width-12, x+(self.root.winfo_width()-width)//2)
        top = min(self.root.winfo_screenheight()-height-80, y+(self.root.winfo_height()-height)//2)
        window.geometry(f"+{max(0,left)}+{max(0,top)}")

    def dialog(self, title):
        window = tk.Toplevel(self.root)
        window.title(self.tr(title))
        window.configure(bg=COLORS[self.config.dark]["bg"])
        window.transient(self.root)
        window.resizable(False, False)
        window.grab_set()
        window.bind("<Escape>", lambda _: window.destroy())
        form = ttk.Frame(window, padding=20)
        form.pack(fill="both", expand=True)
        form.columnconfigure(1, weight=1)
        return window, form

    def dialog_actions(self, window, form, row, submit, label="保存", *, enter_anywhere=True):
        buttons = ttk.Frame(form)
        buttons.grid(row=row, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(buttons, text=self.tr("取消"), width=0, command=window.destroy).pack(side="left", padx=(0, 8))
        confirm = ttk.Button(buttons, text=self.tr(label), width=0, command=submit, style="Accent.TButton")
        confirm.pack(side="left")
        if enter_anywhere:
            window.bind("<Return>", lambda _: submit())
        else:
            confirm.bind("<Return>", lambda _: confirm.invoke())
        return confirm

    def edit_entry(self, index):
        item = self.config.entries[index] if index is not None else None
        window, form = self.dialog("编辑作弊码" if item else "添加作弊码")
        code = tk.StringVar(value=item.command.split()[0] if item else "")
        params = tk.StringVar(value=item.params if item else "")
        param_label = self.display_text("参数")
        description = self.display_text()
        kinds = {self.tr(value): value for value in KINDS}
        kind = tk.StringVar(value=self.tr(item.kind if item else ONCE))
        checked = tk.BooleanVar(value=item.checked if item else True)
        known = {spec.name.split()[0]: spec.name.partition(" ")[2] for spec in (*PRESETS, *SUPPLY_PRESETS, *RECOMMENDED_PRESETS)}
        ttk.Label(form, text=self.tr("作弊码")).grid(row=0, column=0, sticky="w", padx=(0, 12))
        command_field = ttk.Combobox(form, textvariable=code, values=tuple(known), width=42)
        command_field.grid(row=0, column=1, sticky="ew")
        ttk.Label(form, textvariable=param_label).grid(row=1, column=0, sticky="w", pady=(10, 0))
        ttk.Entry(form, textvariable=params).grid(row=1, column=1, pady=(10, 0), sticky="ew")
        ttk.Label(form, text=self.tr("类型")).grid(row=2, column=0, sticky="w", pady=(10, 0))
        category = ttk.Combobox(form, textvariable=kind, values=tuple(kinds), state="readonly")
        category.grid(row=2, column=1, pady=(10, 0), sticky="ew")
        ttk.Checkbutton(form, text=self.tr("勾选到当前方案"), variable=checked).grid(row=3, column=1, sticky="w", pady=(8, 0))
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
                kind.set(self.tr(TARGET if using_province else spec.kind))

        watch_input(window, code, describe_code)
        watch_input(window, params, describe_code)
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
                new = entry(command, kinds[kind.get()], checked.get())
                if new.code in DEDICATED_CODES:
                    raise ValueError("请从专用界面填写目标并确认。")
            except ValueError as error:
                messagebox.showerror(self.tr("指令格式有误"), self.tr(str(error)), parent=window)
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
                if self.selected is not None and str(self.selected) == selected:
                    self.tree.see(selected)
                else:
                    self.status.set("已保存。清除筛选可查看这条指令。")
                window.destroy()

        self.dialog_actions(window, form, 5, submit)
        command_field.focus_set()
        command_field.select_range(0, "end")

    def settings(self):
        window, form = self.dialog("快捷键设置")
        value = tk.StringVar(value=self.config.hotkeys["show"])
        ttk.Label(form, text=self.tr("打开主界面")).grid(row=0, column=0, sticky="w", padx=(0, 15), pady=4)
        field = ttk.Entry(form, textvariable=value, width=18)
        field.grid(row=0, column=1, pady=4, sticky="ew")
        console_keys = {self.tr(key): key for key in CONSOLE_KEYS}
        key = tk.StringVar(value=self.tr(self.config.console_key))
        ttk.Label(form, text=self.tr("游戏控制台键")).grid(row=1, column=0, sticky="w", pady=4)
        ttk.Combobox(form, textvariable=key, values=tuple(console_keys),
                     state="readonly").grid(row=1, column=1, sticky="ew")
        hint = ttk.Label(form, style="Muted.TLabel", wraplength=self.px(430))
        hint.grid(row=2, column=0, columnspan=2, pady=(10, 0), sticky="w")

        def validate(*_):
            try:
                parse_hotkey(value.get().strip())
            except ValueError:
                hint.configure(text=self.tr("请输入有效的按键组合，例如 Ctrl+Shift+F6。"), style="Hidden.TLabel")
                confirm.state(["disabled"])
            else:
                hint.configure(text=self.tr("默认 F6，仅在游戏位于前台时打开主界面。"), style="Muted.TLabel")
                confirm.state(["!disabled"])

        def submit():
            shortcut = value.get().strip()
            try:
                binding = parse_hotkey(shortcut)
            except ValueError as error:
                messagebox.showerror(self.tr("快捷键有误"), self.tr(str(error)), parent=window)
                return
            if self.commit(hotkeys={"show": shortcut}, console_key=console_keys[key.get()]):
                self.listener.open_key = binding
                window.destroy()
                self.restyle()

        confirm = self.dialog_actions(window, form, 3, submit, enter_anywhere=False)
        field.bind("<Return>", lambda _: confirm.invoke())
        ttk.Button(form, text=self.tr("还原 F6"), width=0, style="Toolbar.Quiet.TButton",
                   command=lambda: value.set("F6")).grid(row=3, column=0, sticky="w", pady=(14, 0))
        watch_input(window, value, validate)
        validate()
        window.update_idletasks()
        self.center_dialog(window)
        field.focus_set()
        field.select_range(0, "end")

    def draw_log(self):
        if not self.log_visible:
            return
        first, last = self.log_box.yview()
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.insert("end", "\n".join(stamp + "  " + self.tr(message)
                                              for stamp, _, message in (line.partition("  ") for line in self.notes)))
        if last >= 1 or first == last:
            self.log_box.see("end")
        else:
            self.log_box.yview_moveto(first)
        self.log_box.configure(state="disabled")

    def record(self, message):
        item = f"{datetime.now():%H:%M:%S}  {message}"
        self.notes.append(item)
        self.pending_log.append(item)
        if self.log_flush is None:
            self.log_flush = self.root.after_idle(self.flush_log)

    def flush_log(self):
        self.log_flush = None
        if not self.pending_log:
            return
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            with (DATA / "activity.log").open("a", encoding="utf-8") as output:
                output.write("\n".join(self.pending_log) + "\n")
        except OSError:
            self.status.set("执行记录无法写入磁盘")
        self.pending_log.clear()
        self.draw_log()

    def open_from_game(self, game, serial):
        if self.exiting or not game.active() or not self.inventory or self.listener.interrupt != serial:
            return
        if self.busy or self.cheat_pending or self.faction_pending or self.force_pending:
            return
        self.ui_game = game
        self.refresh_connection_label()
        if self.session == (game.pid, game.hwnd) and self.latest_results:
            self.status.set(self.result_summary())
        else:
            self.status.set("已连接游戏窗口。执行前请暂停游戏。")
        self.show_main()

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
        self.refresh_connection_label()
        return self.ui_game

    def fit_connection(self, width):
        label = self.connection_label
        if label is None:
            return
        text = self.connection.get()
        space = width - self.connection_dot.winfo_reqwidth() - 12
        if width > 1 and int(self.root.tk.call("font", "measure", self.face(16), text)) > space:
            text = self.config.hotkeys["show"]
        if label.cget("text") != text:
            label.configure(text=text)

    def refresh_connection_label(self):
        state = "已找到游戏窗口" if self.ui_game else "未连接游戏"
        message = f"{state}  ·  {self.config.hotkeys['show']}"
        if self.connection.raw != message:
            self.connection.set(message)
            if self.connection_label:
                self.fit_connection(self.connection_label.master.winfo_width())
            if hasattr(self, "return_button") and self.return_button.winfo_exists():
                self.return_button.state(["!disabled" if self.ui_game else "disabled"])
            self.connection_dot.configure(style="Connected.TLabel" if self.ui_game else "Status.TLabel")
            if hasattr(self, "run_one") and self.run_one.winfo_exists():
                shown = sum(self.config.entries[i].checked for i in self.displayed_rows)
                self.update_run_labels(self.checked_count - shown)

    def return_to_game(self):
        game = self.game_for_ui()
        if not game or not game.activate():
            self.status.set("请从 Windows 任务栏切回游戏。")

    def request_cheat(self, action, config=None, *, filtered_preview=False):
        if self.busy or self.cheat_pending or self.faction_pending or self.force_pending:
            self.status.set("请等待当前操作完成。")
            return
        game = self.game_for_ui()
        ready = game is not None and getattr(self.listener, "healthy", False)
        config = config or self.config
        managed = self.managed if game and self.session == (game.pid, game.hwnd) else set()
        plan = execution_plan(config.entries, action, managed)
        count = len(plan)
        if not count:
            self.pages.select(0)
            self.status.set("当前方案没有可执行的已选指令。请在作弊列表勾选对应项目。")
            return

        single = action == "all" and config is not self.config and count == 1
        title = "仅执行此条" if single else CHEAT_BUTTONS[action]
        if not ready and action == "all":
            title = "仅预览此条" if single else "预览所选"
        window, form = self.dialog(title)
        window.resizable(True, True)
        form.columnconfigure(0, weight=1)
        form.columnconfigure(1, weight=0)
        form.rowconfigure(2, weight=1)
        width = self.dialog_table_width()
        heading = self.tr(title)
        if not single:
            heading += "   " + (self.tr("1 条指令") if count == 1 else self.tr("{0} 条指令").format(count))
        results = len(execution_rows(config.entries, action, managed))
        if results != count:
            heading += " · " + self.tr("{0} 项结果").format(results)
        ttk.Label(form, text=heading, font=self.face(22, "bold"), wraplength=width).grid(
            row=0, columnspan=2, sticky="w")
        metadata = [self.tr("仅含当前可见的勾选项")] if filtered_preview else []
        hidden = 0
        if config is self.config:
            metadata.append(self.tr("当前方案 {0}").format(self.profile_name.get()))
            visible = {config.entries[index].identity for index in self.displayed_rows if config.entries[index].checked}
            hidden = sum(item.identity not in visible for item in plan)
            if hidden:
                metadata.append(self.tr("含列表外 {0} 条指令").format(hidden))
        unsupported = {item for item in plan if self.unsupported_switch(item)}
        if unsupported:
            metadata.append(self.tr("版本未适配，预计跳过 {0} 条").format(len(unsupported)))
        if metadata:
            info_style = "Hidden.TLabel" if hidden or unsupported else "Status.TLabel"
            ttk.Label(form, text="   ·   ".join(metadata), style=info_style, wraplength=width).grid(
                row=1, columnspan=2, sticky="w", pady=(2, 6))
        table = ttk.Treeview(form, columns=("effect", "command", "kind"), show="headings",
                             height=min(6, count), selectmode="browse", style="Preset.Treeview")
        for column, label, fraction in (("effect", "效果", .37), ("command", "指令", .38), ("kind", "类型", .25)):
            table.heading(column, text=self.tr(label), anchor="w")
            table.column(column, width=int(width * fraction), anchor="w")
        colors = COLORS[self.config.dark]
        table.tag_configure("unsupported", foreground=colors["warning"])
        table.tag_configure("stripe", background=colors["stripe"])
        for index, item in enumerate(plan):
            spec = SPECS.get(item.code)
            tags = ("stripe",) if index % 2 else ()
            kind = item.kind
            if item in unsupported:
                tags += ("unsupported",)
                kind = "预计跳过"
            table.insert("", "end", iid=str(index), tags=tags,
                         values=(self.tr(spec.label if spec else "自定义指令"), item.command, self.tr(kind)))
        table.grid(row=2, column=0, sticky="nsew", pady=(4, 0))
        scrollbar = ttk.Scrollbar(form, orient="vertical", command=table.yview)
        scrollbar.grid(row=2, column=1, sticky="ns", pady=(4, 0))
        table.configure(yscrollcommand=scrollbar.set)
        lines = []
        if single:
            spec = SPECS.get(plan[0].code)
            if spec and spec.risk:
                lines.append(self.tr(spec.risk))
            elif not spec:
                lines.append(self.tr("请查看本机游戏文档确认指令效果和限制。"))
        elif action == "all":
            lines.append(self.tr("部分指令会影响 AI，也可能产生无法撤销的效果。"))
            if any(item.canonical == "tp" and item.kind == SWITCH for item in plan):
                lines.append(self.tr("鼠标传送安排在最后。请在控制台关闭后点选目的地。"))
        elif action == "leader":
            lines.append(self.tr("请在游戏中先选中一名有效的陆军将领。"))
        if ready:
            lines.append(self.tr("请确认已进入本地单人非铁人存档，游戏已暂停。"))
        elif game is None:
            lines.append(self.tr("预览模式。进入单人非铁人地图后，按 {0} 打开主界面，再执行。").format(
                self.config.hotkeys["show"]))
        else:
            lines.append(self.tr("键鼠监听未启动。重新打开管理器后再执行。"))
        ttk.Label(form, text="\n".join(lines), wraplength=width, justify="left",
                  font=self.face(17)).grid(row=3, columnspan=2, sticky="w", pady=(8, 0))

        def begin():
            if not ready:
                return
            if self.exiting or self.busy or self.cheat_pending or self.faction_pending or self.force_pending or not game.valid():
                self.status.set("当前游戏会话已变更，或有操作正在执行。")
                window.destroy()
                return
            self.confirmed_game = game
            window.destroy()
            self.queue_cheat(action, game, config)

        confirm = self.dialog_actions(window, form, 4, begin, label="执行并返回游戏", enter_anywhere=False)
        if not ready:
            confirm.state(["disabled"])
        if 0 < hidden < count and action == "all":
            # Change only this preview. A second, explicit confirmation is still required.
            def preview_visible():
                rows = [item for item in plan if item.identity in visible]
                window.destroy()
                self.request_cheat("all", replace(config, entries=rows), filtered_preview=True)

            ttk.Button(form, text=self.tr("仅预览可见勾选项"), command=preview_visible,
                       width=0, style="Toolbar.TButton").grid(row=4, column=0, sticky="w", pady=(14,0))
        elif filtered_preview:
            def preview_all():
                window.destroy()
                self.request_cheat("all")

            ttk.Button(form, text=self.tr("返回全部预览"), command=preview_all, width=0,
                       style="Toolbar.TButton").grid(row=4, column=0, sticky="w", pady=(14,0))
        self.fit_table_dialog(window)
        table.focus_set()

    def queue_cheat(self, action, game, config):
        managed = self.managed if self.session == (game.pid, game.hwnd) else set()
        self.latest_results = {command: CommandResult(command, "未执行", "本次尚无此指令的执行记录。")
                               for command in execution_rows(config.entries, action, managed)}
        self.results_title = ("仅执行此条" if action == "all" and config is not self.config
                              and len(config.entries) == 1 else CHEAT_BUTTONS[action])
        self.results_outcome = "正在执行…"
        self.listener.execution_pending = True
        self.cheat_pending = (action, game, config, FocusHandoff(time.monotonic() + 8))
        self.refresh_result_card()
        self.overlay.begin(game, self.results_title)
        self.status.set("等待游戏回到前台并松开键鼠…")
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
            if not messagebox.askokcancel(self.tr("连接游戏"), self.tr("请确认已进入本地单人非铁人地图，且游戏已暂停。"), parent=self.root):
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
        self.queue_cheat("refill", game, replace(self.config, entries=[entry(command, ADJUST)]))

    def request_equipment(self):
        game = self.supply_game()
        if not game:
            return
        window, form = self.dialog("指定装备补充")
        progress = ttk.Label(form, text=self.tr("正在读取本局启用模组的装备和中文名称…"))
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
            progress.configure(text=self.tr(error or "未读取到可选装备型号。"), wraplength=self.px(540))
            ttk.Button(form, text=self.tr("关闭"), command=window.destroy).grid(row=1, column=1, sticky="e", pady=(10, 0))
            return
        window.resizable(True, True)
        form.columnconfigure(0, weight=1)
        form.rowconfigure(2, weight=1)
        progress.configure(font=self.face(20, "bold"))
        search = tk.StringVar()
        amount = tk.StringVar(value="1000")
        search_bar = ttk.Frame(form)
        search_bar.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(6, 8))
        ttk.Label(search_bar, text=self.tr("名称或型号 ID")).pack(side="left", padx=(0, 8))
        field = ttk.Entry(search_bar, textvariable=search, width=12)
        field.pack(side="left", fill="x", expand=True)

        def clear_search():
            search.set("")
            field.focus_set()

        clear = ttk.Button(search_bar, text=self.tr("清除搜索"), command=clear_search, style="Toolbar.TButton")
        clear.pack(side="right", padx=(8, 0))
        rows = max(3, min(10, (window.winfo_screenheight() - self.px(290)) // self.px(37)))
        table = ttk.Treeview(form, show="headings", columns=("name", "model", "year"), selectmode="browse", height=rows)
        for key, title, width in (("name", "中文型号", 205), ("model", "型号 ID", 245), ("year", "年代", 62)):
            table.heading(key, text=self.tr(title))
            table.column(key, width=self.px(width), anchor="center" if key == "year" else "w")
        table.grid(row=2, column=0, columnspan=2, sticky="nsew")
        bar = ttk.Scrollbar(form, orient="vertical", command=table.yview)
        bar.grid(row=2, column=2, sticky="ns")
        table.configure(yscrollcommand=bar.set)
        ttk.Label(form, text=self.tr("补充数量")).grid(row=3, column=0, sticky="w", pady=(8, 0))
        amount_field = ttk.Entry(form, textvariable=amount, width=12)
        amount_field.grid(row=3, column=1, sticky="ew", pady=(8, 0))
        choices = {model.model: model for model in models}
        for model in models:
            table.insert("", "end", iid=model.model, values=(model.label, model.model, model.year or "—"))

        empty = ttk.Label(table, text=self.tr("没有匹配的装备"), style="CardMuted.TLabel")
        hint = ttk.Label(form, style="Muted.TLabel")
        hint.grid(row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))

        def check_input(*_):
            try:
                supply_quantity(amount.get())
            except ValueError:
                message = self.tr("数量须为 1 到 999,999,999 的整数。")
            else:
                message = "" if table.selection() else self.tr("请先选中一种装备型号。")
            hint.configure(text=message)
            confirm.state(["disabled" if message else "!disabled"])

        def filter_models(*_):
            query = search.get()
            visible = [key for key, model in choices.items() if model.matches(query)] if query.strip() else list(choices)
            selected = table.selection()
            if selected and selected[0] not in visible:
                table.selection_remove(*selected)
            table.set_children("", *visible)
            if table.selection():
                table.see(table.selection()[0])
            else:
                table.yview_moveto(0)
            progress.configure(text=self.tr("匹配装备 · {0} / {1}").format(len(visible), len(choices)))
            clear.state(["!disabled" if query else "disabled"])
            if visible:
                empty.place_forget()
            else:
                empty.place(relx=0.5, rely=0.5, anchor="center")
            check_input()

        def submit():
            try:
                selection = table.selection()
                if not selection:
                    raise ValueError("请先选中一种装备型号。")
                command = equipment_command(choices[selection[0]], amount.get())
            except ValueError as failure:
                messagebox.showerror(self.tr("补充装备"), self.tr(str(failure)), parent=window)
                return
            if self.busy or self.cheat_pending or self.faction_pending or self.force_pending or not game.valid():
                self.status.set("游戏会话已变更，或有操作正在执行。")
                window.destroy()
                return
            window.destroy()
            self.queue_supplies(game, command)

        confirm = self.dialog_actions(window, form, 5, submit, label="补充所选装备", enter_anywhere=False)
        table.bind("<<TreeviewSelect>>", check_input)
        amount_field.bind("<Return>", lambda _: confirm.invoke())
        watch_input(window, amount, check_input)
        watch_input(window, search, filter_models)
        filter_models()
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
            if not messagebox.askokcancel(self.tr("读取当前军备"), self.tr("请确认已进入本地单人非铁人地图，且游戏已暂停。"), parent=self.root):
                return
            self.confirmed_game = game
        self.queue_force(service, game)

    def queue_force(self, service, game, approved=None):
        self.listener.execution_pending = True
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
                    with Console(keyboard, asset, ocr, CONSOLE_KEYS[config.console_key], inventory["version"],
                                 profile=profile) as console:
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
        ttk.Label(form, text=self.tr(plan.note), wraplength=self.px(575), justify="left").grid(
            row=0, column=0, columnspan=2, sticky="w")
        if plan.rows:
            table = ttk.Treeview(form, show="headings", columns=("model", "demand", "stock", "amount"),
                                 height=min(len(plan.rows), 7))
            labels = ("型号", "现役" if plan.service == "navy" else "目标库存",
                      "库存", "排产" if plan.service == "navy" else "补入")
            for key, text, width in zip(table["columns"], labels, (290, 78, 78, 78)):
                table.heading(key, text=self.tr(text))
                table.column(key, width=self.px(width), anchor="w" if key == "model" else "center")
            for row in plan.rows:
                table.insert("", "end", values=(f"{row.item.label} · {row.item.model}", row.deployed,
                                                "—" if plan.service == "navy" else row.before, row.amount))
            bar = ttk.Scrollbar(form, orient="vertical", command=table.yview)
            table.configure(yscrollcommand=bar.set)
            table.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
            bar.grid(row=1, column=2, sticky="ns", pady=(10, 0))
            if plan.service == "navy":
                ttk.Label(form, text=self.tr("\n".join(
                    row.item.label + " · " + "、".join(name for _, name in row.item.modules)
                    for row in plan.rows)), wraplength=self.px(575)).grid(row=2, column=0, columnspan=2, sticky="w")
        if any(row.amount for row in plan.rows):
            def submit():
                window.destroy()
                if not (self.busy or self.cheat_pending or self.faction_pending or self.force_pending):
                    self.queue_force(plan.service, game, plan)
            self.dialog_actions(window, form, 3, submit, label="一键应用")
        else:
            ttk.Label(form, text=self.tr("本次没有需要提交的项目。")).grid(row=3, column=0, sticky="w", pady=(8, 0))
            ttk.Button(form, text=self.tr("关闭"), command=window.destroy).grid(row=3, column=1, sticky="e")

    def start_cheat(self, action, game, serial, config):
        if self.session != (game.pid, game.hwnd):
            self.session = (game.pid, game.hwnd)
            self.managed.clear()
        self.busy = True
        self.status.set(f"正在执行 · {self.results_title}")
        self.refresh_result_card()
        self.overlay.update("正在连接控制台并确认游戏版本…")
        inventory = self.inventory

        def work():
            def log(message):
                self.events.put(("log", message))

            def progress(detail, index, total):
                self.events.put(("cheat_progress", (detail, index, total)))

            def on_result(row):
                self.events.put(("command_result", row))

            outcome = "执行中断 · 可查看执行记录"
            failed = True
            try:
                source = Path(inventory["game"]) / "gfx/interface/console_win_bg.dds"
                try:
                    profile = game_data(game, inventory)
                except (OSError, ValueError):
                    profile = None
                keyboard = GameInput(game, lambda: self.listener.cancellation(serial))
                wait_modifiers(keyboard)
                ocr = OCR()
                try:
                    with Console(keyboard, source, ocr, CONSOLE_KEYS[config.console_key], inventory["version"],
                                 NativeSwitches(game), profile) as console:
                        outcome = run(console, config.entries, action, self.managed, inventory["commands"], log, progress, on_result)
                    failed = False
                finally:
                    ocr.close()
            except (Interrupted, OSError, RuntimeError, ValueError) as error:
                outcome = str(error)
                log(str(error))
            except Exception as error:
                log(f"执行中断（{type(error).__name__}）：{error}")
            finally:
                self.events.put(("idle", (outcome, failed)))

        threading.Thread(target=work, daemon=True, name="HOI4 command dispatch").start()

    def open_factions(self, game=None, *, page=None):
        if game is None:
            game = self.game_for_ui()
        if game is not None:
            self.ui_game = game
        if self.faction_panel is None or not self.faction_panel.window.winfo_exists():
            self.faction_panel = FactionPanel(self, COLORS[self.config.dark])
        self.faction_panel.open(game)
        if page:
            self.faction_panel.tabs.select(self.faction_panel.tool_pages[page])

    def load_territory_catalog(self, picker):
        game, inventory, kind = picker.panel.game, self.inventory, picker.kind
        if not inventory:
            picker.finish((), "尚未读取本机游戏目录，请稍后重新打开地图搜索。")
            return

        def work():
            places, error = (), ""
            try:
                if game and game.valid():
                    source, profile = game.exe.parent, game_data(game, inventory)
                else:
                    source, profile = Path(inventory["game"]), Path(inventory["user_dir"])
                places = territory_catalog(source, profile, kind)
            except (OSError, RuntimeError, ValueError) as failure:
                error = self.tr("地图数据读取失败。{0}").format(failure)
            self.events.put(("territory_catalog", (picker, places, error)))

        threading.Thread(target=work, daemon=True, name="Map catalogue").start()

    def queue_faction(self, panel, request):
        if self.busy or self.faction_pending or self.cheat_pending or self.force_pending:
            panel.status.set("已有操作正在执行。")
            return False
        if not getattr(self.listener, "healthy", False) or not self.inventory or not panel.game or not panel.game.valid():
            panel.status.set("请进入本地单人游戏，再从主界面重新打开阵营管理。")
            return False
        if self.confirmed_game != panel.game:
            if not messagebox.askokcancel(self.tr("确认当前会话"), self.tr("请确认已进入本地单人非铁人存档，并先暂停游戏。"),
                                         parent=panel.window):
                return False
            self.confirmed_game = panel.game
        panel.status.set("即将切回游戏。若 Windows 阻止切换，请在 15 秒内手动返回游戏。")
        game = panel.game
        self.listener.execution_pending = True
        self.faction_pending = (panel, game, request, FocusHandoff(time.monotonic() + 15))
        game.activate()
        return True

    def start_faction(self, panel, request, serial):
        game = panel.game
        self.busy = True
        inventory, config = self.inventory, self.config
        has_aliases = bool(panel.aliases)
        known_catalog = (panel.ideologies, panel.autonomy_levels, panel.civil_ideologies) if panel.catalog_ready else None
        panel.status.set("正在等待游戏回执。")

        def work():
            current, aliases, loaded_catalog = None, None, None
            surrender_state = map_preview = report = None
            try:
                profile = game_data(game, inventory)
                source = Path(inventory["game"])
                asset = source / "gfx/interface/console_win_bg.dds"
                definitions = known_catalog
                if definitions is None:
                    try:
                        loaded_catalog = definitions = country_catalog(source, profile)
                    except (OSError, ValueError) as error:
                        self.events.put(("log", f"未能读取本局政体目录：{error}"))
                governments, levels, civil_ideologies = definitions or ({}, {}, ())
                keyboard = GameInput(game, lambda: self.listener.cancellation(serial))
                wait_modifiers(keyboard)
                ocr = OCR()
                try:
                    with Console(keyboard, asset, ocr, CONSOLE_KEYS[config.console_key], inventory["version"],
                                 profile=profile) as console:
                        session = FactionSession(console, profile, tuple(governments), tuple(levels), civil_ideologies)
                        if request is None:
                            current, status = session.snapshot(), "已刷新本局国家、阵营和成员。"
                        elif isinstance(request, CountryEdit):
                            current, status = session.apply_country(request, game.started_at())
                        elif isinstance(request, CivilWar):
                            current, status = session.start_civil_war(request, config.language)
                        elif isinstance(request, SurrenderQuery):
                            current = session.snapshot()
                            surrender_state = session.read_surrender(request.loser)
                            status = "已读取最新投降进度和交战对手。"
                        elif isinstance(request, Surrender):
                            current, report = session.start_surrender(request)
                            status = report.message
                        elif isinstance(request, MapQuery):
                            current = session.snapshot()
                            check_country(request.recipient, current)
                            map_preview = session.read_map(game.exe.parent, request)
                            status = "已读取当前归属与控制权。"
                        elif isinstance(request, MapChange):
                            current, report = session.apply_map(game.exe.parent, request.preview)
                            status = report.message
                        elif isinstance(request, TargetCommand):
                            current, status = session.apply_target(request, inventory["commands"])
                        else:
                            current, status = session.apply(request)
                finally:
                    ocr.close()
                if not has_aliases:
                    aliases = chinese_aliases(inventory["game"], profile)
            except Exception as error:
                status = str(error) or type(error).__name__
                if report is None:
                    if isinstance(request, MapChange):
                        report = MapResult("已拒绝", status, request.preview)
                    elif isinstance(request, Surrender):
                        report = SurrenderResult("已拒绝", status, request)
            self.events.put(("faction_result", (panel, game, request, current, status, aliases, loaded_catalog,
                                                surrender_state, map_preview, report)))

        threading.Thread(target=work, daemon=True, name="HOI4 faction dispatch").start()

    def poll(self):
        try:
            while True:
                kind, data = self.events.get_nowait()
                if kind == "open_manager" and not self.exiting:
                    self.open_from_game(*data)
                elif kind == "audit":
                    self.inventory = data
                    self.select_row()
                    self.listener.allowed = frozenset(path.casefold() for path in data["paths"])
                    mod = " · 56 之路已安装" if data["mods"] else ""
                    self.status.set(f"已找到 HOI4 {data['version']} · 进入地图后使用{mod}")
                    self.record(f"已从本机文档识别 {sum(row['documented'] for row in data['presets'])} / 19 条预设。游戏效果待实测。")
                    if not getattr(self.listener, "healthy", False):
                        self.status.set("Windows 快捷键监听未启动")
                        self.record("无法建立键盘或鼠标监听。")
                elif kind in ("log", "error"):
                    self.record(data)
                    if kind == "error":
                        self.status.set("未识别到游戏安装")
                elif kind == "cheat_progress":
                    self.overlay.update(*data)
                elif kind == "command_result":
                    self.latest_results[data.command] = data
                elif kind == "idle":
                    self.busy = False
                    outcome, failed = data
                    self.results_outcome = outcome
                    self.select_row()
                    self.refresh_result_card()
                    self.status.set(outcome if failed else self.result_summary())
                    self.finish_overlay(outcome, failed)
                elif kind == "equipment_catalog":
                    self.show_equipment(*data)
                elif kind == "territory_catalog":
                    picker, places, error = data
                    if not self.exiting:
                        picker.finish(places, error)
                elif kind == "faction_result":
                    self.busy = False
                    panel, game, request, current, status, aliases, catalog, surrender_state, map_preview, report = data
                    if panel.window.winfo_exists() and game == panel.game and not self.exiting:
                        panel.finish(current, status, aliases, catalog)
                        if surrender_state and current and panel.window.state() != "withdrawn":
                            panel.show_surrender(current, surrender_state)
                        if map_preview:
                            panel.show_map_preview(map_preview)
                        elif isinstance(request, MapQuery):
                            panel.map_failed(request, status)
                        if isinstance(report, MapResult):
                            panel.show_map_result(report)
                        elif isinstance(report, SurrenderResult):
                            panel.show_surrender_result(report)
                    self.record("阵营管理 · " + status)
                    if isinstance(report, SurrenderResult) and report.score is not None:
                        self.record(f"{report.request.winner.tag} · 游戏返回的和谈总点数 {report.score:,}")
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
                    self.results_outcome = note
                    self.select_row()
                    self.refresh_result_card()
                    self.record(note)
                    self.finish_overlay(note, failed=True)
                    if self.root.state() == "iconic":
                        self.show_main()
            elif not self.busy and handoff.observe(now, game.active(), controls_released(), self.listener.interrupt):
                self.cheat_pending = None
                self.start_cheat(action, game, handoff.serial, config)
        if self.faction_pending:
            panel, game, request, handoff = self.faction_pending
            now = time.monotonic()
            if self.exiting or not panel.window.winfo_exists() or panel.game != game:
                self.faction_pending = None
            elif not game.valid() or now >= handoff.deadline:
                self.faction_pending = None
                status = "连接超时，未发送命令。请从游戏前台重新连接。"
                panel.status.set(status)
                if isinstance(request, MapQuery):
                    panel.map_failed(request, status)
                elif isinstance(request, MapChange):
                    panel.show_map_result(MapResult("已拒绝", status, request.preview))
                elif isinstance(request, Surrender):
                    panel.show_surrender_result(SurrenderResult("已拒绝", status, request))
            elif not self.busy and handoff.observe(now, game.active(), controls_released(), self.listener.interrupt):
                self.faction_pending = None
                self.start_faction(panel, request, handoff.serial)
        self.listener.execution_pending = bool(self.busy or self.cheat_pending or self.faction_pending or self.force_pending)
        if self.exiting and not self.busy:
            if self.log_flush is not None:
                self.root.after_cancel(self.log_flush)
                self.flush_log()
            self.root.destroy()
            return
        now = time.monotonic()
        if not self.exiting and now >= self.next_connection_poll and self.root.state() in {"normal", "zoomed"}:
            self.next_connection_poll = now + 1.0
            self.game_for_ui()
        self.overlay.tick(COLORS[self.config.dark])
        self.root.after(45, self.poll)

    def finish_overlay(self, outcome, failed):
        counts = Counter(item.status for item in self.latest_results.values())
        summary = " · ".join(f"{self.tr(label)} {counts[status]}"
                             for status, label in zip(RESULT_ORDER, RESULT_SHORT) if counts[status])
        self.overlay.finish(outcome, failed, summary, any(status != "已确认" for status in counts))

    def close(self):
        self.listener.close()
        self.exiting = True


def main(background=False):
    enable_dpi()
    root = tk.Tk()
    if background:
        root.withdraw()
    App(root, background)
    root.mainloop()
