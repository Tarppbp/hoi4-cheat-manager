"""Execute a plan against a guarded console."""

import re
from collections import Counter
from dataclasses import dataclass

from .console import BatchInterrupted, command_error, confirmed_focus, leader_selected, result_label
from .model import ONCE, ADJUST, SWITCH, TARGET, DEDICATED_CODES, NATIVE_SWITCHES, SPECS, execution_plan, focus_keys
from .supply import PointSession, SupplySession
from .win32 import Interrupted


@dataclass(frozen=True)
class CommandResult:
    command: str
    status: str
    detail: str


def execution_rows(entries, action, managed):
    return tuple(dict.fromkeys(name for item in execution_plan(entries, action, managed)
                               for name in (focus_keys(item) if item.kind == SWITCH else ()) or (item.command,)))


def run(console, entries, action, managed, commands, log, progress=None, on_result=None):
    pending = []
    seen_focus = set()
    research_verified = True
    results = Counter()
    map_ready = False
    points = None

    def report(command, status, detail):
        results[status] += 1
        log(f"{command} · {detail}")
        if on_result:
            on_result(CommandResult(command, status, detail))

    def request(command, expect=None, *, timeout=2.0, label=None):
        before = getattr(console, "submissions", 0)
        try:
            return console.request(command, expect, timeout=timeout)
        except (OSError, RuntimeError, ValueError) as error:
            if getattr(console, "submissions", 0) != before:
                report(label or command, "已发送待核验", f"已尝试提交，回执中断。{error}")
            raise

    plan = execution_plan(entries, action, managed)

    def announce(detail, processed):
        if progress:
            progress(detail, processed, len(plan))

    def flush(processed):
        if pending:
            announce(f"正在批量提交 {len(pending)} 条指令", processed - len(pending))
            try:
                receipts = console.batch(pending, log) or [(command, "已发送（效果待游戏确认）") for command in pending]
            except BatchInterrupted as error:
                for command, detail in error.receipts:
                    report(command, status_for(detail), detail)
                raise
            for command, detail in receipts:
                report(command, status_for(detail), detail)
            pending.clear()

    def start_item(item, index):
        flush(index)
        announce(f"正在处理 {item.command}", index)

    for index, item in enumerate(plan):
        if item.code in DEDICATED_CODES:
            report(item.command, "已跳过", "请从专用界面填写目标并确认。")
            continue
        if item.kind in (ONCE, ADJUST):
            registration = commands.get(item.code)
            research = item.canonical in {"research", "sp_research_all"}
            if registration is None:
                if research:
                    research_verified = False
                report(item.command, "已跳过", "安装文档未登记，跳过。")
                continue
            if item.code not in SPECS and not safe_custom(registration):
                report(item.command, "已跳过", "无法确认是一次性指令，跳过。")
                continue
            if ((item.canonical in {"mastery", "sp_breakthrough"} and
                 not re.fullmatch(r"[1-9][0-9]{0,8}(?: [A-Za-z_][A-Za-z0-9_]*)?", item.params))
                    or (item.canonical == "instant_prepare" and item.params)):
                report(item.command, "已跳过", "推荐指令的参数格式无效。")
                continue
            if research:
                start_item(item, index)
                confirm = lambda lines: research_receipt(item, lines)
                reply = request(item.command, confirm, timeout=5)
                verified = confirm(reply)
                research_verified = verified and research_verified
                if verified:
                    report(item.command, "已确认", "游戏确认已完成。")
                elif command_error(reply):
                    report(item.command, "游戏报错", result_label(reply))
                else:
                    report(item.command, "已发送待核验", "未读到完成回执。")
                continue
            if item.canonical == "ale" and not research_verified:
                report(item.command, "已跳过", "所选科技未确认完成，跳过装备补给。")
                continue
            if item.canonical in PointSession.variables and getattr(console, "profile", None):
                start_item(item, index)
                if points is None:
                    points = PointSession(console, console.profile)
                try:
                    before = points.points(item.canonical)
                except Interrupted:
                    raise
                except (OSError, RuntimeError, ValueError) as error:
                    log(f"{item.command} · 执行前回读失败，将使用普通回执。{error}")
                else:
                    verify_point_change(console, points, item, before, report)
                    continue
            if item.canonical in {"fuel", "ae"}:
                start_item(item, index)
                if not console.profile:
                    report(item.command, "已跳过", "无法确认游戏用户目录。")
                    continue
                try:
                    status, detail = SupplySession(console, console.profile).resupply(item.params, item.canonical == "fuel")
                except (OSError, ValueError) as error:
                    status, detail = "已跳过", str(error)
                report(item.command, status, detail)
                continue
            pending.append(item.command)
        elif item.kind == SWITCH:
            if item.canonical in NATIVE_SWITCHES:
                start_item(item, index)
                confirmed = native_switch(console, item, action != "off", managed, report)
                if item.canonical == "tp":
                    map_ready = confirmed and action != "off"
                continue
            names = focus_keys(item)
            if not names:
                report(item.command, "已跳过", "状态未知，跳过。")
                continue
            start_item(item, index)
            enabled = action != "off"
            for name in names:
                if name in seen_focus:
                    continue
                seen_focus.add(name)
                if not commands.get(name.casefold(), {}).get("absolute_boolean"):
                    report(name, "已跳过", "当前版本无法确认支持绝对设置，状态未知。")
                    continue
                # This documented setter accepts an absolute value even when a previous receipt was unreadable.
                if enabled:
                    managed.add(name)
                output = request(f"{name} {int(enabled)}",
                                 lambda lines: confirmed_focus(lines, name, enabled), label=name)
                if confirmed_focus(output, name, enabled) and not command_error(output):
                    report(name, "已确认", f"游戏确认已{'开启' if enabled else '关闭'}。")
                    if not enabled:
                        managed.discard(name)
                elif command_error(output):
                    report(name, "游戏报错", result_label(output))
                else:
                    report(name, "已发送待核验", "未读到设置回执，状态未知。")
        elif item.kind == TARGET:
            start_item(item, index)
            targeted(console, item, report, request)
    flush(len(plan))
    announce("正在关闭控制台并整理结果…", len(plan))
    summary = " · ".join(f"{status} {count}" for status, count in results.items() if count)
    if map_ready:
        return "鼠标传送已开启，可在地图点目的地" + (f" · {summary}" if summary else "")
    return summary or "本次没有符合条件的指令。"


