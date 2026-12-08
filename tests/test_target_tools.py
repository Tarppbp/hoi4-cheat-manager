from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from cheat_manager.faction_session import FactionSession
from cheat_manager.factions import Country, Snapshot, decode_record
from cheat_manager.model import ONCE, RECOMMENDED_PRESETS, SWITCH, defaults, entry
from cheat_manager.runner import run
from cheat_manager.target_tools import (MapQuery, TargetCommand, checked_target, locate_state, map_id,
                                        parse_territory, search_places, target_effect, territory_catalog,
                                        territory_change, territory_state)


class TargetToolsTests(unittest.TestCase):
    def setUp(self):
        self.chi = Country("CHI", "中国", player=True, war=True)
        self.jap = Country("JAP", "日本", war=True)
        self.snapshot = Snapshot({nation.tag: nation for nation in (self.chi, self.jap)}, {})
        self.records = list(map(decode_record, ["ID_613", "NAME_上海", "OWNER_JAP", "CONTROL_JAP"]))

    def test_territory_moves_the_right_map_scope(self):
        state = MapQuery("owner", 613, self.chi)
        province = MapQuery("control", 10000, self.chi)
        for query in (state, province):
            preview = parse_territory(query, 613, self.records)
            self.assertEqual(preview.current, "JAP")
            statement = territory_change(preview, "token")
            self.assertIn("613 = { is_owned_by = JAP", statement)
            self.assertIn("CHI = { exists = yes is_ironman = no }", statement)
            if query == state:
                self.assertIn("613 = { set_state_owner_to = CHI }", statement)
                self.assertIn("is_controlled_by = JAP", statement)
                self.assertNotIn("set_province_controller", statement)
            else:
                self.assertIn("JAP = { controls_province = 10000 }", statement)
                self.assertIn("CHI = { set_province_controller = 10000 }", statement)
                self.assertNotIn("set_state_owner_to", statement)
                self.assertIn("every_country", territory_state(query, 613, "token"))
        with self.assertRaisesRegex(ValueError, "回执不完整"):
            parse_territory(state, 602, self.records)
        for invalid in ("0", "-2", "1.2", "1 }", "１"):
            with self.assertRaises(ValueError):
                map_id(invalid)

    def test_active_playset_maps_province_and_rejects_ambiguity(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            game, profile, mod = [root / name for name in ("game", "profile", "mod")]
            (profile / "mod").mkdir(parents=True)
            (profile / "dlc_load.json").write_text('{"enabled_mods":["mod/map.mod"]}', "utf-8")
            (profile / "mod/map.mod").write_text(f'path="{mod.as_posix()}"', "utf-8")
            for layer, filename, content in (
                (game, "617.txt", "state = { id = 617 provinces = { 40 50 } }"),
                (mod, "617.txt", "state = { id = 617 provinces = { 80 } }"),
                (mod, "618.txt", "state = { id = 618 provinces = { 80 90 } }"),
            ):
                path = layer / "history/states" / filename
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, "utf-8")
            self.assertEqual(locate_state(game, profile, MapQuery("control", 90, self.chi)), 618)
            for invalid in (40, 80):
                with self.assertRaisesRegex(ValueError, "唯一"):
                    locate_state(game, profile, MapQuery("control", invalid, self.chi))

    def test_search_uses_state_and_province_names_from_the_enabled_playset(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            game, profile, mod = [root / name for name in ("game", "profile", "expansion")]
            (profile / "mod").mkdir(parents=True)
            (profile / "dlc_load.json").write_text('{"enabled_mods":["mod/map.mod"]}', "utf-8")
            (profile / "mod/map.mod").write_text(f'path="{mod.as_posix()}"', "utf-8")
            for folder in (game / "history/states", game / "localisation", mod / "localisation"):
                folder.mkdir(parents=True)
            (game / "history/states/1.txt").write_text("state = { id = 1 name = STATE_1 provinces = { 100 101 } }", "utf-8")
            (game / "localisation/map_l_english.yml").write_text(
                'l_english:\n STATE_1:0 "Nanjing"\n VICTORY_POINTS_100:0 "Pukou"\n', "utf-8")
            (mod / "localisation/map_l_simp_chinese.yml").write_text(
                'l_simp_chinese:\n STATE_1:0 "南京"\n VICTORY_POINTS_100:0 "浦口"\n', "utf-8")
            state = territory_catalog(game, profile, "owner")
            provinces = territory_catalog(game, profile, "control")
            self.assertEqual([row.number for row in search_places(state, "南京")], [1])
            self.assertEqual([row.number for row in search_places(provinces, "NANJING")], [100, 101])
            self.assertEqual([row.number for row in search_places(provinces, "浦口")], [100])
            self.assertEqual([row.number for row in search_places(provinces, "101")], [101])

    def test_requires_a_fresh_map_preview_and_confirms_readback(self):
        approved = parse_territory(MapQuery("owner", 613, self.chi), 613, self.records)
        session = FactionSession(Mock(), Path("ignored"))
        session.snapshot = Mock(return_value=self.snapshot)
        session.receive = Mock(return_value=["APPLIED"])
        session.read_map = Mock(return_value=replace(approved, controller="CHI"))
        rejected = session.apply_map("game", approved)[1]
        self.assertEqual(rejected.status, "已拒绝")
        self.assertIn("重新预览", rejected.message)
        self.assertEqual((rejected.before, rejected.after), (approved, replace(approved, controller="CHI")))
        session.receive.assert_not_called()
        observed = replace(approved, owner="CHI")
        session.read_map = Mock(side_effect=[approved, observed])
        confirmed = session.apply_map("game", approved)[1]
        self.assertEqual((confirmed.status, confirmed.before, confirmed.after), ("已确认", approved, observed))
        self.assertIn("上海 的州归属为 CHI", confirmed.message)
        session.receive.assert_called_once()
        session.receive.reset_mock(return_value=True)
        session.receive.return_value = None
        session.read_map = Mock(side_effect=[approved, observed])
        pending = session.apply_map("game", approved)[1]
        self.assertEqual((pending.status, pending.after), ("待核验", observed))
        session.receive.assert_called_once()

    def test_dedicated_commands_verify_target_and_guard_peace(self):
        action = TargetCommand("whitepeace", self.chi, self.jap)
        checked_target(action, self.snapshot)
        peace = target_effect(action, "token")
        self.assertIn("has_war_with = JAP", peace)
        self.assertEqual(peace.count("NOT = { is_in_peace_conference = yes }"), 2)
        with self.assertRaisesRegex(ValueError, "不同"):
            checked_target(replace(action, opponent=self.chi), self.snapshot)
        with self.assertRaisesRegex(ValueError, "玩家国"):
            checked_target(TargetCommand("finish_decision", self.jap, script_id="demo_mission"), self.snapshot)
        with self.assertRaisesRegex(ValueError, "单个"):
            checked_target(TargetCommand("add_ideas", self.chi, script_id="all"), self.snapshot)
        change = target_effect(TargetCommand("remove_ideas", self.chi, script_id="test_idea"), "token")
        self.assertIn("remove_ideas = test_idea", change)
        self.assertIn("NOT = { has_idea = test_idea }", change)

    def test_recommendations_preserve_defaults_and_batch_skips_target_operations(self):
        self.assertEqual(len(defaults().entries), 19)
        choices = [entry(item.name, item.kind) for item in RECOMMENDED_PRESETS]
        self.assertEqual(entry("instant_prepare", SWITCH).kind, ONCE)
        self.assertEqual(entry("isr", ONCE).kind, SWITCH)
        console = Mock()
        sent = []
        console.batch.side_effect = lambda commands, _: sent.extend(commands)
        console.switch_state.return_value = True
        catalog = {item.code: {} for item in choices}
        old = [entry("setowner CHI 613", ONCE), entry("wp CHI JAP", ONCE)]
        results = []
        run(console, [*choices, *old], "all", set(), catalog, lambda _: None, on_result=results.append)
        self.assertCountEqual(sent, ["mastery 100", "sp_breakthrough 5", "instant_prepare"])
        self.assertTrue(all(result.status == "已跳过" for result in results if result.command in {x.command for x in old}))
