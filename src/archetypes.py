"""
archetypes.py

The team archetypes real players run, found in their teams, with how each one is played.

An archetype is a core of three Pokemon that many teams share (Pelipper + Archaludon + Golisopod,
say). Cores are found greedily on the last 30 days of ladder and Bo3 teams (each player's team once):
the three Pokemon on the most teams make the first archetype, those teams are set aside, and the
search repeats on the rest until a core is on too few teams. A team then belongs to the first
archetype whose core it carries, or, short of the full core, to the archetype whose usual six it
shares four of (two of them from the core). Everything else is "other": one-offs and rare builds.

How it's played comes from what its players did in their games, not from the teams alone:
- its game plan: Trick Room, Tailwind, weather and terrain each count when the team actually set them
  in enough of its games (a Gengar with Trick Room on a few sets doesn't make a Trick Room team)
- the usual leads, turn-1 moves, Mega Evolution and the four brought
- how its games went: win rate next to what the players' ratings predicted, and against each other
  archetype
- who fills each support role (Fake Out, Intimidate, redirection...), from the usage stats' sets

Written to data/replays/summary/<format>_archetypes.json by scripts/summarize_replays.py (twice a
day, with the replays) and read by the Archetypes tab.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

from src.dex import Dex

SUMMARY_DIR = Path(__file__).resolve().parent.parent / "data" / "replays" / "summary"
DAYS = 30
CORE = 3                  # Pokemon in a core
MIN_SHARE = 0.004         # a core must be on this share of teams...
MIN_TEAMS = 40            # ...and at least this many, to make an archetype
MAX_ARCHETYPES = 30
LOOSE_OVERLAP = 4         # a team without the full core joins on this many of the usual six
PLAN_SHARE = 0.35         # a plan counts when the team set it in this share of its games
MIN_VS_GAMES = 30         # games before a head-to-head is shown
SAMPLE_RATING = 1300      # "proven" sample teams: won by a player rated at least this
TOP = 8
PLAYERS = ("p1", "p2")

WEATHER = {"RainDance": "Rain", "SunnyDay": "Sun", "Sandstorm": "Sand", "Snowscape": "Snow"}
FIELD = {"Trick Room": "Trick Room", "Psychic Terrain": "Psychic Terrain", "Grassy Terrain": "Grassy Terrain",
         "Electric Terrain": "Electric Terrain", "Misty Terrain": "Misty Terrain"}
SIDE = {"Tailwind": "Tailwind", "Aurora Veil": "Screens", "Reflect": "Screens", "Light Screen": "Screens"}
# the order a plan is named in: weather first, then speed, then terrain and screens
PLAN_ORDER = ["Rain", "Sun", "Sand", "Snow", "Trick Room", "Tailwind", "Psychic Terrain", "Electric Terrain",
              "Misty Terrain", "Screens"]
# Grassy Terrain isn't in PLAN_ORDER: it comes free with Rillaboom's ability on all sorts of teams,
# so it's shown among the plans but never names an archetype.

# Support roles to show who fills (src/roles.py labels)
ROLE_LABELS = ["Fake Out support", "Intimidate", "Redirector", "Tailwind setter", "Trick Room setter",
               "Speed control", "Rain setter", "Sun setter", "Sand setter", "Snow setter", "Terrain setter",
               "Wide Guard", "Helping Hand support", "Screens", "Disruptor", "Setup sweeper"]

# What each plan does and how it's usually piloted - the plain-words part of "how it's played"
PLAN_GUIDE = {
    "Trick Room": ("Slow, hard-hitting Pokémon move first for five turns (four after the turn it goes up).",
                   "Lead the setter next to something that protects it: Fake Out, redirection or a partner "
                   "that threatens a KO. Get Trick Room up on turn 1, spend the four turns attacking, and "
                   "keep a second setter or a Protect in the back to reset it."),
    "Tailwind": ("Doubles your side's Speed for four turns (three after the turn it goes up).",
                 "Set Tailwind turn 1, usually with Fake Out or Intimidate support beside the setter, then "
                 "attack with mid-speed hitters before the opponent can act. Stall with Protect while it's "
                 "down and set it again."),
    "Rain": ("Water moves hit 50% harder and Fire 50% weaker; Swift Swim doubles Speed; Thunder and "
             "Hurricane can't miss.",
             "The setter's ability starts rain on the switch-in, so lead it with the abuser and hit hard "
             "right away. Watch for opposing weather setters coming in later and overwriting it."),
    "Sun": ("Fire moves hit 50% harder and Water 50% weaker; Chlorophyll doubles Speed; Solar Beam skips "
            "its charge.",
            "Lead the setter with a Fire or Chlorophyll attacker and press damage early. Sun teams often "
            "pair with Trick Room or Tailwind so their attackers move first either way."),
    "Sand": ("Rock types get 50% more Special Defense; Sand Rush doubles Speed; chip damage to everything "
             "but Rock, Ground and Steel.",
             "The setter usually leads or comes in early to start sand, then Sand Rush or Steel/Ground "
             "attackers clean up while the chip adds up on the opponent's side."),
    "Snow": ("Ice types get 50% more Defense; Blizzard can't miss; Aurora Veil can go up.",
             "Snow Warning leads into Aurora Veil and Blizzard spam, softening hits for the rest of the team."),
    "Psychic Terrain": ("Priority moves (Fake Out included) fail against grounded Pokémon; grounded Psychic "
                        "moves hit 30% harder; Expanding Force hits both foes.",
                        "Indeedee's Psychic Surge shuts off Fake Out and priority, so its partner can set up or "
                        "fire Expanding Force freely. Often doubles as a Trick Room team through Indeedee or "
                        "Hatterene."),
    "Grassy Terrain": ("Grounded Pokémon heal a little each turn; Grass moves hit 30% harder; Grassy Glide "
                       "gets priority; Earthquake does half damage.",
                       "Rillaboom brings it in with Fake Out and Grassy Glide, chipping and healing the "
                       "team while the rest of the board attacks."),
    "Electric Terrain": ("Grounded Electric moves hit 30% harder; nobody grounded can fall asleep.",
                         "Built around boosted Electric attacks; the setter usually leads with its attacker."),
    "Misty Terrain": ("Dragon moves do half damage to grounded Pokémon; no status for the grounded.",
                      "A defensive terrain that blunts Dragons and status moves."),
    "Screens": ("Reflect, Light Screen or Aurora Veil cut damage to the whole side for five turns.",
                "Put screens up early, then set up or trade hits behind them."),
}
GOODSTUFFS = ("No weather, terrain or speed control as the plan: strong Pokémon that work well together.",
              "Win on positioning: Fake Out, Intimidate and Protect to trade well, spread moves to "
              "pressure double Protects, and good matchups over a single game plan.")


def _expected(own: float | None, opp: float | None) -> float | None:
    if not own or not opp:
        return None
    return 1.0 / (1.0 + 10 ** ((opp - own) / 400.0))


class Roots:
    """Team-sheet ids for preview names, cached (Froslass-Mega and Froslass are one Pokemon)."""

    def __init__(self, dex: Dex):
        self.dex = dex
        self.cache: dict[str, str | None] = {}
        self.names: dict[str, Counter] = defaultdict(Counter)

    def __call__(self, name: str) -> str | None:
        if name not in self.cache:
            s = self.dex.get_species(name)
            self.cache[name] = self.dex.sheet_id(s) if s is not None else None
        root = self.cache[name]
        if root:
            self.names[root][name] += 1
        return root

    def team(self, names) -> tuple[str, ...]:
        return tuple(sorted({x for x in (self(n) for n in names) if x}))

    def name(self, root: str) -> str:
        """The name players see on team preview (the most common one)."""
        if self.names.get(root):
            return self.names[root].most_common(1)[0][0]
        s = self.dex.get_species(root)
        return s.name if s is not None else root


def find_cores(teams: list[tuple[str, ...]], min_teams: int | None = None,
               max_archetypes: int = MAX_ARCHETYPES) -> list[tuple[str, ...]]:
    """Greedy cores: the trio on the most teams, then the most among the teams left, and so on."""
    floor = min_teams if min_teams is not None else max(MIN_TEAMS, round(MIN_SHARE * len(teams)))
    left = [set(t) for t in teams if len(t) >= CORE]
    cores: list[tuple[str, ...]] = []
    while left and len(cores) < max_archetypes:
        counts = Counter()
        for t in left:
            counts.update(combinations(sorted(t), CORE))
        if not counts:
            break
        core, n = max(counts.items(), key=lambda kv: (kv[1], kv[0]))
        if n < floor:
            break
        cores.append(core)
        left = [t for t in left if not set(core) <= t]
    return cores


class Assigner:
    """Which archetype a team belongs to (an index into the cores), or None."""

    def __init__(self, cores: list[tuple[str, ...]], typical: list[list[str]] | None = None):
        self.cores = [set(c) for c in cores]
        self.typical = [set(t) for t in typical] if typical else None
        self.cache: dict[tuple, int | None] = {}

    def __call__(self, roots: tuple[str, ...]) -> int | None:
        if roots in self.cache:
            return self.cache[roots]
        team = set(roots)
        found = next((i for i, c in enumerate(self.cores) if c <= team), None)
        if found is None and self.typical:
            best = None
            for i, (core, six) in enumerate(zip(self.cores, self.typical)):
                overlap = len(team & six)
                if overlap >= LOOSE_OVERLAP and len(team & core) >= CORE - 1:
                    if best is None or overlap > best[0]:
                        best = (overlap, i)
            found = best[1] if best else None
        self.cache[roots] = found
        return found


def _plans(rec: dict, p: str) -> set[str]:
    """Plans this side actually set up in the game."""
    out = set()
    for row in rec.get("weather") or []:
        if len(row) >= 3 and row[2] == p and row[1] in WEATHER:
            out.add(WEATHER[row[1]])
    for row in rec.get("field") or []:
        if len(row) >= 4 and row[3] == p and row[1] in ("fieldstart", "sidestart"):
            label = FIELD.get(row[2]) or SIDE.get(row[2])
            if label:
                out.add(label)
    return out


def _first_turn(rec: dict, p: str, plan: str) -> int | None:
    turns = []
    for row in rec.get("weather") or []:
        if len(row) >= 3 and row[2] == p and WEATHER.get(row[1]) == plan:
            turns.append(row[0])
    for row in rec.get("field") or []:
        if len(row) >= 4 and row[3] == p and row[1] in ("fieldstart", "sidestart") and \
                (FIELD.get(row[2]) or SIDE.get(row[2])) == plan:
            turns.append(row[0])
    return min(turns) if turns else None


def plan_name(plans: dict[str, float]) -> str:
    """'Rain + Tailwind' from the plans an archetype set in enough of its games."""
    named = sorted((p for p in PLAN_ORDER if plans.get(p, 0) >= PLAN_SHARE), key=lambda p: -plans[p])[:2]
    return " + ".join(sorted(named, key=PLAN_ORDER.index)) or "Goodstuffs"


def guide(name: str) -> list[tuple[str, str, str]]:
    """[(plan, what it does, how it's piloted)] for an archetype's plan name."""
    if name == "Goodstuffs":
        return [("Goodstuffs", *GOODSTUFFS)]
    return [(p, *PLAN_GUIDE[p]) for p in name.split(" + ") if p in PLAN_GUIDE]


def _roles(members: dict[str, float], usage, dex: Dex, doubles: bool) -> dict[str, list]:
    """{role: [[name, share of the archetype's teams], ...]} for the support roles its members fill."""
    if usage is None:
        return {}
    from src.roles import species_roles
    out: dict[str, list] = defaultdict(list)
    for name, share in members.items():
        for tag in species_roles(name, usage, dex, doubles):
            if tag.label in ROLE_LABELS:
                out[tag.label].append([name, round(share, 3)])
    return {r: sorted(v, key=lambda x: -x[1])[:3] for r in ROLE_LABELS if (v := out.get(r))}


def build(records: list[dict], dex: Dex, usage=None, tournament_teams: list[dict] | None = None,
          days: int = DAYS, doubles: bool = True) -> dict | None:
    """The archetypes of the last `days` of replays (see the module docstring)."""
    stamped = [r for r in records if r.get("uploadtime")]
    if not stamped:
        return None
    end = max(r["uploadtime"] for r in stamped)
    start = end - days * 86400
    recent = [r for r in stamped if r["uploadtime"] >= start]
    roots = Roots(dex)

    # each player's team once
    team_of: dict[tuple, tuple[str, ...]] = {}
    for r in recent:
        for p in PLAYERS:
            t = roots.team(r["preview"][p])
            team_of.setdefault(((r["players"][p].get("name") or "").lower(), t), t)
    teams = list(team_of.values())
    if not teams:
        return None
    cores = find_cores(teams)
    if not cores:
        return None

    # the usual six of each core, for teams that carry most of it
    strict = Assigner(cores)
    member_counts = [Counter() for _ in cores]
    for t in teams:
        i = strict(t)
        if i is not None:
            member_counts[i].update(t)
    typical = [[x for x, _ in c.most_common(6)] for c in member_counts]
    assign = Assigner(cores, typical)

    n = len(cores)
    acc = [{
        "teams": Counter(), "players": set(), "games": 0, "won": 0, "counted": 0, "rated": 0, "rated_won": 0,
        "expected": 0.0, "plans": Counter(), "plan_games": 0, "plan_turn": defaultdict(list), "megas": Counter(),
        "leads": Counter(), "lead_won": Counter(), "turn1": Counter(), "brought": Counter(), "turns": 0,
        "vs": defaultdict(lambda: [0, 0, 0, 0, 0.0]), "samples": [],
    } for _ in range(n)]
    for t in teams:
        i = assign(t)
        if i is not None:
            acc[i]["teams"].update(t)
            acc[i]["teams"]["__n__"] += 1
    unassigned = sum(1 for t in teams if assign(t) is None)

    # how many teams fill each role (Fake Out, spread damage, Intimidate...), from their members' usual sets
    role_total, role_by = Counter(), [Counter() for _ in cores]
    if usage is not None:
        from src.analysis import meta_role_keys, team_role_keys
        member_roles: dict[str, set[str]] = {}

        def roles_of(root: str) -> set[str]:
            if root not in member_roles:
                member_roles[root] = meta_role_keys(roots.name(root), usage, dex, doubles)
            return member_roles[root]

        for t in teams:
            keys = team_role_keys([roles_of(x) for x in t])
            role_total.update(keys)
            i = assign(t)
            if i is not None:
                role_by[i].update(keys)

    for r in recent:
        sides = {p: assign(roots.team(r["preview"][p])) for p in PLAYERS}
        for p in PLAYERS:
            i = sides[p]
            if i is None:
                continue
            q = "p2" if p == "p1" else "p1"
            a = acc[i]
            won = r["winner"] == p
            a["games"] += 1
            a["players"].add((r["players"][p].get("name") or "").lower())
            if "weather" in r or "field" in r:   # replays parsed before these were kept can't say
                a["plan_games"] += 1
                plans = _plans(r, p)
                a["plans"].update(plans)
                for plan in plans:
                    turn = _first_turn(r, p, plan)
                    if turn is not None:
                        a["plan_turn"][plan].append(turn)
            mega = (r.get("mega") or {}).get(p)
            a["megas"][mega or ""] += 1
            leads = tuple(sorted(r.get("leads", {}).get(p) or []))
            if len(leads) == 2:
                a["leads"][leads] += 1
                a["lead_won"][leads] += won
            a["turn1"].update({m for _, m, *_ in (r.get("turn1") or {}).get(p) or []})
            brought = tuple(sorted(r.get("brought", {}).get(p) or []))
            if len(brought) == 4:
                a["brought"][brought] += 1
            a["turns"] += r.get("turns") or 0
            if r.get("forfeit"):
                continue
            a["counted"] += 1
            a["won"] += won
            own, opp = r["players"][p].get("rating"), r["players"][q].get("rating")
            exp = _expected(own, opp)
            if exp is not None:
                a["rated"] += 1
                a["rated_won"] += won
                a["expected"] += exp
            j = sides[q]
            if j is not None and j != i:
                v = a["vs"][j]   # games, won, rated games, rated wins, expected wins
                v[0] += 1
                v[1] += won
                if exp is not None:
                    v[2] += 1
                    v[3] += won
                    v[4] += exp
            if won and (own or 0) >= SAMPLE_RATING:
                day = datetime.fromtimestamp(r["uploadtime"], timezone.utc).strftime("%Y-%m-%d")
                a["samples"].append((own, day, r["format"].endswith("bo3"), mega, list(r["preview"][p])))

    # tournament teams: each team's archetype and its record
    tour = [{"teams": 0, "wins": 0, "losses": 0, "best": []} for _ in range(n)]
    for t in tournament_teams or []:
        team = roots.team([s.species for s in t["sets"]])
        i = assign(team)
        if i is None:
            continue
        tour[i]["teams"] += 1
        tour[i]["wins"] += int(t.get("wins") or 0)
        tour[i]["losses"] += int(t.get("losses") or 0)
        tour[i]["best"].append(t)

    out = []
    total_teams = len(teams)
    for i, core in enumerate(cores):
        a = acc[i]
        n_teams = a["teams"].pop("__n__", 0)
        if not n_teams or not a["games"]:
            continue
        games = a["games"]
        plans = {k: round(v / a["plan_games"], 3) for k, v in a["plans"].most_common()} if a["plan_games"] else {}
        name = plan_name(plans)
        members = {roots.name(x): round(c / n_teams, 3) for x, c in a["teams"].most_common(10)}
        seen, samples = set(), []
        for own, day, bo3, mega, preview in sorted(a["samples"], key=lambda s: -s[0]):
            key = roots.team(preview)
            if key in seen:
                continue
            seen.add(key)
            samples.append({"rating": own, "date": day, "bo3": bo3, "mega": mega, "team": preview})
            if len(samples) >= 3:
                break
        best = sorted(tour[i]["best"], key=lambda t: (t["placing"] / max(t.get("players") or 1, 1))
                      if t.get("placing") else 1.0)[:3]
        out.append({
            "id": "-".join(core),
            "order": i,   # the greedy order: a team carrying two cores belongs to the earlier one
            "name": name,
            "core": [roots.name(x) for x in core],
            "teams": n_teams,
            "share": round(n_teams / total_teams, 4),
            "players": len(a["players"]),
            "games": games,
            "won": a["won"], "counted": a["counted"],
            "rated": a["rated"], "rated_won": a["rated_won"], "rated_expected": round(a["expected"], 2),
            "plans": plans,
            "plan_turn": {k: round(sorted(v)[len(v) // 2]) for k, v in a["plan_turn"].items() if v},
            "members": members,
            "megas": {k: round(v / games, 3) for k, v in a["megas"].most_common(4) if k},
            "leads": [[list(k), round(v / games, 3), round(a["lead_won"][k] / v, 3)]
                      for k, v in a["leads"].most_common(3)],
            "turn1": {k: round(v / games, 3) for k, v in a["turn1"].most_common(TOP)},
            "brought": [[list(k), round(v / games, 3)] for k, v in a["brought"].most_common(2)],
            "turns": round(a["turns"] / games, 1),
            "vs": {"-".join(cores[j]): [v[0], v[1], v[2], v[3], round(v[4], 2)]
                   for j, v in a["vs"].items() if v[0] >= MIN_VS_GAMES},
            "roles": _roles(members, usage, dex, doubles),
            "role_share": {k: round(v / n_teams, 3) for k, v in role_by[i].most_common()},
            "samples": samples,
            "tournament": {"teams": tour[i]["teams"], "wins": tour[i]["wins"], "losses": tour[i]["losses"],
                           "best": [{"placing": t.get("placing"), "players": t.get("players"),
                                     "wins": t.get("wins"), "losses": t.get("losses"), "date": t["date"],
                                     "team": [s.species for s in t["sets"]]} for t in best]},
        })
    out.sort(key=lambda x: -x["teams"])
    _unique_names(out)
    fmt = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d")  # noqa: E731
    first = min(r["uploadtime"] for r in recent)
    return {"from": fmt(first), "to": fmt(end), "days": days, "teams": total_teams,
            "other": unassigned, "role_share": {k: round(v / total_teams, 3) for k, v in role_total.most_common()},
            "archetypes": out}


def _unique_names(archetypes: list[dict]) -> None:
    """'Rain + Tailwind' alone can name several archetypes: each gets a short title from its core."""
    for a in archetypes:
        a["title"] = f"{a['name']}: {' / '.join(a['core'])}"


def path_for(format_id: str) -> Path:
    return SUMMARY_DIR / f"{format_id}_archetypes.json"


def save(data: dict, format_id: str) -> None:
    path_for(format_id).write_text(json.dumps({"format": format_id, **data}, separators=(",", ":")))


def load(format_id: str) -> dict | None:
    path = path_for(format_id)
    try:
        return json.loads(path.read_text()) if path.exists() else None
    except (OSError, ValueError):
        return None


def closest(names: list[str], data: dict, dex: Dex) -> dict | None:
    """The archetype a team belongs to (by the saved cores and usual sixes), or None for a one-off."""
    roots = Roots(dex)
    arcs = sorted(data.get("archetypes") or [], key=lambda a: a.get("order", 0))
    cores = [tuple(a["id"].split("-")) for a in arcs]
    typical = [[roots(n) for n in list(a["members"])[:6]] for a in arcs]
    i = Assigner(cores, [[x for x in t if x] for t in typical])(roots.team(names))
    return arcs[i] if i is not None else None


def vs_rows(archetype: dict, data: dict) -> list[dict]:
    """Head-to-heads with each other archetype: win rate and the edge over the ratings' prediction."""
    titles = {a["id"]: a["title"] for a in data["archetypes"]}
    rows = []
    for other, (games, won, rated, rated_won, exp) in archetype.get("vs", {}).items():
        if other not in titles:
            continue
        rate = won / games
        edge = (rated_won - exp) / rated if rated >= MIN_VS_GAMES else None
        rows.append({"against": titles[other], "games": games, "win": rate, "edge": edge})
    return sorted(rows, key=lambda r: -(r["edge"] if r["edge"] is not None else r["win"] - 0.5))
