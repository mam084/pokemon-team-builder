"""Win model: game plan vs game plan, and player skill with uncertainty (Dec 2026).

Two additions to src/match_model.py, tested the way it's trained (L2 logistic, both orientations, C by
forward-chaining CV inside the oldest 70% of tournaments, judged once on the newest 30%, paired bootstrap
over test tournaments against the shipped features).

1. Plan vs plan. Each side's game plans from its six (src/core_report.plan_setters: Rain, Sun, Sand, Snow,
   Trick Room, Psychic Terrain, Tailwind). For every pair of different plans P, Q:
       a_P * b_Q - b_P * a_Q      ("my P into their Q", antisymmetric)
   The shipped model knows Trick Room on a slow team, but not sun into rain or Trick Room into Tailwind. On
   ladder replays, Pokemon x opposing plan improved held-out log loss (+0.0010, labs/gem_edge_lab.py notes).
2. Skill with uncertainty. Glicko-1 instead of Elo: each player has a rating and a rating deviation (RD)
   that shrinks with games and grows with time away. The win chance is damped by both players' RD, so a
   1700 who has played 3 games counts for less than a 1700 with 60. Its c (RD growth per day away) and
   starting RD are tuned on the training period's own log loss, like src/ratings.tune.

    PTB_FORMAT=gen9championsvgc2026regmc python labs/plan_skill_lab.py
"""
import math
import sys
from collections import defaultdict
from datetime import date
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np

from src.core_report import plan_setters
from src.dex import load_dex
from src.formats import CURRENT
from src.match_model import FEATURES, SKILL, Logit, _choose, _design, add_skill, build_dataset, metrics, time_split
from src.matchup import SETTERS
from src.ratings import ordered_matches
from src.usage import load_usage

PLANS = [lab for lab, _, _ in SETTERS]
Q = math.log(10) / 400


# ---- Glicko-1 --------------------------------------------------------------------------------------------

def _g(rd):
    return 1 / math.sqrt(1 + 3 * (Q * rd) ** 2 / math.pi ** 2)


def glicko(matches, rd0=200.0, c=10.0, rd_min=40.0):
    """Pre-match [{..., mu1, mu2, rd1, rd2}] in order. RD grows by c per sqrt(day) away (Glicko-1)."""
    mu = defaultdict(lambda: 1500.0)
    rd = defaultdict(lambda: rd0)
    last = {}
    out = []
    for m in matches:
        d = date.fromisoformat(m["date"][:10]).toordinal()
        a, b = m["p1"], m["p2"]
        for p in (a, b):
            if p in last and d > last[p]:
                rd[p] = min(math.sqrt(rd[p] ** 2 + c ** 2 * (d - last[p])), rd0)
            last[p] = d
        out.append({**m, "mu1": mu[a], "mu2": mu[b], "rd1": rd[a], "rd2": rd[b]})
        s = 1.0 if m["winner"] == a else 0.0
        new = {}
        for p, o, sp in ((a, b, s), (b, a, 1 - s)):
            g = _g(rd[o])
            e = 1 / (1 + 10 ** (-g * (mu[p] - mu[o]) / 400))
            d2 = 1 / (Q ** 2 * g ** 2 * e * (1 - e))
            denom = 1 / rd[p] ** 2 + 1 / d2
            new[p] = (mu[p] + Q / denom * g * (sp - e), max(math.sqrt(1 / denom), rd_min))
        for p, (m_, r_) in new.items():
            mu[p], rd[p] = m_, r_
    return out


def glicko_logodds(r):
    """Log-odds of player 1 winning, damped by both RDs."""
    return _g(math.sqrt(r["rd1"] ** 2 + r["rd2"] ** 2)) * (r["mu1"] - r["mu2"]) * Q


def tune_glicko(matches, train_t):
    best = None
    for rd0 in (150.0, 200.0, 250.0, 350.0):
        for c in (0.0, 5.0, 10.0, 20.0):
            rows = [r for r in glicko(matches, rd0, c) if r["tournament"] in train_t]
            ll = 0.0
            for r in rows:
                p = 1 / (1 + math.exp(-glicko_logodds(r)))
                p = min(max(p, 1e-6), 1 - 1e-6)
                ll -= math.log(p if r["winner"] == r["p1"] else 1 - p)
            ll /= len(rows)
            if best is None or ll < best[0]:
                best = (ll, rd0, c)
    return best


# ---- features --------------------------------------------------------------------------------------------

