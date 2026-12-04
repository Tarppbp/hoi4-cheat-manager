"""Read the active equipment catalog and plan live, player-scoped modernization."""

from collections import defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import re
import secrets

from worldgen.catalog import effective_files, group
from worldgen.pdx import Block, load

from .faction_session import FactionSession
from .factions import branch, scope, tag


LABELS = {"land": "陆军换装", "navy": "海军升级", "air": "空军换装"}
LAND = {
    "infantry_equipment": "步兵装备", "artillery_equipment": "火炮",
    "anti_tank_equipment": "反坦克炮", "anti_air_equipment": "防空炮",
    "motorized_equipment": "卡车", "mechanized_equipment": "机械化装备",
    "support_equipment": "支援装备", "light_tank_equipment": "轻型坦克",
    "medium_tank_equipment": "中型坦克", "heavy_tank_equipment": "重型坦克",
}
AIR = {
    "fighter": ("战斗机", ("fighter_equipment", "jet_fighter_equipment")),
    "cas": ("近距支援机", ("CAS_equipment",)),
    "naval_bomber": ("海军轰炸机", ("nav_bomber_equipment",)),
    "tactical_bomber": ("战术轰炸机", ("tac_bomber_equipment", "jet_tac_bomber_equipment")),
    "strategic_bomber": ("战略轰炸机", ("strat_bomber_equipment", "jet_strat_bomber_equipment")),
    "air_transport": ("运输机", ("transport_plane_equipment",)),
}
NAVY = {
    "ship_hull_light": ("驱逐舰", "destroyer", {
        "fixed_ship_battery_slot": "ship_light_battery", "fixed_ship_engine_slot": "light_ship_engine",
        "fixed_ship_radar_slot": "ship_radar", "fixed_ship_torpedo_slot": "ship_torpedo",
    }),
    "ship_hull_submarine": ("潜艇", "submarine", {
        "fixed_ship_torpedo_slot": "ship_torpedo_sub", "fixed_ship_engine_slot": "sub_ship_engine",
    }),
}
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


@dataclass(frozen=True)
class Candidate:
    family: str
    model: str
    label: str
    year: int
    techs: tuple[str, ...]
    active: bool
    modules: tuple[tuple[str, str], ...] = ()
    airframe: str = ""


@dataclass(frozen=True)
class Row:
    item: Candidate
    deployed: int
    before: int
    amount: int


@dataclass(frozen=True)
class Plan:
    service: str
    country: str
    rows: tuple[Row, ...]
    note: str


def identity(value):
    return isinstance(value, str) and IDENT.fullmatch(value)


def active_layers(game, profile):
    config = json.loads((profile / "dlc_load.json").read_text("utf-8-sig"))
    mods = {}
    ids = []
    for index, relative in enumerate(config.get("enabled_mods", ())):
        descriptor = (profile / relative).resolve()
        if not descriptor.is_relative_to((profile / "mod").resolve()):
            raise ValueError("发现无法确认的模组路径。")
        mod = load(descriptor)
        source = mod.get("path")
        if mod.get("archive") or not source:
            raise ValueError(f"暂时无法读取启用的归档模组：{descriptor.name}。")
        source = (profile / source).resolve()
        if not source.is_dir():
            raise ValueError(f"未找到启用的模组：{descriptor.name}。")
        key = str(index)
        ids.append(key)
        mods[key] = {"path": source, "replace_path": [entry.value for entry in mod.all("replace_path")]}
    return {"game": game, "mods": mods}, ids


def model_family(service, key, item):
    if service == "navy":
        family = item.get("archetype")
        return family if family in NAVY and re.fullmatch(f"{family}_[0-9]+", key) else None
    groups = ({family: (family,) for family in LAND} if service == "land"
              else {role: prefixes for role, (_, prefixes) in AIR.items()})
    for family, prefixes in groups.items():
        for prefix in prefixes:
            if re.fullmatch(f"{prefix}(?:_[0-9]+|_x(?:_[0-9]+)?)?", key):
                return family
    return None


