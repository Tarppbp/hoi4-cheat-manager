"""A compact, non-activating execution notification over the game window."""

import time
import tkinter as tk

from .model import SPECS
from .win32 import exclude_capture, get_style, layer_alpha, position_window, root_window, set_style, show_window


RESULT_SECONDS = 8
ATTENTION_SECONDS = 15
MAX_RESULT_AGE = 60


class ExecutionOverlay:
    def __init__(self, app):
        self.app = app
        self.window = None
        self.hwnd = 0
        self.game = None
        self.placement = None
        self.shown_at = None

    def begin(self, game, title):
        self.game = game
        self.title = title
        self.deadline = None
        self.shown_at = None
        self.waiting = True
        self.warning = False
        self.summary = ""
        self.update("正在等待游戏回到前台…")

    def update(self, detail, done=0, total=0):
        self.detail, self.done, self.total = detail, done, total
        self.dirty = True

    def finish(self, detail, failed=False, summary="", needs_review=False):
        self.waiting = False
        attention = failed or needs_review or any(word in detail for word in ("待核验", "已跳过", "游戏报错"))
        self.summary = summary
        self.deadline = time.monotonic() + MAX_RESULT_AGE
        self.shown_at = None
        self.remaining = ATTENTION_SECONDS if attention else RESULT_SECONDS
        self.title = "执行中断" if failed else ("执行结果 · 请查看" if attention else "执行完成")
        self.warning = attention
        self.update(detail)

    def hide(self):
        if self.shown_at is not None:
            self.remaining -= time.monotonic() - self.shown_at
            self.shown_at = None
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

    def draw(self, width, max_height, palette):
        px = self.app.px
        tr = self.app.tr
        canvas = self.canvas
        accent = palette["warning"] if self.warning else palette["accent"]
        left, right = px(18), width - px(18)
        canvas.delete("all")
        canvas.configure(width=width, bg=palette["card"])
        canvas.create_oval(left, px(20), left + px(9), px(29), fill=accent, outline="")
        heading = canvas.create_text(left + px(18), px(11), anchor="nw", width=right-left-px(18),
                                     text=tr(self.title), font=self.app.face(18, "bold"), fill=accent)
        top = canvas.bbox(heading)[3] + px(6)
        body = tr(self.detail)
        caption = ""
        message = ""
        if self.waiting and self.detail.startswith("正在处理 "):
            command = self.detail.removeprefix("正在处理 ")
            spec = SPECS.get(command.partition(" ")[0].casefold())
            if spec:
                body, caption = tr(spec.label), command
        if self.warning:
            hint = "按 {0} 查看详情" if width < px(330) else "按 {0} 打开主界面，点「查看结果」"
            caption = tr(hint).format(self.app.config.hotkeys["show"])
        if self.summary:
            if self.title == "执行中断":
                message = body
            elif self.detail.startswith("鼠标传送已开启"):
                message = tr(self.detail.partition(" · ")[0])
            body = self.summary
            caption = "\n".join(filter(None, (caption, message)))
        meter = self.waiting and self.total > 0
        if self.waiting:
            max_height = min(max_height, px(188))
        # Reserve space for the raw command or shortcut and the progress rail.
        footer = (px(65) if message else px(32) if caption else 0) + (px(33) if meter else 0) + px(15)
        part = canvas.create_text(left, top, width=right-left, anchor="nw", text=body,
                                  font=self.app.face(18 if self.summary else 22, "bold"), fill=palette["ink"])
        def fit(item, text, bottom):
            if canvas.bbox(item)[3] > bottom:
                lo, hi = 0, len(text)
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    canvas.itemconfigure(item, text=text[:mid].rstrip() + "…")
                    if canvas.bbox(item)[3] <= bottom:
                        lo = mid
                    else:
                        hi = mid - 1
                canvas.itemconfigure(item, text=text[:lo].rstrip() + "…")
            return canvas.bbox(item)[3]

        y = fit(part, body, max_height - footer)
        if caption:
            sub = canvas.create_text(left, y + px(3), anchor="nw", width=right-left, text=caption,
                                     font=self.app.face(17), fill=palette["muted"])
            y = fit(sub, caption, max_height - px(15) - (px(33) if meter else 0))
        if meter:
            label = tr("已处理 {0}/{1}").format(self.done, self.total)
            count = canvas.create_text(right, max_height - px(15), anchor="se", text=label,
                                       font=self.app.face(17, "bold"), fill=palette["ink"])
            x1, y1, _, y2 = canvas.bbox(count)
            track_end = x1 - px(12)
            cy = (y1 + y2) // 2
            if track_end > left:
                canvas.create_rectangle(left, cy-px(3), track_end, cy+px(3), fill=palette["line"], width=0)
                filled = round((track_end-left) * min(1, max(0, self.done/self.total)))
                if filled:
                    canvas.create_rectangle(left, cy-px(3), left+filled, cy+px(3), fill=accent, width=0)
            y = y2
        height = max_height if self.waiting else min(max_height, y + px(14))
        canvas.configure(height=height)
        self.dirty = False
        return height

    def tick(self, palette):
        if self.game is None:
            return
        now = time.monotonic()
        if self.deadline is not None and (
            now >= self.deadline or self.remaining <= 0
            or (self.shown_at is not None and now - self.shown_at >= self.remaining)
        ):
            self.hide()
            self.game = None
            return
        bounds = self.game.client_bounds() if self.game.active() else None
        if bounds is None:
            self.hide()
            return
        left, top, right, bottom = bounds
        px = self.app.px
        width = min(px(460), right - left - px(32))
        max_height = min(px(230), bottom - top - px(64))
        if width < px(240) or max_height < px(175):
            self.hide()
            return
        if not self.window or not self.window.winfo_exists():
            self.placement = None
            if not self.build():
                return
            self.dirty = True
        layout = (width, max_height)
        if self.dirty or self.placement is None or layout != self.layout:
            self.height = self.draw(width, max_height, palette)
            self.layout = layout
        height = self.height
        # Keep the upper-left console area clear, including on narrow game windows.
        placement = (right - width - px(16), bottom - height - px(52), width, height)
        if placement != self.placement:
            if not position_window(self.hwnd, -1, *placement, 0x0050):
                return
            self.placement = placement
        if not self.waiting and self.shown_at is None:
            self.shown_at = now
