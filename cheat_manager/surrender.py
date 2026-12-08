"""Read actual surrender progress and submit a limited peace conference."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re

from .factions import Country, branch, scope, tag


DEFAULT_SCORE_PERCENT = 100
OUTSIDE_CONFERENCE = "NOT = { is_in_peace_conference = yes }"


@dataclass(frozen=True)
class SurrenderQuery:
    loser: str


@dataclass(frozen=True)
class SurrenderState:
    loser: str
    progress: Decimal | None
    enemies: tuple[str, ...]
    capitulated: bool
    in_conference: bool = False


@dataclass(frozen=True)
class Surrender:
    loser: Country
    winner: Country
    score_percent: int = DEFAULT_SCORE_PERCENT


@dataclass(frozen=True)
class SurrenderResult:
    status: str
    message: str
    request: Surrender
    score: int | None = None


def parse_score_percent(raw):
    if not re.fullmatch(r"(?:100|[1-9]?[0-9])", raw.strip()):
        raise ValueError("和谈点数比例须为 0–100 的整数。")
    return int(raw)


def state_effect(loser, token):
    prefix = f"HFM_{token}"
    read = (f"log = {prefix}_EXISTS log = {prefix}_PROGRESS_[?surrender_progress|4] "
            f"every_enemy_country = {{ limit = {{ exists = yes }} log = {prefix}_ENEMY_[This.GetTag] }} "
            + branch("has_capitulated = yes", f"log = {prefix}_CAPITULATED") + " "
            + branch("is_in_peace_conference = yes", f"log = {prefix}_CONFERENCE"))
    return scope(loser, branch("exists = yes is_ironman = no", read))


def parse_state(loser, lines):
    if lines is None or "EXISTS" not in lines:
        raise ValueError("未能读到投降国，或当前存档不支持此操作。")
    enemies = set()
    progress, seen_progress = None, False
    for line in lines:
        kind, _, value = line.partition(" ")
        if kind == "ENEMY":
            if tag(value) != loser:
                enemies.add(value)
        elif kind == "PROGRESS":
            if seen_progress:
                raise ValueError("游戏返回了重复的投降进度，请刷新后重试。")
            seen_progress = True
            try:
                amount = Decimal(value)
                if amount.is_finite() and Decimal(0) <= amount <= Decimal(1):
                    progress = amount
            except InvalidOperation:
                pass
    return SurrenderState(loser, progress, tuple(sorted(enemies)), "CAPITULATED" in lines, "CONFERENCE" in lines)


def checked_surrender(request, state, countries):
    loser, winner = request.loser.tag, request.winner.tag
    if loser == winner:
        raise ValueError("投降国和接收国必须不同。")
    if (not (source := countries.get(loser)) or not (recipient := countries.get(winner))
            or source.name != request.loser.name or recipient.name != request.winner.name):
        raise ValueError("投降双方的信息发生变化，请刷新后重新选择。")
    if state.loser != loser or winner not in state.enemies:
        raise ValueError("投降国与接收国必须正在交战。")
    if state.capitulated:
        raise ValueError("目标国已投降。请先核对本局战争状态。")
    if state.in_conference:
        raise ValueError("目标国已在和平会议中。")
    if type(request.score_percent) is not int or not 0 <= request.score_percent <= 100:
        raise ValueError("和谈点数比例须为 0–100 的整数。")


def surrender_effect(request, token):
    losing, winning = tag(request.loser.tag), tag(request.winner.tag)
    checks = f"exists = yes is_ironman = no has_capitulated = no {OUTSIDE_CONFERENCE}"
    guard = f"exists = yes has_war_with = {losing} {OUTSIDE_CONFERENCE} {scope(losing, checks)}"
    ratio = Decimal(request.score_percent) / 100
    conference = (f"start_peace_conference = {{ tag = {losing} score_factor = {ratio:.2f} "
                  f"winner_scope = LIMITED loser_scope = LIMITED }} log = HFM_{token}_STARTED")
    if request.score_percent:
        conference += " " + branch("is_in_peace_conference = yes pc_is_on_winning_side = yes",
                                  f"log = HFM_{token}_OPENED log = HFM_{token}_SCORE_[?pc_total_score|0]")
    else:
        conference += " " + branch(f"NOT = {{ has_war_with = {losing} }}", f"log = HFM_{token}_WAR_ENDED")
    return scope(winning, branch(guard, conference, f"log = HFM_{token}_REJECTED"))


def conference_score(receipt):
    scores = [line.removeprefix("SCORE ") for line in receipt if line.startswith("SCORE ")]
    if len(scores) == 1 and re.fullmatch(r"(?:[0-9]{1,12}|[0-9]{1,3}(?:,[0-9]{3}){1,3})", scores[0]):
        return int(scores[0].replace(",", ""))
    return None
