"""The manager's shared Tk appearance. All controls retain their ttk bindings."""

from functools import lru_cache
from pathlib import Path
from tkinter import font, ttk
from PIL import Image, ImageDraw, ImageTk

FONT = "Microsoft YaHei UI"
COLORS = {
    False: dict(bg="#f3f4f7", card="#ffffff", input="#ffffff", stripe="#f7f8fb", ink="#191c23",
                muted="#535d6c", line="#d7dbe3", accent="#075ecb", select="#dceaff", accent_ink="#ffffff",
                warning="#904500", danger="#bb2530", hover="#e8eef8", down="#d2def0", tint="#e0edff",
                active="#074ea9", pressed="#003f94", good="#08784e", group="#e6e8ee", focus="#357de0"),
    True: dict(bg="#191a1e", card="#24262c", input="#31343c", stripe="#2b2d34", ink="#f4f5f7",
               muted="#bdc3cf", line="#464a54", accent="#83bdff", select="#20436c", accent_ink="#071f40",
               warning="#ffca7d", danger="#ff959d", hover="#373e4b", down="#475568", tint="#213c5e",
               active="#9bcbff", pressed="#6aa5ed", good="#70d9ae", group="#2b2e35", focus="#99ccff"),
}


def tile(size, fill, stroke=None, border=1, radius=9):
    """Render the corners once. Tk stretches only the straight edge and center."""
    n = size * 3
    im = Image.new("RGBA", (n, n))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, n - 1, n - 1), radius * 3, fill,
                                        outline=stroke, width=border * 3)
    return im.resize((size, size), Image.Resampling.LANCZOS)


ASSETS = Path(__file__).with_name("assets")


@lru_cache(maxsize=12)
def logo(filename, size):
    with Image.open(filename) as src:
        return src.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)


@lru_cache(maxsize=160)
def symbol(name, size, color, paper):
    """Original line icons on a 24-unit grid, rendered at the selected text scale."""
    res = 4
    n = res * size
    image = Image.new("RGBA", (n, n))
    draw = ImageDraw.Draw(image)
    width = max(3, round(n * .085))

    def pts(*coords):
        return tuple(round(value * (n - 1) / 24) for value in coords)

    def line(*coords):
        draw.line(pts(*coords), fill=color, width=width, joint="curve")

    if name == "drop":
        draw.polygon(pts(12, 1, 5.5, 11, 18.5, 11), fill=color)
        draw.ellipse(pts(4.3, 7.3, 19.7, 22.7), fill=color)
        draw.arc(pts(7.3, 10.3, 16.7, 19.7), 95, 175, fill=paper, width=width)
    elif name == "land":
        line(2, 10, 12, 4, 22, 10)
        line(2, 16, 12, 10, 22, 16)
        line(2, 22, 12, 16, 22, 22)
    elif name == "navy":
        draw.ellipse(pts(9, 1, 15, 7), outline=color, width=width)
        line(12, 6, 12, 21)
        line(6, 10, 18, 10)
        line(2, 14, 6, 19, 12, 22, 18, 19, 22, 14)
        line(2, 18, 2, 14, 6, 14)
        line(18, 14, 22, 14, 22, 18)
    elif name == "air":
        draw.polygon(pts(12,1,14,4,14,9,23,14,23,16,14,14,13.5,19,17,21.5,17,23,12,22,7,23,7,21.5,10.5,19,10,14,1,16,1,14,10,9,10,4), fill=color)
    elif name == "list":
        for y in (5, 12, 19):
            line(9, y, 21, y)
            draw.ellipse(pts(2, y-1.6, 5, y+1.6), fill=color)
    elif name == "supply":
        line(2, 7, 12, 2, 22, 7, 22, 17, 12, 22, 2, 17, 2, 7, 12, 12, 22, 7)
        line(12, 12, 12, 22)
        line(7, 4.5, 17, 9.5)
    elif name == "ideas":
        line(9, 3, 11, 10, 18, 12, 11, 14, 9, 21, 7, 14, 1, 12, 7, 10, 9, 3)
        line(19, 1, 19, 8)
        line(15.5, 4.5, 22.5, 4.5)
    elif name == "close":
        draw.ellipse(pts(1.5, 1.5, 22.5, 22.5), fill=color)
        draw.line(pts(8,8,16,16), fill=paper, width=width)
        draw.line(pts(8,16,16,8), fill=paper, width=width)
    elif name == "back":
        line(16, 4, 8, 12, 16, 20)
    elif name == "undo":
        line(9, 4, 3, 10, 9, 16)
        line(4, 10, 15, 10)
        draw.arc(pts(10, 10, 21, 21), 270, 90, fill=color, width=width)
    elif name == "run":
        draw.polygon(pts(6, 3, 21, 12, 6, 21), fill=color)
    elif name == "plus":
        line(12, 4, 12, 20)
        line(4, 12, 20, 12)
    elif name == "flag":
        line(5, 22, 5, 4, 11, 3, 16, 5, 21, 4, 21, 14, 16, 15, 11, 13, 5, 14)
    elif name == "search":
        draw.ellipse(pts(3, 3, 17, 17), outline=color, width=width)
        line(15, 15, 21, 21)
    elif name == "clock":
        draw.ellipse(pts(2, 2, 22, 22), outline=color, width=width)
        line(12, 6, 12, 12, 16, 15)
    elif name == "arrow":
        line(4, 9, 12, 17, 20, 9)
    elif name in ("check", "empty"):
        draw.rounded_rectangle(pts(2, 2, 22, 22), n * .21, fill=color if name=="check" else paper,
                               outline=color, width=round(n * .068))
        if name == "check":
            draw.line(pts(6.5, 12, 10.5, 16, 18, 8), fill=paper, width=round(n * .105), joint="curve")
    elif name == "edit":
        line(4, 20, 5, 15, 16, 4, 20, 8, 9, 19, 4, 20)
        line(13, 7, 17, 11)
    return image.resize((size, size), Image.Resampling.LANCZOS)


