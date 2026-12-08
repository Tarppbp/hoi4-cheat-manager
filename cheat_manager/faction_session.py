"""Read live, nonce-scoped script replies from the current game's log."""

from contextlib import contextmanager
import json
from pathlib import Path
import re
import secrets
import tempfile
import time

from worldgen.pdx import load

from .civil_war import checked_civil_war, civil_war_effect, verify_rebel
from .console import command_error, result_label
from .country_editing import checked_edit, editing_effect, verify_country, write_name_mod
from .factions import TAG, decode_record, parse_snapshot, plan, snapshot_effect
from .model import DATA
from .surrender import SurrenderResult, checked_surrender, conference_score, parse_state, state_effect, surrender_effect
from .target_tools import (MapResult, check_country, checked_target, locate_state, parse_territory,
                           target_effect, territory_change, territory_state)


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
    def __init__(self, console, data, ideologies=(), autonomy_levels=(), civil_ideologies=()):
        self.console = console
        self.data = data
        self.log = data / "logs/game.log"
        self.transport = None
        self.ideologies = ideologies
        self.autonomy_levels = autonomy_levels
        self.civil_ideologies = civil_ideologies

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
        if getattr(self.console, "relative_run_verified", False) is True and self.console.profile == self.data:
            self.transport = "relative"
            return
        for transport in ("relative", "absolute", "inline"):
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
        if (current.command, current.expected, current.original_name) != (
                preview.command, preview.expected, preview.original_name):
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
        if operation.kind == "rename":
            for leader, faction in before.factions.items():
                if leader != operation.leader and leader in after.factions and faction.name != after.factions[leader].name:
                    errors.append(f"另一个阵营的名称也发生变化（领导国 {leader}）。")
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

    def start_civil_war(self, request, language="zh-CN"):
        before = self.snapshot()
        try:
            checked_civil_war(request, before.countries.get(request.before.tag), self.civil_ideologies)
        except ValueError as error:
            return before, str(error)
        token = secrets.token_hex(8)
        start = f"eval_effect {civil_war_effect(request, token)} log = HFM_{token}_APPLIED"
        outcome = "内战指令已提交，效果待核验。请先刷新，确认双方状态。"
        try:
            output = self.receive([start], token, "APPLIED", self.transport, 8)
            if output is not None and "REJECTED" in output:
                return self.snapshot(), "游戏条件已变化，本次未发起内战。"
            after = self.snapshot()
        except (OSError, RuntimeError, ValueError) as error:
            return None, f"{outcome} {error}"

        original = after.countries.get(request.before.tag)
        rebels = [line.removeprefix("REBEL ") for line in output or () if line.startswith("REBEL ")]
        if len(rebels) != 1 or not TAG.fullmatch(rebels[0]) or rebels[0] in before.countries or not (original and original.civil_war):
            return after, outcome
        rebel = rebels[0]
        nation = after.countries.get(rebel)
        if not nation or not nation.civil_war:
            return after, outcome
        token = secrets.token_hex(8)
        check = f"eval_effect {verify_rebel(request, rebel, token)} log = HFM_{token}_DONE"
        try:
            evidence = self.receive([check], token, "DONE", self.transport, 4) or []
        except (OSError, RuntimeError, ValueError) as error:
            return after, f"{outcome} {error}"
        if "WAR" not in evidence:
            return after, outcome
        if request.ideology.style and "STYLE" not in evidence:
            return after, f"已确认内战：{original.name} ({original.tag}) ↔ {nation.name} ({rebel})。叛军领导人路线待核验。"
        return after, (f"已确认内战：{original.name} ({original.tag}) ↔ {nation.name} ({rebel})。\n"
                       f"已确认叛军意识形态：{request.ideology.label(language)}")

    def read_surrender(self, loser):
        if self.transport is None:
            self.handshake()
        token = secrets.token_hex(8)
        command = f"eval_effect {state_effect(loser, token)} log = HFM_{token}_DONE"
        return parse_state(loser, self.receive([command], token, "DONE", self.transport, 6))

    def start_surrender(self, request):
        before = None
        try:
            before = self.snapshot()
            state = self.read_surrender(request.loser.tag)
            checked_surrender(request, state, before.countries)
            token = secrets.token_hex(8)
            command = f"eval_effect {surrender_effect(request, token)} log = HFM_{token}_DONE"
        except (OSError, RuntimeError, ValueError) as error:
            return before, SurrenderResult("已拒绝", str(error), request)
        pending = "定向投降已尝试提交，请在游戏核对和平会议与战争状态。"
        opened = "游戏已开启和平会议，请在游戏内处理和谈。"
        ended = f"已确认 {request.loser.tag} 与 {request.winner.tag} 停止交战。"
        score = None
        try:
            receipt = self.receive([command], token, "DONE", self.transport, 6) or []
            if "REJECTED" in receipt:
                return before, SurrenderResult("已拒绝", "交战或和平会议状态已变化，本次未提交。", request)
            score = conference_score(receipt) if "STARTED" in receipt and request.score_percent else None
            # The game may immediately close its console when the conference screen opens.
            if "STARTED" in receipt and request.score_percent and "OPENED" in receipt:
                return before, SurrenderResult("已确认", opened, request, score)
            if "STARTED" in receipt and not request.score_percent and "WAR_ENDED" in receipt:
                return before, SurrenderResult("已确认", ended, request)
            after = self.read_surrender(request.loser.tag)
        except (OSError, RuntimeError, ValueError):
            return None, SurrenderResult("待核验", pending, request, score)
        if "STARTED" in receipt and request.score_percent and after.in_conference:
            return before, SurrenderResult("已确认", opened, request, score)
        if "STARTED" in receipt and request.winner.tag not in after.enemies:
            try:
                refreshed = self.snapshot()
            except (OSError, RuntimeError, ValueError):
                refreshed = None
            return refreshed, SurrenderResult("已确认", ended, request, score)
        return before, SurrenderResult("待核验", pending, request, score)

    def refresh_country_name(self, key, expected):
        token = secrets.token_hex(8)
        self.console.submit(f"update_loc {key}")
        lookup = f"eval_effect log = HFM_{token}_N_${key}$ log = HFM_{token}_DONE"
        reply = self.receive([lookup], token, "DONE", self.transport, 3)
        return reply is not None and any(line.removeprefix("N ").replace("\u00a0", " ") == expected
                                         for line in reply if line.startswith("N "))

    def read_map(self, game, query):
        if self.transport is None:
            self.handshake()
        state_id = locate_state(game, self.data, query)
        token = secrets.token_hex(8)
        source = f"eval_effect {territory_state(query, state_id, token)} log = HFM_{token}_DONE"
        return parse_territory(query, state_id, self.receive([source], token, "DONE", self.transport, 8))

    def apply_map(self, game, approved):
        before = None
        try:
            before = self.snapshot()
            receiver = check_country(approved.query.recipient, before)
            actual = self.read_map(game, approved.query)
        except (OSError, RuntimeError, ValueError) as error:
            return before, MapResult("已拒绝", str(error), approved)
        if actual != approved:
            return before, MapResult("已拒绝", "地图归属已变化，请重新预览。", approved, actual)
        if receiver == approved.current:
            return before, MapResult("已拒绝", "所选国家已经拥有这一归属或控制权。", approved, actual)
        token = secrets.token_hex(8)
        source = f"eval_effect {territory_change(approved, token)} log = HFM_{token}_DONE"
        pending = "地图操作已尝试提交，实际归属待核验。请重新预览。"
        try:
            reply = self.receive([source], token, "DONE", self.transport, 8) or []
            if "REJECTED" in reply:
                return before, MapResult("已拒绝", "地图归属已变化，请重新预览。", approved)
            after = self.read_map(game, approved.query)
        except (OSError, RuntimeError, ValueError):
            return before, MapResult("待核验", pending, approved)
        if "APPLIED" not in reply or after.current != receiver:
            return before, MapResult("待核验", pending, approved, after)
        status = f"已确认 {after.name} 的州归属为 {receiver}。" if approved.query.kind == "owner" else (
            f"已确认省份 {approved.query.number} 由 {receiver} 控制。")
        report = MapResult("已确认", status, approved, after)
        try:
            return self.snapshot(), report
        except (OSError, RuntimeError, ValueError):
            return None, report

    def apply_target(self, request, commands):
        before = self.snapshot()
        checked_target(request, before)
        if request.code in {"finish_decision", "debug_force_capitulate"}:
            registration = commands.get(request.code, {})
            if not registration or "Not available in release build" in registration.get("body", ""):
                return before, "当前游戏文档未登记这条可用指令。"
            if request.code == "debug_force_capitulate":
                if self.read_surrender(request.country.tag).capitulated:
                    return before, "目标国已投降。请先核对本局战争状态。"
                command = f"debug_force_capitulate {request.country.tag}"
                pending = "强制投降已提交，游戏会在下一次每日结算时处理。"
            else:
                command = f"finish_decision {request.script_id}"
                pending = "限时任务指令已提交，请在决议界面核对结果。"
            lines = self.console.request(command)
            return before, result_label(lines) if command_error(lines) else pending

        token = secrets.token_hex(8)
        source = f"eval_effect {target_effect(request, token)} log = HFM_{token}_DONE"
        pending = "目标指令已尝试提交，游戏效果待核验。"
        try:
            reply = self.receive([source], token, "DONE", self.transport, 8) or []
        except (OSError, RuntimeError, ValueError):
            return before, pending
        if "REJECTED" in reply:
            return before, "当前游戏状态不符合操作条件。"
        if not {"VERIFIED", "APPLIED"} <= set(reply):
            return before, pending
        if request.code != "whitepeace":
            return before, "游戏已确认理念变更。"
        try:
            return self.snapshot(), "游戏已确认两国白和平。"
        except (OSError, RuntimeError, ValueError):
            return None, "游戏已确认两国白和平。"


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
