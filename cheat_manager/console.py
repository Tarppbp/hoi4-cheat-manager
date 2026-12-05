"""Recognize the live console, submit commands and verify fresh output."""

import base64
from difflib import SequenceMatcher
from io import BytesIO
from pathlib import Path
import os
import queue
import re
import secrets
import subprocess
import tempfile
import threading
import time

from .model import DATA
from .win32 import Interrupted


class BatchInterrupted(Interrupted):
    def __init__(self, message, receipts):
        super().__init__(message)
        self.receipts = tuple(receipts)


class OCR:
    def __init__(self):
        powershell = Path(os.environ["WINDIR"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        script = Path(__file__).with_name("ocr.ps1")
        self.process = subprocess.Popen([str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive",
                                        "-ExecutionPolicy", "Bypass", "-File", str(script)],
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                       creationflags=subprocess.CREATE_NO_WINDOW)
        self.results = queue.Queue()
        threading.Thread(target=self.read, daemon=True, name="Windows OCR").start()
        try:
            if self.response(12) != b"READY":
                raise RuntimeError("无法启动 Windows 英语 OCR。")
        except BaseException:
            self.close()
            raise

    def read(self):
        for line in self.process.stdout:
            self.results.put(line.rstrip(b"\r\n"))
        self.results.put(None)

    def response(self, timeout):
        try:
            line = self.results.get(timeout=timeout)
        except queue.Empty as error:
            raise RuntimeError("Windows OCR 响应超时。") from error
        if line is None:
            raise RuntimeError("Windows OCR 已退出。")
        if line.startswith(b"ERROR"):
            raise RuntimeError("Windows OCR 失败：" + line.decode(errors="replace"))
        return line

    def lines(self, image):
        data = BytesIO()
        image.save(data, "PNG", compress_level=1)
        self.process.stdin.write(base64.b64encode(data.getvalue()) + b"\n")
        self.process.stdin.flush()
        text = base64.b64decode(self.response(6)).decode()
        return normalized(text)

    def close(self):
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait(timeout=3)
        self.process.stdin.close()
        self.process.stdout.close()


def normalized(text):
    return [" ".join(line.casefold().split()) for line in text.splitlines() if line.strip()]


def new_lines(before, after):
    if not before:
        return after
    compared = SequenceMatcher(a=before, b=after, autojunk=False)
    matching = [block for block in compared.get_matching_blocks() if block.size]
    if not matching:
        # Without continuity, an unseen old console region could be mistaken for new output.
        return []
    end = matching[-1]
    return after[end.b + end.size:]


class ConsoleImage:
    def __init__(self, asset):
        import cv2
        import numpy as np
        from PIL import Image

        with Image.open(asset) as source:
            w, h = source.size
            dog = source.crop((round(w * .034), 0, round(w * .159), round(h * .144))).convert("RGBA")
        self.source = np.asarray(dog)
        self.templates = []
        for scale in (.65, .75, .85, .9, .95, 1, 1.05, 1.1, 1.2, 1.3, 1.4, 1.5, 1.65, 1.8, 2, 2.25, 2.5, 3):
            resized = cv2.resize(self.source, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
            gray = cv2.cvtColor(resized[:, :, :3], cv2.COLOR_RGB2GRAY)
            mask = (resized[:, :, 3] > 210).astype("uint8")
            self.templates.append((gray, mask, scale))
        self.previous = None

    def bounds(self, image):
        import cv2
        import numpy as np

        gray = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2GRAY)
        w, h = image.size
        # The console is left-aligned by the game. Limit the search to that half.
        region = gray[:, :max(250, w // 2)]
        offsets = (0, 0)
        templates = self.templates
        if self.previous:
            last_x, last_y, template = self.previous
            x0, y0 = max(0, last_x - 14), max(0, last_y - 14)
            height, width = template[0].shape
            region = gray[y0:last_y + height + 15, x0:last_x + width + 15]
            offsets = (x0, y0)
            templates = (template,)
        best = None
        for template in templates:
            icon, mask, scale = template
            hh, ww = icon.shape
            if region.shape[0] < hh or region.shape[1] < ww:
                continue
            scores = cv2.matchTemplate(region, icon, cv2.TM_SQDIFF_NORMED, mask=mask)
            scores[~np.isfinite(scores)] = 2
            score, _, location, _ = cv2.minMaxLoc(scores)
            if score < .073 and (not best or score < best[0]):
                best = (score, location[0] + offsets[0], location[1] + offsets[1], template)
        if not best:
            if self.previous:
                self.previous = None
                return self.bounds(image)
            return None
        _, x, y, template = best
        self.previous = (x, y, template)
        scale = template[2]
        left = max(0, round(x - 18 * scale))
        return (left, min(h - 1, y + round(65 * scale)),
                min(w, left + round(478 * scale)), min(h, y + round(392 * scale)))


class Console:
    def __init__(self, input_device, asset, ocr, console_key, version, switches=None, profile=None):
        self.input = input_device
        self.view = ConsoleImage(asset)
        self.ocr = ocr
        self.key = console_key
        self.version = version
        self.opened = False
        self.probe = None
        self.switches = switches
        self.profile = profile
        self.submissions = 0

    def switch_state(self, name):
        self.input.guard()
        return self.switches.read(name) if self.switches else None

    def frame(self):
        self.input.guard()
        image = self.input.window.capture()
        return image, self.view.bounds(image)

    def expect_frame(self, opened, timeout=4.0):
        time.sleep(.17)
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            image, bounds = self.frame()
            if bool(bounds) == opened:
                return image, bounds
            time.sleep(.08)
        raise RuntimeError("未识别到控制台开合变化。请核对界面缩放、窗口模式及控制台按键。")

    def __enter__(self):
        if self.frame()[1] is not None:
            raise RuntimeError("检测到你已打开控制台。请关上后再用快捷键，保留现有输入。")
        self.input.tap(self.key[1], self.key[0])
        self.expect_frame(True)
        self.opened = True
        try:
            def can_read(lines):
                return version_seen(lines, self.version)

            # Unicode input does not depend on the user's active IME or keyboard layout.
            self.input.physical = False
            if not can_read(self.request("version", can_read)) and not latest_version(self.read(), self.version):
                self.input.physical = True
                if not can_read(self.request("version", can_read)) and not latest_version(self.read(), self.version):
                    raise RuntimeError("无法从游戏控制台确认当前版本和本地会话。")
                if not self.physical_input_verified():
                    raise RuntimeError("无法确认当前输入法能完整输入控制台指令，请切换到英文键盘再试。")
        except BaseException:
            self.__exit__()
            raise
        return self

    def physical_input_verified(self):
        if not self.profile:
            return False
        marker = f"HCM_INPUT_{secrets.token_hex(8)}".encode("ascii")
        try:
            with (self.profile / "logs/game.log").open("rb") as log:
                log.seek(0, 2)
                self.submit(f"eval_effect log = {marker.decode('ascii')}")
                end = time.monotonic() + 2.5
                tail = b""
                while time.monotonic() < end:
                    self.input.guard()
                    tail += log.read()
                    if marker in tail:
                        return True
                    time.sleep(.1)
        except OSError:
            return False
        return False

    def __exit__(self, *_):
        if self.opened and self.input.window.active():
            self.input.guard()
            if self.frame()[1] is not None:
                self.input.tap(self.key[1], self.key[0])
                self.expect_frame(False)
            self.opened = False

    def read(self):
        from PIL import Image

        image, bounds = self.frame()
        if not bounds:
            raise Interrupted("控制台已关闭，已停止发送命令。")
        panel = image.crop(bounds)
        if panel.width < 740:
            panel = panel.resize((panel.width * 2, panel.height * 2), Image.Resampling.LANCZOS)
        lines = self.ocr.lines(panel)
        self.input.guard()
        return lines

    def request(self, command, expect=None, timeout=2.0):
        previous = self.read()
        self.submit(command, check_frame=False)
        delay = time.monotonic() + timeout
        while True:
            time.sleep(.14)
            current = self.read()
            fresh = new_lines(previous, current)
            if command_error(fresh) or (expect(fresh) if expect else fresh):
                return fresh
            if time.monotonic() >= delay:
                return []

    def submit(self, command, check_frame=True):
        if check_frame and not self.alive():
            raise Interrupted("控制台已关闭，未发送命令。")
        self.input.text(command)
        time.sleep(.10)
        self.input.guard()
        self.submissions += 1
        self.input.tap(0x0D)

    def alive(self):
        return self.frame()[1] is not None

    def batch(self, commands, on_send):
        # Probe with read-only help through the same path format as a real batch.
        if self.probe is None:
            def probe_reply(lines):
                return any("freely activating any focuses" in line for line in lines) and not command_error(lines)

            self.probe = probe_reply(self.run_file(["help freefocuses"], probe_reply, 2.0))
            on_send("游戏原生 run 已回应探测。" if self.probe else
                    "原生 run 未确认，本次改用控制台逐条发送。")
        if not self.probe:
            receipts = []
            for command in commands:
                before = getattr(self, "submissions", 0)
                try:
                    if not self.alive():
                        raise Interrupted("控制台已关闭，余下命令已停止。")
                    output = self.request(command)
                except (Interrupted, OSError, RuntimeError) as error:
                    if getattr(self, "submissions", 0) != before:
                        receipts.append((command, "已尝试提交，回执中断。"))
                    raise BatchInterrupted(str(error), receipts) from error
                result = result_label(output)
                receipts.append((command, result))
            return receipts
        marker = "help list_leader_modifiers"
        def confirmed(lines):
            return any("leader and unit modifiers" in line for line in lines)
        before = getattr(self, "submissions", 0)
        unknown = [(command, "已尝试提交批处理，单项效果待核验。") for command in commands]
        try:
            output = self.run_file([*commands, marker], confirmed, 7.0)
        except (Interrupted, OSError, RuntimeError) as error:
            attempted = getattr(self, "submissions", 0) != before
            raise BatchInterrupted(str(error), unknown if attempted else ()) from error
        if command_error(output):
            raise BatchInterrupted("批处理显示游戏报错，无法定位单项。", unknown)
        if not confirmed(output):
            raise BatchInterrupted("已尝试提交批处理，未看到结束回执。为避免重复发放，本次停止。", unknown)
        on_send(f"原生批处理已到达结束回执（{len(commands)} 条）。")
        return [(command, "批处理结束，单项效果待核验。") for command in commands]

    def run_file(self, commands, expect, timeout):
        directory = self.profile or DATA / "batches"
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="ascii", newline="\n", prefix="hcm_",
                                         suffix=".txt", dir=directory, delete=False) as file:
            path = Path(file.name)
            file.write("\n".join(commands) + "\n")
        try:
            value = path.name if self.profile else path.as_posix()
            if not value.isascii():
                return []
            token = f'"{value}"' if " " in value else value
            return self.request(f"run {token}", expect, timeout)
        finally:
            path.unlink(missing_ok=True)


def result_label(lines):
    if error := command_error(lines):
        return f"游戏报错，请查看控制台：{error}"
    return "已发送（效果待游戏确认）"


def command_error(lines):
    return next((line for line in lines if re.search(
        r"unknown command|invalid argument|not available|please specify|no valid|invalid province", line)), "")


def version_seen(lines, version):
    if any("console not available" in line for line in lines):
        return False
    for line in lines:
        # Windows OCR sometimes reads the leading 1 as a quote and a dot as a space.
        match = re.search(r'\bv(?:ersion\s*[:=]?)?\s*([0-9loi"|]+(?:(?:\s*\.\s*|\s+)[0-9loi"|]+){3})', line)
        if match:
            digits = match[1].translate(str.maketrans('lio"|', '11011'))
            components = re.split(r"\s*\.\s*|\s+", digits)
            if ".".join(components) == version:
                return True
    return False


def latest_version(lines, version):
    """Repeated queries can leave identical version output in the visible history."""
    if any("console not available" in line for line in lines):
        return False
    for line in reversed(lines):
        if "unknown command" in line or "invalid argument" in line:
            return False
        if "current version is" in line:
            return version_seen([line], version)
    return False


def confirmed_focus(lines, name, enabled):
    key = name.casefold().replace(".", "")
    state = "enabled" if enabled else "disabled"
    for line in lines:
        clean = re.sub(r"[^a-z]", "", line)
        explicit = re.sub(r"[^a-z0-9:=]", "", line)
        if key == "focusignoreprerequisites":
            clean = clean.replace("focuslgnoreprerequisites", key, 1)
            explicit = explicit.replace("focuslgnoreprerequisites", key, 1)
        # A right bracket can be recognized as a lowercase L at some interface scales.
        state_words = (state,) if enabled else (state, "disabied")
        if any(clean == key + ending + word for ending in ("", "l") for word in state_words):
            return True
        if any(explicit == key + separator + value for separator in ("=", ":")
               for value in (("1", "true") if enabled else ("0", "false"))):
            return True
    return False


def leader_selected(lines):
    names = [line for line in lines if re.search(r"\(\s*leader\s*:\s*[^)\s]", line)]
    return (len(names) == 1 and any("leader modifiers" in line for line in lines)
            and not any(re.search(r"no army|no unit selected|no leader|unknown command", line) for line in lines))