def definition_blocks(env, ids, directory, key):
    for _, path in effective_files(env, ids, directory):
        for entry in group(load(path), key).entries:
            if identity(entry.key) and isinstance(entry.value, Block):
                yield entry.key, entry.value


def equipment_catalog(game, profile, service):
    env, ids = active_layers(game, profile)

    unlocks = defaultdict(set)
    for tech, definition in definition_blocks(env, ids, "common/technologies", "technologies"):
        for field in ("enable_equipments", "enable_equipment_modules"):
            for model in group(definition, field).atoms:
                if identity(model):
                    unlocks[model].add(tech)
    definitions = dict(definition_blocks(env, ids, "common/units/equipment", "equipments"))
    modules = (dict(definition_blocks(env, ids, "common/units/equipment/modules", "equipment_modules"))
               if service == "navy" else {})
    candidates = []
    for key, item in definitions.items():
        family = model_family(service, key, item)
        if not family or item.get("is_archetype") == "yes" or item.get("is_buildable") == "no":
            continue
        techs = tuple(sorted(unlocks[key]))
        active = item.get("active") == "yes"
        if not techs and not active:
            continue
        year = item.get("year", "0")
        label = LAND[family] if service == "land" else (AIR if service == "air" else NAVY)[family][0]
        slots = ()
        if service == "navy":
            # Only the category-specific modules published by the active game data
            # are candidates. The live scan checks each module's enabling tech.
            slots = tuple((slot, name) for slot, prefix in NAVY[family][2].items()
                          for name in sorted(modules) if re.fullmatch(f"{prefix}_[0-9]+", name) and unlocks[name])
        archetype = item.get("archetype")
        frame = archetype if service == "air" and identity(archetype) else ""
        candidates.append(Candidate(family, key, label, int(year) if str(year).isdigit() else 0,
                                    techs, active, slots, frame))
    return tuple(sorted(candidates, key=lambda item: (item.family, item.year, item.model))), {
        name: tuple(sorted(unlocks[name])) for name in modules if unlocks[name]
    }


def unlocked(techs, always=False):
    if always:
        return "always = yes"
    if not techs:
        return "always = no"
    return "OR = { " + " ".join(f"has_tech = {tech}" for tech in techs) + " }"


def stat(emit, field, variable):
    return f"set_temp_variable = {{ hcm_force_value = {variable} }} " + emit(f"{field}_[?hcm_force_value|0]")


def demand_for(service, family):
    if service == "land":
        return f"num_target_equipment_in_armies@{family}"
    if service == "air":
        return f"num_deployed_planes_with_type@{family}"
    return f"num_ships_with_type@{NAVY[family][1]}"


def air_demand(emit, field, family, frames):
    if not frames:
        return stat(emit, field, demand_for("air", family))
    effect = "set_temp_variable = { hcm_force_value = 0 } "
    for frame in frames:
        effect += f"add_to_temp_variable = {{ hcm_force_value = num_deployed_planes_with_type@{frame} }} "
    return effect + emit(f"{field}_[?hcm_force_value|0]")


def stock_check(value, comparison):
    return f"check_variable = {{ var = hcm_force_stock value = {value} compare = {comparison} }}"


def measure_stock(model):
    return f"set_temp_variable = {{ hcm_force_stock = num_equipment@{model} }}"


def ship_name(row):
    suffix = "_".join(value.rpartition("_")[2] for _, value in row.item.modules)
    return "HCM_" + row.item.model + "_" + suffix


def ship_orders(row, country):
    item = row.item
    name = ship_name(row)
    slots = " ".join(f"{slot} = {module}" for slot, module in item.modules)
    return (
        f"create_equipment_variant = {{ name = {name} type = {item.model} modules = {{ {slots} }} }} "
        f"add_equipment_production = {{ equipment = {{ type = {item.model} creator = {country} "
        f"version_name = {name} }} name = {name} requested_factories = 1 amount = {row.amount} }} "
        f"set_country_flag = {name}"
    )


