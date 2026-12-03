"""
gem_edges.py

Each Pokemon's ladder edge: how much it adds to a team's win chance after accounting for both players'
ratings and for every other Pokemon on both teams. Used by the builder to rank Hidden gems picks.

One logistic regression over rated ladder and Bo3 games, on (player 1 - player 2) differences:

    logit P(p1 wins) = a * rating gap + sum of edges on p1's six - sum of edges on p2's six

Every Pokemon is fitted together, so a rare Pokemon on a strong team doesn't take credit for its
teammates. The edges are ridge-penalised (the rating term is not), so a Pokemon with few games stays
near 0 until the data says otherwise.

Why the six from team preview and not the four brought: replays only show Pokemon that were sent out.
Losers reveal all four 96% of the time and winners 79% (Reg M-C), so "brought" leans toward the result;
the six are known before the game.

Edges are in points of win chance near 50% (25 x the log-odds coefficient). numpy only, so the app and
the data refresh wouldn't need scikit-learn if it ships.

    python -m src.gem_edges      # fit on the current regulation, print the top edges
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from src.formats import CURRENT

MODEL_DIR = Path(__file__).resolve().parent.parent / "data" / "evaluation"
# Ridge strength (sklearn's C; larger = less shrinkage). Pooled best over six rolling weeks of Reg M-C
# for games with a rare Pokemon (labs/gem_edge_lab.py). Not used by the app yet: tested, not shipped.
C = 0.001
MIN_GAMES = 20   # Pokemon seen on fewer team previews than this get no edge (0)
POINTS = 25.0    # log-odds -> points of win chance near 50%


def games(records: list[dict], dex) -> list[tuple]:
    """[(rating gap in log-odds, p1 roots, p2 roots, p1 won)] from rated, unforfeited games with both previews."""
    cache: dict[str, str | None] = {}

    def root(name):
        if name not in cache:
            s = dex.get_species(name)
            cache[name] = dex.sheet_id(s) if s is not None else None
        return cache[name]

    out = []
    for r in records:
        prev, pl = r.get("preview") or {}, r.get("players") or {}
        if set(prev) != {"p1", "p2"} or r.get("winner") not in ("p1", "p2") or r.get("forfeit"):
            continue
        ra, rb = (pl.get(p, {}).get("rating") for p in ("p1", "p2"))
        if not (ra and rb):
            continue
        a = frozenset(x for x in map(root, prev["p1"]) if x)
        b = frozenset(x for x in map(root, prev["p2"]) if x)
        out.append(((ra - rb) / 400 * np.log(10), a, b, int(r["winner"] == "p1")))
    return out


def _design(rows, idx):
    X = np.zeros((len(rows), 1 + len(idx)), dtype=np.float32)
    for n, (gap, a, b, _) in enumerate(rows):
        X[n, 0] = gap
        for m in a - b:
            if m in idx:
                X[n, 1 + idx[m]] = 1.0
        for m in b - a:
            if m in idx:
                X[n, 1 + idx[m]] = -1.0
    return X


def fit(rows, c: float = C, min_games: int = MIN_GAMES, iters: int = 30) -> dict:
    """{"edges": {root: points}, "rating": coefficient, "games": n} by Newton's method.

    Minimises C * sum(log loss) * 2 + 0.5 * |edges|^2 (sklearn's scale on symmetric, doubled rows; the
    rating term unpenalised). No intercept: the sides are symmetric."""
    from collections import Counter
    seen = Counter(m for _, a, b, _ in rows for m in (*a, *b))
    mons = sorted(m for m, k in seen.items() if k >= min_games)
    idx = {m: i for i, m in enumerate(mons)}
    if not rows:
        return {"edges": {}, "rating": 0.0, "games": 0}
    X = _design(rows, idx).astype(np.float64)
    y = np.array([r[3] for r in rows], float)
    k = X.shape[1]
    lam = np.full(k, 1.0 / (2 * c))
    lam[0] = 0.0
    w = np.zeros(k)
    for _ in range(iters):
        p = 1 / (1 + np.exp(-(X @ w)))
        grad = X.T @ (p - y) + lam * w
        H = (X * (p * (1 - p))[:, None]).T @ X + np.diag(lam) + 1e-9 * np.eye(k)
        step = np.linalg.solve(H, grad)
        w -= step
        if np.abs(step).max() < 1e-7:
            break
    return {"edges": {m: round(float(POINTS * w[1 + i]), 3) for m, i in idx.items()},
            "rating": float(w[0]), "games": len(rows)}


def path(regulation: str) -> Path:
    return MODEL_DIR / f"{regulation}_gem_edges.json"


def load(regulation: str) -> dict[str, float] | None:
    """{sheet id: edge in points} from the saved fit, or None."""
    p = path(regulation)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text()).get("edges") or None
    except (OSError, ValueError):
        return None


if __name__ == "__main__":
    from src.dex import load_dex
    from src.replays import load_records
    dex = load_dex(CURRENT.regulation)
    recs = [r for f in CURRENT.replays for r in load_records(f)]
    out = fit(games(recs, dex))
    print(f"{out['games']} games")
    for m, e in sorted(out["edges"].items(), key=lambda kv: -kv[1])[:20]:
        print(f"  {m:24s} {e:+.2f}")
