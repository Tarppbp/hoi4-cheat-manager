import ctypes as c
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from cheat_manager.feedback import result_recovery, run_recovery
from cheat_manager.model import (ADJUST, DEFAULT_PROFILE, FOCUS, ONCE, SWITCH, defaults, entry, execution_plan,
                                 filtered_entries, load_config, load_hotkeys, parse_hotkey, save_config)
from cheat_manager.runner import CommandResult


class FeedbackTest(unittest.TestCase):
    def test_distinguishes_unsent_interruption_from_unverified_submission(self):
        focus = "未发送：游戏窗口未能稳定回到前台。"
        self.assertIn("切回游戏", result_recovery(CommandResult("pp 9999", "未执行", ""), focus))
        submitted = CommandResult("pp 9999", "已发送待核验", "已尝试提交，回执中断。")
        self.assertIn("先在游戏中核对", result_recovery(submitted, focus))
        self.assertEqual(run_recovery("鼠标传送已开启，可在地图点目的地"), "")

    def test_uses_the_specific_reason_for_skipped_commands(self):
        no_leader = CommandResult("gain_xp 10000", "已跳过", "未验证到唯一有效的陆军将领，跳过。")
        unknown_toggle = CommandResult("tp", "已跳过", "当前版本或权限无法读取开关状态，跳过。")
        self.assertIn("选中一名陆军将领", result_recovery(no_leader, ""))
        self.assertIn("读到状态", result_recovery(unknown_toggle, ""))
        self.assertEqual(result_recovery(CommandResult("tp", "已确认", "已是开启状态。"), ""), "")


