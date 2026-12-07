"""Validated country edits and the optional local country-name mod."""

from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

from .factions import Country, name, scope, tag


NAME_MOD = "hcm_country_names"
MOD_TITLE = "HOI4 Cheat Manager Country Names"
TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
DELTA = re.compile(r"[+-]?[0-9]{1,6}\Z")
MAX_DELTA = 999999


@dataclass(frozen=True)
class CountryEdit:
    before: Country
    government: str = ""
    autonomy_delta: int = 0
    display_name: str = ""


@dataclass(frozen=True)
class NameAsset:
    key: str
    path: Path
    enabled: bool


def catalog(game, profile):
    # Import locally because the existing military catalog uses FactionSession.
    from .forces import active_layers, definition_blocks
    from .civil_war import CivilWarIdeology
    from .supply import localized_equipment
    from worldgen.catalog import effective_files
    from worldgen.pdx import Block, load

    env, ids = active_layers(Path(game), profile)
    parties = dict(definition_blocks(env, ids, "common/ideologies", "ideologies"))
    types = {}
    for key, definition in parties.items():
        styles = definition.get("types")
        types[key] = sorted({row.key for row in styles.entries if TOKEN.fullmatch(row.key) and
                             isinstance(row.value, Block)}) if isinstance(styles, Block) else []
    levels = {value for _, path in effective_files(env, ids, "common/autonomous_states")
              for state in load(path).all("autonomy_state") if isinstance(state.value, Block)
              for value in [state.value.get("id")]
              if isinstance(value, str) and TOKEN.fullmatch(value)}
    ideology_keys = set(parties) | {style for styles in types.values() for style in styles}
    labels, _ = localized_equipment(env, ids, ideology_keys | levels)
    english, _ = localized_equipment(env, ids, ideology_keys, "english")
    choices = tuple(CivilWarIdeology(key, style, labels.get(key, key), labels.get(style, style),
                                     english.get(key, key), english.get(style, style))
                    for key in sorted(parties) for style in ("", *types[key]))
    return ({code: labels.get(code, code) for code in sorted(parties)},
            {code: labels.get(code, code) for code in sorted(levels)}, choices)


def autonomy_delta(text):
    text = str(text).strip()
    if not DELTA.fullmatch(text) or int(text) == 0:
        raise ValueError("请输入非零整数，可用 +200 或 -100 这样的格式。")
    return int(text)


def checked_edit(edit, actual, governments):
    if actual is None or actual.tag != edit.before.tag:
        raise ValueError("目标国家已不存在，请刷新列表。")
    if not (edit.government or edit.autonomy_delta or edit.display_name):
        raise ValueError("请填写要修改的项目。")
    if edit.government and (edit.government not in governments or not TOKEN.fullmatch(edit.government)):
        raise ValueError("所选意识形态不属于本机当前启用的游戏与模组。")
    if edit.government and (not TOKEN.fullmatch(actual.government) or actual.elections is None):
        raise ValueError("还没有读到该国的政体和选举设置，请先刷新。")
    if edit.government and (actual.government, actual.elections) != (edit.before.government, edit.before.elections):
        raise ValueError("该国政体或选举设置已变化，请核对后重试。")
    if edit.autonomy_delta:
        if type(edit.autonomy_delta) is not int or abs(edit.autonomy_delta) > MAX_DELTA:
            raise ValueError("自治点数变更超出受支持的数值范围。")
        if not actual.subject or not actual.overlord or actual.autonomy is None or not TOKEN.fullmatch(actual.autonomy_level):
            raise ValueError("仅已确认宗主国和自治资料的附属国可以调整点数。")
        if (actual.overlord, actual.autonomy_level) != (edit.before.overlord, edit.before.autonomy_level):
            raise ValueError("宗主国或自治等级已变化，请重新确认。")
        if ((edit.autonomy_delta > 0 and actual.autonomy >= Decimal(1))
                or (edit.autonomy_delta < 0 and actual.autonomy <= Decimal(0))):
            raise ValueError("自治进度已在相应边界。")
    if edit.display_name and (name(edit.display_name) != edit.display_name or actual.name != edit.before.name):
        raise ValueError("国名已变化或输入无效，请刷新后复核。")
    return edit


