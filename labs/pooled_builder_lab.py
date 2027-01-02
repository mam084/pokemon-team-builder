"""Pooled, paired builder test: several held-out weeks, variants compared on the same games (Dec 2026).

labs/offmeta_lab.py --per-game judges one held-out week, and each variant gets its own interval. Its 90%
intervals are about +-1.3 points, too wide to see the half-point changes a builder tweak can make. Here:

1. Pooled weeks. For each cut (default: four weeks of Reg M-C), every model the builder uses is fitted on
   data from before the cut (teammates, co-occurrence, sheet sets, and the learned match model, refitted on
   pre-cut tournaments with the shipped settings), and the following week is held out.
2. Paired. Every variant is scored on the same team-games: for each held-out game whose team holds a core,
   x = how many of the team's other five the variant's teams share (best of its teams), y = won - rating-
   predicted. Slope of y on x, in points of win chance per shared Pokemon; the difference of two variants'
   slopes gets its interval from one bootstrap over (week, player) clusters, resampled jointly, so the
   noise both variants share cancels.

    PTB_FORMAT=gen9championsvgc2026regmc python labs/pooled_builder_lab.py [--cuts 2026-11-12,2026-11-19]

Each week is saved to .cache/pooled_builder_lab/ as it finishes, so a run that stops can resume.
Result (Reg M-C, Dec 3 2026): no ranking rule beat the shipped builds; see docs/experiments.md.

The "clean edge" variants are Hidden gems with the builder's edge bonus read from src/gem_edges.py, fitted
on the replays before each week's cut (as labs/gem_edge_lab.py does). With no saved match model for the
regulation (a new one), the variants that need it (win chance, rating) are skipped.
"""
import copy
import pickle
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np

import labs.offmeta_lab as OFF
import src.builder as B
import src.gem_edges as G
from src import team_rating as R
from src.builder import build_teams
from src.cooccurrence import Cooccurrence
from src.dex import load_dex
from src.evaluate import load_tournament_teams
from src.formats import CURRENT
from src.match_model import FEATURES, SKILL, Logit, _design, add_skill, build_dataset, load_model
from src.matchup import build_archetypes
from src.sheet_sets import sheet_sets_from
from src.usage import load_usage

SAVE_DIR = Path(__file__).resolve().parent.parent / ".cache" / "pooled_builder_lab"
CUTS = ("2026-11-12", "2026-11-19", "2026-11-25")   # tournament matches with team lists start Nov 10
MIN_GAMES, MIN_RATING = 30, 1100


def precut_match_model(cut: str, saved: dict) -> dict:
    """The shipped match model's settings, refitted on tournaments before the cut."""
    df = add_skill(build_dataset(CURRENT.regulation, CURRENT.id, verbose=False), CURRENT.regulation)
    tr = df[df["date"].astype(str) < cut]
    feats = saved["model"]["features"]
    s = saved["settings"]
    m = Logit(s["C"], 0, s.get("shrink", 1.0)).fit(_design(tr, [], feats), tr["won"].to_numpy(float))
    out = copy.deepcopy(saved)
    out["model"]["coef"] = [float(b) for b in m.coef_]
    out["model"]["species"] = []
    return out, len(tr)


