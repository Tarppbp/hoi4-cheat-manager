"""Preset metadata, hotkeys, configuration and execution planning."""

from dataclasses import dataclass, field, replace
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import tempfile
import time
from unicodedata import normalize

from .i18n import DEFAULT_LANGUAGE, LANGUAGES, translate


ONCE, ADJUST, SWITCH, TARGET = "一次性", "补给", "持续开关", "需要目标"
KINDS = (ONCE, ADJUST, SWITCH, TARGET)
DEFAULT_KEYS = {"show": "F6"}
UI_SCALES = (100, 125, 150)
DEFAULT_SCALE = 125
DEFAULT_FUEL = 100_000
MAX_SUPPLY_AMOUNT = 999_999_999
FOCUS = ("Focus.AutoComplete", "Focus.NoChecks", "Focus.IgnorePrerequisites")
BOOLEAN_VARS = {key.casefold(): key for key in (*FOCUS, "Agency.AutoComplete", "Agency.InstantSlotUnlock",
                 "Decision.NoChecks", "IntelNetwork.Instant", "Operation.Instant")}
NATIVE_SWITCHES = frozenset({"allowtraits", "nocb", "yesman", "tp", "ic", "it", "instant_wargoal", "roic",
                             "instantshiprefit", "easy_decisions", "tdebug", "bisc", "sp_instant"})
DEDICATED_CODES = frozenset({"setowner", "setcontroller", "finish_decision", "add_ideas", "remove_ideas",
                              "whitepeace", "wp", "debug_force_capitulate", "dfc"})


@dataclass(frozen=True)
class Spec:
    name: str
    kind: str
    label: str
    risk: str = ""
    aliases: tuple[str, ...] = ()


PRESETS = (
    Spec("research all", ONCE, "解锁常规科技", "解锁后无法撤销"),
    Spec("allowtraits", SWITCH, "放宽将领特质限制", "已分配特质不会撤销"),
    Spec("manpower", ADJUST, "增加人力", "累计生效"),
    Spec("nocb", SWITCH, "解除外交条件", "可能影响 AI；已执行外交行动不会撤销", ("allowdiplo", "adiplo")),
    Spec("yesman", SWITCH, "AI 同意外交请求", "直接影响 AI；已执行外交行动不会撤销", ("ai_accept",)),
    Spec("tp", SWITCH, "鼠标瞬间移动", "在游戏选择部队，再用鼠标指定目的地；也可填省份 ID", ("teleport",)),
    Spec("ic", SWITCH, "瞬间建造", "可能同时影响 AI；已完工项目不会撤销", ("instantconstruction",)),
    Spec("it", SWITCH, "瞬间训练", "AI 影响范围待实测；已完工项目不会撤销", ("instanttraining",)),
    Spec("ff", SWITCH, "放宽并加速国策", "可能同时影响 AI；已完成国策不会撤销", ("freefocuses",)),
    Spec("instant_wargoal", SWITCH, "瞬间取得战争目标", "AI 影响范围待实测；已取得目标不会撤销"),
    Spec("roic", SWITCH, "点击科技即研究", "已研究科技不会撤销", ("research_on_icon_click",)),
    Spec("cp 9999", ADJUST, "增加指挥点数", "仍受游戏上限约束"),
    Spec("st 9999", ADJUST, "增加稳定度", "仍受游戏上限约束", ("add_stability",)),
    Spec("ws 9999", ADJUST, "增加战争支持度", "仍受游戏上限约束", ("add_war_support",)),
    Spec("pp 9999", ADJUST, "增加政治点数", "累计生效", ("political_power",)),
    Spec("gain_xp 10000", TARGET, "增加当前将领经验", "需有效陆军将领；已增加经验不会撤销"),
    Spec("ale 999999", ADJUST, "增加最新型号装备", "累计生效；仅取得当前可用装备", ("add_latest_equipment",)),
    Spec("xp 9999", ADJUST, "增加陆海空军经验", "仍受游戏上限约束"),
    Spec("sp_research_all", ONCE, "解锁特别项目", "解锁后无法撤销，可能创建科学家", ("sp_ra",)),
)
SUPPLY_PRESETS = (
    Spec(f"fuel {DEFAULT_FUEL}", ADJUST, "补充燃油", "受燃油库容量限制", ("army_juice",)),
    Spec("ae", ADJUST, "补充指定装备", "累计生效，填写数量和装备型号 ID", ("add_equipment",)),
)
RECOMMENDED_PRESETS = (
    Spec("instantshiprefit", SWITCH, "瞬间改装军舰", "已改装的军舰不会恢复原配置", ("isr",)),
    Spec("mastery 100", ONCE, "增加学说熟练度"),
    Spec("sp_breakthrough 5", ONCE, "增加特别项目突破点", aliases=("sp_br",)),
    Spec("sp_instant", SWITCH, "每日结算完成已启动的特别项目", "跳过原型迭代及其奖励"),
    Spec("easy_decisions", SWITCH, "简化决议费用与计时", "可能同时影响 AI", ("ezd",)),
    Spec("instant_prepare", ONCE, "立即完成海军登陆准备"),
    Spec("bisc", SWITCH, "忽略海军登陆制海权检查", "可能同时影响 AI", ("bypass_invasion_superiority_check",)),
    Spec("tdebug", SWITCH, "显示地图调试信息与 ID", aliases=("provtooltipdebug",)),
)
SPECS = {alias: spec for spec in (*PRESETS, *SUPPLY_PRESETS, *RECOMMENDED_PRESETS)
         for alias in (spec.name.split()[0], *spec.aliases)}
