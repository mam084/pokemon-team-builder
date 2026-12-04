"""Win model: learn team effects from ladder replays too (Dec 2026).

The learned match model (src/match_model.py) fits its team features on ~13,000 tournament matches with
team lists. Ladder replays have ten times as many rated games with both team previews, but only the six
species: each is stood in by its most common set (src/usage.popular_set), Mega on the first Mega-capable
member, as src/match_model._sides does.

1. Ladder model: skill (ladder rating log-odds) + the shipped team FEATURES, L2 logistic, fitted on ladder
   games before the tournament test window (no overlap). Its C is chosen on the last ladder week before it.
2. Its team part becomes one feature on tournament matches: "ladder team score" = the ladder model's
   log-odds with skill set to 0.
3. Tournament variants, fitted on the oldest 70% (C by forward-chaining CV), judged on the newest 30% with a
   paired bootstrap over tournaments against the shipped model.

    PTB_FORMAT=gen9championsvgc2026regmc python labs/ladder_team_lab.py

Result (Reg M-C, Dec 3 2026): not shipped, see docs/experiments.md ("Team effects from ladder replays").
"""
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np
import pandas as pd

from src.builder import build_members
from src.dex import load_dex
from src.formats import CURRENT
from src.match_model import (FEATURES, SKILL, Logit, _choose, _design, add_skill, build_dataset,
                             matchup_features, metrics, pair_parts, side_profile, time_split)
from src.replays import load_records
from src.usage import load_usage

MIN_RATING = 1100


def ladder_rows(before_ts: float, dex, usage) -> pd.DataFrame:
    cache = {}

    def members(names):
        sets = [usage.popular_set(n, dex) for n in names]
        if any(s is None for s in sets):
            return None
        mega = next((i for i, s in enumerate(sets) if s.is_mega(dex)), None)
        out = []
        for i, s in enumerate(sets):
            key = (s.species, i == mega)
            if key not in cache:
                cache[key] = build_members([s], dex, evolve=0 if i == mega else None)[0]
            out.append(cache[key])
        return out

    rows, t0 = [], time.time()
    for fmt in CURRENT.replays:
        for r in load_records(fmt):
            t = r.get("uploadtime") or 0
            if t >= before_ts or r.get("forfeit") or r.get("winner") not in ("p1", "p2"):
                continue
            prev, pl = r.get("preview") or {}, r["players"]
            if set(prev) != {"p1", "p2"} or len(prev["p1"]) != 6 or len(prev["p2"]) != 6:
                continue
            ra, rb = pl["p1"].get("rating"), pl["p2"].get("rating")
            if not (ra and rb) or min(ra, rb) < MIN_RATING:
                continue
            a, b = members(prev["p1"]), members(prev["p2"])
            if a is None or b is None:
                continue
            row = {"t": t, "won": int(r["winner"] == "p1"), "skill (ladder)": (ra - rb) / 400 * math.log(10)}
            row.update(matchup_features(pair_parts(a, b), a, b))
            pa, pb = side_profile(a), side_profile(b)
            for k in pa:
                row[k] = pa[k] - pb[k]
            rows.append(row)
    print(f"ladder: {len(rows)} games featurized in {time.time() - t0:.0f}s", flush=True)
    return pd.DataFrame(rows)


def main():
    reg = CURRENT.regulation
    dex, usage = load_dex(reg), load_usage(CURRENT.id, recent=False)
    df = add_skill(build_dataset(reg, CURRENT.id, verbose=False), reg).reset_index(drop=True)
    y = df["won"].to_numpy(float)
    tr, te = time_split(df)
    test_start = df[te]["date"].min()
    ts = datetime.strptime(test_start, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()
    print(f"tournaments: train {tr.sum()}, test {te.sum()} (from {test_start})")

    lad = ladder_rows(ts, dex, usage)
    feats_l = ["skill (ladder)"] + FEATURES
    yl = lad["won"].to_numpy(float)
    val = lad["t"] >= ts - 7 * 86400
    best = None
    for c in (0.001, 0.003, 0.01, 0.03, 0.1, 1.0):
        m = Logit(c).fit(_design(lad[~val], [], feats_l), yl[~val])
        ll = metrics(m.predict(_design(lad[val], [], feats_l)), yl[val])["log_loss"]
        base = Logit(c).fit(_design(lad[~val], [], ["skill (ladder)"]), yl[~val])
        ll0 = metrics(base.predict(_design(lad[val], [], ["skill (ladder)"])), yl[val])["log_loss"]
        print(f"  ladder C={c}: last-week log loss {ll:.5f} (ladder skill only {ll0:.5f})", flush=True)
        if best is None or ll < best[0]:
            best = (ll, c)
    lm = Logit(best[1]).fit(_design(lad, [], feats_l), yl)
    print("ladder team coefficients (largest):")
    for f, b in sorted(zip(feats_l, lm.coef_), key=lambda z: -abs(z[1] * np.sqrt((lad[z[0]] ** 2).mean())))[:10]:
        print(f"  {f:32s} {b:+.4f}")

    team_coef = lm.coef_[1:]
    df["ladder team score"] = _design(df, [], FEATURES) @ team_coef

    variants = {
        "shipped (skill + team)": SKILL + FEATURES,
        "+ ladder team score": SKILL + FEATURES + ["ladder team score"],
        "skill + ladder team score only": SKILL + ["ladder team score"],
        "skill only": SKILL,
    }
    preds = {}
    for name, feats in variants.items():
        cv, c, w = _choose(df[tr], feats, [])
        m = Logit(c, 0, w).fit(_design(df[tr], [], feats), y[tr])
        preds[name] = m.predict(_design(df[te], [], feats))
        r = metrics(preds[name], y[te])
        print(f"{name:32s} C={c:<6} cv {cv:.5f}  test log loss {r['log_loss']:.5f}  acc {r['accuracy']:.3%}  "
              f"AUC {r['auc']:.3f}", flush=True)

    yt = y[te]
    tour = df[te]["tournament"].to_numpy()
    uniq = np.unique(tour)
    idx = {t: np.flatnonzero(tour == t) for t in uniq}
    rng = np.random.default_rng(0)
    draws = [np.concatenate([idx[t] for t in rng.choice(uniq, len(uniq))]) for _ in range(2000)]

    def losses(p):
        p = np.clip(p, 1e-6, 1 - 1e-6)
        return -(yt * np.log(p) + (1 - yt) * np.log(1 - p))
    for a, b in (("shipped (skill + team)", "+ ladder team score"),
                 ("shipped (skill + team)", "skill + ladder team score only"),
                 ("skill only", "skill + ladder team score only"),
                 ("skill only", "shipped (skill + team)")):
        d = losses(preds[a]) - losses(preds[b])
        bs = [d[k].mean() for k in draws]
        print(f"{b} vs {a}: log loss gain {d.mean():+.5f} (95% {np.percentile(bs, 2.5):+.5f} to "
              f"{np.percentile(bs, 97.5):+.5f})")


if __name__ == "__main__":
    main()
