"""Live faction data and validated HOI4 script effects."""

from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
import re
import unicodedata


TAG = re.compile(r"[A-Z0-9]{3}\Z")
TOKEN = re.compile(r"[a-f0-9]{16}\Z")


def tag(value):
    if not isinstance(value, str) or not TAG.fullmatch(value):
        raise ValueError("国家 TAG 不符合游戏格式。")
    return value


def name(value):
    if not isinstance(value, str):
        raise ValueError("请填写阵营名称。")
    cleaned = unicodedata.normalize("NFC", value.strip()).replace("\u00a0", " ")
    if not cleaned or len(cleaned) > 80 or any(
        letter in '\"\\[]{}$§;#=<>' or unicodedata.category(letter).startswith("C")
        or (letter.isspace() and letter != " ") for letter in cleaned
    ):
        raise ValueError("名称须为 1–80 字，可用中文、日文和英文。请移除控制字符及游戏脚本标记。")
    return cleaned


def name_token(value):
    # The console lexer strips quotes before compiling the Clausewitz code.
    return name(value).replace(" ", "\u00a0")


def decode_record(line):
    kind, separator, data = line.partition("_")
    if kind in {"C", "F", "M"} and separator:
        code, _, field = data.partition("_")
        return f"{kind} {code} {field.replace(chr(160), ' ')}"
    return kind + (" " + data if separator else "")


def scope(country, text):
    return f"{tag(country)} = {{ {text} }}"


def branch(condition, effect, otherwise=""):
    alternate = f" else = {{ {otherwise} }}" if otherwise else ""
    return f"if = {{ limit = {{ {condition} }} {effect} }}{alternate}"


@dataclass(frozen=True)
class Country:
    tag: str
    name: str
    war: bool = False
    player: bool = False
    government: str = ""
    elections: bool | None = None
    subject: bool = False
    overlord: str = ""
    autonomy: Decimal | None = None
    autonomy_level: str = ""
    civil_war: bool = False


@dataclass(frozen=True)
class Faction:
    leader: str
    name: str
    members: tuple[str, ...]
    locked: bool = False


@dataclass
class Snapshot:
    countries: dict[str, Country]
    factions: dict[str, Faction]
    bridge: bool = False

    def __post_init__(self):
        self.membership = {member: faction for faction in self.factions.values() for member in faction.members}
        players = [country.tag for country in self.countries.values() if country.player]
        self.player = players[0] if len(players) == 1 else None


def snapshot_effect(token, ideologies=(), autonomy_levels=()):
    if not TOKEN.fullmatch(token):
        raise ValueError("无效的游戏请求编号。")

    def emit(fields):
        return f"log = HFM_{token}_" + fields.replace(" ", "_")

    subject = [
        emit("S [This.GetTag]"),
        "overlord = { " + emit("O [Prev.GetTag] [This.GetTag]") + " }",
        emit("A [This.GetTag] [?autonomy_ratio|3]"),
        *(branch(f"has_autonomy_state = {level}", emit(f"T [This.GetTag] {level}")) for level in autonomy_levels),
    ]
    writer = [
        "limit = { exists = yes }",
        emit("C [This.GetTag] [This.GetName]"),
        branch("has_war = yes", emit("W [This.GetTag]")),
        branch("has_civil_war = yes", emit("CW [This.GetTag]")),
        branch("is_ai = no", emit("P [This.GetTag]")),
        *(branch(f"has_government = {kind}", emit(f"G [This.GetTag] {kind}")) for kind in ideologies),
        branch("has_elections = yes", emit("E [This.GetTag] 1"), emit("E [This.GetTag] 0")),
        branch("is_subject = yes", " ".join(subject)),
        branch("is_in_faction = yes", emit("I [This.GetTag]")),
        branch("is_faction_leader = yes", " ".join([
            emit("F [This.GetTag] [This.GetFactionName]"),
            branch("has_country_flag = hfm_ai_lock", emit("L [This.GetTag]")),
            f'every_faction_member = {{ limit = {{ exists = yes }} {emit("M [Prev.GetTag] [This.GetTag]")} }}',
        ])),
    ]
    return " ".join([emit("BEGIN"), branch("has_global_flag = hfm_rules_loaded", emit("BRIDGE")),
                     "every_country = { " + " ".join(writer) + " }", emit("END")])