def setup(cut: str):
    reg = CURRENT.regulation
    dex, usage = load_dex(reg), load_usage(CURRENT.id, recent=False)
    teams = load_tournament_teams(reg, dex)
    cut_ts = datetime.strptime(cut, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()
    OFF.CUT = cut
    before, after = OFF._records_split(cut_ts)
    after = [r for r in after if (r.get("uploadtime") or 0) < cut_ts + 7 * 86400]
    usage.teammates = OFF._teammates(before, teams, dex)
    usage.cooc = Cooccurrence([t["sets"] for t in teams if t["date"] < cut], dex)
    usage.sheet_sets = sheet_sets_from([t for t in teams if t["date"] < cut], [r for r in before if r.get("sheets")],
                                       dex, end=cut, days=30)
    root = lambda n: dex.sheet_id(dex.get_species(n)) if dex.get_species(n) else None  # noqa: E731
    name_of = {}
    for n in usage.team_sheet_usage(dex):
        name_of.setdefault(root(n), n)
    share = {root(n): v for n, v in usage.team_sheet_usage(dex).items()}
    usage.clean_edges = G.fit(G.games(before, dex))["edges"]   # pre-cut only, shipped C
    games = []
    for r in after:
        if r.get("forfeit"):
            continue
        ra, rb = (r["players"][p].get("rating") or 0 for p in ("p1", "p2"))
        if min(ra, rb) < MIN_RATING:
            continue
        for p, own, opp in (("p1", ra, rb), ("p2", rb, ra)):
            roots = frozenset(x for x in (root(s) for s in r["preview"][p]) if x)
            if len(roots) != 6:
                continue
            exp = 1 / (1 + 10 ** ((opp - own) / 400))
            games.append((f"{cut}:{r['players'][p]['name'].lower()}", roots, (r["winner"] == p) - exp))
    count = Counter(x for _, roots, _ in games for x in roots)
    cores = [c for c, n in count.items() if n >= MIN_GAMES and c in name_of and usage.popular_set(name_of[c], dex)]
    del before, after
    return dex, usage, root, name_of, share, games, cores


# ---- variants: (label, mode, build function) ----------------------------------------------------------

def plain(mode):
    def f(core, dex, usage, ctx):
        return build_teams(core, dex, usage, mode=mode)
    return f


def pick_by(mode, key, pool=9, keep=3):
    """Build `pool` teams, keep the `keep` best by key(team) - the learned win chance or the team rating."""
    def f(core, dex, usage, ctx):
        cache = ctx.setdefault("pools", {})
        if (mode, core) not in cache:   # one pool per core, shared by every ranking
            cache[(mode, core)] = build_teams(core, dex, usage, mode=mode, alternatives=pool)
        teams = cache[(mode, core)]
        if not teams:
            return teams
        scored = [(key(t, dex, usage, ctx), i, t) for i, t in enumerate(teams)]
        scored.sort(key=lambda z: (-z[0], z[1]))
        return [t for _, _, t in scored[:keep]]
    return f


def clean_edge(mode, weight):
    """build_teams with EDGE_WEIGHT = weight and the edge read from the pre-cut clean edges."""
    def f(core, dex, usage, ctx):
        clean = usage.clean_edges

        def edge(pset, dex_, usage_):
            s = dex_.get_species(pset.species)
            return clean.get(dex_.sheet_id(s), 0.0) if s is not None else 0.0
        old = B.EDGE_WEIGHT, B._edge
        B.EDGE_WEIGHT, B._edge = weight, edge
        try:
            return build_teams(core, dex, usage, mode=mode)
        finally:
            B.EDGE_WEIGHT, B._edge = old
    return f


def chance(t, dex, usage, ctx):
    return R.learned_vs_meta(t.sets, dex, usage, ctx["model"], ctx["sides"], ctx["weights"])


def rating(t, dex, usage, ctx):
    fit = R.teammate_fit(t.sets, dex, usage.teammates)
    if fit is None:
        return -1e9
    return R.combined(fit, chance(t, dex, usage, ctx), ctx["ref"])


def fit_only(t, dex, usage, ctx):
    fit = R.teammate_fit(t.sets, dex, usage.teammates)
    return -1e9 if fit is None else fit


VARIANTS = [
    ("hidden", "hidden", plain("hidden")),
    ("hidden: best 3 of 9 by win chance", "hidden", pick_by("hidden", chance)),
    ("hidden: best 3 of 9 by rating", "hidden", pick_by("hidden", rating)),
    ("hidden: first 3 of 9 by fit", "hidden", pick_by("hidden", fit_only)),
    ("off-meta", "neutral", plain("neutral")),
    ("off-meta: best 3 of 9 by win chance", "neutral", pick_by("neutral", chance)),
    ("hidden: clean edge 2", "hidden", clean_edge("hidden", 2.0)),
    ("hidden: clean edge 5", "hidden", clean_edge("hidden", 5.0)),
    ("hidden: clean edge 10", "hidden", clean_edge("hidden", 10.0)),
]
NEEDS_MODEL = {"hidden: best 3 of 9 by win chance", "hidden: best 3 of 9 by rating",
               "off-meta: best 3 of 9 by win chance"}


def slope(x, y):
    xc = x - x.mean()
    d = (xc ** 2).sum()
    return 0.0 if d == 0 else float((xc * (y - y.mean())).sum() / d)


def main(cuts=CUTS, variants=VARIANTS, boot=1000, only_buckets=None):
    saved = load_model(CURRENT.regulation)
    ref = R.load_reference(CURRENT.regulation)
    if saved is None or ref is None:   # a new regulation: no learned match model yet
        print(f"no match model for {CURRENT.regulation}: skipping {', '.join(sorted(NEEDS_MODEL))}")
        variants = [v for v in variants if v[0] not in NEEDS_MODEL]
    rows = defaultdict(list)    # label -> [(cluster, x, y, bucket)]
    t0 = time.time()
    for cut in cuts:
        saved_rows = SAVE_DIR / f"pooled_rows_{CURRENT.regulation}_{cut}.pkl"
        if saved_rows.exists():   # a week already built (the run can resume)
            for lab, r in pickle.loads(saved_rows.read_bytes()).items():
                rows[lab] += r
            print(f"{cut}: loaded saved rows", flush=True)
            continue
        week = defaultdict(list)
        dex, usage, root, name_of, share, games, cores = setup(cut)
        if saved is not None and ref is not None:
            model, n_tr = precut_match_model(cut, saved)
            sides, weights = R.meta_sides(build_archetypes(usage, dex, team_size=6), usage, dex)
            ctx = {"model": model, "sides": sides, "weights": weights, "ref": ref}
        else:
            ctx, n_tr = {}, 0
        print(f"{cut}: {len(games)} team-games, {len(cores)} cores, match model on {n_tr} pre-cut matches "
              f"[{time.time() - t0:.0f}s]", flush=True)
        core_set = set(cores)
        for label, mode, fn in variants:
            built = {}
            for c in cores:
                built[c] = [{root(p.species) for p in b.sets} - {c} for b in fn(name_of[c], dex, usage, ctx)]
            for who, roots, res in games:
                for c in roots & core_set:
                    if built.get(c):
                        u = share.get(c, 0)
                        bucket = "under 3%" if u < 3 else "3%+"
                        week[label].append((who, max(len((roots - {c}) & s) for s in built[c]), res, bucket))
            print(f"  built {label} [{time.time() - t0:.0f}s]", flush=True)
        SAVE_DIR.mkdir(parents=True, exist_ok=True)
        saved_rows.write_bytes(pickle.dumps(dict(week)))
        for lab, r in week.items():
            rows[lab] += r
        del usage
    report(rows, variants, boot)


def report(rows, variants, boot=1000):
    labels = [v[0] for v in variants]
    base_of = {lab: ("hidden" if lab.startswith("hidden") else "off-meta") for lab in labels}
    for bucket in ("all", "under 3%", "3%+"):
        print(f"\n== cores used {bucket} ==")
        data = {}
        for lab in labels:
            r = [z for z in rows[lab] if bucket == "all" or z[3] == bucket]
            data[lab] = (np.array([z[0] for z in r]), np.array([z[1] for z in r], float), np.array([z[2] for z in r]))
        if any(len(d[0]) < 50 for d in data.values()):
            print("  too few games")
            continue
        # same rows in every variant of a mode (same games, same cores): check, then pair
        for lab in labels:
            who, x, y = data[lab]
            base = base_of[lab]
            bw, bx, by = data[base]
            paired = len(bx) == len(x) and (bw == who).all()
            uniq = np.unique(who)
            idx = {w: np.flatnonzero(who == w) for w in uniq}
            rng = np.random.default_rng(0)
            bs, bd = [], []
            for _ in range(boot):
                pick = np.concatenate([idx[w] for w in rng.choice(uniq, len(uniq))])
                s = slope(x[pick], y[pick])
                bs.append(s)
                if paired and lab != base:
                    bd.append(s - slope(bx[pick], y[pick]))
            line = (f"{lab:38s} n={len(x):6d} shared {x.mean():.2f}/5  slope {100 * slope(x, y):+.2f} "
                    f"(90% {100 * np.percentile(bs, 5):+.2f} to {100 * np.percentile(bs, 95):+.2f})")
            if bd:
                d = 100 * (slope(x, y) - slope(bx, y))
                line += (f"  vs {base}: {d:+.2f} (90% {100 * np.percentile(bd, 5):+.2f} to "
                         f"{100 * np.percentile(bd, 95):+.2f})")
            print(line, flush=True)


if __name__ == "__main__":
    cuts = CUTS
    if "--cuts" in sys.argv:
        cuts = tuple(sys.argv[sys.argv.index("--cuts") + 1].split(","))
    main(cuts)
