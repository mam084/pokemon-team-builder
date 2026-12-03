"""
analysis.py

Everything the app reports about a team:

- defense:  how each type hits each member (with Megas and type-relevant
            abilities like Levitate or Purifying Salt applied)
- offense:  what the team's actual moves hit super effectively, by type and
            against the Pokemon people are really using
- roles:    a checklist of jobs a Champions team usually wants covered
            (Fake Out, speed control, redirection, Intimidate...)
- speed:    real level-50 Speed stats next to the meta's common benchmarks

Team-vs-meta matchups and threats (with damage calcs) live in matchup.py.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, replace

import pandas as pd

from src.dex import Dex, Species, to_id
from src.stats import calc_stat, parse_spread
from src.team import PokemonSet
from src.type_chart import ALL_TYPES, ability_defensive_multiplier, move_type
from src.usage import UsageData


# Power set by weight, Speed, HP or item rather than a fixed number; type effectiveness still applies.
# (Fixed-damage moves like Seismic Toss or Super Fang ignore type matchups, so they aren't here.)
VARIABLE_POWER = {"lowkick", "grassknot", "heatcrash", "heavyslam", "hardpress", "gyroball", "electroball",
                  "reversal", "flail", "beatup", "fling"}


# --------------------------------------------------------------------------
# A team member as the battle sees it
# --------------------------------------------------------------------------
@dataclass
class Member:
    label: str
    form: Species
    types: list[str]          # lowercase, for the type chart
    ability_id: str
    stats: dict
    moves: list[dict]         # move records from the dex
    pset: PokemonSet | None = None
    battler: object = None    # src.damage.Battler, for damage calcs

    @property
    def damaging_moves(self) -> list[dict]:
        """Attacks the damage calc can run, including those whose power depends on weight, Speed
        or HP (Low Kick, Gyro Ball...), which the dex lists at base power 0."""
        from src.damage import VARIABLE_POWER as CALCULATED
        return [m for m in self.moves if m["category"] != "Status"
                and ((m["basePower"] or 0) > 0 or m["id"] in CALCULATED)]

    @property
    def coverage_moves(self) -> list[dict]:
        """Moves that hit by type matchup: damaging moves plus Beat Up and Fling, whose power the
        calc doesn't model but whose type still counts."""
        return self.damaging_moves + [m for m in self.moves if m["id"] in VARIABLE_POWER
                                      and not ((m["basePower"] or 0) > 0) and m not in self.damaging_moves]


def build_members(team: list[PokemonSet], dex: Dex, evolve: int | None | str = "all") -> list[Member]:
    """
    Team members as they battle. `evolve` picks who Mega Evolves: "all" (every
    Mega Stone holder - fine for per-Pokemon views), an index into `team` (only
    that one; other stone holders fight in their base forme), or None (nobody).
    """
    from src.damage import Battler  # local import: damage imports nothing from here, but keep it light

    members = []
    for i, pset in enumerate(team):
        mega = evolve == "all" or evolve == i
        key = _member_key(pset, dex, mega)
        hit = _MEMBERS.get(key)
        if hit is not None:
            _MEMBERS.move_to_end(key)
            members.append(hit if hit.pset is pset else replace(hit, pset=pset))
            continue
        form = pset.battle_form(dex, mega)
        if form is None:
            continue
        label = form.name if form.is_mega else (pset.nickname or form.name)
        members.append(Member(
            label=label,
            form=form,
            types=[t.lower() for t in form.types],
            ability_id=to_id(pset.battle_ability(dex, mega)),
            stats=pset.stats(dex, mega),
            moves=[dex.moves[to_id(m)] for m in pset.moves if to_id(m) in dex.moves],
            pset=pset,
            battler=Battler.from_set(pset, dex, mega=mega),
        ))
        _MEMBERS[key] = members[-1]
        while len(_MEMBERS) > MEMBERS_MAX:
            _MEMBERS.popitem(last=False)
    return members


# Built members by set: the swap search rebuilds whole teams that differ by one Pokémon (~28k members per
# Find swaps), so each set is built once. Members are never changed after they're built; a hit is
# handed back with the caller's own PokemonSet. ~2,000 recent sets (a few MB).
MEMBERS_MAX = 2000
_MEMBERS: "OrderedDict[tuple, Member]" = OrderedDict()


def _member_key(pset: PokemonSet, dex: Dex, mega: bool) -> tuple:
    return (id(dex), mega, pset.species, pset.item, pset.ability, pset.nature, pset.nickname,
            tuple(sorted(pset.sps.items())), tuple(pset.moves))


