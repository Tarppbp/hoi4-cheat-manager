"""Read live, nonce-scoped script replies from the current game's log."""

from contextlib import contextmanager
import json
from pathlib import Path
import re
import secrets
import tempfile
import time

from worldgen.pdx import load

from .country_editing import checked_edit, editing_effect, verify_country, write_name_mod
from .factions import decode_record, parse_snapshot, plan, snapshot_effect
from .model import DATA


def game_data(window, inventory):
    flags = json.loads((window.exe.parent / "launcher-settings.json").read_text(encoding="utf-8-sig"))
    root = flags.get("gameDataPath", "")
    documented = Path(inventory["user_dir"]).resolve()
    if root.startswith("%USER_DOCUMENTS%/"):
        tail = root.removeprefix("%USER_DOCUMENTS%/").replace("\\", "/")
        if tail.casefold() == "paradox interactive/hearts of iron iv":
            return documented
        raise ValueError("未识别到安全的游戏用户目录。")
    directory = Path(root)
    if str(window.exe).casefold() == inventory["paths"][0].casefold() and directory.resolve() != documented:
        raise ValueError("Steam 游戏的用户目录和本机记录不符。")
    if not directory.is_absolute() or not directory.is_dir():
        raise ValueError("未找到游戏当前使用的用户目录。")
    return directory.resolve()


def companion_enabled(root):
    try:
        config = json.loads((root / "dlc_load.json").read_text(encoding="utf-8-sig"))
        for relative in config.get("enabled_mods", []):
            descriptor = (root / relative).resolve()
            if descriptor.is_relative_to(root / "mod") and descriptor.is_file():
                if load(descriptor).get("name") == "Faction Manager Rules":
                    return True
    except (ValueError, OSError, TypeError):
        pass
    return False


