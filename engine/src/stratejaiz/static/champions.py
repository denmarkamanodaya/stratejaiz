"""Data Dragon `championFull.json` -> one row per champion with abilities (P3). Pure."""

from __future__ import annotations

import re
from typing import Any

from stratejaiz.static.aliases import normalize

SPELL_SLOTS = ("q", "w", "e", "r")
# Approximate: ability or passive text mentions healing or lifesteal (word match, not "health").
_HEALS = re.compile(r"\b(heal|heals|healing|healed|restores? health|lifesteal|omnivamp)\b", re.I)


def heals(champ: dict[str, Any]) -> bool:
    """True when the champion's ability or passive text mentions self or ally healing."""
    text = " ".join(
        [f"{s.get('description', '')} {s.get('tooltip', '')}" for s in champ.get("spells", [])]
        + [champ.get("passive", {}).get("description", "")]
    )
    return bool(_HEALS.search(text))


def damage_type(info: dict[str, Any]) -> str:
    """'physical', 'magic' or 'mixed' from Data Dragon's 0-10 attack/magic ratings (approximate).

    GRID has no damage split (LEARNING.md), so profiles take the type from here. Equal ratings
    give 'mixed'.
    """
    attack, magic = info.get("attack", 0), info.get("magic", 0)
    if attack == magic:
        return "mixed"
    return "physical" if attack > magic else "magic"


def champion_rows(full: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per champion: names, tags, resource, damage type, Q/W/E/R names and cooldowns."""
    rows = []
    for key, champ in full.get("data", {}).items():
        spells = champ.get("spells", [])
        row: dict[str, Any] = {
            "name_norm": normalize(champ["name"]),
            "champion_key": key,
            "name": champ["name"],
            "tags": champ.get("tags", []),
            "resource": champ.get("partype"),
            "damage_type": damage_type(champ.get("info", {})),
            "image": champ.get("image", {}).get("full"),
            "heals": heals(champ),
            "r_image": (spells[3].get("image", {}).get("full") if len(spells) > 3 else None),
        }
        for slot, spell in zip(SPELL_SLOTS, spells, strict=False):
            row[f"{slot}_name"] = spell.get("name")
            row[f"{slot}_cooldown"] = [float(c) for c in spell.get("cooldown", [])]
        rows.append(row)
    return rows
