import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from cheat_manager.factions import Faction, Operation, Options, decode_record, name_token, parse_snapshot, plan, snapshot_effect
from cheat_manager.model import DEFAULT_KEYS, defaults, load_hotkeys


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

    def test_preset_and_existing_config_migration(self):
        operation = Operation("preset", "SOV", title="北方協議 New", members=("D02",), enabled=True)
        preview = plan(self.snapshot, operation, Options())
        self.assertEqual(preview.expected["SOV"], Faction("SOV", "北方協議 New", ("D02", "SOV"), True))
        self.assertIn("remove_from_faction = FIN", preview.command)
        self.assertIn("add_to_faction = D02", preview.command)
        original = {key: value for key, value in DEFAULT_KEYS.items() if key != "factions"}
        original["all"] = "F7"
        migrated = load_hotkeys(original)
        self.assertEqual({key: migrated[key] for key in original}, original)
        self.assertNotEqual(migrated["factions"], "F7")
        self.assertEqual(len(defaults().entries), 19)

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
