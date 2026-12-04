"""
ratings.py

Player skill ratings from Limitless results, so the match model can tell "this
team won" apart from "this player won".

An Elo rating per player, updated match by match in date / round order over
every Limitless match (with or without team lists). Every match gets each
player's rating *before* it was played, so a rating never sees the result it
is used to predict. New players start at 1500 and move faster (a bigger K)
until they have a few games:

    K = K_BASE * (1 + NEW_BOOST / (1 + games played))

K_BASE is chosen to predict best on the older tournaments only.

Also a Glicko-1 rating (Dec 2026, labs/plan_skill_lab.py): a rating plus a rating deviation (RD) that
shrinks with games and grows with days away, so the win chance between two players is damped by how sure
we are of both. Next to Elo in the match model it improved held-out log loss by +0.0014 (95% +0.0004 to
+0.0024) and helped at every train / test split tried. Its starting RD and growth per day are tuned on
the older tournaments only.

    python -m src.ratings      # tune K on the training period, print accuracy
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import date
from pathlib import Path

from src.formats import CURRENT

TOURNAMENT_DIR = Path(__file__).resolve().parent.parent / "data" / "tournaments"
START = 1500.0
K_BASE = 32.0   # tuned on the older tournaments (python -m src.ratings)
NEW_BOOST = 1.0


def expected(diff: float) -> float:
    """P(win) for a rating difference, standard Elo scale."""
    return 1 / (1 + 10 ** (-diff / 400))


def ordered_matches(regulation: str) -> list[dict]:
    """Every decided match, oldest first (by tournament date, then phase, then round)."""
    teams = json.loads((TOURNAMENT_DIR / f"{regulation}.json").read_text())["teams"]
    dates = {t["tournament"]: t["date"] for t in teams}
    matches = json.loads((TOURNAMENT_DIR / f"{regulation}_matches.json").read_text())["matches"]
    decided = [m for m in matches if m["winner"] in (m["p1"], m["p2"]) and m["tournament"] in dates]
    for m in decided:
        m["date"] = dates[m["tournament"]]
    return sorted(decided, key=lambda m: (m["date"], m["tournament"], m.get("phase") or 0, m.get("round") or 0))


def run(matches: list[dict], k_base: float = K_BASE, new_boost: float = NEW_BOOST) -> list[dict]:
    """Pre-match ratings for every match: [{..., r1, r2, g1, g2}] in the same order."""
    rating: dict[str, float] = defaultdict(lambda: START)
    games: dict[str, int] = defaultdict(int)
    out = []
    for m in matches:
        a, b = m["p1"], m["p2"]
        ra, rb, ga, gb = rating[a], rating[b], games[a], games[b]
        out.append({**m, "r1": ra, "r2": rb, "g1": ga, "g2": gb})
        score = 1.0 if m["winner"] == a else 0.0
        e = expected(ra - rb)
        rating[a] = ra + k_base * (1 + new_boost / (1 + ga)) * (score - e)
        rating[b] = rb + k_base * (1 + new_boost / (1 + gb)) * ((1 - score) - (1 - e))
        games[a], games[b] = ga + 1, gb + 1
    return out


def log_loss(rows: list[dict]) -> float:
    total = 0.0
    for r in rows:
        p = min(max(expected(r["r1"] - r["r2"]), 1e-6), 1 - 1e-6)
        total += -math.log(p if r["winner"] == r["p1"] else 1 - p)
    return total / len(rows)


def tune(regulation: str = CURRENT.regulation, train_share: float = 0.7) -> dict:
    """Pick K_BASE / NEW_BOOST by log loss on the older tournaments only."""
    matches = ordered_matches(regulation)
    tournaments = list(dict.fromkeys(m["tournament"] for m in matches))
    train_t = set(tournaments[: round(len(tournaments) * train_share)])
    best = None
    for k in (8, 12, 16, 24, 32, 48):
        for boost in (0, 1, 3, 6):
            rows = [r for r in run(matches, k, boost) if r["tournament"] in train_t]
            loss = log_loss(rows)
            if best is None or loss < best[0]:
                best = (loss, k, boost)
    return {"train_log_loss": round(best[0], 5), "k_base": best[1], "new_boost": best[2]}


# ---- Glicko-1 --------------------------------------------------------------------------------------------

Q = math.log(10) / 400
RD_MIN = 40.0


def _g(rd: float) -> float:
    return 1 / math.sqrt(1 + 3 * (Q * rd) ** 2 / math.pi ** 2)


def glicko(matches: list[dict], rd0: float = 150.0, c: float = 20.0) -> list[dict]:
    """Pre-match Glicko ratings for every match: [{..., mu1, mu2, rd1, rd2}] in the same order.
    New players start at 1500 with RD rd0; a player's RD grows by c per sqrt(day) away, up to rd0."""
    mu: dict[str, float] = defaultdict(lambda: START)
    rd: dict[str, float] = defaultdict(lambda: rd0)
    last: dict[str, int] = {}
    out = []
    for m in matches:
        day = date.fromisoformat(str(m["date"])[:10]).toordinal()
        a, b = m["p1"], m["p2"]
        for p in (a, b):
            if p in last and day > last[p]:
                rd[p] = min(math.sqrt(rd[p] ** 2 + c ** 2 * (day - last[p])), rd0)
            last[p] = day
        out.append({**m, "mu1": mu[a], "mu2": mu[b], "rd1": rd[a], "rd2": rd[b]})
        s = 1.0 if m["winner"] == a else 0.0
        new = {}
        for p, o, sp in ((a, b, s), (b, a, 1 - s)):
            g = _g(rd[o])
            e = 1 / (1 + 10 ** (-g * (mu[p] - mu[o]) / 400))
            d2 = 1 / (Q ** 2 * g ** 2 * e * (1 - e))
            denom = 1 / rd[p] ** 2 + 1 / d2
            new[p] = (mu[p] + Q / denom * g * (sp - e), max(math.sqrt(1 / denom), RD_MIN))
        for p, (m_, r_) in new.items():
            mu[p], rd[p] = m_, r_
    return out


def glicko_logodds(r: dict) -> float:
    """Log-odds that player 1 wins, damped by both players' RD."""
    return _g(math.sqrt(r["rd1"] ** 2 + r["rd2"] ** 2)) * (r["mu1"] - r["mu2"]) * Q


def tune_glicko(matches: list[dict], train_share: float = 0.7) -> dict:
    """Pick the starting RD and its growth per day by log loss on the older tournaments only."""
    tournaments = list(dict.fromkeys(m["tournament"] for m in matches))
    train_t = set(tournaments[: round(len(tournaments) * train_share)])
    best = None
    for rd0 in (150.0, 200.0, 250.0, 350.0):
        for c in (0.0, 5.0, 10.0, 20.0):
            total, n = 0.0, 0
            for r in glicko(matches, rd0, c):
                if r["tournament"] not in train_t:
                    continue
                p = min(max(1 / (1 + math.exp(-glicko_logodds(r))), 1e-6), 1 - 1e-6)
                total -= math.log(p if r["winner"] == r["p1"] else 1 - p)
                n += 1
            if n and (best is None or total / n < best[0]):
                best = (total / n, rd0, c)
    if best is None:
        return {"train_log_loss": None, "rd0": 150.0, "c": 20.0}
    return {"train_log_loss": round(best[0], 5), "rd0": best[1], "c": best[2]}


if __name__ == "__main__":
    print(tune())
    print(tune_glicko(ordered_matches(CURRENT.regulation)))
