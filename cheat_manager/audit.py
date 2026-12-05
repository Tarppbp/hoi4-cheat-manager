"""Compare the presets against the documentation shipped with the local build."""

import hashlib
import json
import os
from pathlib import Path
import re

from worldgen.environment import RT56_CN, RT56_SUPPLY, detect

from .model import PRESETS, atomic_json


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def installed():
    env = detect()
    game = Path(env["game"])
    executable = game / "hoi4.exe"
    document = game / "documentation/console_commands_documentation.md"
    text = document.read_text(encoding="utf-8-sig")
    section, _, tweaks = text.partition("## All Tweakable Variables")
    commands = {}
    for match in re.finditer(r"(?m)^## ([^\n]+)\n([\s\S]*?)(?=^## |\Z)", section):
        name, body = match.groups()
        aliases = re.search(r"(?im)^\* Aliases:\s*([^\n]+)", body)
        registration = {"name": name, "body": body.strip()}
        for alias in [name, *(aliases[1].split(",") if aliases else [])]:
            commands[alias.strip().casefold()] = registration
    if ("force enabled" in tweaks and "force disabled by using zero" in tweaks):
        for match in re.finditer(r"(?m)^## ([^\n]+)\n\* Type: Boolean\n(?!\* Not available)", tweaks):
            name = match[1]
            commands[name.casefold()] = {"name": name, "absolute_boolean": True}
    checks = []
    for spec in PRESETS:
        name = spec.name.split()[0]
        registration = commands.get(name)
        checks.append({"command": spec.name, "documented": bool(registration),
                       "registration": registration["name"] if registration else None,
                       "kind": spec.kind, "in_game": "待实测"})
    checksum = digest(executable)
    paths = [str(executable)]
    copy = Path(os.environ["LOCALAPPDATA"]) / "HOI4WorldGen" / f"engine-{env['build_id']}"
    if (copy / ".worldgen-engine.json").is_file():
        marker = json.loads((copy / ".worldgen-engine.json").read_text(encoding="utf-8-sig"))
        copy_exe = copy / "hoi4.exe"
        if (marker == {"source": str(game), "build": env["build_id"]} and copy_exe.is_file()
                and digest(copy_exe) == checksum):
            paths.append(str(copy_exe))
    return {"version": env["version"], "build": env["build_id"], "paths": paths, "user_dir": env["user_dir"],
            "game": str(game), "executable_sha256": checksum, "documentation": str(document),
            "documentation_sha256": digest(document),
            "mods": [env["mods"][id] for id in (RT56_CN, RT56_SUPPLY) if id in env["mods"]],
            "playset": env["enabled_mods"], "native_run_documented": "run" in commands,
            "presets": checks, "commands": commands}


def save_audit(path):
    result = installed()
    atomic_json(path, result)
    return result
