"""
build_sheet.py

A build sheet for entering a team in Pokemon Champions itself: for each Pokemon, the item, ability,
nature (and which stats it raises and lowers), the Stat Points to put in each stat in the game's order,
the moves, and the level-50 stats to check against the summary screen. The Showdown paste stays the way
to move a team between tools; this is the one to follow on a phone while building in the game.
"""

from __future__ import annotations

from src.dex import STAT_LABELS, STATS, Dex
from src.team import PokemonSet

GAME_STAT = {"hp": "HP", "atk": "Attack", "def": "Defense", "spa": "Sp. Atk", "spd": "Sp. Def", "spe": "Speed"}


def sheet_rows(team: list[PokemonSet], dex: Dex) -> list[dict]:
    """[{name, item, ability, nature, nature_effect, sps: [(stat, points)], spent, moves, stats}] in team order."""
    rows = []
    for p in team:
        nat = dex.get_nature(p.nature) or {}
        effect = (f"+{GAME_STAT[nat['plus']]}, −{GAME_STAT[nat['minus']]}"
                  if nat.get("plus") and nat.get("minus") and nat["plus"] != nat["minus"] else "no change")
        stats = p.stats(dex, mega=False)
        rows.append({
            "name": p.species,
            "item": p.item or "no item",
            "ability": p.ability or p.battle_ability(dex, mega=False),
            "nature": p.nature,
            "nature_effect": effect,
            "sps": [(GAME_STAT[s], int(p.sps.get(s, 0))) for s in STATS if int(p.sps.get(s, 0))],
            "spent": sum(int(v) for v in p.sps.values()),
            "moves": list(p.moves),
            "stats": " / ".join(f"{STAT_LABELS[s]} {stats[s]}" for s in STATS),
        })
    return rows


def sheet_text(team: list[PokemonSet], dex: Dex) -> str:
    """Plain text of the sheet, to copy or save."""
    blocks = []
    for r in sheet_rows(team, dex):
        points = ", ".join(f"{s} {v}" for s, v in r["sps"]) or "none"
        blocks.append("\n".join([
            f"{r['name']} @ {r['item']}",
            f"Ability: {r['ability']}",
            f"Nature: {r['nature']} ({r['nature_effect']})",
            f"Stat Points ({r['spent']}): {points}",
            "Moves: " + " / ".join(r["moves"]),
            f"Level 50 stats: {r['stats']}",
        ]))
    return "\n\n".join(blocks)


__all__ = ["GAME_STAT", "sheet_rows", "sheet_text"]