def parse_snapshot(lines):
    countries, faction_names, members = {}, {}, {}
    wars, players, locks, enrolled = set(), set(), set(), set()
    subjects, civil_wars, detail = set(), set(), {}
    bridge = False
    for line in lines:
        kind, _, payload = line.partition(" ")
        if kind == "BRIDGE":
            bridge = True
            continue
        first, _, value = payload.partition(" ")
        if kind in {"C", "F", "M", "W", "CW", "P", "L", "I", "S"}:
            tag(first)
        if kind in {"G", "E", "O", "A", "T"}:
            code, _, field = payload.partition("_")
            tag(code)
            fields = detail.setdefault(code, {})
            if kind in fields:
                raise ValueError("国家详情重复，请刷新后再试。")
            fields[kind] = field
        if kind == "C":
            if first in countries or not value:
                raise ValueError("游戏返回了重复或缺失的国家资料。")
            countries[first] = value
        elif kind == "F":
            if first in faction_names or not value:
                raise ValueError("游戏返回了重复或缺失的阵营资料。")
            faction_names[first] = value
        elif kind == "M":
            members.setdefault(first, set()).add(tag(value))
        elif kind == "W":
            wars.add(first)
        elif kind == "CW":
            civil_wars.add(first)
        elif kind == "P":
            players.add(first)
        elif kind == "L":
            locks.add(first)
        elif kind == "I":
            enrolled.add(first)
        elif kind == "S":
            subjects.add(first)
    if not countries or len(players) != 1 or not (wars | civil_wars | players) <= countries.keys():
        raise ValueError("无法确认处于本地单人地图，或本局数据未完整返回。")
    if not (members.keys() | locks) <= faction_names.keys():
        raise ValueError("阵营成员与领导国记录不一致。")
    factions, seen = {}, set()
    for leader, label in faction_names.items():
        group = members.get(leader, set()) | {leader}
        if not group <= countries.keys() or group & seen:
            raise ValueError("检测到不存在或重复的阵营成员。")
        seen.update(group)
        factions[leader] = Faction(leader, label, tuple(sorted(group)), leader in locks)
    if enrolled != seen:
        raise ValueError("阵营成员快照缺失。请刷新后再操作。")
    result = {}
    for code, label in countries.items():
        fields = detail.get(code, {})
        ratio = None
        raw = fields.get("A")
        if raw:
            try:
                amount = Decimal(raw)
                if amount.is_finite() and Decimal(0) <= amount <= Decimal(1):
                    ratio = amount
            except InvalidOperation:
                pass
        overlord = fields.get("O", "")
        if overlord not in countries or code not in subjects:
            overlord = ""
        result[code] = Country(code, label, code in wars, code in players, fields.get("G", ""),
                               {"0": False, "1": True}.get(fields.get("E")), code in subjects,
                               overlord, ratio, fields.get("T", ""), code in civil_wars)
    return Snapshot(result, factions, bridge)


@dataclass(frozen=True)
class Options:
    free_create: bool = True
    free_join: bool = True
    free_exit: bool = True
    wartime_exit: bool = False


@dataclass(frozen=True)
class Operation:
    kind: str
    country: str = ""
    leader: str = ""
    title: str = ""
    members: tuple[str, ...] = ()
    enabled: bool | None = None


LABELS = {"create": "创建阵营", "rename": "更名", "lead": "更换领导国", "add": "添加成员",
          "remove": "移除成员", "join": "玩家加入", "leave": "玩家退出", "transfer": "转移国家",
          "dissolve": "解散阵营", "preset": "应用阵营预设", "lock": "设置 AI 退出限制"}


@dataclass
class Plan:
    command: str
    description: str
    expected: dict[str, Faction | None]
    watch: tuple[str, ...]
    immediate_wars: dict[str, bool]
    original_name: str = ""

    def with_rejection(self, notice):
        before, marker, after = self.command.rpartition("log = HFM_GUARD_REJECTED")
        if not marker:
            raise ValueError("阵营操作缺少安全检查。")
        return before + f"log = {notice}" + after

    def verify(self, snapshot):
        errors = []
        for leader, intended in self.expected.items():
            actual = snapshot.factions.get(leader)
            if actual != intended:
                if intended is None:
                    errors.append(f"{leader} 仍为阵营领导国")
                else:
                    errors.append(f"{leader} 的名称、成员或规则与预期不同")
        for country, previous in self.immediate_wars.items():
            actual = snapshot.countries.get(country)
            if actual is None or actual.war != previous:
                errors.append(f"{country} 的交战状态发生变化")
        return errors