class PresetTest(unittest.TestCase):
    def test_search_recognizes_player_terms_without_altering_executable_names(self):
        rows = defaults().entries
        queries = {"ＴＰ": "tp", "瞬移": "tp", "同意外交": "yesman", "解除外交限制": "nocb",
                   "瞬间制造": "ic", "快速训练": "it", "瞬移 teleport": "tp"}
        for query, command in queries.items():
            for language in ("zh-CN", "en"):
                matches = [item.command for _, item in filtered_entries(rows, query, language=language)]
                self.assertEqual(matches, [command])
        self.assertEqual(len(rows), 19)
        self.assertEqual(list(filtered_entries([entry("teleport", SWITCH)], "tp"))[0][0], 0)

    def test_visible_count_uses_same_deduplication_as_execution(self):
        rows = [*defaults().entries, entry("teleport", SWITCH), entry("tp 123", ONCE),
                entry("pp 9999", ADJUST), entry("pp 13", ADJUST, False)]
        count = len({item.identity for item in rows if item.checked})
        self.assertEqual(count, 20)
        self.assertEqual(count, len(execution_plan(rows, "all", set())))

    def test_preview_switch_support_uses_game_build(self):
        from cheat_manager.win32 import STEAM_27269202, supports_switch
        for command in ("tp", "nocb", "yesman", "ic", "it"):
            self.assertTrue(supports_switch(STEAM_27269202, command))
            self.assertFalse(supports_switch("unrecognized", command))
        for command in ("allowtraits", "instant_wargoal", "roic"):
            self.assertFalse(supports_switch(STEAM_27269202, command))

    def test_legacy_entries_remain_editable_in_separate_profiles(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "presets.json"
            original = defaults()
            original.entries[0] = entry("research 1", ONCE, False)
            save_config(path, original)
            legacy = json.loads(path.read_text("utf-8"))
            legacy.pop("profile")
            legacy.pop("profiles")
            path.write_text(json.dumps(legacy), encoding="utf-8")
            active = load_config(path).copy_profile(" 后勤 ")
            active.entries[0] = entry("research all", ONCE)
            active.entries[2] = replace(active.entries[2], checked=False)
            second = active.copy_profile("Naval")
            save_config(path, second)
            saved = load_config(path)
            self.assertEqual(saved.profile, "Naval")
            self.assertEqual(saved.profile_names, (DEFAULT_PROFILE, "Naval", "后勤"))
            self.assertEqual(saved.choose_profile(DEFAULT_PROFILE).entries, original.entries)
            self.assertEqual(saved.choose_profile("后勤").entries, active.entries)
            with self.assertRaises(ValueError):
                saved.copy_profile("naval")
            deleted = saved.delete_profile()
            self.assertEqual(deleted.profile_names, (DEFAULT_PROFILE, "后勤"))
            self.assertEqual(deleted.entries, original.entries)

    def test_filters_use_labels_aliases_and_original_row_positions(self):
        rows = defaults().entries
        rows[14] = entry("pp 9999", ADJUST, False)
        self.assertEqual(list(filtered_entries(rows, "政治 9999", ADJUST)), [(14, rows[14])])
        self.assertEqual(list(filtered_entries(rows, "POLITICAL_POWER", ADJUST, True)), [])
        self.assertEqual(list(filtered_entries(rows, "YESMAN", ADJUST)), [])
        self.assertEqual(list(filtered_entries(rows, "AI_ACCEPT", SWITCH)), [(4, rows[4])])

    def test_persistence_and_editing(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "presets.json"
            config = defaults()
            self.assertEqual(len(config.entries), 19)
            config.entries[0] = entry("research 1", ONCE, False)
            config.entries.pop(1)
            config.entries.append(entry("fuel 25000", ADJUST))
            config.hotkeys["show"] = "Ctrl+Shift+F4"
            config.dark = False
            save_config(path, config)
            self.assertEqual(load_config(path), config)
            with self.assertRaises(ValueError):
                parse_hotkey("shift+ctrl+ctrl+f4")
            for unsafe in ("pp 9999\nxp 12", "run outside.txt", "savegame", "pp 1; xp 2", "load test"):
                with self.subTest(unsafe=unsafe), self.assertRaises(ValueError):
                    entry(unsafe, ONCE)

    def test_locked_preset_retries_without_overwriting_on_permanent_failure(self):
        import os

        with TemporaryDirectory() as folder:
            path = Path(folder) / "presets.json"
            original = defaults()
            save_config(path, original)
            edited = original.copy_profile("新方案")
            edited.entries[0] = replace(edited.entries[0], checked=False)
            with patch("cheat_manager.model.time.sleep"), patch(
                "cheat_manager.model.os.replace", side_effect=PermissionError
            ) as blocked:
                with self.assertRaises(PermissionError):
                    save_config(path, edited)
            self.assertEqual(blocked.call_count, 4)
            self.assertEqual(load_config(path), original)
            self.assertEqual(list(path.parent.iterdir()), [path])

            replace_file = os.replace
            attempts = []

            def briefly_locked(source, destination):
                attempts.append(source)
                if len(attempts) == 1:
                    raise PermissionError
                replace_file(source, destination)

            with patch("cheat_manager.model.os.replace", briefly_locked):
                save_config(path, edited)
            self.assertEqual(load_config(path), edited)
            self.assertEqual(attempts[0], attempts[1])

    def test_action_routing(self):
        config = defaults()
        plans = {action: [item.command for item in execution_plan(config.entries, action, set())]
                 for action in ("all", "off", "refill", "leader")}
        self.assertEqual(plans["all"][:2], ["research all", "sp_research_all"])
        self.assertEqual(plans["all"][-2:], ["ale 999999", "tp"])
        self.assertEqual(plans["leader"], ["gain_xp 10000"])
        self.assertEqual(plans["refill"], ["manpower", "cp 9999", "st 9999", "ws 9999", "pp 9999", "xp 9999", "ale 999999"])
        self.assertNotIn("research all", plans["off"])

    def test_migration_keeps_only_the_main_window_shortcut(self):
        legacy = {"all": "F6", "factions": "F7", "off": "invalid", "refill": "F10", "leader": "F11"}
        self.assertEqual(load_hotkeys(legacy), {"show": "F6"})
        self.assertEqual(load_hotkeys(dict(legacy, show="Ctrl+Shift+F6")), {"show": "Ctrl+Shift+F6"})
        self.assertEqual(load_hotkeys(dict(legacy, show="invalid")), {"show": "F6"})
        with TemporaryDirectory() as folder:
            path = Path(folder) / "presets.json"
            config = defaults()
            config.entries[0] = entry("research 1", ONCE, False)
            config.hotkeys = dict(legacy, show="Ctrl+Shift+F6")
            save_config(path, config)
            payload = path.read_bytes()
            loaded = load_config(path)
            self.assertEqual(loaded.entries, config.entries)
            self.assertEqual(loaded.hotkeys, {"show": "Ctrl+Shift+F6"})
            self.assertEqual(path.read_bytes(), payload)


class FakeConsole:
    def __init__(self, leader=None, research=True):
        self.leader = leader or []
        self.research = research
        self.sent = []
        self.switches = {}
        self.submissions = 0

    def batch(self, items, log):
        self.sent.extend(items)

    def request(self, command, expect=None, timeout=0):
        self.sent.append(command)
        if command == "list_leader_modifiers":
            return self.leader if expect(self.leader) else []
        if command in ("research all", "sp_research_all"):
            text = "instant researched all!" if command == "research all" else "researched all special projects"
            return [text] if self.research and expect([text]) else []
        if expect:
            name, _, state = command.rpartition(" ")
            lines = [f"[ {name} ] {'Enabled' if state == '1' else 'Disabled'}".casefold()]
            return lines if expect(lines) else []
        return [command]

    def switch_skip_reason(self):
        return "状态未知，本次未发送指令。"

    def switch_state(self, name):
        return self.switches.get(name)

    def request_switch(self, command, name, enabled, timeout=3.0):
        self.sent.append(command)
        self.switches[name] = not self.switches[name]
        return self.switches[name] is enabled


class ConsoleTest(unittest.TestCase):
    def test_switches_idempotent_aliases_deduplicated_and_unknown_skipped(self):
        from cheat_manager.runner import run
        config = defaults()
        config.entries += [entry("Focus.AutoComplete", SWITCH), entry("fa", SWITCH), entry("freefocuses", SWITCH)]
        commands = {item.code: {} for item in config.entries}
        registration = {key: dict(name=key) for key in commands}
        registration.update((name.casefold(), {"absolute_boolean": True}) for name in FOCUS)
        managed = set()
        for _ in range(2):
            console = FakeConsole()
            notes = []
            run(console, config.entries, "all", managed, registration, notes.append)
            self.assertEqual([item for item in console.sent if item.startswith("Focus.")], [name + " 1" for name in FOCUS])
            self.assertTrue(all(item not in console.sent for item in ("ic", "it", "allowtraits", "ff", "nocb", "tp", "gain_xp 10000")))
            self.assertEqual(console.sent[:2], ["research all", "sp_research_all"])
            self.assertEqual(console.sent[-1], "ale 999999")
            self.assertTrue(any("ic · 状态未知，本次未发送指令。" in item for item in notes))
        console = FakeConsole()
        run(console, [], "off", managed, registration, lambda _: None)
        self.assertCountEqual(console.sent, [name + " 0" for name in FOCUS])
        self.assertFalse(managed)

    def test_five_native_switches_are_only_sent_on_the_first_pass(self):
        from cheat_manager.runner import run
        commands = ("yesman", "nocb", "tp", "ic", "it")
        entries = [entry(name, SWITCH) for name in commands]
        console = FakeConsole()
        console.switches = dict.fromkeys(commands, False)
        managed = set()
        for attempt in range(2):
            console.sent.clear()
            rows = []
            run(console, entries, "all", managed, {}, lambda _: None, on_result=rows.append)
            self.assertCountEqual(console.sent, commands if attempt == 0 else ())
            self.assertTrue(all(console.switches.values()))
            self.assertEqual(len(rows), 5)
            self.assertTrue(all(row.status == "已确认" for row in rows))
            self.assertTrue(all("已是开启状态" in row.detail for row in rows) if attempt else
                            all("游戏状态确认已开启" in row.detail for row in rows))

    def test_unsupported_build_and_unmapped_command_have_distinct_skip_reasons(self):
        from cheat_manager.console import Console
        from cheat_manager.i18n import translate
        from cheat_manager.win32 import NativeSwitches, STEAM_27269202, SWITCH_LAYOUTS
        reader = NativeSwitches.__new__(NativeSwitches)
        reader.game = Mock()
        reader.game.valid.return_value = True
        reader.tooltip = None
        console = Console.__new__(Console)
        console.version = "1.20.2.0"
        console.switches = reader
        for digest, expected in (("unknown", "此游戏构建尚未适配开关识别"),
                                 (STEAM_27269202, "此游戏构建尚未适配这条指令")):
            reader.digest = digest
            reader.layout = SWITCH_LAYOUTS.get(digest, {})
            self.assertIsNone(reader.read("unmapped"))
            reason = console.switch_skip_reason()
            self.assertIn(expected, reason)
            self.assertIn("本次未发送指令", reason)
            translated = translate(reason, "en")
            self.assertIn("State unknown. No command was sent.", translated)
            self.assertNotRegex(translated, r"[\u3400-\u9fff]")
            self.assertIn(console.version, translated)

    def test_focus_never_sends_an_unverified_setter(self):
        from cheat_manager.runner import run
        console = FakeConsole()
        rows = []
        run(console, [entry("ff", SWITCH)], "all", set(), {}, lambda _: None, on_result=rows.append)
        self.assertEqual(console.sent, [])
        self.assertEqual([(row.command, row.status) for row in rows], [(name, "已跳过") for name in FOCUS])

    def test_progress_reports_pending_batch_before_the_next_command(self):
        from cheat_manager.runner import run
        entries = [entry("manpower", ADJUST), entry("pp 12", ADJUST), entry("nocb", SWITCH)]
        console = FakeConsole()
        stages = []

        def progress(detail, done, total):
            stages.append((detail, done, total, list(console.sent)))

        run(console, entries, "all", set(), {"manpower": {}, "pp": {}}, lambda _: None, progress=progress)
        self.assertEqual(stages, [
            ("正在批量提交 2 条指令", 0, 3, []),
            ("正在处理 nocb", 2, 3, ["manpower", "pp 12"]),
            ("正在关闭控制台并整理结果…", 3, 3, ["manpower", "pp 12"]),
        ])

    def test_point_results_distinguish_change_and_no_change(self):
        from cheat_manager.runner import verify_point_change
        item = entry("cp 10", ADJUST)
        for after, status in [(63, "已确认"), (53, "已回读无变化")]:
            console = Mock(submissions=0)
            points = Mock()
            points.points.return_value = ("SWI", after)
            report = Mock()
            verify_point_change(console, points, item, ("SWI", 53), report)
            console.submit.assert_called_once_with("cp 10")
            self.assertEqual(report.call_args.args[:2], ("cp 10", status))
            self.assertIn(f"53 → {after}", report.call_args.args[2])

    def test_target_needs_one_verified_leader(self):
        from cheat_manager.runner import run
        for proof, valid in [
            (["fail, no army is selected?"], False),
            (["army (leader: zhang)", "leader modifiers"], True),
            (["army (leader: zhang)", "army (leader: li)", "leader modifiers"], False),
            (["army (leader: zhang)", "army (no leader)", "leader modifiers"], False),
        ]:
            console = FakeConsole(proof)
            run(console, defaults().entries, "leader", set(), {}, lambda _: None)
            self.assertEqual(console.sent, ["list_leader_modifiers", *(["gain_xp 10000"] if valid else [])])

    def test_native_diplomacy_and_mouse_teleport_only_flip_when_needed(self):
        from cheat_manager.runner import run
        entries = [entry("nocb", SWITCH), entry("allowdiplo", SWITCH), entry("yesman", SWITCH),
                   entry("instant_wargoal", SWITCH), entry("tp", "需要目标")]
        console = FakeConsole()
        console.switches = {"nocb": False, "tp": False, "yesman": True, "instant_wargoal": False}
        managed = set()
        notes = []
        for _ in range(2):
            self.assertIn("鼠标传送已开启", run(console, entries, "all", managed, {}, notes.append))
        self.assertEqual(console.sent, ["nocb", "instant_wargoal", "tp"])
        self.assertTrue(all(console.switches.values()))
        self.assertCountEqual(managed, console.switches)
        run(console, [], "off", managed, {}, notes.append)
        self.assertFalse(any(console.switches.values()))
        self.assertFalse(managed)

    def test_province_teleport_stays_command_target_without_leader_probe(self):
        from cheat_manager.runner import run
        console = FakeConsole()
        run(console, [entry("tp 123", SWITCH)], "all", set(), {}, lambda _: None)
        self.assertEqual(console.sent, ["tp 123"])

    def test_foreground_handoff_requires_released_controls_and_stable_serial(self):
        from cheat_manager.win32 import FocusHandoff
        handoff = FocusHandoff(deadline=12)
        self.assertFalse(handoff.observe(1, False, True, 1))
        self.assertFalse(handoff.observe(2, True, False, 2))
        self.assertFalse(handoff.observe(3, True, True, 2))
        self.assertFalse(handoff.observe(3.3, True, True, 3))
        self.assertTrue(handoff.observe(3.6, True, True, 3))
        self.assertFalse(handoff.observe(12, True, True, 3))

    def test_advanced_equipment_requires_selected_research_receipt(self):
        from cheat_manager.runner import execution_rows, run
        console = FakeConsole(research=False)
        entries = [entry("ale 12", ADJUST), entry("research all", ONCE), entry("sp_research_all", ONCE)]
        commands = {item.code: dict(name=item.code) for item in entries}
        notes = []
        results = []
        run(console, entries, "all", set(), commands, notes.append, on_result=results.append)
        self.assertEqual(console.sent, ["research all", "sp_research_all"])
        self.assertTrue(any("跳过装备补给" in line for line in notes))
        self.assertEqual([item.command for item in results], list(execution_rows(entries, "all", set())))
        self.assertEqual([item.status for item in results], ["已发送待核验", "已发送待核验", "已跳过"])

    def test_explicit_research_error_blocks_equipment_and_keeps_engine_message(self):
        from cheat_manager.runner import run
        console = FakeConsole()
        console.request = Mock(return_value=["unknown command: sp_research_all"])
        results = []
        entries = [entry("ale 12", ADJUST), entry("sp_research_all", ONCE)]
        run(console, entries, "all", set(), {"ale": {}, "sp_research_all": {}}, lambda _: None,
            on_result=results.append)
        self.assertEqual([item.status for item in results], ["游戏报错", "已跳过"])
        self.assertIn("unknown command: sp_research_all", results[0].detail)
        console.request.assert_called_once()

    def test_run_fallback_or_no_retry_after_real_submission(self):
        from cheat_manager.console import Console
        from cheat_manager.win32 import Interrupted
        for probe, receipt, expected in [(False, False, 2), (True, False, 0), (True, True, 0)]:
            console = Console.__new__(Console)
            console.probe = None
            console.run_file = Mock(side_effect=[["enable freely activating any focuses"] if probe else [],
                                                 ["lists leader and unit modifiers"] if receipt else []])
            console.request = Mock(return_value=[])
            console.alive = Mock(return_value=True)
            notes = []
            if probe and not receipt:
                with self.assertRaises(Interrupted):
                    console.batch(["cp 9999", "pp 9999"], notes.append)
            else:
                console.batch(["cp 9999", "pp 9999"], notes.append)
            self.assertEqual(console.request.call_count, expected)
            self.assertEqual(console.run_file.call_count, 2 if probe else 1)

    def test_verified_input_skips_batch_probe_and_native_switch_needs_no_ocr(self):
        from cheat_manager.console import Console
        from cheat_manager.faction_session import FactionSession

        console = Console.__new__(Console)
        console.profile = Path("test-profile")
        console.input = Mock()
        console.input_receipt = Mock(return_value=True)
        console.verify_input()
        session = FactionSession(console, console.profile)
        session.receive = Mock()
        session.handshake()
        self.assertEqual(session.transport, "relative")
        session.receive.assert_not_called()
        console.run_file = Mock(return_value=["lists leader and unit modifiers"])
        console.batch(["pp 50"], lambda _: None)
        self.assertEqual(console.run_file.call_args.args[0], ["pp 50", "help list_leader_modifiers"])
        console.run_file.assert_called_once()
        console.submit, console.read = Mock(), Mock()
        for state, expected in ((True, True), (None, False)):
            console.switch_state = Mock(return_value=state)
            self.assertIs(console.request_switch("tp", "tp", True), expected)
        console.read.assert_not_called()

    def test_stale_state_is_not_a_fresh_receipt(self):
        from cheat_manager.console import new_lines, confirmed_focus
        before = ["old version", "[ focus.autocomplete ] enabled", "other"]
        self.assertEqual(new_lines(before, before), [])
        latest = new_lines(before, before[1:] + ["[ focus.autocomplete ] disabled"])
        self.assertTrue(confirmed_focus(latest, "Focus.AutoComplete", False))
        self.assertFalse(confirmed_focus(latest, "Focus.AutoComplete", True))
        self.assertFalse(confirmed_focus(["focus.autocomplete 1"], "Focus.AutoComplete", True))
        self.assertTrue(confirmed_focus(["[focus.lgnoreprerequisites] enabled"], "Focus.IgnorePrerequisites", True))
        self.assertTrue(confirmed_focus(["[focus.lgnoreprerequisitesl disabied"], "Focus.IgnorePrerequisites", False))
        self.assertEqual(new_lines(before, ["unrelated screen"]), [])

    def test_version_ocr_and_game_mode_block(self):
        from cheat_manager.console import version_seen
        self.assertTrue(version_seen(["operation postern vl .20.1 0"], "1.20.1.0"))
        self.assertTrue(version_seen(["current version is: operation postern vl .20.1 .o.ofd1"], "1.20.1.0"))
        self.assertTrue(version_seen(['current version is. operation postern v" .20.1 .o-ofd1 (37bc)'], "1.20.1.0"))
        self.assertFalse(version_seen(['current version is. operation postern v" .20.1 .o1-ofd1'], "1.20.1.0"))
        self.assertFalse(version_seen(["current version is: operation postern vl .20.2 .o.ofd1"], "1.20.1.0"))
        self.assertFalse(version_seen(["operation postern v1.20.2.0"], "1.20.1.0"))
        self.assertFalse(version_seen(["console not available in multiplayer or ironman mode.", "v1.20.1.0"],
                                      "1.20.1.0"))

    def test_reopening_console_verifies_fresh_input_without_old_ocr_history(self):
        from cheat_manager.console import Console
        console = Console.__new__(Console)
        console.input, console.key, console.profile = Mock(), (0, 0xC0), Path("test-profile")
        console.frame = Mock(return_value=(None, None))
        console.expect_frame = Mock()
        console.request = Mock()
        modes = []

        def receipt(batch):
            modes.append((console.input.physical, batch))
            return next(outcomes)

        console.input_receipt = receipt
        outcomes = iter((True, False, False, True, False, False, False, False))
        with console:
            self.assertFalse(console.input.physical)
        with console:
            self.assertTrue(console.input.physical)
        with self.assertRaisesRegex(RuntimeError, "未返回输入校验回执"), console:
            self.fail("Unverified input must not execute a command")
        self.assertEqual(modes, [(False, True), (False, True), (False, False), (True, True),
                                 (False, True), (False, False), (True, True), (True, False)])
        console.request.assert_not_called()

    def test_global_shortcut_is_forwarded_outside_game(self):
        from cheat_manager.win32 import HotkeyListener, KeyEvent
        listener = HotkeyListener.__new__(HotkeyListener)
        listener.interrupt, listener.consumed = 0, {}
        listener.open_key, listener.allowed = (0, 0x75), frozenset()
        listener.dispatch = Mock()
        event = KeyEvent(0x75, 0, 0, 0, 0)
        with patch("cheat_manager.win32.modifiers", return_value=0), patch("cheat_manager.win32.get_game", return_value=None), patch(
            "cheat_manager.win32.next_hook", return_value=0
        ):
            self.assertEqual(listener.keyboard(0, 0x100, c.addressof(event)), 0)
            self.assertEqual(listener.keyboard(0, 0x101, c.addressof(event)), 0)
            listener.dispatch.assert_not_called()
        game = Mock()
        with patch("cheat_manager.win32.modifiers", return_value=0), patch("cheat_manager.win32.get_game", return_value=game):
            self.assertEqual(listener.keyboard(0, 0x100, c.addressof(event)), 1)
            self.assertEqual(listener.keyboard(0, 0x100, c.addressof(event)), 1)
            self.assertEqual(listener.keyboard(0, 0x101, c.addressof(event)), 1)
            listener.dispatch.assert_called_once_with(game, listener.interrupt)

    def test_console_toggle_and_submit_include_physical_scan_codes(self):
        from cheat_manager.win32 import GameInput
        keyboard = GameInput(Mock(), lambda: False)
        keyboard.send = Mock()
        for vk, scan in [(0xC0, 0x29), (0x0D, 0x1C)]:
            keyboard.tap(vk)
            events = keyboard.send.call_args.args[0]
            self.assertEqual([(event.value.keyboard.scan, event.value.keyboard.flags) for event in events],
                             [(scan, 8), (scan, 10)])

    def test_retired_shortcuts_are_forwarded_to_the_game(self):
        from cheat_manager.win32 import HotkeyListener, KeyEvent
        listener = HotkeyListener.__new__(HotkeyListener)
        listener.interrupt, listener.consumed = 0, {}
        listener.open_key, listener.allowed = (0, 0x75), frozenset()
        listener.dispatch = Mock()
        game = Mock()
        with patch("cheat_manager.win32.modifiers", return_value=0), patch(
            "cheat_manager.win32.next_hook", return_value=0
        ), patch("cheat_manager.win32.get_game", return_value=game) as foreground:
            for key in range(0x76, 0x7B):
                old_key = KeyEvent(key, 0, 0, 0, 0)
                self.assertEqual(listener.keyboard(0, 0x100, c.addressof(old_key)), 0)
                self.assertEqual(listener.keyboard(0, 0x101, c.addressof(old_key)), 0)
            listener.dispatch.assert_not_called()
            foreground.assert_not_called()

    def test_manager_hotkey_does_not_interrupt_running_job(self):
        from cheat_manager.win32 import HotkeyListener, KeyEvent, MouseEvent
        listener = HotkeyListener.__new__(HotkeyListener)
        listener.interrupt, listener.consumed = 8, {}
        listener.execution_pending = True
        listener.open_key, listener.allowed = (0, 0x75), frozenset()
        listener.dispatch = Mock()
        window_key = KeyEvent(0x75, 0, 0, 0, 0)
        pointer = MouseEvent()
        with patch("cheat_manager.win32.modifiers", return_value=0), patch(
            "cheat_manager.win32.next_hook", return_value=0
        ), patch("cheat_manager.win32.get_game", return_value=Mock()):
            self.assertEqual(listener.keyboard(0, 0x100, c.addressof(window_key)), 1)
            self.assertEqual(listener.keyboard(0, 0x101, c.addressof(window_key)), 1)
            self.assertEqual(listener.cancellation(8), "")
            listener.dispatch.assert_not_called()
            listener.mouse(0, 0x201, c.addressof(pointer))
        self.assertIn("鼠标左键", listener.cancellation(8))
