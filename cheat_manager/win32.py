"""Foreground-only hotkeys and Windows input."""

import ctypes as c
from ctypes import wintypes as w
from dataclasses import dataclass
from hashlib import file_digest
from pathlib import Path
import threading
import time

U = c.WinDLL("user32", use_last_error=True)
K = c.WinDLL("kernel32", use_last_error=True)
RESULT = c.c_ssize_t
CALLBACK = c.WINFUNCTYPE(RESULT, c.c_int, w.WPARAM, w.LPARAM)


def bind(dll, name, result, *args):
    procedure = getattr(dll, name)
    procedure.restype = result
    procedure.argtypes = args
    return procedure


foreground = bind(U, "GetForegroundWindow", w.HWND)
set_foreground = bind(U, "SetForegroundWindow", w.BOOL, w.HWND)
is_iconic = bind(U, "IsIconic", w.BOOL, w.HWND)
show_window = bind(U, "ShowWindowAsync", w.BOOL, w.HWND, c.c_int)
window_pid = bind(U, "GetWindowThreadProcessId", w.DWORD, w.HWND, c.POINTER(w.DWORD))
open_process = bind(K, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
close_handle = bind(K, "CloseHandle", w.BOOL, w.HANDLE)
enum_modules = bind(K, "K32EnumProcessModules", w.BOOL, w.HANDLE, c.POINTER(w.HMODULE), w.DWORD, c.POINTER(w.DWORD))
read_memory = bind(K, "ReadProcessMemory", w.BOOL, w.HANDLE, c.c_void_p, c.c_void_p, c.c_size_t,
                   c.POINTER(c.c_size_t))
image_name = bind(K, "QueryFullProcessImageNameW", w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD))
process_times = bind(K, "GetProcessTimes", w.BOOL, w.HANDLE, *(c.POINTER(w.FILETIME),) * 4)
client_rect = bind(U, "GetClientRect", w.BOOL, w.HWND, c.POINTER(w.RECT))
to_screen = bind(U, "ClientToScreen", w.BOOL, w.HWND, c.POINTER(w.POINT))
key_state = bind(U, "GetAsyncKeyState", w.SHORT, c.c_int)
keyboard_layout = bind(U, "GetKeyboardLayout", w.HKL, w.DWORD)
key_for_character = bind(U, "VkKeyScanExW", w.SHORT, w.WCHAR, w.HKL)
set_hook = bind(U, "SetWindowsHookExW", w.HHOOK, c.c_int, CALLBACK, w.HINSTANCE, w.DWORD)
next_hook = bind(U, "CallNextHookEx", RESULT, w.HHOOK, c.c_int, w.WPARAM, w.LPARAM)
unhook = bind(U, "UnhookWindowsHookEx", w.BOOL, w.HHOOK)
get_message = bind(U, "GetMessageW", w.BOOL, c.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
post_message = bind(U, "PostThreadMessageW", w.BOOL, w.DWORD, w.UINT, w.WPARAM, w.LPARAM)
module = bind(K, "GetModuleHandleW", w.HMODULE, w.LPCWSTR)
ENUM_CALLBACK = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
enum_windows = bind(U, "EnumWindows", w.BOOL, ENUM_CALLBACK, w.LPARAM)
is_visible = bind(U, "IsWindowVisible", w.BOOL, w.HWND)
get_window = bind(U, "GetWindow", w.HWND, w.HWND, w.UINT)
root_window = bind(U, "GetAncestor", w.HWND, w.HWND, w.UINT)
get_style = bind(U, "GetWindowLongW", w.LONG, w.HWND, c.c_int)
set_style = bind(U, "SetWindowLongW", w.LONG, w.HWND, c.c_int, w.LONG)
layer_alpha = bind(U, "SetLayeredWindowAttributes", w.BOOL, w.HWND, w.DWORD, w.BYTE, w.DWORD)
position_window = bind(U, "SetWindowPos", w.BOOL, w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT)
exclude_capture = bind(U, "SetWindowDisplayAffinity", w.BOOL, w.HWND, w.DWORD)


class MouseInput(c.Structure):
    _fields_ = [("x", w.LONG), ("y", w.LONG), ("data", w.DWORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", c.c_size_t)]


class KeyInput(c.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", c.c_size_t)]


class InputValue(c.Union):
    _fields_ = [("keyboard", KeyInput), ("mouse", MouseInput)]


class Input(c.Structure):
    _fields_ = [("type", w.DWORD), ("value", InputValue)]


class KeyEvent(c.Structure):
    _fields_ = [("vk", w.DWORD), ("scan", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", c.c_size_t)]


class MouseEvent(c.Structure):
    _fields_ = [("point", w.POINT), ("data", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", c.c_size_t)]


send_input = bind(U, "SendInput", w.UINT, w.UINT, c.POINTER(Input), c.c_int)
MOD_KEYS = (0x11, 0x12, 0x10, 0x5B)
MOD_EVENTS = frozenset((*MOD_KEYS, 0x5C, *range(0xA0, 0xA6)))
MOUSE_ACTIVITY = {0x201: "鼠标左键", 0x204: "鼠标右键", 0x207: "鼠标中键",
                  0x20B: "鼠标侧键", 0x20A: "鼠标滚轮", 0x20E: "鼠标横向滚动"}
# HOI4 uses the physical console and return keys even when text input uses Unicode.
CONSOLE_SCAN_CODES = {0xC0: 0x29, 0x0D: 0x1C, 0x32: 0x03, 0x33: 0x04}

# Steam 26921304, Windows x64. The RVAs locate the booleans used by the
# native console handlers. A different executable gets no native-state
# access. Console commands remain the only way this tool changes game state.
STEAM_26921304 = "b6eac19f0ebf966a2bf2025c0fd1baa187468e4078ad15bcfbb712a26f65e432"
STEAM_27269202 = "7c0be4eabf7dff4b9f0196850587325668f383180ae27a6d50623ce307683ecf"
SWITCH_LAYOUTS = {
    STEAM_27269202: {
        "nocb": 0x33EE407, "yesman": 0x33EE409, "tp": 0x33EE40B,
        "ic": 0x33EE418, "it": 0x33EE41B,
    },
    STEAM_26921304: {
        "roic": 0x33E3F06, "nocb": 0x33E3F07, "allowtraits": 0x33E3F08,
        "yesman": 0x33E3F09, "tp": 0x33E3F0B, "ic": 0x33E3F18, "it": 0x33E3F1B,
        "instant_wargoal": 0x33E3F34,
        "instantshiprefit": 0x33E3F19, "easy_decisions": (0x33E3F23, 0x33E3F22),
        "bisc": 0x33E3F24, "sp_instant": 0x33E3F71,
    }
}
TOOLTIP_LAYOUTS = {STEAM_26921304: (0x33F1190, 0x80)}


def supports_switch(digest, name):
    if name == "tdebug":
        return digest in TOOLTIP_LAYOUTS
    return name in SWITCH_LAYOUTS.get(digest, {})


class NativeSwitches:
    def __init__(self, game):
        self.game = game
        self.layout = {}
        self.tooltip = None
        self.digest = None
        self.reason = ""
        if game.exe.name.casefold() == "hoi4.exe" and game.valid():
            try:
                with game.exe.open("rb") as executable:
                    digest = file_digest(executable, "sha256").hexdigest()
                self.digest = digest
                self.layout = SWITCH_LAYOUTS.get(digest, {})
                self.tooltip = TOOLTIP_LAYOUTS.get(digest)
            except OSError:
                pass

    def read(self, name):
        offset = self.layout.get(name)
        tooltip = self.tooltip if name == "tdebug" else None
        self.reason = ""
        if not self.game.valid():
            self.reason = "游戏窗口已更换或关闭。"
            return None
        if self.digest is None:
            self.reason = "无法核对游戏程序的文件指纹。"
            return None
        if self.digest not in SWITCH_LAYOUTS:
            self.reason = "此游戏构建尚未适配开关识别。"
            return None
        if not supports_switch(self.digest, name):
            self.reason = "此游戏构建尚未适配这条指令的开关识别。"
            return None
        handle = open_process(0x0410, False, self.game.pid)  # PROCESS_QUERY_INFORMATION | PROCESS_VM_READ
        if not handle:
            self.reason = ("Windows 拒绝读取游戏进程。请检查游戏与管理器是否以相同权限运行。"
                           if c.get_last_error() == 5 else "无法打开游戏进程读取状态。")
            return None
        try:
            main = w.HMODULE()
            needed = w.DWORD()
            if not enum_modules(handle, c.byref(main), c.sizeof(main), c.byref(needed)) or not main.value:
                self.reason = "无法定位当前游戏进程的主模块。"
                return None

            def sample(address, value):
                count, length = c.c_size_t(), c.sizeof(value)
                if read_memory(handle, address, c.byref(value), length, c.byref(count)) and count.value == length:
                    return value.value
                return None

            if tooltip:
                pointer = sample(main.value + tooltip[0], c.c_size_t())
                if not pointer:
                    self.reason = "未读到有效的游戏提示状态。"
                    return None
                values = {sample(pointer + tooltip[1], c.c_ubyte())}
            else:
                offsets = offset if isinstance(offset, tuple) else (offset,)
                values = {sample(main.value + address, c.c_ubyte()) for address in offsets}
            if values in ({0}, {1}):
                return values == {1}
            self.reason = ("未能完整读取游戏开关值。" if None in values
                           else "游戏返回的开关值无效或不一致。")
            return None
        finally:
            close_handle(handle)


def enable_dpi():
    try:
        bind(U, "SetProcessDpiAwarenessContext", w.BOOL, w.HANDLE)(c.c_void_p(-4))
    except AttributeError:
        U.SetProcessDPIAware()


def held(vk):
    return bool(key_state(vk) & 0x8000)


def modifiers():
    return sum(1 << index for index, key in enumerate(MOD_KEYS) if held(key) or (key == 0x5B and held(0x5C)))


def controls_released():
    return not any(held(key) for key in range(1, 255))


@dataclass
class FocusHandoff:
    deadline: float
    settled_since: float | None = None
    serial: int | None = None

    def observe(self, now, foreground_ready, released, serial):
        if not foreground_ready or not released:
            self.settled_since = None
            return False
        if self.settled_since is None or serial != self.serial:
            self.settled_since = now
            self.serial = serial
            return False
        return now < self.deadline and now - self.settled_since >= .28


class Interrupted(RuntimeError):
    pass


@dataclass(frozen=True)
class GameWindow:
    hwnd: int
    pid: int
    exe: Path

    def active(self):
        return foreground() == self.hwnd and self.valid()

    def valid(self):
        pid = w.DWORD()
        return bool(window_pid(self.hwnd, c.byref(pid)) and pid.value == self.pid)

    def activate(self):
        if not self.valid():
            return False
        if is_iconic(self.hwnd):
            show_window(self.hwnd, 9)
        return bool(set_foreground(self.hwnd))

    def started_at(self):
        handle = open_process(0x1000, False, self.pid) if self.valid() else None
        if not handle:
            return None
        try:
            values = [w.FILETIME() for _ in range(4)]
            if process_times(handle, *(c.byref(value) for value in values)):
                born = (values[0].dwHighDateTime << 32) | values[0].dwLowDateTime
                return (born - 116444736000000000) / 10000000
        finally:
            close_handle(handle)
        return None

    def client_bounds(self):
        rect = w.RECT()
        origin = w.POINT()
        if client_rect(self.hwnd, c.byref(rect)) and to_screen(self.hwnd, c.byref(origin)):
            return origin.x, origin.y, origin.x + rect.right, origin.y + rect.bottom
        return None

    def capture(self):
        from PIL import ImageGrab

        bounds = self.client_bounds()
        if not self.active() or bounds is None:
            raise Interrupted("游戏窗口已失去焦点。")
        if bounds[2] - bounds[0] < 400 or bounds[3] - bounds[1] < 300:
            raise Interrupted("游戏窗口尺寸太小，无法辨认控制台。")
        image = ImageGrab.grab(bbox=bounds, all_screens=True)
        if not self.active():
            raise Interrupted("截图时游戏窗口失去焦点。")
        return image


def identify_game(hwnd, allowed):
    pid = w.DWORD()
    if not hwnd or not window_pid(hwnd, c.byref(pid)):
        return None
    handle = open_process(0x1000, False, pid.value)
    if not handle:
        return None
    try:
        length = w.DWORD(32768)
        result = c.create_unicode_buffer(length.value)
        if image_name(handle, 0, result, c.byref(length)):
            path = Path(result.value)
            if str(path).casefold() in allowed:
                return GameWindow(hwnd, pid.value, path)
    finally:
        close_handle(handle)
    return None


def get_game(allowed):
    return identify_game(foreground(), allowed)


def find_game(allowed):
    matches = []

    @ENUM_CALLBACK
    def visit(hwnd, _):
        if is_visible(hwnd) and not get_window(hwnd, 4) and (game := identify_game(hwnd, allowed)):
            matches.append(game)
            return len(matches) < 2
        return True

    enum_windows(visit, 0)
    return matches[0] if len(matches) == 1 else None


def stroke(vk=0, scan=0, flags=0):
    return Input(1, InputValue(keyboard=KeyInput(vk, scan, flags, 0, 0)))


class GameInput:
    def __init__(self, window, cancelled):
        self.window = window
        self.cancelled = cancelled
        self.physical = False

    def guard(self):
        if not self.window.active():
            raise Interrupted("执行中断：游戏失去了前台焦点。")
        reason = self.cancelled()
        if reason:
            raise Interrupted(f"执行中断：{reason}" if isinstance(reason, str) else "执行中断：检测到新输入或执行已取消。")

    def send(self, events):
        self.guard()
        if modifiers():
            raise Interrupted("修饰键仍被按住，已中断。")
        buffer = (Input * len(events))(*events)
        if send_input(len(buffer), buffer, c.sizeof(Input)) != len(buffer):
            raise Interrupted("Windows 未接受完整键盘输入。")

    def tap(self, vk, modifier_mask=0):
        keys = [key for index, key in enumerate(MOD_KEYS) if modifier_mask & (1 << index)]
        scan = CONSOLE_SCAN_CODES.get(vk)
        press = [stroke(scan=scan, flags=8), stroke(scan=scan, flags=10)] if scan else [stroke(vk), stroke(vk, flags=2)]
        self.send([*(stroke(key) for key in keys), *press,
                   *(stroke(key, flags=2) for key in reversed(keys))])

    def text(self, value):
        if self.physical:
            thread = window_pid(self.window.hwnd, None)
            layout = keyboard_layout(thread)
            events = []
            for char in value:
                key = key_for_character(char, layout)
                if key == -1 or key >> 8 & ~1:
                    raise Interrupted(f"当前键盘布局无法直接输入字符 {char!r}。")
                if key >> 8:
                    events.append(stroke(0x10))
                events.extend((stroke(key & 255), stroke(key & 255, flags=2)))
                if key >> 8:
                    events.append(stroke(0x10, flags=2))
            self.send(events)
            return
        self.send([event for char in value for event in (stroke(scan=ord(char), flags=4),
                                                        stroke(scan=ord(char), flags=6))])


class HotkeyListener:
    execution_pending = False
    interrupt_reason = "检测到新的键鼠输入。"

    def __init__(self, dispatch):
        self.dispatch = dispatch
        self.open_key = None
        self.allowed = frozenset()
        self.interrupt = 0
        self.consumed = {}
        self.ready = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True, name="HOI4 hotkeys")
        self.thread.start()
        self.ready.wait(3)

    def interrupt_for(self, reason):
        self.interrupt_reason = reason
        self.interrupt += 1

    def cancellation(self, serial):
        return self.interrupt_reason if serial != self.interrupt else ""

    def keyboard(self, code, message, address):
        if code >= 0:
            event = c.cast(address, c.POINTER(KeyEvent)).contents
            if not event.flags & 0x10:
                key = event.vk
                if message in (0x101, 0x105) and key in self.consumed:
                    game, serial = self.consumed.pop(key)
                    if game.active():
                        if serial == self.interrupt:
                            self.dispatch(game, serial)
                        return 1
                if message in (0x100, 0x104):
                    if key in self.consumed:
                        return 1
                    game = get_game(self.allowed) if self.open_key == (modifiers(), key) else None
                    if game and self.execution_pending:
                        # A repeated manager hotkey should neither reopen the UI nor cancel the running job.
                        self.consumed[key] = (game, None)
                        return 1
                    if key not in MOD_EVENTS:
                        self.interrupt_for("检测到新的键盘输入。")
                    if game:
                        self.consumed[key] = (game, self.interrupt)
                        return 1
        return next_hook(None, code, message, address)

    def mouse(self, code, message, address):
        if code >= 0 and message in MOUSE_ACTIVITY:
            event = c.cast(address, c.POINTER(MouseEvent)).contents
            if not event.flags & 1:
                self.interrupt_for(f"检测到{MOUSE_ACTIVITY[message]}操作。")
        return next_hook(None, code, message, address)

    def run(self):
        keys = CALLBACK(self.keyboard)
        pointer = CALLBACK(self.mouse)
        self.thread_id = K.GetCurrentThreadId()
        hooks = (set_hook(13, keys, module(None), 0), set_hook(14, pointer, module(None), 0))
        self.healthy = all(hooks)
        self.ready.set()
        try:
            if self.healthy:
                message = w.MSG()
                while get_message(c.byref(message), None, 0, 0) > 0:
                    pass
        finally:
            for hook in hooks:
                if hook:
                    unhook(hook)

    def close(self):
        self.open_key = None
        self.interrupt_for("管理器正在关闭。")
        if self.ready.is_set():
            post_message(self.thread_id, 0x0012, 0, 0)


def wait_modifiers(input_device, timeout=1.0):
    deadline = time.monotonic() + timeout
    while modifiers():
        input_device.guard()
        if time.monotonic() >= deadline:
            raise Interrupted("请先松开 Ctrl、Shift、Alt 或 Win 键。")
        time.sleep(0.02)