class ForceSession(FactionSession):
    def call(self, writer):
        if self.transport is None:
            self.handshake()
        token = secrets.token_hex(8)

        def emit(field):
            return f"log = HFM_{token}_{field}"

        statements = [emit("BEGIN"), *writer(emit), emit("END")]
        if self.transport == "inline":
            commands = ["eval_effect " + " ".join(statements)]
        else:
            commands = [f"eval_effect {statement}" for statement in statements]
        reply = self.receive(commands, token, "END", self.transport, 12)
        if reply is None:
            raise RuntimeError("游戏没有返回完整回执。请刷新状态，系统不会自动重发。")
        return reply

    def player(self):
        replies = self.call(lambda emit: [
            "every_country = { limit = { exists = yes is_ai = no } " + emit("P_[This.GetTag]") + " }"
        ])
        players = [tag(line[2:]) for line in replies if line.startswith("P ")]
        if len(players) != 1:
            raise ValueError("无法确认当前唯一玩家国。")
        return players[0]

    def preview(self, service, candidates, modules):
        country = self.player()
        families = tuple(sorted({item.family for item in candidates}))
        module_names = tuple(sorted({name for item in candidates for _, name in item.modules}))
        frame_families = defaultdict(set)
        for item in candidates:
            if item.airframe:
                frame_families[item.airframe].add(item.family)

        def scan(emit):
            parts = [branch("is_ai = no", emit("PLAYER"), emit("REJECT"))]
            for i, family in enumerate(families):
                field = f"D_{i}"
                if service == "air":
                    frames = sorted(frame for frame, roles in frame_families.items() if roles == {family})
                    parts.append(air_demand(emit, field, family, frames))
                else:
                    parts.append(stat(emit, field, demand_for(service, family)))
            if service == "navy":
                parts.append(stat(emit, "Y_0", "num_of_naval_factories"))
            for i, item in enumerate(candidates):
                parts.append(branch(unlocked(item.techs, item.active), emit(f"T_{i}")))
            for i, module in enumerate(module_names):
                parts.append(branch(unlocked(modules[module]), emit(f"M_{i}")))
            return [scope(country, " ".join(parts[i:i+6])) for i in range(0, len(parts), 6)]

        replies = self.call(scan)
        if "PLAYER" not in replies or "REJECT" in replies:
            raise ValueError("玩家国已经变化。")
        demands = numbers(replies, "D", len(families))
        if service == "navy" and not numbers(replies, "Y", 1)[0]:
            return Plan(service, country, (), "当前玩家国没有船坞。")
        available = {module_names[i] for i in indices(replies, "M", len(module_names))}
        best = {}
        for i in sorted(indices(replies, "T", len(candidates))):
            item = candidates[i]
            if service == "navy":
                slots = {slot: max((name for key, name in item.modules if key == slot and name in available),
                                   key=lambda value: int(value.rpartition("_")[2]), default="")
                         for slot in NAVY[item.family][2]}
                required = tuple(NAVY[item.family][2])[:2]
                if any(not slots[slot] for slot in required):
                    continue
                item = Candidate(item.family, item.model, item.label, item.year, item.techs, item.active,
                                 tuple((slot, name) for slot, name in slots.items() if name))
            best[item.family] = item
        possible = [Row(best[family], count, 0, (min(2, count) if service == "navy" else min(2000000, count)))
                    for family, count in zip(families, demands)
                    if family in best and (count > 0 or service == "air")]
        if not possible:
            return Plan(service, country, (), "未读到有现役需求且已解锁的受支持型号。")
        if service == "navy":
            replies = self.call(lambda emit: [scope(country, " ".join(
                branch(f"has_country_flag = {ship_name(row)}", emit(f"Q_{i}"))
                for i, row in enumerate(possible)))])
            rows = tuple(row for i, row in enumerate(possible) if i not in indices(replies, "Q", len(possible)))
            return Plan(service, country, rows, "同舰体改装在游戏舰队界面办理。此处为驱逐舰、潜艇预览新舰排产，每线申请 1 座船坞。同一设计每局自动提交一次。")
        def read_reserves(emit):
            result = []
            for i, row in enumerate(possible):
                item = row.item
                read = stat(emit, f"S_{i}", f"num_equipment@{item.model}")
                if service == "land":
                    read += " " + stat(emit, f"E_{i}", f"num_equipment_in_armies@{item.model}")
                elif not row.deployed:
                    older = [candidate for candidate in candidates
                             if candidate.family == item.family and candidate.model != item.model]
                    combined = "set_temp_variable = { hcm_force_value = 0 } "
                    for other in older:
                        combined += f"add_to_temp_variable = {{ hcm_force_value = num_equipment@{other.model} }} "
                    read += " " + combined + emit(f"E_{i}_[?hcm_force_value|0]")
                else:
                    read += " " + emit(f"E_{i}_0")
                result.append(scope(country, read))
            return result

        stock = self.call(read_reserves)
        quantities = numbers(stock, "S", len(possible))
        extras = numbers(stock, "E", len(possible))
        rows = []
        for row, amount, extra in zip(possible, quantities, extras):
            if service == "land":
                target = max(0, row.amount - extra)
            else:
                # Some designer-enabled playsets classify deployed aircraft under
                # their airframe rather than their mission. Offer a bounded reserve
                # only when there is real national stock of that conventional role.
                if not (row.deployed or amount or extra):
                    continue
                target = (row.amount if row.deployed else 100)
            rows.append(Row(row.item, target, amount, max(0, target - amount)))
        note = ("目标库存等于陆军总需求减去现役已领用的该型号。各师按模板限制和原生补给领用。"
                if service == "land" else "优先按游戏返回的现役数量准备库存。现役分类读数缺失时，已有同用途常规机型库存的类别补足 100 架。舰载机与自定义模块机待适配。")
        return Plan(service, country, tuple(rows), note)

    def apply(self, plan):
        if self.player() != plan.country:
            raise ValueError("玩家国已经变化，本次未提交。")
        applicable = tuple(row for row in plan.rows if row.amount)

        def commands(emit):
            statements = []
            for i, row in enumerate(applicable):
                item = row.item
                condition = "is_ai = no " + unlocked(item.techs, item.active)
                if plan.service == "navy":
                    condition += f" NOT = {{ has_country_flag = {ship_name(row)} }} num_of_naval_factories > 0"
                    effect = ship_orders(row, plan.country) + " " + emit(f"Q_{i}")
                else:
                    need = row.before + row.amount
                    condition += " " + stock_check(row.before - .5, "greater_than_or_equals")
                    condition += " " + stock_check(row.before + .5, "less_than")
                    effect = (f"add_equipment_to_stockpile = {{ type = {item.model} amount = {row.amount} producer = {plan.country} }} "
                              + measure_stock(item.model) + " "
                              + branch(stock_check(need - .5, "greater_than_or_equals"), emit(f"V_{i}"), emit(f"U_{i}")))
                preflight = "" if plan.service == "navy" else measure_stock(item.model) + " "
                statements.append(scope(plan.country, preflight + branch(condition, effect, emit(f"K_{i}"))))
            return statements

        replies = self.call(commands)
        states = {index: text for marker, text in (
            ("V", "库存已达到计划数量"), ("U", "已提交，库存未达目标"), ("K", "条件变化，已跳过"),
            ("Q", "船厂请求已送达，请查看游戏生产线"),
        ) for index in indices(replies, marker, len(applicable))}
        return [f"{row.item.label} {row.item.model} · {states.get(i, '未读到单项回执')}"
                for i, row in enumerate(applicable)]


def indices(replies, key, count):
    found = set()
    for reply in replies:
        name, _, value = reply.partition(" ")
        if name == key and value.isdecimal() and int(value) < count:
            found.add(int(value))
    return found


def numbers(replies, key, count):
    result = {}
    for reply in replies:
        name, _, value = reply.partition(" ")
        index, _, amount = value.partition("_")
        if name == key and index.isdecimal() and re.fullmatch(r"-?[0-9]+(?:,[0-9]{3})*", amount):
            result[int(index)] = max(0, int(amount.replace(",", "")))
    if set(result) != set(range(count)):
        raise RuntimeError("游戏未返回完整的装备数量，不可应用该计划。")
    return [result[index] for index in range(count)]
