import unittest

from cheat_manager.forces import Candidate, ForceSession, numbers, ship_name


class PreviewSession(ForceSession):
    def __init__(self, records):
        self.records = iter(records)
        self.scripts = []

    def call(self, writer):
        self.scripts.append(writer(lambda value: value))
        return next(self.records)


class ForcesTest(unittest.TestCase):
    def test_upgrade_selects_newest_unlocked_and_only_tops_up(self):
        items = (
            Candidate("infantry_equipment", "infantry_equipment_1", "步兵", 1936, (), True),
            Candidate("infantry_equipment", "infantry_equipment_2", "步兵", 1939, ("tech_b",), False),
            Candidate("infantry_equipment", "infantry_equipment_3", "步兵", 1942, ("tech_c",), False),
        )
        preview = PreviewSession([["P CHI"], ["PLAYER", "D 0_1,000", "T 0", "T 1"], ["S 0_250", "E 0_0"]])
        plan = preview.preview("land", items, {})
        self.assertEqual(plan.rows[0].item.model, "infantry_equipment_2")
        self.assertEqual(plan.rows[0].amount, 750)
        apply = PreviewSession([["P CHI"], ["V 0"]])
        self.assertIn("库存已达到计划数量", apply.apply(plan)[0])
        self.assertIn("producer = CHI", apply.scripts[-1][0])
        self.assertIn("has_tech = tech_b", apply.scripts[-1][0])

    def test_navies_keep_existing_ships_and_suppress_repeat_orders(self):
        modules = {
            "light_ship_engine_1": ("basic_dd",), "light_ship_engine_2": ("modern_dd",),
            "ship_light_battery_1": ("first_gun",),
        }
        item = Candidate("ship_hull_light", "ship_hull_light_2", "驱逐舰", 1936, ("basic_dd",), False, (
            ("fixed_ship_battery_slot", "ship_light_battery_1"), ("fixed_ship_engine_slot", "light_ship_engine_1"),
            ("fixed_ship_engine_slot", "light_ship_engine_2"),
        ))
        scan = ["PLAYER", "D 0_7", "Y 0_3", "T 0", "M 0", "M 2"]
        first = PreviewSession([["P CHI"], scan, []])
        plan = first.preview("navy", (item,), modules)
        self.assertEqual(plan.rows[0].amount, 2)
        apply = PreviewSession([["P CHI"], ["Q 0"]])
        self.assertIn("船厂请求已送达", apply.apply(plan)[0])
        self.assertIn(f"has_country_flag = {ship_name(plan.rows[0])}", apply.scripts[-1][0])
        self.assertNotIn("destroy_ships", apply.scripts[-1][0])
        already = PreviewSession([["P CHI"], scan, ["Q 0"]])
        self.assertEqual(already.preview("navy", (item,), modules).rows, ())

    def test_fails_closed_for_missing_counts_or_changed_country(self):
        with self.assertRaisesRegex(RuntimeError, "完整"):
            numbers(["D 0_1"], "D", 2)
        session = PreviewSession([["P ENG"]])
        from cheat_manager.forces import Plan
        with self.assertRaisesRegex(ValueError, "变化"):
            session.apply(Plan("land", "CHI", (), ""))

    def test_air_uses_unique_archetypes_and_preserves_a_stock_buffer(self):
        item = Candidate("fighter", "fighter_equipment_3", "战斗机", 1944, ("aircraft",),
                         False, airframe="small_plane_airframe")
        session = PreviewSession([["P CHI"], ["PLAYER", "D 0_370", "T 0"], ["S 0_200", "E 0_0"]])
        plan = session.preview("air", (item,), {})
        self.assertIn("num_deployed_planes_with_type@small_plane_airframe", session.scripts[1][0])
        self.assertEqual((plan.rows[0].deployed, plan.rows[0].amount), (370, 170))
