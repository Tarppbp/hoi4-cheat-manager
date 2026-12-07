from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from cheat_manager.civil_war import CivilWar, CivilWarIdeology, checked_civil_war, civil_war_effect, parse_size
from cheat_manager.country_editing import catalog
from cheat_manager.factions import Country, Snapshot, decode_record, parse_snapshot
from cheat_manager.faction_session import FactionSession


class CivilWarTests(unittest.TestCase):
    def setUp(self):
        self.country = Country("CHI", "中国", government="democratic", player=True)
        self.choice = CivilWarIdeology("neutrality", "social_nationalism")
        self.request = CivilWar(self.country, self.choice, 50)
        self.before = Snapshot({"CHI": self.country}, {})
        self.after = Snapshot({"CHI": replace(self.country, civil_war=True, war=True),
                               "D01": Country("D01", "叛军", True, civil_war=True, government="neutrality")}, {})

    def test_guards_target_scope_and_rebel_route(self):
        checked_civil_war(self.request, self.country, (self.choice,))
        command = civil_war_effect(self.request, "0123456789abcdef")
        self.assertTrue(command.startswith("CHI = { if = { limit = { exists = yes is_ironman = no has_civil_war = no"))
        self.assertIn("start_civil_war = { ideology = neutrality ruling_party = democratic size = 0.50", command)
        self.assertIn("set_country_leader_ideology = social_nationalism", command)
        self.assertIn("REBEL_[This.GetTag]", command)
        for invalid in ("0", "100", "-1", "17.5", "30; help"):
            with self.assertRaisesRegex(ValueError, "1–99"):
                parse_size(invalid)
        with self.assertRaisesRegex(ValueError, "已处于内战"):
            checked_civil_war(self.request, self.after.countries["CHI"], (self.choice,))
        with self.assertRaisesRegex(ValueError, "信息已变化"):
            checked_civil_war(self.request, replace(self.country, government="communism"), (self.choice,))
        with self.assertRaisesRegex(ValueError, "不属于"):
            checked_civil_war(self.request, self.country, (CivilWarIdeology("neutrality"),))

    def test_snapshot_reads_civil_war_separately_from_external_war(self):
        rows = list(map(decode_record, ("C_CHI_中国", "C_D02_叛军", "C_SOV_苏联", "P_CHI", "W_SOV", "W_D02", "CW_D02")))
        parties = parse_snapshot(rows).countries
        self.assertTrue(parties["D02"].civil_war)
        self.assertTrue(parties["SOV"].war)
        self.assertFalse(parties["SOV"].civil_war)

    def test_native_receipt_checks_exact_opponent_and_subtype(self):
        session = FactionSession(Mock(), Path("ignored"), civil_ideologies=(self.choice,))
        session.snapshot = Mock(side_effect=[self.before, self.after])
        session.receive = Mock(side_effect=[["REBEL D01"], ["WAR", "STYLE"]])
        snapshot, status = session.start_civil_war(self.request)
        self.assertIs(snapshot, self.after)
        self.assertIn("已确认内战：中国 (CHI) ↔ 叛军 (D01)", status)
        submitted, checked = [call.args[0][0] for call in session.receive.call_args_list]
        self.assertIn("start_civil_war", submitted)
        self.assertIn("D01 = { if = { limit = { exists = yes has_civil_war = yes has_war_with = CHI", checked)
        self.assertIn("has_country_leader_ideology = social_nationalism", checked)

    def test_no_repeat_or_assumption_without_a_receipt(self):
        session = FactionSession(Mock(), Path("ignored"), civil_ideologies=(self.choice,))
        session.snapshot = Mock(side_effect=[self.before, self.after, self.after])
        session.receive = Mock(return_value=None)
        self.assertIn("效果待核验", session.start_civil_war(self.request)[1])
        self.assertIn("已处于内战", session.start_civil_war(self.request)[1])
        session.receive.assert_called_once()

    def test_catalog_uses_active_playset_and_localizes_styles(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            game, profile, mod = [root / item for item in ("game", "profile", "mod")]
            (profile / "mod").mkdir(parents=True)
            (profile / "dlc_load.json").write_text('{"enabled_mods":["mod/special.mod"]}', "utf-8")
            (profile / "mod/special.mod").write_text(f'path="{mod.as_posix()}"', "utf-8")
            definition = game / "common/ideologies/00_definition.txt"
            definition.parent.mkdir(parents=True)
            definition.write_text("ideologies = { neutrality = { types = { old_route = {} } } }", "utf-8")
            override = mod / "common/ideologies/00_definition.txt"
            override.parent.mkdir(parents=True)
            override.write_text("ideologies = { neutrality = { types = { test_nationalism = {} } } }", "utf-8")
            for locale, group, route in (("simp_chinese", "威权主义", "测试民族主义"), ("english", "Authoritarian", "Test nationalism")):
                loc = mod / "localisation" / f"example_l_{locale}.yml"
                loc.parent.mkdir(exist_ok=True)
                loc.write_text(f'l_{locale}:\n neutrality:0 "{group}"\n test_nationalism:0 "{route}"\n', "utf-8-sig")
            governments, _, options = catalog(game, profile)
            self.assertEqual(governments, {"neutrality": "威权主义"})
            self.assertEqual([item.style for item in options], ["", "test_nationalism"])
            self.assertIn("测试民族主义", options[1].label("zh-CN"))
            self.assertIn("Test nationalism", options[1].label("en"))
