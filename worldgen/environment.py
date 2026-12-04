"""Discover Steam, HOI4, Workshop and user data through local files."""

from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import winreg

from .pdx import Block, load

APP = "394360"
RT56_CN = "2129897125"
RT56_SUPPLY = "3057351603"


def registry(hive, key, field):
    try:
        with winreg.OpenKey(hive, key) as handle:
            return os.path.expandvars(winreg.QueryValueEx(handle, field)[0])
    except OSError:
        return None


def json_file(path, default=None):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else default


def find_steam():
    candidates = [
        registry(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        registry(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        str(Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Steam"),
    ]
    for candidate in candidates:
        if candidate and (Path(candidate) / "steamapps/libraryfolders.vdf").is_file():
            return Path(candidate)
    raise ValueError("Steam 的 libraryfolders.vdf 未找到。请用 --steam 指定 Steam 根目录。")


def user_directory():
    documents = registry(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        "Personal",
    )
    return Path(documents or Path.home() / "Documents") / "Paradox Interactive/Hearts of Iron IV"


def steam_stamp(value):
    return datetime.fromtimestamp(int(value), timezone.utc).isoformat() if value and value.isdecimal() else None


def mod_info(folder, manifest=None):
    descriptor = load(folder / "descriptor.mod")
    dep = descriptor.get("dependencies")
    return {
        "id": folder.name,
        "name": descriptor.get("name", folder.name),
        "version": descriptor.get("version"),
        "supported_version": descriptor.get("supported_version"),
        "dependencies": list(dep.atoms) if isinstance(dep, Block) else [],
        "replace_path": [entry.value for entry in descriptor.all("replace_path")],
        "path": str(folder),
        "manifest": manifest.get("manifest") if manifest else None,
        "updated_utc": steam_stamp(manifest.get("timeupdated")) if manifest else None,
    }


def launcher_playsets(user):
    db = user / "launcher-v2.sqlite"
    if not db.is_file():
        return []
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as connection:
        connection.row_factory = sqlite3.Row
        try:
            return [dict(row) for row in connection.execute("""
                SELECT p.name AS playset, p.isActive AS active, pm.position,
                    pm.enabled, m.gameRegistryId AS registry_id,
                    COALESCE(m.displayName, m.name) AS name, m.steamId AS steam_id
                FROM playsets p LEFT JOIN playsets_mods pm ON pm.playsetId = p.id
                LEFT JOIN mods m ON m.id = pm.modId
                WHERE p.isRemoved IS NOT 1
                ORDER BY p.isActive DESC, p.name, pm.position
            """)]
        except sqlite3.OperationalError:
            return []


def save_header(path):
    with path.open("rb") as file:
        header = file.read(8)
    if header[:7] == b"HOI4bin":
        return "HOI4bin"
    if header[:7] == b"HOI4txt":
        return "HOI4txt"
    if header.startswith(b"PK\x03\x04"):
        return "ZIP"
    return header.hex()


def detect(steam=None, user=None):
    steam = Path(steam).resolve() if steam else find_steam()
    user = Path(user).resolve() if user else user_directory()
    folders = load(steam / "steamapps/libraryfolders.vdf").get("libraryfolders")
    libraries = [Path(item.value.get("path")).resolve() for item in folders.entries
                 if isinstance(item.value, Block) and item.value.get("path")]
    installed = []
    for library in libraries:
        path = library / f"steamapps/appmanifest_{APP}.acf"
        if path.is_file():
            manifest = load(path).get("AppState")
            game = library / "steamapps/common" / manifest.get("installdir")
            if (game / "hoi4.exe").is_file():
                installed.append((library, manifest, game))
    if len(installed) != 1:
        raise ValueError(f"预期找到一份可用的 HOI4，实际找到 {len(installed)} 份。")
    library, manifest, game = installed[0]
    mods = {}
    for root in libraries:
        workshop = root / "steamapps/workshop"
        path = workshop / f"appworkshop_{APP}.acf"
        workshop_data = load(path).get("AppWorkshop") if path.is_file() else None
        metadata = workshop_data.get("WorkshopItemsInstalled") if workshop_data else None
        for desc in sorted((workshop / f"content/{APP}").glob("*/descriptor.mod")):
            info = mod_info(desc.parent, metadata.get(desc.parent.name) if metadata else None)
            if info["id"] in mods and root != library:
                continue
            mods[info["id"]] = info
    load_list = json_file(user / "dlc_load.json", {}) or {}
    local = {}
    for descriptor in sorted((user / "mod").glob("*.mod")):
        definition = load(descriptor)
        local[f"mod/{descriptor.name}"] = {
            "name": definition.get("name"),
            "steam_id": definition.get("remote_file_id"),
            "version": definition.get("version"),
            "supported_version": definition.get("supported_version"),
            "replace_path": [entry.value for entry in definition.all("replace_path")],
            "path": definition.get("path") or definition.get("archive"),
        }
    dlcs = []
    for folder in ("dlc", "integrated_dlc"):
        for descriptor in sorted((game / folder).rglob("*.dlc")):
            definition = load(descriptor)
            dlcs.append({"name": definition.get("name"), "steam_id": definition.get("steam_id"),
                         "kind": folder, "file": descriptor.relative_to(game).as_posix()})
    save_root = user / "save games"
    local_saves = [{"file": p.name, "bytes": p.stat().st_size, "format": save_header(p)}
                   for p in sorted(save_root.glob("*.hoi4"))]
    cloud = Counter(save_header(p) for p in steam.glob(f"userdata/*/{APP}/remote/**/*.hoi4"))
    settings = json_file(game / "launcher-settings.json")
    return {
        "steam": str(steam),
        "libraries": list(map(str, libraries)),
        "game": str(game),
        "build_id": manifest.get("buildid"),
        "version": settings["rawVersion"],
        "version_display": settings["version"],
        "installed_depots": [
            {"id": entry.key, "manifest": entry.value.get("manifest"),
             "dlc_app_id": entry.value.get("dlcappid")}
            for entry in manifest.get("InstalledDepots", Block([], [], 0)).entries
        ],
        "user_dir": str(user),
        "mods": mods,
        "user_descriptors": local,
        "enabled_mods": load_list.get("enabled_mods", []),
        "disabled_dlcs": load_list.get("disabled_dlcs", []),
        "playsets": launcher_playsets(user),
        "dlcs": dlcs,
        "save_dir": str(save_root),
        "saves": local_saves,
        "cloud_save_formats": dict(cloud),
        "script_docs": str(game / "documentation"),
    }
