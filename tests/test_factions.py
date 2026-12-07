import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from cheat_manager.factions import Faction, Operation, Options, decode_record, name_token, parse_snapshot, plan, snapshot_effect


class FactionEffectsTest(unittest.TestCase):
    def setUp(self):
        self.records = ["BRIDGE", "C CHI 中华民国", "C USA 美国", "C D01 临时国家", "C D02 第二个临时国家",
                        "C SOV 苏联", "C FIN 芬兰", "P CHI", "W D01", "F USA 北约", "M USA D01",
                        "F SOV 华约", "M SOV FIN", "I USA", "I D01", "I SOV", "I FIN"]
        self.snapshot = parse_snapshot(self.records)

    def test_snapshot_dynamic_countries(self):
        self.assertEqual(self.snapshot.player, "CHI")
        self.assertTrue(self.snapshot.bridge)
        self.assertEqual(self.snapshot.membership["D01"].leader, "USA")
        self.assertEqual(self.snapshot.countries["D01"].name, "临时国家")
        with self.assertRaises(ValueError):
            parse_snapshot([record for record in self.records if record != "M USA D01"])
        script = snapshot_effect("1234567890abcdef")
        self.assertIn("every_country", script)
        self.assertNotIn("CHI", script)

    def test_create_and_rename_unicode(self):
        label = "亚太協議 Pacific"
        created = plan(self.snapshot, Operation("create", "CHI", title=label), Options())
        self.assertIn(f"create_faction = {name_token(label)}", created.command)
        self.assertEqual(decode_record("F_D01_" + name_token(label)), f"F D01 {label}")
        self.assertEqual(created.expected["CHI"], Faction("CHI", label, ("CHI",)))
        renamed = plan(self.snapshot, Operation("rename", leader="USA", title="日本与加拿大 New"), Options())
        self.assertIn("set_faction_name = 日本与加拿大\u00a0New", renamed.command)
        with self.assertRaises(ValueError):
            plan(self.snapshot, Operation("create", "CHI", title='}" log = "'), Options())

    def test_rename_uses_the_selected_members_faction_even_during_war(self):
        from unittest.mock import patch
        from cheat_manager.faction_ui import FactionPanel

        panel = FactionPanel.__new__(FactionPanel)
        panel.snapshot, panel.window = self.snapshot, object()
        panel.tr = lambda message: message
        panel.selected_country, panel.selected_faction = Mock(return_value="D01"), Mock(return_value="SOV")
        panel.submit = Mock()
        with patch("cheat_manager.faction_ui.simpledialog.askstring", return_value="太平洋条约") as dialog:
            panel.action("rename")
        self.assertEqual(dialog.call_args.kwargs["initialvalue"], "北约")
        operation = panel.submit.call_args.args[0]
        self.assertEqual((operation.country, operation.leader), ("D01", "USA"))
        approved = plan(self.snapshot, operation, Options(wartime_exit=False))
        self.assertIn("USA = { set_faction_name", approved.command)
        self.assertNotIn("SOV", approved.command)
        self.assertIn("北约 → 太平洋条约 · 领导国 USA", approved.description)
        self.assertTrue(approved.immediate_wars["D01"])
        with self.assertRaisesRegex(ValueError, "已不属于"):
            plan(self.snapshot, Operation("rename", "D01", "SOV", "错误阵营"), Options())

    def test_rename_requires_reconfirmation_if_the_original_name_changed(self):
        from cheat_manager.faction_session import FactionSession

        operation = Operation("rename", "D01", "USA", "改名测试")
        options = Options()
        approved = plan(self.snapshot, operation, options)
        session = FactionSession(Mock(), Path("ignored"))
        refreshed = parse_snapshot(["F USA 新的北约" if row == "F USA 北约" else row for row in self.records])
        session.snapshot = Mock(return_value=refreshed)
        session.receive = Mock()
        self.assertEqual(session.apply((operation, options, approved))[0], refreshed)
        session.receive.assert_not_called()

    def test_dissolve_war_and_switches(self):
        for operation in (Operation("transfer", "D01", "SOV"), Operation("remove", "D01", "USA"),
                          Operation("dissolve", leader="USA")):
            with self.subTest(action=operation.kind), self.assertRaisesRegex(ValueError, "战争期间"):
                plan(self.snapshot, operation, Options())
            approved = plan(self.snapshot, operation, Options(wartime_exit=True))
            self.assertTrue(approved.immediate_wars["D01"])
            self.assertIn("has_war = yes", approved.command)
            self.assertNotIn("white_peace", approved.command)
        with self.assertRaisesRegex(ValueError, "自由加入"):
            plan(self.snapshot, Operation("join", leader="USA"), Options(free_join=False))
        with self.assertRaisesRegex(ValueError, "自由创建"):
            plan(self.snapshot, Operation("create", "CHI", title="联合"), Options(free_create=False))

    def test_leadership_transfer_and_ai_rule(self):
        leading = plan(self.snapshot, Operation("lead", "FIN", "SOV"), Options())
        self.assertIn("FIN = { set_faction_leader = yes", leading.command)
        self.assertIsNone(leading.expected["SOV"])
        guard = plan(self.snapshot, Operation("lock", leader="SOV", enabled=True), Options())
        self.assertTrue(guard.expected["SOV"].locked)
        self.snapshot.bridge = False
        with self.assertRaisesRegex(ValueError, "子 Mod"):
            plan(self.snapshot, Operation("lock", leader="SOV", enabled=True), Options())
        with self.assertRaisesRegex(ValueError, "领导权"):
            plan(self.snapshot, Operation("transfer", "USA", "SOV"), Options(wartime_exit=True))

    def test_preset_applies_expected_membership(self):
        operation = Operation("preset", "SOV", title="北方協議 New", members=("D02",), enabled=True)
        preview = plan(self.snapshot, operation, Options())
        self.assertEqual(preview.expected["SOV"], Faction("SOV", "北方協議 New", ("D02", "SOV"), True))
        self.assertIn("remove_from_faction = FIN", preview.command)
        self.assertIn("add_to_faction = D02", preview.command)

    def test_live_log_ignores_stale_reply_and_preserves_unicode(self):
        from cheat_manager.faction_session import FactionSession

        with TemporaryDirectory() as folder:
            root = Path(folder)
            logs = root / "logs"
            logs.mkdir()
            file = logs / "game.log"
            token = "0180000000000001"
            file.write_text(f"HFM_{token}_BEGIN\nHFM_{token}_C_D01_Stale\nHFM_{token}_END\n", encoding="utf-8")
            console = Mock()

            def submit(_):
                records = (f"HFM_{token}_BEGIN", f"HFM_{token}_C_D01_東京 联盟",
                           f"HFM_{token}_P_D01", "HFM_0123456789000000_C_D99_Foreign", f"HFM_{token}_END")
                with file.open("a", encoding="utf-8") as stream:
                    for record in records:
                        stream.write("[18:22:20][1936.01.01.12]: " + record + "\n")

            console.submit.side_effect = submit
            received = FactionSession(console, root).receive(["eval_effect ..."], token, "END", "inline", 1)
            self.assertEqual(received, ["C D01 東京 联盟", "P D01"])
            self.assertEqual(parse_snapshot(received).countries["D01"].name, "東京 联盟")
