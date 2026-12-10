"""Resolve the current playset's equipment models and build supply commands."""

from dataclasses import dataclass
from decimal import Decimal
from functools import cached_property, lru_cache
from pathlib import Path
import re
import unicodedata

from worldgen.catalog import effective_files

from .factions import scope
from .forces import LAND, ForceSession, active_layers, definition_blocks, identity, measure_stock
from .model import supply_quantity
from .win32 import Interrupted


LOC = re.compile(r'^\s*([A-Za-z_][A-Za-z0-9_]*):\d*\s+"((?:[^"\\]|\\.)*)"', re.M)
CHINESE = re.compile(r"[\u3400-\u9fff]")


@lru_cache(maxsize=1)
def search_words(query):
    return unicodedata.normalize("NFKC", query).casefold().split()


@dataclass(frozen=True)
class EquipmentModel:
    model: str
    label: str
    family: str
    year: int
    aliases: tuple[str, ...]

    @cached_property
    def search_text(self):
        return unicodedata.normalize("NFKC", " ".join(
            (self.label, self.family, self.model, str(self.year or ""), *self.aliases)
        )).casefold()

    def matches(self, query):
        return all(word in self.search_text for word in search_words(query))


def localized_equipment(env, ids, keys, language="simp_chinese"):
    roots = [Path(env["game"]).resolve(), *(env["mods"][key]["path"] for key in ids)]
    values, aliases = {}, {}
    files = effective_files(env, ids, "localisation", f"*l_{language}.yml")

    def order(item):
        name, path = item
        layer = max(index for index, root in enumerate(roots) if path.is_relative_to(root))
        return ("replace" in Path(name).parts, layer, name.casefold())

    for _, path in sorted(files, key=order):
        for match in LOC.finditer(path.read_text(encoding="utf-8-sig", errors="replace")):
            key, value = match.groups()
            value = re.sub(r"§.", "", value).strip()
            if not value or (language == "simp_chinese" and not CHINESE.search(value)):
                continue
            if key in keys:
                values[key] = value
                aliases.setdefault(key, set()).add(value)
            elif len(key) > 4 and key[:3].isupper() and key[3] == "_" and key[4:] in keys:
                aliases.setdefault(key[4:], set()).add(value)
    return values, aliases


def supply_catalog(game, profile):
    env, ids = active_layers(game, profile)
    definitions = dict(definition_blocks(env, ids, "common/units/equipment", "equipments"))
    labels, aliases = localized_equipment(env, ids, set(definitions))
    models = []
    for model, item in definitions.items():
        if item.get("is_archetype") == "yes" or item.get("is_buildable") == "no":
            continue
        family = item.get("archetype", model)
        family_label = labels.get(family) or LAND.get(family, "")
        label = labels.get(model) or family_label or model
        year = item.get("year", "0")
        names = set(aliases.get(model, ())) | set(aliases.get(family, ()))
        if family in LAND:
            names.add(LAND[family])
        models.append(EquipmentModel(model, label, family_label, int(year) if str(year).isascii() and str(year).isdigit() else 0,
                                     tuple(sorted(names - {label, family_label}))))
    return tuple(sorted(models, key=lambda item: (item.family or item.label, item.year, item.label, item.model)))


def fuel_command(value):
    return f"fuel {supply_quantity(value)}"


def equipment_command(item, value):
    if not identity(item.model):
        raise ValueError("装备型号无法传给游戏。")
    return f"ae {supply_quantity(value)} {item.model}"


class PointSession(ForceSession):
    variables = {"cp": "command_power", "pp": "political_power"}

    def points(self, code):
        field = self.variables[code]
        replies = self.call(lambda emit: [
            "every_country = { limit = { exists = yes is_ai = no is_ironman = no } "
            + emit("POINTS_[This.GetTag]_[?" + field + "|3]") + " }"
        ])
        values = [re.fullmatch(r"POINTS ([A-Z][A-Z0-9]{2})_(-?[0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,3})?)", row)
                  for row in replies if row.startswith("POINTS")]
        if len(values) != 1 or values[0] is None:
            raise ValueError("无法回读唯一玩家国的点数。")
        country, amount = values[0].groups()
        return country, Decimal(amount.replace(",", ""))


class SupplySession(ForceSession):
    def stock(self, country, model=""):
        def statements(emit):
            if model:
                query = measure_stock(model) + " " + emit("V_[?hcm_force_stock|0]")
            else:
                query = emit("V_[?fuel_k|3]") + " " + emit("CAP_[?max_fuel_k|3]")
            return [scope(country, "if = { limit = { is_ai = no is_ironman = no } " + query
                          + " } else = { " + emit("DENIED") + " }")]

        replies = self.call(statements)
        if "DENIED" in replies:
            raise RuntimeError("游戏拒绝读取：目标必须是本地非铁人局的玩家国。")
        metrics = {}
        for reply in replies:
            name, _, field = reply.partition(" ")
            if name in {"V", "CAP"}:
                if name in metrics:
                    raise RuntimeError("游戏返回重复库存数值。")
                field = field.strip()
                if not re.fullmatch(r"[0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,3})?", field):
                    raise RuntimeError("游戏返回无法识别的库存数值。")
                metrics[name] = Decimal(field.replace(",", "")) * (1 if model else 1000)
        if "V" not in metrics:
            raise RuntimeError("游戏回执缺少当前库存数值。")
        if not model and "CAP" not in metrics:
            raise RuntimeError("游戏回执缺少燃油容量。")
        return metrics["V"], metrics.get("CAP")

    def resupply(self, params, fuel):
        if fuel:
            amount, model = supply_quantity(params), ""
            command = fuel_command(amount)
        else:
            amount_text, _, model = params.partition(" ")
            amount = supply_quantity(amount_text)
            if not identity(model):
                raise ValueError("指定装备需要填写数量和一个型号 ID。")
            command = f"ae {amount} {model}"
        try:
            country = self.player()
            before, maximum = self.stock(country, model)
        except Interrupted:
            raise
        except (OSError, RuntimeError, ValueError) as error:
            return "已跳过", f"补给前读取失败，未发送。{error}"
        caption = f"{country} · {model or '燃油'}"
        if maximum == 0:
            return "已跳过", "当前玩家国的燃油容量为 0。"
        if maximum is not None and before >= maximum:
            return "已跳过", f"{caption}已满（{before:,.0f}），无需补充。"
        submissions = getattr(self.console, "submissions", 0)
        try:
            self.console.submit(command)
        except (OSError, RuntimeError, ValueError) as error:
            if getattr(self.console, "submissions", 0) != submissions:
                return "已发送待核验", f"已尝试提交，回执中断。{error}"
            raise
        try:
            after, _ = self.stock(country, model)
        except (OSError, RuntimeError, ValueError) as error:
            return "已发送待核验", f"已发送一次，回读失败。{error}"
        change = after - before
        note = f"{caption} {before:,.0f} → {after:,.0f}"
        if change == amount or maximum is not None and change > 0 and after == maximum:
            return "已确认", f"{note}（增加 {change:,.0f}）。"
        return "已发送待核验", f"{note}。请在游戏核对实收数量与型号。"
