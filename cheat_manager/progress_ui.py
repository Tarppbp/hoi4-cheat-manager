"""A compact, non-activating execution notification over the game window."""

import time
import tkinter as tk

from .win32 import exclude_capture, get_style, layer_alpha, position_window, root_window, set_style, show_window


class ExecutionOverlay:
    def __init__(self, app):
        self.app = app
        self.window = None
        self.hwnd = 0
        self.game = None
        self.placement = None
        self.last_draw = 0.0

    def begin(self, game, title):
        self.game = game
        self.title = title
        self.deadline = None
        self.waiting = True
        self.update("正在等待游戏回到前台…")

    def update(self, detail, done=0, total=0):
        self.detail, self.done, self.total = detail, done, total
        self.dirty = True

    def finish(self, detail, failed=False):
        self.waiting = False
        self.deadline = time.monotonic() + 8
        attention = failed or any(word in detail for word in ("待核验", "已跳过", "游戏报错"))
        self.title = "执行结果 · 请查看" if attention else "执行完成"
        self.warning = attention
        self.update(detail)

    def hide(self):
        if self.placement is not None:
            if self.window and self.window.winfo_exists():
                show_window(self.hwnd, 0)
            self.placement = None

    def build(self):
        self.window = tk.Toplevel(self.app.root, takefocus=False)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.canvas = tk.Canvas(self.window, highlightthickness=0, takefocus=False)
        self.canvas.pack(fill="both", expand=True)
        self.window.update_idletasks()
        self.hwnd = root_window(self.window.winfo_id(), 2)
        if not self.hwnd:
            self.window.destroy()
            self.window = None
            return False
        # A layered transparent window passes mouse input through to the game.
        style = get_style(self.hwnd, -20)
        set_style(self.hwnd, -20, (style | 0x080800A0) & ~0x00040000)
        layer_alpha(self.hwnd, 0, 246, 2)
        exclude_capture(self.hwnd, 0x11)
        self.window.deiconify()
        exclude_capture(self.hwnd, 0x11)
        return True

    def draw(self, width, height, palette):
        px = self.app.px
        ink = palette["warning"] if not self.waiting and self.warning else palette["accent"]
        self.canvas.configure(width=width, height=height, bg=palette["card"])
        self.canvas.delete("all")
        self.canvas.create_rectangle(0, 0, px(4), height, fill=ink, width=0)
        self.canvas.create_text(px(15), px(11), anchor="nw", text=self.app.tr(self.title),
                                font=self.app.face(18, "bold"), fill=palette["ink"])
        self.canvas.create_text(px(15), px(38), anchor="nw", width=width - px(30),
                                text=self.app.tr(self.detail), font=self.app.face(15), fill=palette["muted"])
        if self.waiting:
            left, right, top = px(15), width - px(15), height - px(13)
            self.canvas.create_rectangle(left, top, right, top + px(4), fill=palette["line"], width=0)
            if self.total:
                end = left + int((right - left) * min(1, self.done / self.total))
                self.canvas.create_rectangle(left, top, max(left + 1, end), top + px(4), fill=ink, width=0)
                self.canvas.create_text(right, px(12), anchor="ne", text=f"{self.done}/{self.total}",
                                        font=self.app.face(14), fill=palette["ink"])
            else:
                span = px(44)
                progress = (time.monotonic() % 1.4) / 1.4
                start = left + int((right - left - span) * progress)
                self.canvas.create_rectangle(start, top, start + span, top + px(4), fill=ink, width=0)
        self.dirty = False
        self.last_draw = time.monotonic()

    def tick(self, palette):
        if self.game is None:
            return
        if self.deadline is not None and time.monotonic() >= self.deadline:
            self.hide()
            self.game = None
            return
        bounds = self.game.client_bounds() if self.game.active() else None
        if bounds is None:
            self.hide()
            return
        left, top, right, bottom = bounds
        px = self.app.px
        width = min(px(360), right - left - px(32))
        if width < px(240) or bottom - top < px(180):
            self.hide()
            return
        if not self.window or not self.window.winfo_exists():
            self.placement = None
            if not self.build():
                return
            self.dirty = True
        height = px(100)
        # Keep the upper-left console area clear, including on narrow game windows.
        placement = (right - width - px(16), bottom - height - px(52), width, height)
        animate = self.waiting and not self.total and time.monotonic() - self.last_draw >= .08
        if self.dirty or placement != self.placement or animate:
            self.draw(width, height, palette)
        if placement != self.placement:
            position_window(self.hwnd, -1, *placement, 0x0050)
            self.placement = placement
