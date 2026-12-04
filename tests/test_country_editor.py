from dataclasses import replace
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cheat_manager.country_editing import CountryEdit, checked_edit, editing_effect, verify_country, write_name_mod
from cheat_manager.factions import Country, decode_record, parse_snapshot, snapshot_effect


class CountryEditorTests(unittest.TestCase):
    def test_snapshot_decodes_government_and_subject_without_confusing_faction_role(self):
        state = parse_snapshot([decode_record(raw) for raw in (
            "C_CHI_中华民国", "C_MAN_满洲国", "C_SWI_瑞士", "P_CHI", "I_CHI", "I_MAN",
            "F_CHI_南京阵营", "M_CHI_MAN", "S_MAN", "O_MAN_CHI", "E_MAN_0", "G_MAN_neutrality",
            "T_MAN_autonomy_puppet", "A_MAN_0.421",
        )])
        subject = state.countries["MAN"]
        self.assertEqual((subject.overlord, subject.elections, subject.government, subject.autonomy),
                         ("CHI", False, "neutrality", Decimal("0.421")))
        self.assertEqual(state.membership["MAN"].leader, "CHI")
        self.assertFalse(state.countries["SWI"].subject)
        text = snapshot_effect("123456789abcdef0", ["democratic"], ["autonomy_puppet"])
        self.assertIn("has_government = democratic", text)
        self.assertIn("has_autonomy_state = autonomy_puppet", text)

    def test_edits_preserve_elections_and_guard_existing_subject(self):
        original = Country("MAN", "满洲国", True, False, "neutrality", False,
                           True, "CHI", Decimal("0.42"), "autonomy_puppet")
        request = CountryEdit(original, "democratic", -120, "")
        self.assertEqual(checked_edit(request, original, {"democratic"}), request)
        command = editing_effect(request, original, "", "log = changed", "log = rejected")
        self.assertIn("is_subject_of = CHI", command)
        self.assertIn("ruling_party = democratic elections_allowed = no", command)
        self.assertIn("add_autonomy_score = { value = -120 }", command)
        self.assertNotIn("set_autonomy =", command)
        with self.assertRaises(ValueError):
            checked_edit(request, replace(original, overlord="JAP"), {"democratic"})
        with self.assertRaises(ValueError):
            checked_edit(request, replace(original, subject=False), {"democratic"})
        result = verify_country(request, original,
                                replace(original, government="democratic", autonomy=Decimal("0.31")), False)
        self.assertIn("已确认政体", result)
        self.assertIn("42.0% → 31.0%", result)

    def test_country_name_is_written_only_to_local_mod_and_checked_for_enablement(self):
        with TemporaryDirectory() as directory:
            profile = Path(directory).resolve()
            config = profile / "dlc_load.json"
            config.write_text('{"enabled_mods":[]}', encoding="utf-8")
            first = write_name_mod(profile, "CHI", "华夏共和国", ("democratic", "neutrality"))
            self.assertFalse(first.enabled)
            self.assertIn("华夏共和国", first.path.read_text(encoding="utf-8-sig"))
            self.assertIn(f"{first.key}_democratic_DEF", first.path.read_text(encoding="utf-8-sig"))
            self.assertEqual(config.read_text(encoding="utf-8"), '{"enabled_mods":[]}')
            config.write_text(json.dumps({"enabled_mods": ["mod/hcm_country_names.mod"]}), encoding="utf-8")
            second = write_name_mod(profile, "CHI", "华夏共和国", ("democratic", "neutrality"))
            self.assertTrue(second.enabled)
            self.assertEqual(first.key, second.key)
            with self.assertRaises(ValueError):
                write_name_mod(profile, "CHI", '无效"名称')