def plan(snapshot, operation, options):
    kind, country, leader = operation.kind, operation.country, operation.leader
    if kind not in LABELS or not snapshot.player:
        raise ValueError("未识别到本局玩家或所选操作。")
    if kind in {"join", "leave"}:
        country = snapshot.player
    if any(code not in snapshot.countries for code in (country, leader) if code):
        raise ValueError("选择的国家已不在当前游戏。请刷新列表。")
    current = snapshot.membership.get(country)
    target = snapshot.factions.get(leader)
    mutations, conditions, warnings, expected = [], [], [], {}
    watched = set()
    description = LABELS[kind]
    original_name = ""

    def watch(code):
        if code in watched:
            return
        nation = snapshot.countries[code]
        group = snapshot.membership.get(code)
        checks = ["exists = yes", f"has_war = {'yes' if nation.war else 'no'}"]
        if group:
            checks.append("is_faction_leader = yes" if code == group.leader
                          else f"is_in_faction_with = {group.leader}")
        else:
            checks.append("is_in_faction = no")
        conditions.append(scope(code, " ".join(checks)))
        watched.add(code)

    def inspect(group):
        if group is None:
            raise ValueError("请选择一个有效阵营。")
        for code in group.members:
            watch(code)
        # Ensure a newcomer cannot change the approved blast radius between preview and execution.
        conditions.append("NOT = { any_country = { exists = yes is_in_faction_with = " + group.leader +
                          " NOT = { OR = { " + " ".join(f"tag = {member}" for member in group.members) + " } } } }")

    def require_option(setting, explanation):
        if not setting:
            raise ValueError(explanation)

    def require_departure(codes):
        codes = tuple(codes)
        if snapshot.player in codes:
            require_option(options.free_exit, "请先启用「允许自由退出阵营」。")
        wartime = sorted(code for code in codes if snapshot.countries[code].war)
        if wartime:
            require_option(options.wartime_exit, "以下国家正在交战。请先启用「允许战争期间退出阵营」：" +
                           "、".join(wartime))
            warnings.append("战时退出涉及 " + "、".join(wartime) + "。现有战争仍由游戏维持。")

    def allow_entry(code, group_members):
        if code == snapshot.player:
            require_option(options.free_join, "请先启用「允许自由加入阵营」。")
        # This is evaluated against live diplomacy on the same engine tick as the mutation.
        for member in group_members:
            if member != code:
                conditions.append(scope(code, f"NOT = {{ has_war_with = {member} }}"))

    def change(code, effect):
        watch(code)
        mutations.append(scope(code, effect))

    def prepare_departure(code, group):
        if group.locked:
            change(code, "set_country_flag = { flag = hfm_ordered_departure days = 1 }")

    if kind == "create":
        require_option(options.free_create, "请先启用「允许自由创建阵营」。")
        if not country or current:
            raise ValueError("请选择一个未加入任何阵营的创建国。")
        display = name(operation.title)
        change(country, f"create_faction = {name_token(display)}")
        expected[country] = Faction(country, display, (country,))
    elif kind == "rename":
        if country and (current is None or current.leader != leader):
            raise ValueError("所选国家已不属于待更名阵营，请刷新后重新选择。")
        inspect(target)
        display = name(operation.title)
        original_name = target.name
        if display == original_name:
            raise ValueError("阵营已经使用这个名称。")
        description = f"阵营更名 · {original_name} → {display} · 领导国 {leader}"
        change(leader, f"set_faction_name = {name_token(display)}")
        expected[leader] = replace(target, name=display)
    elif kind == "lead":
        inspect(target)
        if country not in target.members or country == leader:
            raise ValueError("新领导国必须是该阵营另一名现有成员。")
        change(country, "set_faction_leader = yes")
        if target.locked:
            mutations.append(branch(scope(country, "is_faction_leader = yes"),
                                    scope(leader, "clr_country_flag = hfm_ai_lock") +
                                    " " + scope(country, "set_country_flag = hfm_ai_lock")))
        expected.update({leader: None, country: replace(target, leader=country)})
        warnings.append("领导权由 " + leader + " 移交给 " + country + "。这可能影响阵营规则、目标和其他 Mod 事件。")
    elif kind in {"add", "join", "transfer"}:
        if not country:
            raise ValueError("请选择要加入或转移的国家。")
        inspect(target)
        if current == target or (current and kind != "transfer"):
            raise ValueError("该国已加入阵营。跨阵营操作请使用「转移国家」。")
        if kind == "transfer":
            if not current or current.leader == country:
                raise ValueError("转移需要非领导国的现有成员。请先移交阵营领导权。")
            inspect(current)
            require_departure((country,))
            prepare_departure(country, current)
            change(country, "leave_faction = yes")
            expected[current.leader] = replace(current, members=tuple(tag for tag in current.members if tag != country))
            warnings.append(f"{country} 将先离开 {current.name}，再加入 {target.name}。")
        allow_entry(country, target.members)
        watch(country)
        addition = scope(leader, f"add_to_faction = {tag(country)}")
        mutations.append(branch(scope(country, "is_in_faction = no"), addition) if kind == "transfer" else addition)
        expected[leader] = replace(target, members=tuple(sorted((*target.members, country))))
    elif kind in {"remove", "leave"}:
        if kind == "leave":
            target = current
            leader = target.leader if target else ""
        inspect(target)
        if country not in target.members or country == leader:
            raise ValueError("请选择非领导国的实际成员。阵营领导国须先移交领导权。")
        require_departure((country,))
        watch(country)
        prepare_departure(country, target)
        if kind == "leave":
            change(country, "leave_faction = yes")
        else:
            change(leader, f"remove_from_faction = {tag(country)}")
            warnings.append("游戏可能为被移除国施加短期外交限制。")
        expected[leader] = replace(target, members=tuple(code for code in target.members if code != country))
    elif kind == "dissolve":
        inspect(target)
        require_departure(target.members)
        if target.locked:
            change(leader, "clr_country_flag = hfm_ai_lock")
        change(leader, "dismantle_faction = yes")
        if target.locked:
            mutations.append(branch(scope(leader, "is_faction_leader = yes"),
                                    scope(leader, "set_country_flag = hfm_ai_lock")))
        expected[leader] = None
        warnings.append("以下成员会失去阵营关系：" + "、".join(target.members))
    elif kind == "lock":
        inspect(target)
        require_option(snapshot.bridge, "本局尚未加载阵营规则子 Mod。")
        if type(operation.enabled) is not bool:
            raise ValueError("请选择启用或关闭 AI 退出限制。")
        if target.locked == operation.enabled:
            raise ValueError("AI 退出限制已处于该状态。")
        change(leader, ("set" if operation.enabled else "clr") + "_country_flag = hfm_ai_lock")
        expected[leader] = replace(target, locked=operation.enabled)
    elif kind == "preset":
        display = name(operation.title)
        chosen = tuple(sorted(set(operation.members) | {tag(country)}))
        if any(code not in snapshot.countries for code in chosen):
            raise ValueError("预设包含本局不存在的国家。")
        if current and country != current.leader:
            raise ValueError("预设领导国必须未入盟，或已是当前阵营的领导国。")
        old = current.members if current else ()
        if current:
            inspect(current)
        else:
            require_option(options.free_create, "请先启用「允许自由创建阵营」。")
        additions = set(chosen) - set(old)
        removals = set(old) - set(chosen)
        require_departure(removals)
        if any(code in snapshot.membership for code in additions):
            raise ValueError("有预设成员已在其他阵营。请先核对并转移。")
        for code in sorted(additions):
            if code != country:
                allow_entry(code, chosen)
            watch(code)
        for code in sorted(removals):
            prepare_departure(code, current)
            change(country, f"remove_from_faction = {tag(code)}")
        effect = "set_faction_name" if current else "create_faction"
        if not current or current.name != display:
            change(country, f"{effect} = {name_token(display)}")
        for code in sorted(additions - {country}):
            change(country, f"add_to_faction = {tag(code)}")
        locked = bool(current and current.locked)
        if operation.enabled is not None and operation.enabled != locked:
            require_option(snapshot.bridge, "该预设包含规则变更。请先加载阵营规则子 Mod。")
            change(country, ("set" if operation.enabled else "clr") + "_country_flag = hfm_ai_lock")
            locked = operation.enabled
        expected[country] = Faction(country, display, chosen, locked)
        if removals:
            warnings.append("将移除 " + "、".join(sorted(removals)) + "。")
    if not mutations:
        raise ValueError("游戏已经符合该预设。")
    if any(snapshot.countries[code].war for code in watched) and not any("战时" in text for text in warnings):
        warnings.append("涉及正在交战的国家。游戏将检查敌对关系，操作不下达停战或参战命令。")
    return Plan(branch(" ".join(conditions), " ".join(mutations), "log = HFM_GUARD_REJECTED"),
                "\n".join([description, *warnings]), expected, tuple(sorted(watched)),
                {code: snapshot.countries[code].war for code in sorted(watched)}, original_name)
