"""Clean ladder edges for Hidden gems: tested on the held-out week (Dec 2026).

The old edge bonus (EDGE_WEIGHT, src/core_report.replay_index) is won - expected over games where a
Pokemon was *brought*, one Pokemon at a time. Two problems:
  1. Replays only show Pokemon sent out: losers reveal all four 96% of the time, winners 79%, so a
     Pokemon that often sits unrevealed in the back during wins looks worse than it is.
  2. A rare Pokemon on a strong team takes credit for its teammates.
src/gem_edges.py fits every Pokemon on the six at once, with both players' ratings, ridge-penalised.

1. Choose the ridge strength C: fit on replays before CUT - 7 days, log loss on the week before CUT.
2. Do the edges predict held-out games? Log loss on the held-out week (from CUT), ratings alone vs
   ratings + edges, all games and games with a Pokemon on under 3% of teams.
3. The builder test of labs/offmeta_lab.py (per_game): Hidden gems and Off-meta with no edge, the old
   edges and the clean ones, at several weights.

    PTB_FORMAT=gen9championsvgc2026regmc python labs/gem_edge_lab.py [--builder] [--shipped-c] [--cut YYYY-MM-DD]

--cut sets the first day of the held-out week (default: labs/offmeta_lab.CUT, 2026-11-12 for Reg M-C);
for a new regulation, use the day a week before its newest replays.

Result (Reg M-C, Dec 3 2026): tested, not shipped. See docs/experiments.md, "Clean ladder edges".
"""
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np

import labs.offmeta_lab as OFF
import src.builder as B
import src.gem_edges as G
from labs.offmeta_lab import per_game
from src.dex import load_dex
from src.formats import CURRENT
from src.replays import load_records

DAY = 86400
KEEP = ("uploadtime", "players", "winner", "forfeit", "preview")


def records(dex):
    out = []
    for f in CURRENT.replays:
        for r in load_records(f):
            out.append({k: r[k] for k in KEEP if k in r})
    return out


def log_loss(rows, fitted, edges_on=True):
    e, a_r = fitted["edges"], fitted["rating"]
    out = []
    for gap, a, b, y in rows:
        z = a_r * gap
        if edges_on:
            z += (sum(e.get(m, 0.0) for m in a - b) - sum(e.get(m, 0.0) for m in b - a)) / G.POINTS
        p = min(max(1 / (1 + np.exp(-z)), 1e-6), 1 - 1e-6)
        out.append(-np.log(p if y else 1 - p))
    return np.array(out)


def main(builder: bool):
    dex = load_dex(CURRENT.regulation)
    if "--cut" in sys.argv:
        OFF.CUT = sys.argv[sys.argv.index("--cut") + 1]   # per_game reads it from the module
    cut = datetime.strptime(OFF.CUT, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()
    recs = records(dex)
    before = [r for r in recs if (r.get("uploadtime") or 0) < cut]
    week = [r for r in recs if cut <= (r.get("uploadtime") or 0) < cut + 7 * DAY]
    tune_tr = G.games([r for r in before if r["uploadtime"] < cut - 7 * DAY], dex)
    tune_va = G.games([r for r in before if r["uploadtime"] >= cut - 7 * DAY], dex)
    print(f"tuning: {len(tune_tr)} games to fit, {len(tune_va)} to choose C")
    best = None
    for c in (0.0003, 0.001, 0.002, 0.005, 0.01):
        f = G.fit(tune_tr, c=c)
        v = log_loss(tune_va, f).mean()
        print(f"  C={c}: log loss {v:.5f} (ratings alone {log_loss(tune_va, f, False).mean():.5f})")
        if best is None or v < best[0]:
            best = (v, c)
    c = best[1]
    print(f"chosen C={c} (shipped: {G.C})")

    if "--shipped-c" in sys.argv:
        c = G.C
    fitted = G.fit(G.games(before, dex), c=c)
    test = G.games(week, dex)
    seen = Counter(m for _, a, b, _ in G.games(before, dex) for m in (*a, *b))
    total = sum(seen.values()) / 6
    rare = {m for m, k in seen.items() if k / total < 0.03}
    base_only = G.fit(G.games(before, dex), c=1e-9)   # edges ~0: ratings alone, same rating scale
    l0, l1 = log_loss(test, base_only, False), log_loss(test, fitted)
    rng = np.random.default_rng(0)
    for label, mask in (("all games", np.ones(len(test), bool)),
                        ("a Pokemon under 3% on either team", np.array([bool((a | b) & rare) for _, a, b, _ in test]))):
        d = (l0 - l1)[mask]
        bs = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(1000)]
        print(f"held-out week, {label} ({mask.sum()}): log loss gain {d.mean():+.5f} "
              f"(95% {np.percentile(bs, 2.5):+.5f} to {np.percentile(bs, 97.5):+.5f})")
    top = sorted(((m, e) for m, e in fitted["edges"].items() if m in rare), key=lambda kv: -kv[1])[:12]
    print("top rare edges (pre-week):", ", ".join(f"{m} {e:+.1f}" for m, e in top))

    if not builder:
        return
    clean = fitted["edges"]

    def clean_edge(pset, dex_, usage):
        s = dex_.get_species(pset.species)
        return clean.get(dex_.sheet_id(s), 0.0) if s is not None else 0.0

    variants = [("hidden, no edge", "hidden", {"EDGE_WEIGHT": 0.0})]
    for w in (2.0, 5.0):
        variants.append((f"hidden, old edge {w:g}", "hidden", {"EDGE_WEIGHT": w}))
    for w in (2.0, 5.0, 10.0):
        variants.append((f"hidden, clean edge {w:g}", "hidden", {"EDGE_WEIGHT": w, "_edge": clean_edge}))
    variants += [("off-meta, no edge", "neutral", {"EDGE_WEIGHT": 0.0}),
                 ("off-meta, clean edge 5", "neutral", {"EDGE_WEIGHT": 5.0, "_edge": clean_edge})]
    per_game(variants=variants)


if __name__ == "__main__":
    main("--builder" in sys.argv)