def editing_effect(edit, actual, name_key, accepted, rejected):
    conditions = ["exists = yes", "is_ironman = no"]
    effects = []
    if edit.government and edit.government != actual.government:
        elections = "yes" if actual.elections else "no"
        conditions.extend((f"has_government = {actual.government}", f"has_elections = {elections}"))
        effects.append(f"set_politics = {{ ruling_party = {edit.government} elections_allowed = {elections} }}")
    if edit.autonomy_delta:
        conditions.extend(("is_subject = yes", f"is_subject_of = {tag(actual.overlord)}"))
        conditions.append(f"has_autonomy_state = {actual.autonomy_level}")
        effects.insert(0, f"add_autonomy_score = {{ value = {edit.autonomy_delta} }}")
    if name_key:
        if not TOKEN.fullmatch(name_key):
            raise ValueError("生成的国名标识无效。")
        effects.append(f"set_cosmetic_tag = {name_key}")
    if not effects:
        return ""
    return scope(actual.tag, "if = { limit = { " + " ".join(conditions) + " } " +
                 " ".join(effects) + f" {accepted} }} else = {{ {rejected} }}")


def local_name_key(country, title):
    return f"HCM_NAME_{tag(country)}_{sha256(name(title).encode('utf-8')).hexdigest()[:16]}"


def write_name_mod(profile, country, title, ideologies=()):
    profile = profile.resolve()
    key = local_name_key(country, title)
    folder = profile / "mod" / NAME_MOD
    external = profile / "mod" / f"{NAME_MOD}.mod"
    descriptor = 'name="' + MOD_TITLE + '"\nsupported_version="1.20.*"\n'
    public = descriptor + "path=" + json.dumps(folder.as_posix(), ensure_ascii=False) + "\n"
    loc = {}
    for lang, directory in (("simp_chinese", "simp_chinese"), ("english", "english")):
        path = folder / "localisation" / directory / f"{key}_l_{lang}.yml"
        payload = [f"l_{lang}:"]
        for group in ("", *(f"_{item}" for item in ideologies if TOKEN.fullmatch(item))):
            for suffix in ("", "_DEF", "_ADJ"):
                payload.append(f" {key}{group}{suffix}:0 " + json.dumps(title, ensure_ascii=False))
        loc[path] = ("\n".join(payload) + "\n").encode("utf-8-sig")
    files = {external: public.encode(), folder / "descriptor.mod": descriptor.encode(), **loc}
    for target, content in files.items():
        if target.resolve() != target or (target.exists() and target.read_bytes() != content):
            raise ValueError(f"本地国名 Mod 的目标路径或同名文件有冲突：{target.name}。")
    for target, content in files.items():
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with target.open("xb") as output:
                    output.write(content)
            except FileExistsError:
                if target.read_bytes() != content:
                    raise ValueError(f"已有不同的国名下发文件：{target.name}。") from None
    try:
        config = json.loads((profile / "dlc_load.json").read_text("utf-8-sig"))
        enabled = any((profile / relative).resolve() == external for relative in config.get("enabled_mods", []))
    except (OSError, ValueError, TypeError):
        enabled = False
    return NameAsset(key, max(loc, key=lambda target: target.stat().st_mtime_ns), enabled)


def verify_country(edit, before, after, name_applied):
    if after is None:
        return "回读时找不到目标国家。"
    notes = []
    if edit.government:
        success = after.government == edit.government and after.elections == before.elections
        notes.append("已确认政体 " + after.government if success else "未确认政体与选举设置")
    if edit.autonomy_delta:
        if before.overlord != after.overlord or before.autonomy_level != after.autonomy_level:
            notes.append("宗主国或自治等级发生变化，请在游戏核对")
        elif after.autonomy is not None and ((after.autonomy - before.autonomy) * edit.autonomy_delta > 0):
            notes.append(f"已确认自治比例 {before.autonomy:.1%} → {after.autonomy:.1%}")
        else:
            notes.append("暂未核实自治比例变化，可能达到当前等级边界或等待游戏刷新")
    if name_applied:
        notes.append(f"已确认国名 {after.name}" if after.name == edit.display_name else f"游戏返回国名 {after.name}，请核对")
    if before.war != after.war:
        notes.append("交战标志已变化，请在游戏核对")
    return " · ".join(notes)
