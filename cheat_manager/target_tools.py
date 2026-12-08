"""Validate actions that require an explicit country or map target."""

from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata

from worldgen.catalog import effective_files, group
from worldgen.pdx import load

from .factions import Country, branch, scope, tag
from .surrender import OUTSIDE_CONFERENCE


MAP_ACTIONS = {"owner": "更改州归属", "control": "更改省份控制"}
TARGET_ACTIONS = {"finish_decision": "完成限时任务", "add_ideas": "添加民族精神或顾问",
                  "remove_ideas": "移除民族精神或顾问", "whitepeace": "白和平",
                  "debug_force_capitulate": "强制投降"}


@dataclass(frozen=True)
class MapQuery:
    kind: str
    number: int
    recipient: Country


@dataclass(frozen=True)
class MapPreview:
    query: MapQuery
    state_id: int
    name: str
    owner: str
    controller: str

    @property
    def current(self):
        return self.owner if self.query.kind == "owner" else self.controller


@dataclass(frozen=True)
class MapChange:
    preview: MapPreview


@dataclass(frozen=True)
class MapResult:
    status: str
    message: str
    before: MapPreview
    after: MapPreview | None = None


@dataclass(frozen=True)
class MapPlace:
    state_id: int
    state_name: str
    province_id: int | None = None
    province_name: str = ""
    aliases: tuple[str, ...] = ()
    chinese_names: tuple[str, str] = ("", "")

    @property
    def number(self):
        return self.state_id if self.province_id is None else self.province_id

    def matches(self, words):
        value = " ".join((str(self.number), str(self.state_id), self.state_name, self.province_name,
                          *self.aliases, *self.chinese_names))
        normalized = unicodedata.normalize("NFKC", value).casefold()
        return all(word in normalized for word in words)


@dataclass(frozen=True)
class TargetCommand:
    code: str
    country: Country | None = None
    opponent: Country | None = None
    script_id: str = ""


def map_id(value):
    if not re.fullmatch(r"[1-9][0-9]{0,8}", value.strip()):
        raise ValueError("请输入有效的数字 ID。")
    return int(value)


def map_layers(game, profile):
    from .forces import active_layers
    return active_layers(Path(game), profile)


def map_definitions(env, ids):
    for _, file in effective_files(env, ids, "history/states"):
        state = group(load(file), "state")
        identifier = state.get("id")
        name = state.get("name")
        if isinstance(identifier, str) and identifier.isascii() and identifier.isdecimal():
            yield int(identifier), name if isinstance(name, str) else "", tuple(
                int(value) for value in group(state, "provinces").atoms if value.isascii() and value.isdecimal()
            )


def territory_catalog(game, profile, kind):
    from .supply import localized_equipment

    env, ids = map_layers(game, profile)
    states = tuple(map_definitions(env, ids))
    keys = {name for _, name, _ in states if name}
    if kind == "control":
        keys.update(f"VICTORY_POINTS_{number}" for _, _, provinces in states for number in provinces)
    chinese, cn_aliases = localized_equipment(env, ids, keys)
    english, en_aliases = localized_equipment(env, ids, keys, "english")
    places = []
    for state_id, name, provinces in states:
        for number in provinces if kind == "control" else (None,):
            province_key = f"VICTORY_POINTS_{number}" if number is not None else ""
            aliases = (cn_aliases.get(name, set()) | en_aliases.get(name, set()) |
                       cn_aliases.get(province_key, set()) | en_aliases.get(province_key, set()))
            places.append(MapPlace(state_id, english.get(name, chinese.get(name, "")), number,
                                   english.get(province_key, chinese.get(province_key, "")), tuple(sorted(aliases)),
                                   (chinese.get(name, ""), chinese.get(province_key, ""))))
    return tuple(sorted(places, key=lambda place: (place.state_id, place.number)))


def search_places(places, text):
    query = unicodedata.normalize("NFKC", text).strip().casefold()
    if query.isascii() and query.isdecimal():
        number = int(query)
        exact = [place for place in places if place.number == number]
        return exact or [place for place in places if place.state_id == number]
    words = query.split()
    return [place for place in places if not words or place.matches(words)]