class FactionSession:
    def __init__(self, console, data, ideologies=(), autonomy_levels=()):
        self.console = console
        self.data = data
        self.log = data / "logs/game.log"
        self.transport = None
        self.ideologies = ideologies
        self.autonomy_levels = autonomy_levels

    def receive(self, commands, token, terminal, transport, timeout):
        # Each request records the current file position before any console input.
        with self.log.open("rb") as stream:
            stream.seek(0, 2)
            with self.request_file(commands, transport) as command:
                self.console.submit(command)
                end = time.monotonic() + timeout
                buffer = b""
                marker = f"HFM_{token}_".encode("ascii")
                payload = []
                begun = terminal != "END"
                while time.monotonic() < end:
                    self.console.input.guard()
                    buffer += stream.read()
                    lines = buffer.split(b"\n")
                    buffer = lines.pop()
                    for line in lines:
                        if marker not in line:
                            continue
                        text = line.split(marker, 1)[1].rstrip(b"\r").decode("utf-8", errors="strict").strip()
                        if text == "BEGIN":
                            begun = True
                        elif text == terminal and begun:
                            return payload
                        elif begun:
                            payload.append(decode_record(text))
                    time.sleep(.1)
        return None

    @contextmanager
    def request_file(self, commands, transport):
        if transport == "inline":
            if len(commands) != 1:
                raise ValueError("当前控制台需要逐条提交。")
            yield commands[0]
            return
        staging = self.data if transport == "relative" else DATA / "batches"
        staging.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", prefix="hfm_",
                                         suffix=".txt", dir=staging, delete=False) as output:
            path = Path(output.name)
            output.write("\n".join(commands) + "\n")
        try:
            value = path.name if transport == "relative" else path.as_posix()
            yield "run " + (f'"{value}"' if " " in value else value)
        finally:
            path.unlink(missing_ok=True)

    def handshake(self):
        for transport in ("absolute", "relative", "inline"):
            token = secrets.token_hex(8)
            commands = [f"eval_effect log = HFM_{token}_PING"]
            if self.receive(commands, token, "PING", transport, 2.5) is not None:
                self.transport = transport
                return
        raise RuntimeError("控制台未返回游戏日志探测。请确认已进入地图及当前游戏支持 eval_effect。")

    def snapshot(self):
        if self.transport is None:
            self.handshake()
        token = secrets.token_hex(8)
        reply = self.receive(["eval_effect " + snapshot_effect(token, self.ideologies, self.autonomy_levels)],
                             token, "END", self.transport, 8)
        if reply is None:
            raise RuntimeError("原生控制台未返回完整阵营快照。")
        current = parse_snapshot(reply)
        current.bridge = current.bridge and companion_enabled(self.data)
        return current

    def apply(self, request):
        operation, options, preview = request
        before = self.snapshot()
        try:
            current = plan(before, operation, options)
        except ValueError as error:
            return before, str(error)
        if current.command != preview.command or current.expected != preview.expected:
            return before, "游戏状态已变更，已刷新。请重新确认操作。"
        token = secrets.token_hex(8)
        guard = f"HFM_{token}_REJECTED"
        statement = current.with_rejection(guard)
        command = f"eval_effect {statement} log = HFM_{token}_APPLIED"
        output = self.receive([command], token, "APPLIED", self.transport, 6)
        if output is None:
            raise RuntimeError("未收到修改回执。请刷新本局确认结果，系统不会重发。")
        if "REJECTED" in output:
            return self.snapshot(), "游戏拒绝操作。请检查阵营成员、交战状态和目标敌对关系。"
        after = self.snapshot()
        errors = current.verify(after)
        if errors:
            return after, "游戏已回读，出现需要核对的差异：" + "。".join(errors)
        return after, "游戏已确认：" + current.description.splitlines()[0]

    def apply_country(self, edit, started_at):
        before = self.snapshot()
        actual = before.countries.get(edit.before.tag)
        try:
            checked_edit(edit, actual, self.ideologies)
        except ValueError as error:
            return before, str(error)
        key, pending = "", ""
        if edit.display_name and edit.display_name != actual.name:
            asset = write_name_mod(self.data, actual.tag, edit.display_name, self.ideologies)
            if asset.enabled and started_at and asset.path.stat().st_mtime < started_at:
                key = asset.key
            elif asset.enabled and self.refresh_country_name(asset.key, edit.display_name):
                key = asset.key
            else:
                pending = ("自定义名已写入本地国名 Mod。请启用「HOI4 Cheat Manager Country Names」"
                           "并重启游戏，再打开同一存档，在编辑国家时重新应用同一国名。")
        token = secrets.token_hex(8)
        command = editing_effect(edit, actual, key, f"log = HFM_{token}_CHANGED", f"log = HFM_{token}_REJECTED")
        if not command:
            return before, pending or "已是所需状态。"
        output = self.receive([f"eval_effect {command} log = HFM_{token}_DONE"], token, "DONE", self.transport, 8)
        if output is None:
            return None, "未收到修改回执，请刷新核对实际结果。"
        if "CHANGED" not in output or "REJECTED" in output:
            return self.snapshot(), "目标条件已变化，本次未应用。"
        after = self.snapshot()
        status = verify_country(edit, actual, after.countries.get(actual.tag), bool(key))
        return after, " · ".join(part for part in (status, pending) if part)

    def refresh_country_name(self, key, expected):
        token = secrets.token_hex(8)
        self.console.submit(f"update_loc {key}")
        lookup = f"eval_effect log = HFM_{token}_N_${key}$ log = HFM_{token}_DONE"
        reply = self.receive([lookup], token, "DONE", self.transport, 3)
        return reply is not None and any(line.removeprefix("N ").replace("\u00a0", " ") == expected
                                         for line in reply if line.startswith("N "))


def chinese_aliases(game, profile):
    folders = [Path(game)]
    try:
        config = json.loads((profile / "dlc_load.json").read_text(encoding="utf-8-sig"))
        for relative in config.get("enabled_mods", []):
            file = (profile / relative).resolve()
            if file.is_relative_to(profile / "mod") and file.is_file():
                location = load(file).get("path")
                if location:
                    folder = Path(location)
                    folders.append(folder if folder.is_absolute() else profile / folder)
    except (OSError, ValueError, TypeError):
        pass
    result = {}
    for folder in folders:
        for file in sorted((folder / "localisation").rglob("*l_simp_chinese.yml")):
            if not re.search(r"countr|_cosmetic|_nation", file.name, re.I):
                continue
            try:
                content = file.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue
            for key, label in re.findall(r'^\s+([A-Z0-9]{3})(?:_(?:neutrality|democratic|communism|fascism))?:\d*\s+"([^"\n]+)"',
                                         content, flags=re.M):
                if not label.startswith("$"):
                    result[key] = label
    return result