class Appearance:
    def __init__(self, root):
        self.root = root
        self.style = ttk.Style(root)
        self.style.theme_use("clam")
        self.images = {}
        self.icons = {}
        self.window_icon = None
        self.window_images = {}

    def update_logo(self, app):
        path = ASSETS / ("Dark.ico" if app.config.dark else "Default.ico")
        if path != self.window_icon:
            # Cache the pixel-fitted ICO frames rather than reopening a file on every theme change.
            if path not in self.window_images:
                with Image.open(path) as icons:
                    self.window_images[path] = [
                        ImageTk.PhotoImage(icons.ico.getimage((size, size)), master=self.root)
                        for size in (32, 16, 20, 24, 40, 48, 64)
                    ]
            self.root.iconphoto(True, *self.window_images[path])
            self.window_icon = path
        for key, size in (("app", 37), ("brand", 44), ("mini", 23)):
            icon = logo(path, app.px(size))
            previous = self.icons.get(key)
            if previous and previous.width() == icon.width:
                previous.paste(icon)
            else:
                self.icons[key] = ImageTk.PhotoImage(icon, master=self.root)

    def surface(self, name, px, states, radius=9):
        """Share immutable image elements across windows, scales and theme switches."""
        # Tk tiles the center on Windows. A single-pixel center makes large panels very slow.
        edge = px(radius + 1)
        key = (name, edge, tuple(states))
        if key not in self.images:
            element = f"Manager{len(self.images)}.{name}"
            images = [ImageTk.PhotoImage(tile(edge * 2 + 64, bg, line, thick, edge - 1), master=self.root)
                      for _, bg, line, thick in states]
            variants = [(state, image) for (state, *_), image in zip(states[1:], images[1:])]
            self.style.element_create(element, "image", images[0], *variants, border=edge, padding=0, width=0, height=0, sticky="nsew")
            self.images[key] = (element, images)
        return self.images[key][0]

    def apply(self, app, p):
        px, face, style = app.px, app.face, self.style
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            font.nametofont(name, root=self.root).configure(family=FONT, size=-px(20))
        style.configure(".", font=face(20), background=p["bg"], foreground=p["ink"])
        for key, value in (("font", face(19)), ("background", p["card"]), ("foreground", p["ink"]),
                           ("selectBackground", p["select"]), ("selectForeground", p["ink"])):
            self.root.option_add("*TCombobox*Listbox." + key, value)
        self.update_logo(app)
        for name, color, size in (("land", "accent", 28), ("navy", "accent", 28),
                                  ("air", "accent", 28), ("drop", "accent", 25),
                                  ("list", "accent", 21), ("supply", "accent", 21), ("ideas", "accent", 21),
                                  ("back", "accent", 16), ("undo", "accent", 18), ("close", "muted", 18), ("run", "accent_ink", 17), ("flag", "accent", 20),
                                  ("search", "muted", 18), ("plus", "accent", 18), ("clock", "muted", 18),
                                  ("check", "accent", 21), ("empty", "muted", 21), ("edit", "accent", 18), ("arrow", "muted", 15)):
            img = symbol(name, px(size), p[color], p["accent_ink" if name == "check" else "card"])
            if name in self.icons and self.icons[name].width() == px(size):
                self.icons[name].paste(img)
            else:
                self.icons[name] = ImageTk.PhotoImage(img, master=self.root)
        self.arrow_name = f"Arrow{app.config.ui_scale}"
        if self.arrow_name+".downarrow" not in style.element_names():
            # Keep the element name ending in downarrow for the standard combobox bindings.
            for suffix in ("downarrow", "indicator"):
                style.element_create(self.arrow_name+"." + suffix, "image", self.icons["arrow"], sticky="")
            self.images[self.arrow_name] = self.icons["arrow"]
        else:
            self.images[self.arrow_name].paste(symbol("arrow", px(15), p["muted"], p["card"]))
        for name, color, size in (("Version", "muted", 16), ("Hidden", "warning", 16), ("Connected", "good", 14),
                                  ("Status", "muted", 16), ("Muted", "muted", 18), ("Toolbar", "ink", 18),
                                  ("Card", "ink", 19), ("CardMuted", "muted", 17), ("Warning", "warning", 17)):
            style.configure(name + ".TLabel", foreground=p[color], font=face(size),
                            background=p["card" if name.startswith("Card") or name == "Warning" else "bg"])
        style.configure("Code.TLabel", background=p["stripe"], foreground=p["ink"],
                        font=face(18, family="Consolas"), padding=(px(8), px(4)))
        style.configure("CardBody.TFrame", background=p["card"])
        panel = self.surface("panel", px, [("", p["card"], p["line"], 1)], radius=12)
        style.layout("Panel.TFrame", [(panel, {"sticky": "nswe"})])
        style.configure("Panel.TFrame", background=p["bg"])
        style.configure("TSeparator", background=p["line"], lightcolor=p["line"], darkcolor=p["line"],
                        bordercolor=p["line"])
        style.configure("Hairline.TFrame", background=p["line"])
        self.buttons(p, px, face)
        self.inputs(p, px, face)
        self.lists(p, px, face)

    def buttons(self, p, px, face):
        style = self.style
        def button_layout(fill, border, over, down, focus):
            edge = self.surface("button", px, [
                ("", p[fill], p.get(border), 1), ("disabled", p["group"], None, 1),
                ("pressed", p[down], None, 1), ("focus", p[fill], p[focus], 2),
                ("active", p[over], p.get(border), 1)])
            return [(edge, {"sticky":"nswe", "children":[("Button.padding", {
                "sticky":"nswe", "children":[("Button.label", {"sticky":"nswe"})]})]})]
        for name, bg, border, color, active, down, focus in (
            ("TButton", "input", "line", "ink", "hover", "down", "focus"),
            ("Accent.TButton", "accent", None, "accent_ink", "active", "pressed", "ink"),
            ("Tint.TButton", "tint", None, "accent", "select", "down", "focus"),
            ("Nav.TButton", "bg", None, "ink", "group", "down", "focus"),
            ("Current.TButton", "tint", None, "accent", "select", "down", "focus"),
            ("Clear.TButton", "input", None, "muted", "hover", "down", "focus"),
            ("Label.TButton", "card", None, "accent", "hover", "down", "focus"),
            ("Quiet.TButton", "bg", None, "ink", "group", "down", "focus"),
            ("Card.TButton", "card", "line", "ink", "hover", "down", "focus"),
            ("Review.TButton", "input", "line", "warning", "hover", "down", "focus"),
            ("Danger.TButton", "input", "line", "danger", "hover", "down", "focus"),
        ):
            style.layout(name, button_layout(bg, border, active, down, focus))
            style.configure(name, foreground=p[color], background=p["bg"], anchor="center",
                            font=face(19), padding=(px(11), px(5)), borderwidth=0)
            base = p["card" if name=="Card.TButton" else "bg"]
            style.map(name, background=[("disabled",base),("active",base)], foreground=[("disabled", p["muted"]), ("!disabled", p[color])])
        for name in ("Nav", "Current"):
            style.configure(name+".TButton", font=face(18,"bold" if name=="Current" else "normal"),
                            padding=(px(11),px(9)), anchor="w")
        style.configure("Clear.TButton", background=p["input"], padding=0)
        style.map("Clear.TButton", background=[("active",p["input"])])
        style.configure("Label.TButton", background=p["card"], font=face(16), padding=(px(4),px(3)))
        style.map("Label.TButton", background=[("active",p["card"])])
        for name in ("Action", "Action.Accent", "Action.Tint", "Action.Card"):
            style.configure(name+".TButton", font=face(18, "bold" if name=="Action.Accent" else "normal"),
                            padding=(px(11), px(6)))
        for name in ("Toolbar", "Toolbar.Accent", "Toolbar.Quiet", "Toolbar.Tint", "Toolbar.Card", "Review"):
            style.configure(name+".TButton", font=face(17), padding=(px(9), px(4)))
        style.configure("Single.Tint.TButton", font=face(18,"bold"), padding=(px(9),px(6)))
        for name in ("Single.Tint.TButton", "Toolbar.Card.TButton", "Card.Toolbar.Tint.TButton"):
            style.configure(name, background=p["card"])
            style.map(name, background=[("disabled",p["card"]), ("active",p["card"])])
        style.configure("TMenubutton", font=face(17), background=p["bg"], foreground=p["ink"],
                        padding=(px(9),px(4)), arrowcolor=p["ink"], arrowsize=px(13))
        menu = self.surface("menu", px, [
            ("", p["input"], p["line"], 1), ("pressed", p["down"], None, 1),
            ("focus", p["input"], p["focus"], 2), ("active", p["hover"], None, 1)])
        style.layout("TMenubutton", [(menu, {"sticky":"nswe","children":[
            ("Menubutton.padding", {"sticky":"nswe", "children":[
                (self.arrow_name+".indicator", {"side":"right"}), ("Menubutton.label", {"side":"left"})]})]})])

    def inputs(self, p, px, face):
        style = self.style
        field = self.surface("field", px, [
            ("", p["input"], p["line"], 1), ("focus", p["input"], p["focus"], 2),
            ("active", p["input"], p["muted"], 1)])
        style.layout("Search.TFrame", [(field, {"sticky":"nswe"})])
        style.configure("Search.TFrame", background=p["bg"])
        style.configure("Search.TLabel", foreground=p["muted"], background=p["input"], font=face(17))
        style.layout("Search.TEntry", [("Entry.textarea", {"sticky":"nswe"})])
        style.configure("Search.TEntry", fieldbackground=p["input"], foreground=p["ink"],
                        background=p["input"], insertcolor=p["ink"], padding=0, borderwidth=0)
        for name in ("Entry", "Combobox"):
            parts = [(name+".padding", {"sticky":"nswe","children":[(name+".textarea", {"sticky":"nswe"})]})]
            if name == "Combobox":
                parts.insert(0, (self.arrow_name+".downarrow", {"side":"right", "sticky":""}))
            if name == "Combobox":
                parts = [("Combobox.padding", {"sticky":"nswe", "children":[parts[0], ("Combobox.textarea", {"sticky":"nswe"})]})]
            style.layout("T"+name, [(field, {"sticky":"nswe","children":parts})])
            style.configure("T"+name, fieldbackground=p["input"], background=p["bg"], foreground=p["ink"],
                            insertcolor=p["ink"], arrowcolor=p["muted"], bordercolor=p["input"], arrowsize=px(15),
                            lightcolor=p["input"], darkcolor=p["input"], padding=(px(9), px(5)))
            style.configure("Toolbar.T"+name, font=face(18), padding=(px(9),px(4)))
        style.configure("Card.Toolbar.TEntry", background=p["card"])
        style.map("TCombobox", background=[("readonly", p["bg"]), ("active", p["bg"])], fieldbackground=[("readonly", p["input"])],
                  foreground=[("disabled", p["muted"]), ("readonly", p["ink"])],
                  selectforeground=[("readonly", p["ink"])], selectbackground=[("readonly", p["input"])])
        check = "Choice" + str(px(21)) + ".indicator"
        if check not in style.element_names():
            self.images[check] = [ImageTk.PhotoImage(symbol(n,px(19),p[c],p[b]), master=self.root)
                                  for n,c,b in (("empty","muted","card"),("check","accent","accent_ink"))]
            style.element_create(check,"image",self.images[check][0], ("selected",self.images[check][1]), sticky="")
        else:
            for image, name, color, base in zip(self.images[check], ("empty","check"), ("muted","accent"), ("card","accent_ink")):
                image.paste(symbol(name,px(19),p[color],p[base]))
        style.layout("TCheckbutton",[(check, {"side":"left"}), ("Checkbutton.focus", {"side":"left",
                     "children":[("Checkbutton.padding", {"children":[("Checkbutton.label", {"sticky":"nswe"})]})]})])
        style.configure("TCheckbutton", focuscolor=p["focus"], indicatorbackground=p["input"],
                        indicatorforeground=p["accent_ink"], indicatorsize=px(16))
        style.configure("Toolbar.TCheckbutton", font=face(17))
        style.map("TCheckbutton", background=[("active", p["bg"])], indicatorbackground=[("selected",p["accent"])])

    def lists(self, p, px, face):
        style = self.style
        style.configure("TNotebook", background=p["bg"], borderwidth=0, tabmargins=0,
                        bordercolor=p["bg"], lightcolor=p["bg"], darkcolor=p["bg"])
        tab = self.surface("tab", px, [
            ("", p["bg"], None, 1), ("selected focus",p["card"],p["focus"],2),
            ("selected",p["card"],p["line"],1), ("active",p["group"],None,1)])
        style.layout("TNotebook.Tab", [(tab, {"sticky":"nswe","children":[("Notebook.padding", {
            "sticky":"nswe","children":[("Notebook.label", {"sticky":"nswe"})]})]})])
        style.configure("TNotebook.Tab", font=face(18, "bold"), padding=(px(13),px(5)),
                        background=p["bg"], foreground=p["muted"], borderwidth=0)
        style.map("TNotebook.Tab", foreground=[("selected",p["accent"]),("active",p["ink"])],
                  expand=[("selected",(0,0,0,0))])
        style.layout("Side.TNotebook.Tab", [])
        style.configure("Side.TNotebook", tabmargins=0, borderwidth=0, padding=0)
        for orientation in ("Vertical","Horizontal"):
            style.configure(orientation+".TScrollbar", troughcolor=p["card"], background=p["line"],
                            arrowcolor=p["muted"], bordercolor=p["card"], lightcolor=p["line"],
                            darkcolor=p["line"], arrowsize=px(13), gripcount=0, borderwidth=0)
        for orient in ("Vertical","Horizontal"):
            key = orient+".TScrollbar"
            style.map(key, background=[("disabled", p["card"]),("active",p["muted"])],
                      arrowcolor=[("disabled",p["card"])],troughcolor=[("disabled",p["card"])])
        style.configure("Treeview", background=p["card"], fieldbackground=p["card"], foreground=p["ink"],
                        borderwidth=0, bordercolor=p["card"], lightcolor=p["card"], darkcolor=p["card"],
                        rowheight=px(39), font=face(20))
        style.configure("Treeview.Heading", background=p["card"], foreground=p["muted"], padding=(4,px(5)),
                        bordercolor=p["card"], lightcolor=p["card"], darkcolor=p["card"], font=face(17, "bold"))
        style.configure("Preset.Treeview", font=face(19), rowheight=px(37))
        style.layout("Command.Preset.Treeview.Item", [("Treeitem.padding", {"sticky":"nswe","children":[
            ("Treeitem.image", {"side":"left", "sticky":""})]})])
        style.configure("Command.Preset.Treeview.Item", padding=(px(13),0,0,0))
        style.configure("Preset.Treeview.Heading", font=face(16,"bold"), padding=(4,px(4)))
        style.map("Treeview.Heading", background=[("active",p["hover"])])
        style.map("Treeview", background=[("selected",p["select"])],foreground=[("selected",p["ink"])])