SPECS.update({name: Spec(display, SWITCH, "布尔开关", "已发生的效果不会撤销",
                         ("fa",) if display == FOCUS[0] else ())
              for name, display in BOOLEAN_VARS.items()})
SPECS["fa"] = SPECS[FOCUS[0].casefold()]
BLOCKED = frozenset({"run", "quit", "exit", "restart", "resign", "reload", "save", "savegame",
                     "savecheck", "ironman", "tag", "observe", "debug", "debug_mode", "helplog"})
MODIFIERS = {"CTRL": 1, "ALT": 2, "SHIFT": 4, "WIN": 8}
KEYS = {f"F{index}": 0x6F + index for index in range(1, 25)}
KEYS.update({chr(key): key for key in (*range(48, 58), *range(65, 91))})
KEYS.update({"INSERT": 0x2D, "DELETE": 0x2E, "HOME": 0x24, "END": 0x23, "PAGEUP": 0x21, "PAGEDOWN": 0x22,
             "LEFT": 0x25, "UP": 0x26, "RIGHT": 0x27, "DOWN": 0x28, "PAUSE": 0x13})
DATA = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "HOI4CheatManager"
DEFAULT_PROFILE = "默认方案"


def parse_hotkey(value):
    parts = [part.strip().upper() for part in value.split("+")]
    modifiers = parts[:-1]
    key = parts[-1]
    if (key not in KEYS or any(mod not in MODIFIERS for mod in modifiers)
            or len(set(modifiers)) != len(modifiers)):
        raise ValueError(f"无效快捷键 {value!r}，示例 Ctrl+Shift+F6。")
    return sum(MODIFIERS[mod] for mod in modifiers), KEYS[key]


def load_hotkeys(hotkeys):
    value = hotkeys.get("show") if isinstance(hotkeys, dict) else None
    if isinstance(value, str):
        try:
            parse_hotkey(value)
        except ValueError:
            pass
        else:
            return {"show": value.strip()}
    return DEFAULT_KEYS.copy()


@dataclass(frozen=True)
class Entry:
    command: str
    kind: str
    checked: bool = True

    @property
    def code(self):
        return self.command.split()[0].casefold()

    @property
    def canonical(self):
        spec = SPECS.get(self.code)
        return spec.name.split()[0].casefold() if spec else self.code

    @property
    @lru_cache(maxsize=2048)
    def identity(self):
        return self.canonical, self.params.casefold()

    @property
    def params(self):
        return self.command.split(maxsplit=1)[1] if " " in self.command else ""


