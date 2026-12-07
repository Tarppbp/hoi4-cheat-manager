import ctypes as c
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from cheat_manager.model import (ADJUST, DEFAULT_PROFILE, FOCUS, ONCE, SWITCH, defaults, entry, execution_plan,
                                 filtered_entries, load_config, load_hotkeys, parse_hotkey, save_config)


class PresetTest(unittest.TestCase):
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

    def batch(self, items, log):
        self.sent.extend(items)

    def request(self, command, expect=None, timeout=0):
        self.sent.append(command)
        if command in self.switches:
            self.switches[command] = not self.switches[command]
            return ["native toggle receipt"]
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

    def switch_state(self, name):
        return self.switches.get(name)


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
            self.assertTrue(any("ic · 当前版本或权限无法读取" in item for item in notes))
        console = FakeConsole()
        run(console, [], "off", managed, registration, lambda _: None)
        self.assertCountEqual(console.sent, [name + " 0" for name in FOCUS])
        self.assertFalse(managed)

    def test_focus_never_sends_an_unverified_setter(self):
        from cheat_manager.runner import run
        console = FakeConsole()
        rows = []
        run(console, [entry("ff", SWITCH)], "all", set(), {}, lambda _: None, on_result=rows.append)
        self.assertEqual(console.sent, [])
        self.assertEqual([(row.command, row.status) for row in rows], [(name, "已跳过") for name in FOCUS])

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
        from cheat_manager.console import latest_version, version_seen
        self.assertTrue(version_seen(["operation postern vl .20.1 0"], "1.20.1.0"))
        self.assertTrue(version_seen(["current version is: operation postern vl .20.1 .o.ofd1"], "1.20.1.0"))
        self.assertTrue(version_seen(['current version is. operation postern v" .20.1 .o-ofd1 (37bc)'], "1.20.1.0"))
        self.assertFalse(version_seen(['current version is. operation postern v" .20.1 .o1-ofd1'], "1.20.1.0"))
        self.assertFalse(version_seen(["current version is: operation postern vl .20.2 .o.ofd1"], "1.20.1.0"))
        repeated = ["unknown command", "• version", "current version is: operation postern vl .20.1 .o.ofd1",
                    "build timestamp: nov 25 2026"]
        self.assertTrue(latest_version(repeated, "1.20.1.0"))
        self.assertFalse(latest_version(repeated + ["unknown command"], "1.20.1.0"))
        self.assertFalse(latest_version(repeated + ["console not available in ironman mode"], "1.20.1.0"))
        self.assertFalse(version_seen(["operation postern v1.20.2.0"], "1.20.1.0"))
        self.assertFalse(version_seen(["console not available in multiplayer or ironman mode.", "v1.20.1.0"],
                                      "1.20.1.0"))

    def test_console_prefers_unicode_and_requires_a_verified_physical_fallback(self):
        from cheat_manager.console import Console
        for response, verified in [(["current version is: v1.20.1.0"], True), ([], False)]:
            console = Console.__new__(Console)
            console.input, console.key, console.version = Mock(), (0, 0xC0), "1.20.1.0"
            console.frame = Mock(return_value=(None, None))
            console.expect_frame = Mock()
            console.read = Mock(return_value=[])
            console.request = Mock(side_effect=[response, ["current version is: v1.20.1.0"]])
            console.physical_input_verified = Mock(return_value=False)
            if verified:
                self.assertIs(console.__enter__(), console)
                self.assertFalse(console.input.physical)
                console.physical_input_verified.assert_not_called()
            else:
                with self.assertRaisesRegex(RuntimeError, "输入法"):
                    console.__enter__()
                console.physical_input_verified.assert_called_once()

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