def mega_variants(team: list[PokemonSet], dex: Dex) -> list[tuple[str | None, list[Member]]]:
    """
    One version of the team per choice of which Mega Stone holder Mega Evolves
    (only one can per battle): [(who evolves, members), ...]. A team with zero or
    one stone has a single version.
    """
    stones = [i for i, p in enumerate(team) if p.is_mega(dex)]
    if len(stones) <= 1:
        who = team[stones[0]].battle_form(dex).name if stones else None
        return [(who, build_members(team, dex))]
    return [(team[i].battle_form(dex).name, build_members(team, dex, evolve=i)) for i in stones]


# --------------------------------------------------------------------------
# Defense
# --------------------------------------------------------------------------
def defense_matrix(members: list[Member]) -> pd.DataFrame:
    """Rows: attacking type. Columns: team member. Values: damage multiplier."""
    data = {
        m.label: [ability_defensive_multiplier(m.types, t, m.ability_id) for t in ALL_TYPES]
        for m in members
    }
    return pd.DataFrame(data, index=[t.title() for t in ALL_TYPES])


def defense_summary(matrix: pd.DataFrame) -> pd.DataFrame:
    """Per attacking type: how many members are weak / resist / immune, plus a verdict."""
    rows = []
    for atk_type, values in matrix.iterrows():
        weak = int((values > 1).sum())
        resist = int(((values < 1) & (values > 0)).sum())
        immune = int((values == 0).sum())
        quad = int((values >= 4).sum())
        if weak >= 3 and resist + immune <= 1:
            verdict = "Major weakness"
        elif weak >= 2 and resist + immune == 0:
            verdict = "Shared weakness"
        elif weak > resist + immune:
            verdict = "Leaning weak"
        else:
            verdict = ""
        rows.append({"type": atk_type, "weak": weak, "4x": quad, "resist": resist,
                     "immune": immune, "verdict": verdict})
    return pd.DataFrame(rows).set_index("type")


# --------------------------------------------------------------------------
# Offense
# --------------------------------------------------------------------------
def _best_hit(members: list[Member], defending_types: list[str], ability_id: str = "") -> tuple[float, list[str]]:
    best, hitters = 0.0, []
    for m in members:
        for mv in m.coverage_moves:
            mult = ability_defensive_multiplier(defending_types, move_type(mv, m.ability_id).lower(), ability_id)
            if mult > best:
                best, hitters = mult, [f"{m.label} ({mv['name']})"]
            elif mult == best and mult > 1:
                hitters.append(f"{m.label} ({mv['name']})")
    return best, hitters


def offense_by_type(members: list[Member]) -> pd.DataFrame:
    """Best multiplier the team's moves get against each single defending type."""
    rows = []
    for t in ALL_TYPES:
        best, hitters = _best_hit(members, [t])
        rows.append({"type": t.title(), "best": best, "hit_by": ", ".join(hitters[:4])})
    return pd.DataFrame(rows).set_index("type")


def meta_form(name: str, usage: UsageData, dex: Dex) -> tuple[Species | None, str]:
    """A meta Pokemon's battle form and ability, assuming its most common item."""
    item = usage.common_item(name, dex)
    form = dex.battle_form(name, item)
    if form is None:
        return None, ""
    if form.is_mega:
        return form, to_id(form.abilities[0])
    abilities = usage.section(name, "abilities")
    ability = next(iter(abilities), form.abilities[0])
    return form, to_id(ability)


def coverage_vs_meta(members: list[Member], dex: Dex, usage: UsageData, n: int = 30) -> pd.DataFrame:
    rows = []
    for name, pct in usage.ranked(n):
        form, ability = meta_form(name, usage, dex)
        if form is None:
            continue
        best, hitters = _best_hit(members, [t.lower() for t in form.types], ability)
        rows.append({
            "pokemon": form.name, "usage %": round(pct, 1), "types": "/".join(form.types),
            "best hit": best, "super effective from": ", ".join(hitters[:3]) or "—",
        })
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------
# Roles
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Role:
    key: str
    label: str
    why: str
    moves: frozenset = frozenset()
    abilities: frozenset = frozenset()
    doubles_only: bool = False
    essential: bool = False