def entry(command, kind, checked=True):
    command = command.strip()
    if (not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*(?: [ -~]+)?", command)
            or len(command) > 180 or any(char in command for char in ";|\\\"")):
        raise ValueError("请填写一条英文控制台命令。参数可用空格分隔。")
    code = command.split()[0].casefold()
    if code in BLOCKED or code.startswith(("load", "save", "write", "dump", "reload", "export")):
        raise ValueError("此入口只执行作弊指令。请在游戏中管理存档和会话。")
    spec = SPECS.get(code)
    if kind not in KINDS or type(checked) is not bool:
        raise ValueError("指令分类或勾选状态无效。")
    actual_kind = spec.kind if spec else kind
    if spec and spec.name == "tp" and len(command.split()) > 1:
        actual_kind = TARGET
    return Entry(" ".join(command.split()), actual_kind, checked)


def supply_quantity(value):
    value = str(value).strip()
    if not re.fullmatch(r"[1-9][0-9]{0,8}", value):
        raise ValueError(f"数量须为 1 到 {MAX_SUPPLY_AMOUNT:,} 的整数。")
    return int(value)


@dataclass
class Config:
    entries: list[Entry]
    hotkeys: dict[str, str]
    console_key: str = "反引号 / ~"
    dark: bool = True
    profile: str = DEFAULT_PROFILE
    profiles: dict[str, list[Entry]] = field(default_factory=dict)
    ui_scale: int = DEFAULT_SCALE
    fuel_amount: int = DEFAULT_FUEL
    language: str = DEFAULT_LANGUAGE

    @property
    def profile_names(self):
        names = {self.profile, *self.profiles} - {DEFAULT_PROFILE}
        return (DEFAULT_PROFILE, *sorted(names, key=str.casefold))

    def choose_profile(self, name):
        if name == self.profile:
            return self
        stored = self.profiles.copy()
        entries = stored.pop(name)
        stored[self.profile] = self.entries.copy()
        return replace(self, profile=name, profiles=stored, entries=entries.copy())

    def copy_profile(self, name):
        name = clean_profile_name(name)
        if name.casefold() in {key.casefold() for key in self.profile_names}:
            raise ValueError("方案名称已存在。")
        stored = {**self.profiles, self.profile: self.entries.copy()}
        return replace(self, profile=name, profiles=stored, entries=self.entries.copy())

    def delete_profile(self):
        if self.profile == DEFAULT_PROFILE:
            raise ValueError("默认方案可编辑。请选择一个自定义方案来删除。")
        selected = self.choose_profile(DEFAULT_PROFILE)
        del selected.profiles[self.profile]
        return selected


def clean_profile_name(value):
    if not isinstance(value, str):
        raise ValueError("方案名称无效。")
    value = value.strip()
    if not value or len(value) > 40 or not value.isprintable():
        raise ValueError("请输入 1 至 40 个可见字符作为方案名称。")
    return value


# Search synonyms never become executable aliases.
SEARCH_TERMS = {
    "tp": "瞬移 传送 军队瞬间移动",
    "nocb": "解除外交限制 无限制外交 自由宣战",
    "yesman": "同意外交 外交全同意",
    "ic": "瞬间制造 秒建 快速建造",
    "it": "秒训 快速训练",
}


@lru_cache(maxsize=2048)
def _search_text(command, kind, language):
    spec = SPECS.get(command.split()[0].casefold())
    labels = (spec.label, spec.name, *spec.aliases) if spec else ("自定义",)
    fields = (command, kind, *labels)
    if language != DEFAULT_LANGUAGE:
        fields += tuple(translate(field, language) for field in fields)
    if spec and spec.name in SEARCH_TERMS:
        fields += (SEARCH_TERMS[spec.name],)
    return normalize("NFKC", " ".join(fields)).casefold()


def filtered_entries(entries, query, kind=None, checked_only=False, language=DEFAULT_LANGUAGE):
    terms = normalize("NFKC", query).casefold().split()
    for index, item in enumerate(entries):
        if (kind and item.kind != kind) or (checked_only and not item.checked):
            continue
        if terms:
            text = _search_text(item.command, item.kind, language)
            if terms[0] not in text or (len(terms) > 1 and not all(term in text for term in terms[1:])):
                continue
        yield index, item


