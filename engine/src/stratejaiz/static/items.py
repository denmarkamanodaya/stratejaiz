"""Data Dragon items -> one Summoner's Rift row per item name, with a class (P3). Pure.

Classes (first rule that matches wins):
1. trinket: 'Trinket' tag.
2. consumable: `consumed` or 'Consumable' tag.
3. support: the World Atlas line, i.e. 'GoldPer' + 'Vision' tags at <= 500 gold, closed over
   recipe links (the quest upgrade World Atlas -> Runic Compass has no link in Data Dragon).
4. jungle: 'Jungle' tag, no recipe, <= 500 gold.
5. boots: 'Boots' tag.
6. starter: no recipe, no upgrade, 'Lane' tag, <= 500 gold.
7. completed: has a recipe and no Summoner's Rift upgrade (Ornn masterworks do not count).
8. component: upgrades into something.
9. other.
"""

from __future__ import annotations

import re
from typing import Any

from stratejaiz.static.aliases import normalize

SR_MAP = "11"
_GRIEVOUS = re.compile(r"grievous\s*wounds", re.IGNORECASE)
SUPPORT_TAGS = frozenset({"GoldPer", "Vision"})
CHEAP_GOLD = 500

ItemJson = dict[str, dict[str, Any]]


def _on_rift(item: dict[str, Any]) -> bool:
    return bool(item.get("maps", {}).get(SR_MAP))


def rift_items(data: ItemJson) -> dict[str, dict[str, Any]]:
    """Item id -> item for everything available on Summoner's Rift."""
    return {key: item for key, item in data.items() if _on_rift(item)}


def _real_upgrades(item: dict[str, Any], rift: dict[str, dict[str, Any]]) -> list[str]:
    return [k for k in item.get("into", []) if k in rift and not rift[k].get("requiredAlly")]


def _support_line(rift: dict[str, dict[str, Any]]) -> set[str]:
    line = {
        k for k, it in rift.items()
        if set(it.get("tags", [])) >= SUPPORT_TAGS and it["gold"]["total"] <= CHEAP_GOLD
    }  # fmt: skip
    todo = list(line)
    while todo:
        item = rift[todo.pop()]
        for link in item.get("into", []) + item.get("from", []):
            if link in rift and link not in line:
                line.add(link)
                todo.append(link)
    return line


def classify(key: str, item: dict[str, Any], rift: dict[str, dict[str, Any]],
             support: set[str]) -> str:  # fmt: skip
    """Item class by the rules in the module docstring."""
    tags = set(item.get("tags", []))
    gold = item.get("gold", {}).get("total", 0)
    has_recipe = bool(item.get("from"))
    upgrades = _real_upgrades(item, rift)
    if "Trinket" in tags:
        return "trinket"
    if item.get("consumed") or "Consumable" in tags:
        return "consumable"
    if key in support:
        return "support"
    if "Jungle" in tags and not has_recipe and gold <= CHEAP_GOLD:
        return "jungle"
    if "Boots" in tags:
        return "boots"
    if not has_recipe and not upgrades and "Lane" in tags and gold <= CHEAP_GOLD:
        return "starter"
    if has_recipe and not upgrades:
        return "completed"
    if upgrades:
        return "component"
    return "other"


def item_rows(data: ItemJson) -> list[dict[str, Any]]:
    """One row per normalised item name on the Rift. On a name clash the lowest numeric id wins
    (mode-specific copies such as Arena items use six-digit ids)."""
    rift = rift_items(data)
    support = _support_line(rift)
    chosen: dict[str, tuple[str, dict[str, Any]]] = {}
    for key in sorted(rift, key=int):
        chosen.setdefault(normalize(rift[key]["name"]), (key, rift[key]))
    return [
        {
            "name_norm": norm,
            "item_key": key,
            "name": item["name"],
            "cost": item.get("gold", {}).get("total"),
            "class": classify(key, item, rift, support),
            "tags": item.get("tags", []),
            "from_keys": item.get("from", []),
            "into_keys": _real_upgrades(item, rift),
            "image": item.get("image", {}).get("full"),
            "grievous": bool(_GRIEVOUS.search(item.get("description", ""))),
        }
        for norm, (key, item) in chosen.items()
    ]