ROLES = [
    Role("speed", "Speed control", "Tailwind, Trick Room or speed drops decide who moves first.",
         frozenset({"tailwind", "trickroom", "icywind", "electroweb", "thunderwave", "rocktomb",
                    "bulldoze", "scaryface", "stringshot", "glare", "nuzzle"}), essential=True),
    Role("fakeout", "Fake Out", "Free turns to set up or stop a threat.",
         frozenset({"fakeout"}), doubles_only=True, essential=True),
    Role("protect", "Protect on most members", "Doubles revolves around scouting and stalling with Protect.",
         frozenset({"protect", "detect", "spikyshield", "kingsshield", "banefulbunker", "silktrap",
                    "burningbulwark"}), doubles_only=True),
    Role("intimidate", "Intimidate / Attack drops", "Blunts physical attackers.",
         frozenset({"partingshot", "willowisp", "nobleroar", "charm", "featherdance", "lunge",
                    "breakingswipe", "tickle"}),
         frozenset({"intimidate"})),
    Role("priorityblock", "Fake Out / priority blocker",
         "Stops Fake Out and other priority moves, so a Tailwind or Trick Room setter gets its move off.",
         frozenset({"quickguard", "psychicterrain"}),
         frozenset({"queenlymajesty", "dazzling", "armortail", "psychicsurge"}), doubles_only=True),
    Role("redirect", "Redirection", "Follow Me / Rage Powder pull attacks off a setup partner.",
         frozenset({"followme", "ragepowder"}),
         frozenset({"lightningrod", "stormdrain"}), doubles_only=True),
    Role("guard", "Wide / Quick Guard", "Blocks spread moves or priority for the whole side.",
         frozenset({"wideguard", "quickguard"}), doubles_only=True),
    Role("pivot", "Pivoting", "U-turn / Parting Shot reposition and reuse Fake Out or Intimidate.",
         frozenset({"uturn", "voltswitch", "partingshot", "flipturn", "teleport", "chillyreception"})),
    Role("spread", "Spread damage", "Hitting both foes at once pressures double Protects.",
         doubles_only=True),
    Role("setup", "Setup / win condition", "A boosting move that can snowball a game.",
         frozenset({"swordsdance", "nastyplot", "calmmind", "bulkup", "dragondance", "irondefense",
                    "quiverdance", "shellsmash", "coil", "growth", "geomancy", "victorydance",
                    "tidyup", "curse", "workup", "rockpolish", "agility"})),
    Role("field", "Weather / terrain", "Sets the conditions your team plays around.",
         frozenset({"sunnyday", "raindance", "sandstorm", "snowscape", "grassyterrain",
                    "psychicterrain", "electricterrain", "mistyterrain"}),
         frozenset({"drought", "drizzle", "sandstream", "snowwarning", "grassysurge", "psychicsurge",
                    "electricsurge", "mistysurge", "orichalcumpulse", "hadronengine"})),
    Role("status", "Disruption", "Taunt, Encore, sleep or burns break up opposing plans.",
         frozenset({"taunt", "encore", "spore", "sleeppowder", "yawn", "willowisp", "thunderwave",
                    "disable", "imprison", "haze", "clearsmog", "roar", "whirlwind"})),
    Role("recovery", "Recovery / support healing", "Keeps your win condition on the field.",
         frozenset({"recover", "roost", "slackoff", "strengthsap", "lifedew", "pollenpuff", "healpulse",
                    "wish", "moonlight", "morningsun", "synthesis", "shoreup", "junglehealing"}),
         frozenset({"hospitality", "regenerator"})),
]


def providers(role: Role, members: list[Member]) -> list[str]:
    return [label for label, _ in provider_sources(role, members)]


def provider_sources(role: Role, members: list[Member]) -> list[tuple[str, str]]:
    """[(member, what gives it the role)], e.g. ("Dragonite", "Thunder Wave")."""
    out = []
    for m in members:
        if role.key == "spread":
            spread = [mv["name"] for mv in m.damaging_moves if mv["spread"]]
            if spread:
                out.append((m.label, ", ".join(spread)))
            continue
        if role.abilities and m.ability_id in role.abilities:
            name = next((a for a in m.form.abilities if to_id(a) == m.ability_id), m.ability_id)
            out.append((m.label, name))
            continue
        moves = [mv["name"] for mv in m.moves if mv["id"] in role.moves]
        if moves:
            out.append((m.label, ", ".join(moves)))
    return out


def role_checklist(members: list[Member], doubles: bool) -> pd.DataFrame:
    rows = []
    for role in ROLES:
        if role.doubles_only and not doubles:
            continue
        sources = provider_sources(role, members)
        who = [label for label, _ in sources]
        if role.key == "protect":
            ok = len(who) >= max(1, len(members) - 2)
            status = "Yes" if ok else ("Partly" if who else "Missing")
        else:
            status = "Yes" if who else ("Missing" if role.essential else "Optional")
        rows.append({"status": status, "role": role.label, "covered by": ("; ".join(label if role.key in ("protect", "fakeout") else f"{label} ({src})"
                                        for label, src in sources) or "—"), "why it matters": role.why})
    return pd.DataFrame(rows)


USUAL = 30.0   # % of a meta Pokemon's sets that must run a move or ability for it to count