CONSOLE_KEYS = {"反引号 / ~": (0, 0xC0), "Shift+2": (4, 0x32), "Shift+3": (4, 0x33)}


def defaults():
    return Config([entry(spec.name, spec.kind) for spec in PRESETS], DEFAULT_KEYS.copy())


def load_config(path):
    if not path.exists():
        return defaults()
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["schema"] != 1:
        raise ValueError("此版本无法读取该配置格式。")
    def decode_entries(rows):
        return [entry(item["command"], item["kind"], item["checked"]) for item in rows]

    loaded = decode_entries(data["entries"])
    hotkeys = load_hotkeys(data.get("hotkeys"))
    if data["console_key"] not in CONSOLE_KEYS or type(data["dark"]) is not bool:
        raise ValueError("界面或控制台按键配置无效。")
    active = clean_profile_name(data.get("profile", DEFAULT_PROFILE))
    profiles = data.get("profiles", {})
    if not isinstance(profiles, dict):
        raise ValueError("方案列表配置无效。")
    names = [active, *(clean_profile_name(key) for key in profiles)]
    if (DEFAULT_PROFILE not in names or len(set(key.casefold() for key in names)) != len(names)
            or any(key != clean_profile_name(key) for key in profiles)):
        raise ValueError("方案名称重复或缺少默认方案。")
    stored = {key: decode_entries(rows) for key, rows in profiles.items()}
    scale = data.get("ui_scale", DEFAULT_SCALE)
    if type(scale) is not int or scale not in UI_SCALES:
        scale = DEFAULT_SCALE
    try:
        fuel = supply_quantity(data.get("fuel_amount", DEFAULT_FUEL))
    except ValueError:
        fuel = DEFAULT_FUEL
    language = data.get("language", DEFAULT_LANGUAGE)
    if not isinstance(language, str) or language not in LANGUAGES:
        language = DEFAULT_LANGUAGE
    return Config(loaded, hotkeys, data["console_key"], data["dark"], active, stored, scale, fuel, language)


def atomic_json(path, data):
    content = json.dumps(data, ensure_ascii=False, indent=2)
    path.parent.mkdir(parents=True, exist_ok=True)
    output = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    temp = Path(output.name)
    try:
        with output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        # On Windows a reader may briefly hold the destination without delete sharing.
        for delay in (0.008, 0.016, 0.032):
            try:
                os.replace(temp, path)
                return
            except PermissionError:
                time.sleep(delay)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def save_config(path, config):
    # Entry is immutable and only holds strings and booleans. Avoid recursively
    # copying every inactive profile when one checkbox changes.
    data = {"schema": 1, **vars(config)}
    data["entries"] = [vars(item) for item in config.entries]
    data["profiles"] = {key: [vars(item) for item in rows] for key, rows in config.profiles.items()}
    atomic_json(path, data)


def focus_keys(item):
    if item.canonical == "ff":
        return FOCUS
    name = BOOLEAN_VARS.get(item.canonical)
    return (name,) if name else ()


def execution_plan(entries, action, managed):
    selected = [item for item in entries if item.checked]
    if action == "refill":
        selected = [item for item in selected if item.kind == ADJUST]
    elif action == "leader":
        selected = [item for item in selected if item.canonical == "gain_xp"]
        selected = selected[:1]
    elif action == "off":
        selected = [item for item in selected if item.kind == SWITCH]
        selected.extend(entry(name, SWITCH) for name in sorted(managed))

    def priority(item):
        if item.canonical in {"research", "sp_research_all"}:
            return 0
        if item.canonical == "ale":
            return 2
        if item.canonical == "tp" and item.kind == SWITCH:
            return 3
        return 1

    plan, seen = [], set()
    for item in sorted(selected, key=priority):
        identity = item.identity
        if identity in seen:
            continue
        seen.add(identity)
        plan.append(item)
    return plan