def locate_state(game, profile, query):
    if query.kind not in MAP_ACTIONS or type(query.number) is not int or not 1 <= query.number <= 999999999:
        raise ValueError("请输入有效的数字 ID。")
    env, ids = map_layers(game, profile)
    matches = [state_id for state_id, _, provinces in map_definitions(env, ids)
               if (query.number == state_id if query.kind == "owner" else query.number in provinces)]
    if len(matches) != 1:
        raise ValueError("在本局地图数据中找不到唯一的州或陆地省份。请核对 ID 类型。")
    return matches[0]


def territory_state(query, state_id, token):
    prefix = f"HFM_{token}"
    state = (f"{state_id} = {{ log = {prefix}_ID_[This.GetID] log = {prefix}_NAME_[This.GetName] "
             f"owner = {{ log = {prefix}_OWNER_[This.GetTag] }}")
    if query.kind == "owner":
        return state + f" controller = {{ log = {prefix}_CONTROL_[This.GetTag] }} }}"
    return (state + f" }} every_country = {{ limit = {{ exists = yes controls_province = {query.number} }} "
            f"log = {prefix}_CONTROL_[This.GetTag] }}")


def parse_territory(query, state_id, records):
    seen = {}
    for row in records or ():
        key, _, value = row.partition(" ")
        if key in {"ID", "NAME", "OWNER", "CONTROL"}:
            if key in seen or not value:
                raise ValueError("地图归属回执不完整，请刷新或核对 ID。")
            seen[key] = value
    if seen.keys() != {"ID", "NAME", "OWNER", "CONTROL"} or seen["ID"] != str(state_id):
        raise ValueError("地图归属回执不完整，请刷新或核对 ID。")
    return MapPreview(query, state_id, seen["NAME"], tag(seen["OWNER"]), tag(seen["CONTROL"]))


def check_country(country, snapshot):
    actual = snapshot.countries.get(country.tag) if country else None
    if actual is None or actual.name != country.name:
        raise ValueError("目标国家已变化，请刷新国家列表。")
    return tag(actual.tag)


def territory_change(preview, token):
    query = preview.query
    receiver = tag(query.recipient.tag)
    old_owner, old_controller = tag(preview.owner), tag(preview.controller)
    state = preview.state_id
    guards = f"{scope(receiver, 'exists = yes is_ironman = no')} {state} = {{ is_owned_by = {old_owner}"
    if query.kind == "owner":
        guards += f" is_controlled_by = {old_controller} }}"
        change = f"{state} = {{ set_state_owner_to = {receiver} }}"
    else:
        guards += f" }} {scope(old_controller, f'controls_province = {query.number}')}"
        change = scope(receiver, f"set_province_controller = {query.number}")
    return branch(guards, f"{change} log = HFM_{token}_APPLIED", f"log = HFM_{token}_REJECTED")


def checked_target(request, snapshot):
    code = request.code
    if code not in TARGET_ACTIONS:
        raise ValueError("请选择一个支持的目标操作。")
    if code in {"finish_decision", "add_ideas", "remove_ideas"}:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", request.script_id) or request.script_id.casefold() == "all":
            raise ValueError("请输入单个有效的决议或理念 ID。")
    first = check_country(request.country, snapshot)
    if code == "finish_decision" and first != snapshot.player:
        raise ValueError("当前玩家国已变化，请重新选择。")
    if code == "whitepeace" and check_country(request.opponent, snapshot) == first:
        raise ValueError("请选择两个不同的国家。")
    if code == "debug_force_capitulate" and not snapshot.countries[first].war:
        raise ValueError("请选择正在交战的国家。")


def target_effect(request, token):
    code, first = request.code, request.country.tag
    prefix = f"HFM_{token}"
    if code == "whitepeace":
        second = tag(request.opponent.tag)
        guards = f"has_war_with = {second} {scope(second, f'exists = yes {OUTSIDE_CONFERENCE}')} {OUTSIDE_CONFERENCE}"
        effect, confirmed = f"white_peace = {{ tag = {second} }}", f"NOT = {{ has_war_with = {second} }}"
    elif code in {"add_ideas", "remove_ideas"}:
        effect = f"{code} = {request.script_id}"
        present = f"has_idea = {request.script_id}"
        absent = f"NOT = {{ {present} }}"
        guards, confirmed = (absent, present) if code == "add_ideas" else (present, absent)
    else:
        raise ValueError("请选择一个支持的目标操作。")
    applied = f"{effect} {branch(confirmed, f'log = {prefix}_VERIFIED')} log = {prefix}_APPLIED"
    return scope(first, branch(f"exists = yes is_ironman = no {guards}", applied, f"log = {prefix}_REJECTED"))
