from dataclasses import replace
from decimal import Decimal
from pathlib import Path
import unittest
from unittest.mock import Mock

from cheat_manager.faction_session import FactionSession
from cheat_manager.factions import Country, Snapshot, decode_record
from cheat_manager.surrender import (Surrender, checked_surrender, conference_score, parse_score_percent,
                                     parse_state, state_effect, surrender_effect)


class SurrenderTests(unittest.TestCase):
    def setUp(self):
        self.loser = Country("D01", "测试国", war=True)
        self.recipient = Country("USA", "美国", war=True, player=True)
        self.other = Country("SOV", "苏联", war=True)
        self.snapshot = Snapshot({country.tag: country for country in (self.loser, self.recipient, self.other)}, {})
        self.state = parse_state("D01", list(map(decode_record, ["EXISTS", "PROGRESS_0.5000", "ENEMY_USA"])))
        self.request = Surrender(self.loser, self.recipient, 50)

    def test_reads_dynamic_progress_and_uses_exact_sides(self):
        self.assertEqual(self.state.progress, Decimal("0.5"))
        self.assertIn("every_enemy_country", state_effect("D01", "0123456789abcdef"))
        self.assertIn("[?surrender_progress|4]", state_effect("D01", "0123456789abcdef"))
        checked_surrender(self.request, self.state, self.snapshot.countries)
        command = surrender_effect(self.request, "0123456789abcdef")
        self.assertTrue(command.startswith("USA = { if = { limit = { exists = yes has_war_with = D01"))
        self.assertIn("D01 = { exists = yes is_ironman = no has_capitulated = no", command)
        self.assertEqual(command.count("NOT = { is_in_peace_conference = yes }"), 2)
        self.assertNotIn("surrender_progress", command)
        self.assertIn("start_peace_conference = { tag = D01 score_factor = 0.50 winner_scope = LIMITED loser_scope = LIMITED }", command)
        self.assertIn("pc_is_on_winning_side = yes", command)
        self.assertIn("SCORE_[?pc_total_score|0]", command)
        self.assertIn("HFM_0123456789abcdef_OPENED", command)
        self.assertNotIn("set_variable", command)
        self.assertNotIn("D01 = { start_peace_conference", command)

    def test_requires_the_specific_enemy_and_rejects_unsafe_percentages(self):
        for invalid in ("-1", "101", "50.1", "50; help"):
            with self.assertRaises(ValueError):
                parse_score_percent(invalid)
        self.assertEqual([parse_score_percent(text) for text in ("0", "35", "100")], [0, 35, 100])
        for request, state, hint in (
            (replace(self.request, winner=self.other), self.state, "必须正在交战"),
            (replace(self.request, winner=self.loser), self.state, "必须不同"),
            (replace(self.request, score_percent=101), self.state, "和谈点数比例"),
            (replace(self.request, score_percent=True), self.state, "和谈点数比例"),
            (self.request, replace(self.state, in_conference=True), "已在和平会议"),
        ):
            with self.subTest(hint=hint), self.assertRaisesRegex(ValueError, hint):
                checked_surrender(request, state, self.snapshot.countries)
        checked_surrender(self.request, replace(self.state, progress=None), self.snapshot.countries)
        zero = surrender_effect(replace(self.request, score_percent=0), "0123456789abcdef")
        self.assertIn("score_factor = 0.00", zero)
        self.assertIn("HFM_0123456789abcdef_WAR_ENDED", zero)
        self.assertNotIn("SCORE_", zero)
        self.assertIn("score_factor = 1.00", surrender_effect(Surrender(self.loser, self.recipient), "0123456789abcdef"))

    def test_accepts_only_an_unambiguous_native_score(self):
        self.assertEqual(conference_score(["STARTED", "SCORE 1,234"]), 1234)
        self.assertIsNone(conference_score(["STARTED"]))
        self.assertIsNone(conference_score(["SCORE 2", "SCORE 3"]))
        self.assertIsNone(conference_score(["SCORE [?pc_total_score] "]))

    def test_submission_is_single_and_rechecks_the_actual_relationship(self):
        session = FactionSession(Mock(), Path("ignored"))
        session.snapshot = Mock(return_value=self.snapshot)
        session.read_surrender = Mock(side_effect=[self.state, replace(self.state, enemies=())])
        session.receive = Mock(return_value=["STARTED", "SCORE 1,234"])
        report = session.start_surrender(self.request)[1]
        self.assertIn("已确认 D01 与 USA 停止交战", report.message)
        self.assertEqual((report.status, report.request, report.score), ("已确认", self.request, 1234))
        session.receive.assert_called_once()

    def test_verifies_open_conference_even_before_the_war_ends(self):
        session = FactionSession(Mock(), Path("ignored"))
        session.snapshot = Mock(return_value=self.snapshot)
        session.read_surrender = Mock(side_effect=[self.state, replace(self.state, in_conference=True)])
        session.receive = Mock(return_value=["STARTED", "SCORE 180"])
        report = session.start_surrender(self.request)[1]
        self.assertIn("已开启和平会议", report.message)
        self.assertEqual((report.status, report.score), ("已确认", 180))
        session.receive.assert_called_once()

    def test_accepts_native_open_receipt_without_reopening_console(self):
        session = FactionSession(Mock(), Path("ignored"))
        session.snapshot = Mock(return_value=self.snapshot)
        session.read_surrender = Mock(side_effect=[self.state, RuntimeError("console closed")])
        session.receive = Mock(return_value=["STARTED", "OPENED", "SCORE 0"])
        report = session.start_surrender(self.request)[1]
        self.assertIn("已开启和平会议", report.message)
        self.assertEqual((report.status, report.score), ("已确认", 0))
        session.read_surrender.assert_called_once_with(self.loser.tag)

    def test_stale_selection_or_missing_receipt_never_resubmits(self):
        session = FactionSession(Mock(), Path("ignored"))
        session.snapshot = Mock(return_value=self.snapshot)
        session.read_surrender = Mock(return_value=replace(self.state, enemies=("SOV",)))
        session.receive = Mock(return_value=None)
        rejected = session.start_surrender(self.request)[1]
        self.assertIn("必须正在交战", rejected.message)
        self.assertEqual(rejected.status, "已拒绝")
        session.receive.assert_not_called()
        session.read_surrender = Mock(return_value=self.state)
        pending = session.start_surrender(self.request)[1]
        self.assertIn("已尝试提交", pending.message)
        self.assertEqual((pending.status, pending.score), ("待核验", None))
        session.receive.assert_called_once()