def add_plans(df, setters):
    def flags(species):
        present = {lab for s in species for lab in setters.get(s, [])}
        return {p: float(p in present) for p in PLANS}
    fa = [flags(s) for s in df["species_a"]]
    fb = [flags(s) for s in df["species_b"]]
    cols = []
    for p, q in combinations(PLANS, 2):
        name = f"plan: {p} into {q}"
        df[name] = [x[p] * y[q] - y[p] * x[q] for x, y in zip(fa, fb)]
        if (df[name] != 0).mean() >= 0.005:
            cols.append(name)
    return cols


def add_glicko(df, regulation, train_t):
    matches = ordered_matches(regulation)
    ll, rd0, c = tune_glicko(matches, train_t)
    pre = {(r["tournament"], r.get("phase"), r.get("round"), r["p1"], r["p2"]): r for r in glicko(matches, rd0, c)}
    rows = [pre.get(k) for k in zip(df["tournament"], df["phase"], df["round"], df["p1"], df["p2"])]
    df["skill (Glicko)"] = [glicko_logodds(r) if r else 0.0 for r in rows]
    return rd0, c, ll


def main():
    reg = CURRENT.regulation
    dex, usage = load_dex(reg), load_usage(CURRENT.id, recent=False)
    df = add_skill(build_dataset(reg, CURRENT.id, verbose=False), reg).reset_index(drop=True)
    y = df["won"].to_numpy(float)
    tr, te = time_split(df)
    train_t = set(df[tr]["tournament"])
    plan_cols = add_plans(df, plan_setters(usage, dex))
    rd0, c, ll = add_glicko(df, reg, train_t)
    print(f"{len(df)} matches: train {tr.sum()}, test {te.sum()} ({df[te]['date'].min()} to {df[te]['date'].max()})")
    print(f"plan pairs kept: {len(plan_cols)}; Glicko rd0={rd0} c={c} (train log loss {ll:.4f})")

    variants = {
        "shipped (Elo + team)": SKILL + FEATURES,
        "+ plan vs plan": SKILL + FEATURES + plan_cols,
        "Glicko instead of Elo": ["skill (Glicko)", "experience"] + FEATURES,
        "Glicko + Elo": ["skill (Glicko)"] + SKILL + FEATURES,
        "Glicko + plan vs plan": ["skill (Glicko)", "experience"] + FEATURES + plan_cols,
        "skill only (Elo)": SKILL,
        "skill only (Glicko)": ["skill (Glicko)", "experience"],
    }
    preds, fitted = {}, {}
    for name, feats in variants.items():
        cv, c_, w = _choose(df[tr], feats, [])
        m = Logit(c_, 0, w).fit(_design(df[tr], [], feats), y[tr])
        preds[name] = m.predict(_design(df[te], [], feats))
        fitted[name] = (feats, m)
        r = metrics(preds[name], y[te])
        print(f"{name:24s} C={c_:<7} cv {cv:.5f}  test log loss {r['log_loss']:.5f}  acc {r['accuracy']:.3%}  "
              f"AUC {r['auc']:.3f}", flush=True)

    tour = df[te]["tournament"].to_numpy()
    uniq = np.unique(tour)
    idx = {t: np.flatnonzero(tour == t) for t in uniq}
    yt = y[te]

    def losses(p):
        p = np.clip(p, 1e-6, 1 - 1e-6)
        return -(yt * np.log(p) + (1 - yt) * np.log(1 - p))
    rng = np.random.default_rng(0)
    draws = [np.concatenate([idx[t] for t in rng.choice(uniq, len(uniq))]) for _ in range(2000)]
    for a, b in (("shipped (Elo + team)", "+ plan vs plan"), ("shipped (Elo + team)", "Glicko instead of Elo"),
                 ("shipped (Elo + team)", "Glicko + Elo"), ("shipped (Elo + team)", "Glicko + plan vs plan"),
                 ("skill only (Elo)", "skill only (Glicko)")):
        d = losses(preds[a]) - losses(preds[b])    # positive: b better
        bs = [d[k].mean() for k in draws]
        print(f"{b} vs {a}: log loss gain {d.mean():+.5f} (95% {np.percentile(bs, 2.5):+.5f} to "
              f"{np.percentile(bs, 97.5):+.5f})")

    feats, m = fitted["+ plan vs plan"]
    print("\nplan vs plan effects (win-chance points, '+' = first plan wins):")
    for f, b in zip(feats, m.coef_):
        if f.startswith("plan:"):
            print(f"  {f:40s} {25 * b:+.2f}   (in {(df[f] != 0).mean():.1%} of matches)")


if __name__ == "__main__":
    main()