def status_for(detail):
    return "游戏报错" if detail.startswith("游戏报错") else "已发送待核验"


def verify_point_change(console, points, item, before, report):
    submissions = console.submissions
    try:
        console.submit(item.command)
        after = points.points(item.canonical)
    except (OSError, RuntimeError, ValueError) as error:
        if console.submissions != submissions:
            report(item.command, "已发送待核验", f"点数回读未完成。{error}")
        raise
    if before[0] != after[0]:
        report(item.command, "已发送待核验", "前后回执的玩家国不同。")
        return
    before_text, after_text = (f"{value:,.3f}".rstrip("0").rstrip(".") for _, value in (before, after))
    detail = f"{before[0]} · {before_text} → {after_text}"
    if before[1] == after[1]:
        report(item.command, "已回读无变化", f"{detail}。点数未变，可能已到上限。")
    else:
        report(item.command, "已确认", detail)


def research_receipt(item, lines):
    if command_error(lines):
        return False
    if item.canonical == "sp_research_all":
        pattern = r"researched all special projects|all special projects (?:have been )?researched"
    elif item.params.casefold() == "all":
        pattern = r"instant(?:ly)? researched all|all technolog(?:y|ies) (?:have been )?researched"
    else:
        pattern = r"instant(?:ly)? researched "
    return any(re.search(pattern, line) for line in lines)


def native_switch(console, item, enabled, managed, report):
    name = item.canonical
    if item.params:
        report(item.command, "已跳过", "持续开关使用原生无参数指令，跳过。")
        return False
    before = console.switch_state(name)
    if before is None:
        report(item.command, "已跳过", console.switch_skip_reason())
        return False
    if before != enabled:
        if enabled:
            managed.add(name)
        submissions = console.submissions
        try:
            confirmed = console.request_switch(item.command, name, enabled)
        except (OSError, RuntimeError, ValueError) as error:
            if console.submissions != submissions:
                report(item.command, "已发送待核验", f"已尝试提交，回执中断。{error}")
            raise
        if not confirmed:
            report(item.command, "已发送待核验", "已发送，但未读到目标开关状态。")
            return False
    if enabled:
        managed.add(name)
    else:
        managed.discard(name)
    state = "开启" if enabled else "关闭"
    detail = f"已是{state}状态。" if before == enabled else f"游戏状态确认已{state}。"
    if name == "tp" and enabled:
        detail += "关闭控制台后，使用游戏里的移动鼠标操作点目的地。"
    report(item.command, "已确认", detail)
    return True


def safe_custom(registration):
    description = registration.get("body", "").casefold()
    return ("* arguments:" in description and
            not re.search(r"\btoggl|\bswitch|\bon/off|\bon or off|\benable[sd]?\b|\bdisable[sd]?\b"
                          r"|\bmultiplayer|\bsavegame\b|\brestart|\bfile\b", description))


def targeted(console, item, report, request):
    if item.canonical == "tp" and not re.fullmatch(r"[1-9]\d{0,8}", item.params):
        report(item.command, "已跳过", "省份 ID 无效，跳过。")
        return
    if item.canonical == "gain_xp" and not re.fullmatch(r"[1-9]\d{0,8}", item.params):
        report(item.command, "已跳过", "经验须为正整数，跳过。")
        return
    if item.canonical not in {"tp", "gain_xp"}:
        report(item.command, "已跳过", "当前版本没有目标验证方式，跳过。")
        return
    if item.canonical == "gain_xp" and not leader_selected(console.request("list_leader_modifiers", leader_selected, timeout=2.4)):
        report(item.command, "已跳过", "未验证到唯一有效的陆军将领，跳过。")
        return
    output = request(item.command)
    detail = result_label(output)
    report(item.command, "游戏报错" if detail.startswith("游戏报错") else "已发送待核验", f"{detail}。")
