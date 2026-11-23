"""Data Dragon adapter and joins on hand-written fixtures (no Riot files, no network)."""

import json

import pytest

from stratejaiz.static import aliases
from stratejaiz.static.champions import champion_rows, damage_type
from stratejaiz.static.ddragon import DDragon, version_for_patch
from stratejaiz.static.items import item_rows

SR = {"11": True}
RQ = chr(0x2019)  # right single quotation mark, as GRID and Riot sometimes write it


def _item(name, gold, tags=(), into=None, frm=None, maps=SR, **extra):
    item = {"name": name, "gold": {"total": gold}, "tags": list(tags), "maps": maps,
            "image": {"full": f"{name}.png"}, **extra}  # fmt: skip
    if into:
        item["into"] = into
    if frm:
        item["from"] = frm
    return item


ITEMS = {
    "1001": _item("Boots", 300, ["Boots"], into=["3006"]),
    "3006": _item("Berserker's Greaves", 1100, ["Boots", "AttackSpeed"], frm=["1001"]),
    "1055": _item("Doran's Blade", 450, ["Damage", "Lane"]),
    "1036": _item("Long Sword", 350, ["Damage", "Lane"], into=["3031"]),
    "3031": _item("Infinity Edge", 3500, ["CriticalStrike"], frm=["1036"]),
    "1031": _item("Infinity Edge", 2500, ["CriticalStrike"], maps={"11": False}),
    "2003": _item("Health Potion", 50, ["Consumable"], consumed=True),
    "3340": _item("Stealth Ward", 0, ["Trinket", "Vision"]),
    "3865": _item("World Atlas", 400, ["GoldPer", "Vision", "Lane"]),
    "3867": _item("Bounty of Worlds", 400, ["GoldPer", "Vision"], into=["3876"]),
    "3876": _item("Solstice Sleigh", 400, ["Health", "Lane"], frm=["3867"]),
    "1101": _item("Scorchclaw Pup", 450, ["Jungle"]),
    "8001": _item("Anathema's Chains", 2500, ["Health"], frm=["1036"]),
    "7001": _item("Masterwork", 3000, ["Health"], requiredAlly="Ornn"),
}


def test_normalize_handles_unicode_quotes_case_and_spaces():
    assert aliases.normalize(f"  Kai{RQ}Sa ") == "kai'sa"
    assert aliases.normalize(f"K{RQ}Sante") == aliases.normalize("K'SANTE")
    assert aliases.normalize("Nunu  &  Willump") == "nunu & willump"


def test_alias_table_maps_a_grid_name_to_its_data_dragon_name(monkeypatch):
    monkeypatch.setitem(aliases.ALIASES, "luden's companion", "luden's echo")

    assert aliases.canonical(f"Luden{RQ}s Companion") == "luden's echo"
    assert aliases.canonical("Ahri") == "ahri"


@pytest.mark.parametrize(
    ("patch", "version"),
    [("15.10", "15.10.1"), ("15.2", "15.2.1"), ("16.5", "16.4.1"), ("16.17", "16.4.1")],
)
def test_version_for_patch_prefers_exact_then_nearest_earlier(patch, version):
    versions = ["16.4.1", "15.10.1", "15.9.1", "15.2.1", "15.1.1"]

    assert version_for_patch(patch, versions) == version


def test_version_for_patch_refuses_a_patch_older_than_every_version():
    with pytest.raises(LookupError):
        version_for_patch("14.1", ["15.1.1"])


def test_item_classes_follow_tags_recipes_and_gold():
    rows = {r["name"]: r for r in item_rows(ITEMS)}

    classes = {name: r["class"] for name, r in rows.items()}
    assert classes == {
        "Boots": "boots", "Berserker's Greaves": "boots", "Doran's Blade": "starter",
        "Long Sword": "component", "Infinity Edge": "completed", "Health Potion": "consumable",
        "Stealth Ward": "trinket", "World Atlas": "support", "Bounty of Worlds": "support",
        "Solstice Sleigh": "support", "Scorchclaw Pup": "jungle",
        "Anathema's Chains": "completed", "Masterwork": "other",
    }  # fmt: skip


def test_item_name_clash_keeps_the_rift_item():
    rows = {r["name"]: r for r in item_rows(ITEMS)}

    assert (rows["Infinity Edge"]["item_key"], rows["Infinity Edge"]["cost"]) == ("3031", 3500)


def test_champion_rows_carry_ability_cooldowns_and_damage_type():
    spells = [
        {"name": "Q", "cooldown": [7]},
        {"name": "W", "cooldown": [9]},
        {"name": "E", "cooldown": [14]},
        {"name": "Spirit Rush", "cooldown": [130, 105, 80]},
    ]
    ahri = {"name": "Ahri", "tags": ["Mage"], "partype": "Mana", "spells": spells,
            "info": {"attack": 3, "magic": 8}, "image": {"full": "Ahri.png"}}  # fmt: skip
    full = {"data": {"Ahri": ahri}}

    [row] = champion_rows(full)

    assert row["r_name"] == "Spirit Rush"
    assert row["r_cooldown"] == [130.0, 105.0, 80.0]
    assert row["damage_type"] == "magic"
    assert damage_type({"attack": 5, "magic": 5}) == "mixed"


def test_ddragon_fetches_each_file_once_then_reads_the_cache(tmp_path):
    calls = []

    def fake_fetch(url):
        calls.append(url)
        return json.dumps({"data": {}}).encode()

    client = DDragon(tmp_path, fetch=fake_fetch)
    client.data("15.1.1", "item")
    client.data("15.1.1", "item")

    assert len(calls) == 1
    assert calls[0].endswith("/cdn/15.1.1/data/en_US/item.json")
    assert (tmp_path / "15.1.1" / "item.json").exists()
