"""Search installed map data without sending input to the game."""

import tkinter as tk
from tkinter import ttk

from .target_tools import MAP_ACTIONS, search_places
from .ui_utils import watch_input


class TerritoryPicker:
    def __init__(self, panel, kind, choose):
        self.panel, self.kind, self.choose = panel, kind, choose
        self.tr = panel.tr
        self.places = ()
        self.visible = ()
        app = panel.app
        self.window = window = tk.Toplevel(panel.window)
        window.title(self.tr("搜索地图"))
        window.transient(panel.window)
        window.geometry(f"{min(820, window.winfo_screenwidth() - 50)}x{min(560, window.winfo_screenheight() - 100)}")
        window.minsize(520, 350)
        window.bind("<Escape>", lambda _: window.destroy())
        window.grab_set()
        content = ttk.Frame(window, padding=16)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text=self.tr(MAP_ACTIONS[kind]), font=app.face(26, "bold")).pack(anchor="w")
        ttk.Label(content, text=self.tr("输入中文地名、英文地名或数字 ID")).pack(anchor="w", pady=(8, 3))
        self.query = tk.StringVar(master=window)
        search = ttk.Entry(content, textvariable=self.query)
        search.pack(fill="x")
        table = ttk.Frame(content)
        table.pack(fill="both", expand=True, pady=(8, 8))
        self.tree = tree = ttk.Treeview(table, columns=("number", "place", "state"), show="headings", selectmode="browse")
        tree.heading("number", text=self.tr("州 ID" if kind == "owner" else "省份 ID"), anchor="w")
        tree.column("number", width=app.px(110), minwidth=90, stretch=False)
        tree.heading("place", text=self.tr("地点"), anchor="w")
        tree.column("place", width=app.px(210), minwidth=135)
        tree.heading("state", text=self.tr("所属州"), anchor="w")
        tree.column("state", width=app.px(240), minwidth=145)
        if kind == "owner":
            tree.configure(displaycolumns=("number", "place"))
        scroll = ttk.Scrollbar(table, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(fill="both", expand=True)
        footer = ttk.Frame(content)
        footer.pack(fill="x")
        self.status = app.display_text("正在读取启动器启用的地图数据…")
        ttk.Label(footer, textvariable=self.status, style="Muted.TLabel", wraplength=420).pack(side="left", fill="x", expand=True)
        self.use = ttk.Button(footer, text=self.tr("使用所选地点"), style="Accent.TButton", command=self.accept, state="disabled")
        self.use.pack(side="right")
        watch_input(window, self.query, lambda *_: self.render() if self.places else None)
        tree.bind("<<TreeviewSelect>>", lambda _: self.use.configure(state="normal" if tree.selection() else "disabled"))
        tree.bind("<Double-1>", lambda event: self.accept() if tree.identify_row(event.y) else None)
        window.bind("<Return>", lambda _: self.accept())
        search.focus_set()

    def names(self, place):
        cn_state, cn_province = place.chinese_names
        if self.panel.app.config.language != "en":
            return cn_state or place.state_name, cn_province or place.province_name
        return place.state_name or cn_state, place.province_name or cn_province

    def finish(self, places, error):
        if not self.window.winfo_exists():
            return
        if error:
            self.status.set(error)
            return
        self.places = places
        self.render()

    def render(self):
        matches = search_places(self.places, self.query.get())
        self.visible = matches[:400]
        self.tree.delete(*self.tree.get_children())
        for index, place in enumerate(self.visible):
            state, province = self.names(place)
            label = (province if self.kind == "control" else state) or self.tr("未命名")
            self.tree.insert("", "end", iid=str(index), values=(place.number, label, f"{state} ({place.state_id})"))
        self.use.configure(state="disabled")
        if len(self.visible) == 1 and len(matches) == 1:
            self.tree.selection_set("0")
            self.use.configure(state="normal")
        if len(matches) > len(self.visible):
            self.status.set(self.tr("共有 {0} 项，显示前 400 项。可继续缩小搜索范围。").format(len(matches)))
        else:
            self.status.set(self.tr("找到 {0} 个地点").format(len(matches)) if matches else "未找到匹配地点。")

    def accept(self):
        selection = self.tree.selection()
        if selection:
            place = self.visible[int(selection[0])]
            state, province = self.names(place)
            self.window.destroy()
            self.choose(place.number, province or state)
