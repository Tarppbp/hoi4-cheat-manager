"""Execute a plan against a guarded console."""

import re
from collections import Counter

from .console import confirmed_focus, leader_selected, result_label
from .model import ONCE, ADJUST, SWITCH, TARGET, NATIVE_SWITCHES, SPECS, execution_plan, focus_keys
from .supply import SupplySession


def run(console, entries, action, managed, commands, log, progress=None):
    pending = []
    seen_focus = set()
    research_verified = True
    results = Counter()
    map_ready = False

    def report(command, status, detail):
        results[status] += 1
        log(f"{command} · {detail}")

    def flush():
        if pending:
            receipts = console.batch(pending, log) or ()
            failed = sum(result.startswith("游戏报错") for _, result in receipts)
            results["游戏报错"] += failed
            results["已发送待核验"] += len(pending) - failed
            pending.clear()

    plan = execution_plan(entries, action, managed)
    for index, item in enumerate(plan):
        if progress:
            progress(f"正在处理 {item.command}", index - len(pending), len(plan))
        if item.kind in (ONCE, ADJUST):
            registration = commands.get(item.code)
            if not registration:
                report(item.command, "已跳过", "安装文档未登记，跳过。")
                continue
            if item.code not in SPECS and not safe_custom(registration):
                report(item.command, "已跳过", "无法确认是一次性指令，跳过。")
                continue
            if item.canonical in {"research", "sp_research_all"}:
                expected = ("researched all special projects" if item.canonical == "sp_research_all"
                            else "instant researched all" if item.params.casefold() == "all"
                            else "instant researched ")
                reply = console.request(item.command, lambda lines: any(expected in line for line in lines), timeout=5)
                research_verified = bool(reply) and research_verified
                report(item.command, "已确认" if reply else "已发送待核验",
                       "游戏确认已完成。" if reply else "未读到完成回执。")
                continue
            if item.canonical == "ale" and not research_verified:
                report(item.command, "已跳过", "所选科技未确认完成，跳过装备补给。")
                continue
            if item.canonical in {"fuel", "ae"}:
                flush()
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
                flush()
                confirmed = native_switch(console, item, action != "off", managed, report)
                if item.canonical == "tp":
                    map_ready = confirmed and action != "off"
                continue
            names = focus_keys(item)
            if not names:
                report(item.command, "已跳过", "状态未知，跳过。")
                continue
            flush()
            enabled = action != "off"
            for name in names:
                if name in seen_focus:
                    continue
                seen_focus.add(name)
                # Record any attempted setter so F9 can explicitly turn it off even after a missing receipt.
                if enabled:
                    managed.add(name)
                output = console.request(f"{name} {int(enabled)}",
                                         lambda lines: confirmed_focus(lines, name, enabled))
                if output:
                    report(name, "已确认", f"游戏确认已{'开启' if enabled else '关闭'}。")
                    if not enabled:
                        managed.discard(name)
                else:
                    report(name, "已发送待核验", "未读到设置回执，状态未知。")
        elif item.kind == TARGET:
            flush()
            targeted(console, item, report)
    flush()
    if progress:
        progress("正在关闭控制台并整理结果…", len(plan), len(plan))
    summary = " · ".join(f"{status} {count}" for status, count in results.items() if count)
    if map_ready:
        return "鼠标传送已开启，可在地图点目的地" + (f" · {summary}" if summary else "")
    return summary or "本次没有符合条件的指令。"


def native_switch(console, item, enabled, managed, report):
    name = item.canonical
    if item.params:
        report(item.command, "已跳过", "持续开关使用原生无参数指令，跳过。")
        return False
    before = console.switch_state(name)
    if before is None:
        report(item.command, "已跳过", "当前版本或权限无法读取开关状态，跳过。")
        return False
    if before != enabled:
        if enabled:
            managed.add(name)
        output = console.request(item.command, lambda _: console.switch_state(name) is enabled, timeout=3)
        if console.switch_state(name) is not enabled:
            detail = result_label(output)
            report(item.command, "游戏报错" if detail.startswith("游戏报错") else "已发送待核验",
                   f"{detail}。未读到目标开关状态。")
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


def targeted(console, item, report):
    if item.canonical == "tp" and not re.fullmatch(r"[1-9]\d{0,8}", item.params):
        report(item.command, "已跳过", "省份 ID 无效，跳过。")
        return
    if item.canonical == "gain_xp" and not re.fullmatch(r"[1-9]\d{0,8}", item.params):
        report(item.command, "已跳过", "经验须为正整数，跳过。")
        return
    if item.canonical not in {"tp", "gain_xp"}:
        report(item.command, "已跳过", "当前版本没有目标验证方式，跳过。")
        return
    if item.canonical == "gain_xp" and not console.request("list_leader_modifiers", leader_selected, timeout=2.4):
        report(item.command, "已跳过", "未验证到唯一有效的陆军将领，跳过。")
        return
    output = console.request(item.command)
    detail = result_label(output)
    report(item.command, "游戏报错" if detail.startswith("游戏报错") else "已发送待核验", f"{detail}。")
