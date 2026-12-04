"""Index the active game data and report overlapping mod files."""

from collections import defaultdict
import csv
from pathlib import Path

from .environment import RT56_CN
from .pdx import Block, DATE, load

FILE_GROUPS = {
    "states": "history/states", "countries": "history/countries", "oob": "history/units",
    "tags": "common/country_tags", "ideologies": "common/ideologies",
    "categories": "common/state_category", "buildings": "common/buildings",
    "resources": "common/resources", "technologies": "common/technologies",
    "equipment": "common/units/equipment", "upgrades": "common/units/equipment/upgrades", "ideas": "common/ideas",
    "focuses": "common/national_focus", "characters": "common/characters",
    "autonomy": "common/autonomous_states", "wargoals": "common/wargoals",
    "bookmarks": "common/bookmarks", "opinion_modifiers": "common/opinion_modifiers",
}


def mods_for(env, ids):
    if len(set(ids)) != len(ids):
        raise ValueError("播放列表含重复 MOD。")
    for modid in ids:
        if modid not in env["mods"]:
            raise ValueError(f"本机没有 Workshop MOD {modid}。")
    return [env["mods"][modid] for modid in ids]


def effective_files(env, ids, directory, pattern="*.txt"):
    result = {}
    directory_key = directory.casefold()
    layers = [(Path(env["game"]), ())]
    layers += [(Path(mod["path"]), mod["replace_path"]) for mod in mods_for(env, ids)]
    for root, replacements in layers:
        for prefix in (entry.replace("\\", "/").strip("/").casefold() for entry in replacements):
            if directory_key == prefix or directory_key.startswith(prefix + "/"):
                result.clear()
            else:
                for key in tuple(result):
                    if key.startswith(prefix + "/"):
                        del result[key]
        for path in sorted((root / directory).rglob(pattern)):
            if path.is_file():
                label = path.relative_to(root).as_posix()
                result[label.casefold()] = (label, path)
    return [result[key] for key in sorted(result)]


def group(root, name):
    block = root.get(name)
    return block if isinstance(block, Block) else Block([], [], 0)


def integers(block):
    return {entry.key: int(entry.value) for entry in block.entries
            if isinstance(entry.value, str) and entry.value.isdecimal()}


def overlaps(env, ids):
    table = defaultdict(list)
    names = {}
    replacement = {}
    for mod in mods_for(env, ids):
        replacement[mod["id"]] = mod["replace_path"]
        root = Path(mod["path"])
        for folder in ("history", "map", "common", "events", "interface", "localisation"):
            for file in (root / folder).rglob("*"):
                if file.is_file():
                    relative = file.relative_to(root).as_posix()
                    table[relative.casefold()].append(mod["id"])
                    names[relative.casefold()] = relative
    exact = [{"path": names[key], "mods_in_order": mods} for key, mods in sorted(table.items())
             if len(set(mods)) > 1]
    return {"mod_ids": ids, "replace_path": replacement, "exact_path_overlaps": exact,
            "overlaps_by_folder": dict(sorted(count_folders(exact).items()))}


def count_folders(overlaps):
    counts = defaultdict(int)
    for entry in overlaps:
        parts = entry["path"].split("/")
        folder = "/".join(parts[:2]) if len(parts) > 2 else parts[0]
        counts[folder] += 1
    return counts


