"""Adaptive navigation and shared search control for the Windows manager."""
from tkinter import ttk

from . import __version__
from .ui_utils import watch_input


class SearchBox(ttk.Frame):
    """Keep the hint outside the text variable so it can never become a filter."""

    def __init__(self, parent, app, query, hint, reset, down):
        px = app.px
        super().__init__(parent, style="Search.TFrame", padding=(px(9), px(4)))
        self.query = query
        self._state = None
        glyph = ttk.Label(self, image=app.icons["search"], style="Search.TLabel")
        glyph.pack(side="left", padx=(0, px(5)))
        self.clear = ttk.Button(self, image=app.icons["close"], command=self.clear_text,
                                style="Clear.TButton", width=0)
        self.entry = entry = ttk.Entry(self, textvariable=query, width=6,
                                         font=app.face(18), style="Search.TEntry")
        entry.pack(side="left", fill="both", expand=True)
        self.hint = ttk.Label(self, text=app.tr(hint), style="Search.TLabel", cursor="xterm")
        self.short = app.tr("搜索")
        self.full = app.tr(hint)
        self.min_hint = self.hint.winfo_reqwidth()
        self.hint.place(in_=entry, relwidth=1, relheight=1)
        entry.bind("<Configure>", self.fit)
        for label in (glyph, self.hint):
            label.bind("<Button-1>", lambda _: entry.focus_set())
        entry.bind("<Down>", down)
        entry.bind("<Escape>", lambda _: reset())
        entry.bind("<FocusIn>", lambda _: self.update_field(True))
        entry.bind("<FocusOut>", lambda _: self.update_field(False))
        watch_input(self, query, lambda *_: self.update_field(entry.instate(["focus"])))
        self.update_field(False)

    def fit(self, event):
        self.hint.configure(text=self.full if event.width >= self.min_hint else self.short)

    def clear_text(self):
        self.query.set("")
        self.entry.focus_set()

    def update_field(self, focused):
        state = bool(self.query.get()), focused
        if state == self._state:
            return
        self._state = state
        self.state(["focus" if focused else "!focus"])
        if state[0]:
            self.hint.place_forget()
            if not self.clear.winfo_manager():
                self.clear.pack(side="right", before=self.entry)
        else:
            self.clear.pack_forget()
            if focused:
                self.hint.place_forget()
            else:
                self.hint.place(in_=self.entry, relwidth=1, relheight=1)


class Sidebar(ttk.Frame):
    """Wide-window alternative to the same notebook and profile selector."""

    def __init__(self, parent, app):
        px = app.px
        super().__init__(parent, width=px(201), padding=(px(12), px(15), px(12), px(12)))
        self.pack_propagate(False)
        self.app = app
        brand = ttk.Frame(self)
        brand.pack(fill="x", pady=(0, px(20)))
        ttk.Label(brand, image=app.icons["brand"]).pack(side="left", padx=(0, px(7)))
        ttk.Label(brand, text="HOI4", font=app.face(22,"bold")).pack(anchor="w")
        ttk.Label(brand, text=app.tr("作弊管理器"), style="Status.TLabel").pack(anchor="w")
        self.items = []
        for index, icon in enumerate(("list", "supply", "ideas")):
            label = app.pages.tab(index, "text")
            if app.config.language == "en" and index:
                label = app.tr("军备与补给" if index == 1 else "推荐")
            button = ttk.Button(self, image=app.icons[icon], compound="left", text="  " + label,
                                style="Nav.TButton", width=0, command=lambda n=index: app.pages.select(n))
            button.pack(fill="x", pady=2)
            self.items.append(button)
        ttk.Frame(self, height=1, style="Hairline.TFrame").pack(fill="x", padx=px(8), pady=px(9))
        ttk.Button(self, image=app.icons["flag"], compound="left", text="  " + app.tr("阵营管理"),
                   style="Nav.TButton", width=0, command=app.open_factions).pack(fill="x")
        ttk.Frame(self, height=1, style="Hairline.TFrame").pack(fill="x", padx=px(8), pady=px(12))
        self.profile_slot = ttk.Frame(self)
        self.profile_slot.pack(fill="x", padx=px(5))
        ttk.Label(self, text=f"v{__version__}", style="Version.TLabel").pack(side="bottom", anchor="w", padx=px(8))
        ttk.Button(self, text=app.tr("快捷键设置"), width=0, style="Toolbar.Quiet.TButton",
                   command=app.settings).pack(side="bottom", anchor="w", pady=px(6))

    def select(self, index):
        for n, button in enumerate(self.items):
            button.configure(style="Current.TButton" if index == n else "Nav.TButton")
        self.app.page_title.configure(text=self.app.pages.tab(index,"text"))
