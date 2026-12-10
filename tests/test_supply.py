from pathlib import Path
from decimal import Decimal
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from cheat_manager.factions import decode_record
from cheat_manager.model import ADJUST, DEFAULT_FUEL, defaults, entry, execution_plan, load_config, save_config
from cheat_manager.supply import PointSession, SupplySession, equipment_command, supply_catalog


class SupplyTests(unittest.TestCase):
    def test_point_readback_requires_one_player_and_parses_numeric_value(self):
        session = PointSession.__new__(PointSession)
        session.call = Mock(return_value=[decode_record("POINTS_SWI_1,050.125")])
        self.assertEqual(session.points("pp"), ("SWI", Decimal("1050.125")))
        for records in ([], ["POINTS SWI_80", "POINTS FRA_55"], ["POINTS SWI_?"]):
            session.call.return_value = records
            with self.assertRaises(ValueError):
                session.points("cp")

    def test_catalog_uses_enabled_mod_and_searches_generic_and_country_names(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            game, profile, mod = (root / name for name in ("game", "profile", "workshop"))
            (profile / "mod").mkdir(parents=True)
            (profile / "dlc_load.json").write_text('{"enabled_mods":["mod/rt56.mod"]}', encoding="utf-8")
            (profile / "mod/rt56.mod").write_text(f'path="{mod.as_posix()}"', encoding="utf-8")
            equipment = game / "common/units/equipment"
            equipment.mkdir(parents=True)
            (equipment / "base.txt").write_text(
                "equipments = { motorized_equipment = { is_archetype = yes } "
                "motorized_equipment_1 = { archetype = motorized_equipment year = 1936 } }", encoding="utf-8")
            (mod / "common/units/equipment").mkdir(parents=True)
            (mod / "common/units/equipment/mod.txt").write_text(
                "equipments = { motorized_equipment_x = { archetype = motorized_equipment year = 1952 } }",
                encoding="utf-8")
            for path, payload in (
                (game / "localisation/base_l_simp_chinese.yml", ' motorized_equipment_1:0 "卡车"\n'),
                (mod / "localisation/replace/mod_l_simp_chinese.yml",
                 ' motorized_equipment_1:0 "摩托化装备"\n'
                 ' motorized_equipment_x:0 "52年型卡车"\n CHI_motorized_equipment_x:0 "民生货车"\n'),
            ):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("l_simp_chinese:\n" + payload, encoding="utf-8-sig")
            models = {item.model: item for item in supply_catalog(game, profile)}
            self.assertEqual(set(models), {"motorized_equipment_1", "motorized_equipment_x"})
            self.assertEqual(models["motorized_equipment_1"].label, "摩托化装备")
            target = models["motorized_equipment_x"]
            self.assertTrue(target.matches("民生货车 1952"))
            self.assertFalse(target.matches("火炮"))
            self.assertEqual(equipment_command(target, "137"), "ae 137 motorized_equipment_x")
            for invalid in ("0", "-100", "1.5", "10; help", "1000000000"):
                with self.assertRaises(ValueError):
                    equipment_command(target, invalid)

    def test_original_presets_and_optional_f10_fuel(self):
        config = defaults()
        self.assertEqual(len(config.entries), 19)
        self.assertEqual(config.fuel_amount, DEFAULT_FUEL)
        fuel = entry("army_juice 25000", ADJUST)
        self.assertIn(fuel, execution_plan(config.entries + [fuel], "refill", set()))
        with TemporaryDirectory() as directory:
            path = Path(directory) / "presets.json"
            config.fuel_amount = 25000
            save_config(path, config)
            self.assertEqual(load_config(path).fuel_amount, 25000)

    def test_readback_detects_exact_gear_and_capped_fuel_without_retry(self):
        console = Mock()
        session = SupplySession(console, Path("ignored"))
        session.player = Mock(return_value="CHI")
        session.call = Mock(side_effect=[["V 3,074"], ["V 3,211"], ["V 250.000", "CAP 320.000"],
                                         ["V 320.000", "CAP 320.000"], ["V 320.000", "CAP 320.000"],
                                         ["V 3,211"], RuntimeError("超时")])
        self.assertEqual(session.resupply("137 motorized_equipment_1", False)[0], "已确认")
        self.assertEqual(session.resupply("100000", True)[0], "已确认")
        self.assertEqual(session.resupply("100000", True)[0], "已跳过")
        self.assertEqual(session.resupply("123 motorized_equipment_1", False)[0], "已发送待核验")
        self.assertEqual([call.args[0] for call in console.submit.call_args_list],
                         ["ae 137 motorized_equipment_1", "fuel 100000", "ae 123 motorized_equipment_1"])

    def test_fuel_capacity_survives_actual_shared_log_decoder(self):
        console = Mock()
        session = SupplySession(console, Path("ignored"))
        session.player = Mock(return_value="CHI")
        session.transport = "inline"
        session.receive = Mock(side_effect=[list(map(decode_record, ["V_0.000", "CAP_320.000"])),
                                            list(map(decode_record, ["V_25.000", "CAP_320.000"]))])
        self.assertEqual(session.resupply("25000", True)[0], "已确认")
        self.assertIn("CAP_[?max_fuel_k|3]", session.receive.call_args.args[0][0])
        console.submit.assert_called_once_with("fuel 25000")

    def test_preflight_distinguishes_missing_capacity_and_zero_capacity_before_writing(self):
        console = Mock()
        session = SupplySession(console, Path("ignored"))
        session.player = Mock(return_value="CHI")
        session.call = Mock(side_effect=[["V 0.000"], ["V 0.000", "CAP 0.000"], ["DENIED"]])
        for hint in ("缺少燃油容量", "燃油容量为 0", "目标必须是本地非铁人局的玩家国"):
            status, detail = session.resupply("25000", True)
            self.assertEqual(status, "已跳过")
            self.assertIn(hint, detail)
        console.submit.assert_not_called()