def catalog(env, ids=None):
    ids = ids if ids is not None else [RT56_CN]
    mods = mods_for(env, ids)
    data = {"game": env["game"], "game_version": env["version"], "build_id": env["build_id"],
            "mods": mods, "warnings": [], "file_counts": {}}
    parsed = {}
    for kind, directory in FILE_GROUPS.items():
        files = effective_files(env, ids, directory)
        data["file_counts"][kind] = len(files)
        items = []
        for label, path in files:
            try:
                items.append((label, path, load(path)))
            except ValueError as error:
                data["warnings"].append(str(error))
        parsed[kind] = items
    tags = {}
    for _, _, root in parsed["tags"]:
        tags.update({entry.key: entry.value for entry in root.entries
                     if len(entry.key) == 3 and isinstance(entry.value, str)})
    data["tags"] = tags
    data["countries"] = {}
    for label, path, root in parsed["countries"]:
        tag = path.stem.split(" ", 1)[0]
        if tag in tags:
            record = {"file": label, "source": str(path), "capital": root.get("capital"),
                      "oob": sorted({entry.value for entry in root.walk()
                                     if entry.key in {"oob", "set_oob", "set_naval_oob", "set_air_oob"}
                                     and isinstance(entry.value, str)})}
            if tag in data["countries"]:
                data["warnings"].append(f"duplicate country history for {tag}: {label}")
            data["countries"][tag] = record
    data["states"] = {}
    data["ambiguous_states"] = []
    for label, path, root in parsed["states"]:
        state = group(root, "state")
        id_ = state.get("id")
        if not isinstance(id_, str) or not id_.isdecimal():
            data["warnings"].append(f"state ID absent in {label}")
            continue
        history = group(state, "history")
        if id_ in data["states"]:
            data["ambiguous_states"].append(id_)
            data["warnings"].append(f"duplicate state ID {id_}: {label}")
        data["states"][id_] = {
            "file": label, "source": str(path), "name": state.get("name"), "owner": history.get("owner"),
            "dated_history": [entry.key for entry in history.entries if DATE.fullmatch(entry.key)],
            "population": state.get("manpower"), "category": state.get("state_category"),
            "provinces": [int(p) for p in group(state, "provinces").atoms if isinstance(p, str) and p.isdecimal()],
            "cores": [entry.value for entry in history.all("add_core_of")],
            "claims": [entry.value for entry in history.all("add_claim_by")],
            "buildings": integers(group(history, "buildings")), "resources": integers(group(state, "resources")),
        }
    data["provinces"] = {}
    definitions = effective_files(env, ids, "map", "definition.csv")
    if definitions:
        _, source = definitions[0]
        with source.open(encoding="utf-8-sig", errors="replace", newline="") as file:
            for row in csv.reader(file, delimiter=";"):
                if len(row) >= 7 and row[0].isdecimal():
                    data["provinces"][row[0]] = {"kind": row[4], "coast": row[5].lower() == "true"}
    for kind, key in (("ideologies", "ideologies"), ("resources", "resources"),
                      ("technologies", "technologies"), ("equipment", "equipments"),
                      ("characters", "characters")):
        data[kind] = sorted({item.key for _, _, root in parsed[kind] for item in group(root, key).entries
                             if isinstance(item.value, Block)})
    for kind, key in (("categories", "state_categories"), ("autonomy", "autonomy_state"),
                      ("wargoals", "wargoal_types"), ("opinion_modifiers", "opinion_modifiers")):
        data[kind] = sorted({item.key for _, _, root in parsed[kind]
                             for item in group(root, key).entries if isinstance(item.value, Block)})
        if kind == "autonomy":
            data[kind] = sorted({node.get("id") for _, _, root in parsed[kind]
                                 for entry in root.all(key) if isinstance((node := entry.value), Block) and node.get("id")})
    data["buildings"] = {}
    for _, _, root in parsed["buildings"]:
        for entry in group(root, "buildings").entries:
            if isinstance(entry.value, Block):
                limits = group(entry.value, "level_cap")
                data["buildings"][entry.key] = {
                    "province_max": limits.get("province_max"), "state_max": limits.get("state_max"),
                    "coastal": entry.value.get("only_coastal") == "yes",
                    "shared": limits.get("shares_slots") == "yes",
                }
    data["ideas"] = sorted({definition.key for _, _, root in parsed["ideas"]
                            for category in group(root, "ideas").entries if isinstance(category.value, Block)
                            for definition in category.value.entries if isinstance(definition.value, Block)})
    data["upgrades"] = {
        entry.key: {"cap": entry.value.get("max_level"), "source": str(path)}
        for _, path, root in parsed["upgrades"] for entry in root.walk()
        if isinstance(entry.value, Block) and entry.value.get("max_level") is not None
    }
    data["focuses"] = sorted({focus.get("id") for _, _, root in parsed["focuses"] for entry in root.walk()
                              if entry.key in {"focus", "shared_focus"} and isinstance((focus := entry.value), Block)
                              and focus.get("id")})
    data["oob"] = sorted(path.stem for _, path, _ in parsed["oob"])
    data["bookmarks"] = [
        {"name": entry.value.get("name"), "date": entry.value.get("date"), "file": label, "source": str(path)}
        for label, path, root in parsed["bookmarks"] for entry in group(root, "bookmarks").all("bookmark")
        if isinstance(entry.value, Block)
    ]
    data["compatibility"] = overlaps(env, ids)
    return data
