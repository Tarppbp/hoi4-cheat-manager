"""Guarded civil-war actions for the current game's ideology catalog."""

from dataclasses import dataclass
import re

from .country_editing import TOKEN
from .factions import Country, branch, scope, tag


@dataclass(frozen=True)
class CivilWarIdeology:
    group: str
    style: str = ""
    group_zh: str = ""
    style_zh: str = ""
    group_en: str = ""
    style_en: str = ""

    def label(self, language):
        group, style = (self.group_en, self.style_en) if language == "en" else (self.group_zh, self.style_zh)
        if self.style:
            return f"{group or self.group} / {style or self.style} · {self.style}"
        return f"{group or self.group} · {self.group}"


@dataclass(frozen=True)
class CivilWar:
    before: Country
    ideology: CivilWarIdeology
    size: int


def parse_size(value):
    value = value.strip()
    if not re.fullmatch(r"[1-9][0-9]?", value):
        raise ValueError("叛军规模须为 1–99 的整数。")
    return int(value)


def checked_civil_war(request, actual, ideologies):
    if actual is None or actual.tag != request.before.tag:
        raise ValueError("目标国家已不存在，请刷新列表。")
    if actual.civil_war:
        raise ValueError("这个国家已处于内战中。")
    if not actual.government or not TOKEN.fullmatch(actual.government):
        raise ValueError("还没有读到目标国家的政体，请先刷新。")
    if (actual.name, actual.government) != (request.before.name, request.before.government):
        raise ValueError("目标国信息已变化，请刷新后重新确认内战。")
    ideology = request.ideology
    if ideology not in ideologies or not TOKEN.fullmatch(ideology.group) or (
            ideology.style and not TOKEN.fullmatch(ideology.style)):
        raise ValueError("所选意识形态不属于本机当前启用的游戏与模组。")
    if type(request.size) is not int or not 1 <= request.size <= 99:
        raise ValueError("叛军规模须为 1–99 的整数。")


def civil_war_effect(request, token):
    country = request.before
    ideology = request.ideology
    root = f"HFM_{token}"
    conditions = f"exists = yes is_ironman = no has_civil_war = no has_government = {country.government}"
    style = f"set_country_leader_ideology = {ideology.style} " if ideology.style else ""
    revolt = (f"start_civil_war = {{ ideology = {ideology.group} ruling_party = {country.government} "
              f"size = 0.{request.size:02d} {style}log = {root}_REBEL_[This.GetTag] }}")
    return scope(country.tag, branch(conditions, revolt, f"log = {root}_REJECTED"))


def verify_rebel(request, rebel, token):
    conditions = (f"exists = yes has_civil_war = yes has_war_with = {tag(request.before.tag)} "
                  f"has_government = {request.ideology.group}")
    style = request.ideology.style
    return scope(rebel, branch(conditions, f"log = HFM_{token}_WAR " + (
        branch(f"has_country_leader_ideology = {style}", f"log = HFM_{token}_STYLE") if style else "")))
