"""Install the optional rules as a local mod, leaving launcher playsets untouched."""

import json
import os
from pathlib import Path
import shutil

from worldgen.environment import user_directory


NAME = "faction_manager_rules.mod"
SOURCE = Path(__file__).resolve().parents[1] / "deliverables/cheat-manager/faction-rules"


def install(profile, source=SOURCE):
    profile = Path(profile).resolve()
    mods = profile / "mod"
    directory = mods / "faction_manager_rules"
    descriptor = mods / NAME
    if mods.resolve() != mods or directory.resolve() != directory or descriptor.resolve() != descriptor:
        raise ValueError("规则子 Mod 的目标不能重定向到另一个目录。")
    source_descriptor = (source / "descriptor.mod").read_text(encoding="utf-8")
    wanted = source_descriptor.rstrip() + "\npath=" + json.dumps(directory.as_posix(), ensure_ascii=False) + "\n"
    if descriptor.exists() and descriptor.read_text(encoding="utf-8-sig") != wanted:
        raise ValueError(f"已存在同名且内容不同的 Mod 描述文件 {descriptor}")
    for file in sorted(source.rglob("*")):
        if not file.is_file():
            continue
        target = directory / file.relative_to(source)
        if target.resolve() != target:
            raise ValueError(f"Mod 文件目标被重定向 {target}")
        if target.exists() and target.read_bytes() != file.read_bytes():
            raise ValueError(f"已有规则子 Mod 文件内容不同 {target}")
    for file in sorted(source.rglob("*")):
        if file.is_file():
            target = directory / file.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.copyfile(file, target)
    if not descriptor.exists():
        with descriptor.open("x", encoding="utf-8", newline="\n") as output:
            output.write(wanted)
    return descriptor


if __name__ == "__main__":
    print(install(user_directory()))