def meta_role_keys(name: str, usage: UsageData, dex: Dex, doubles: bool = True) -> set[str]:
    """The ROLES (keys) a meta Pokemon's usual sets fill: a move or ability on at least USUAL% of its
    sets. `name` is a usage entry (Charizard-Mega-Y) or a team-sheet name (its most used entry)."""
    entry = usage.entry(name)
    if entry is None:
        variants = usage.variants(name, dex)
        entry = usage.entry(variants[0]) if variants else None
        name = variants[0] if variants else name
    if entry is None:
        return set()
    moves = {to_id(k) for k, v in entry["moves"].items() if v >= USUAL}
    abilities = {to_id(k) for k, v in entry["abilities"].items() if v >= USUAL}
    form = dex.get_species(name)
    if form is not None and form.is_mega:   # a Mega's ability is fixed
        abilities = {to_id(form.abilities[0])}
    spread = any((mv := dex.moves.get(m)) and mv["spread"] and mv["category"] != "Status" and mv["basePower"]
                 for m in moves)
    keys = set()
    for role in ROLES:
        if role.doubles_only and not doubles:
            continue
        if role.key == "spread":
            if spread:
                keys.add(role.key)
        elif moves & role.moves or abilities & role.abilities:
            keys.add(role.key)
    return keys


def team_role_keys(member_keys: list[set[str]]) -> set[str]:
    """A team's ROLES from its members' (Protect counts when all but two members have it)."""
    keys = set().union(*member_keys) if member_keys else set()
    if sum("protect" in k for k in member_keys) < max(1, len(member_keys) - 2):
        keys.discard("protect")
    return keys


def provides_role(role_key: str, move_ids: set[str], ability_ids: set[str], has_spread: bool = False) -> bool:
    role = next(r for r in ROLES if r.key == role_key)
    if role.key == "spread":
        return has_spread
    return bool(move_ids & role.moves) or bool(ability_ids & role.abilities)


# --------------------------------------------------------------------------
# Speed
# --------------------------------------------------------------------------
def meta_speed(name: str, usage: UsageData, dex: Dex) -> dict | None:
    form, _ = meta_form(name, usage, dex)
    if form is None:
        return None
    base = form.base_stats["spe"]
    spreads = usage.section(name, "spreads")
    common = nature = sps = None
    if spreads:
        nature_name, sps = parse_spread(next(iter(spreads)))
        nature = dex.get_nature(nature_name)
        common = calc_stat(base, sps["spe"], "spe", nature)
    scarf_pct = usage.section(name, "items").get("choicescarf", 0)
    scarf = scarf_pct >= 20
    # A Scarf is held instead of a Mega Stone: a Scarf set fights in the base forme, at its Speed
    # (an entry whose top item is Garchompite Z can still be 25% Scarf Garchomp, never a Scarf Mega)
    scarf_form = dex.get_species(form.battle_only[0] if form.battle_only else form.base_species) \
        if (form.is_mega or form.battle_only) else form
    scarf_speed = None
    if scarf and scarf_form is not None and sps is not None:
        scarf_speed = calc_stat(scarf_form.base_stats["spe"], sps["spe"], "spe", nature) * 3 // 2
    return {
        "pokemon": form.name,
        "base": base,
        "min": calc_stat(base, 0, "spe", {"minus": "spe"}),
        "common": common,
        "max": calc_stat(base, 32, "spe", {"plus": "spe"}),
        "scarf": scarf and scarf_speed is not None,
        "scarf_pct": round(scarf_pct),
        "scarf_pokemon": scarf_form.name if scarf_form is not None else form.name,
        "scarf_speed": scarf_speed,
    }


def speed_table(members: list[Member], dex: Dex, usage: UsageData | None, n: int = 25) -> pd.DataFrame:
    from src.stats import effective_speed
    rows = []
    for m in members:
        scarf = m.pset is not None and to_id(m.pset.item or "") == "choicescarf"
        rows.append({"pokemon": f"{m.label} (yours{', Scarf' if scarf else ''})",
                     "speed": effective_speed(m.stats["spe"], m.pset.item if m.pset else None),
                     "who": "Your team", "note": ""})
    fastest = max((r["speed"] for r in rows), default=0)
    if usage is not None:
        # the n most used, plus anything else in the top 30 that's faster than your fastest
        for rank, (name, _) in enumerate(usage.ranked(30)):
            info = meta_speed(name, usage, dex)
            if info is None or info["common"] is None:
                continue
            scarf_speed = info["scarf_speed"] if info["scarf"] else None
            if rank < n or info["common"] > fastest or (scarf_speed or 0) > fastest:
                rows.append({"pokemon": info["pokemon"], "speed": info["common"],
                             "who": "Meta (most common spread)", "note": ""})
                if scarf_speed:
                    rows.append({"pokemon": f"{info['scarf_pokemon']} (Scarf, {info['scarf_pct']}% of sets)",
                                 "speed": scarf_speed,
                                 "who": "Meta (most common spread)", "note": "often Choice Scarf"})
    return pd.DataFrame(rows).sort_values("speed", ascending=False).reset_index(drop=True)
