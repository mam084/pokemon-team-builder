"""Archetypes (src/archetypes.py), the Archetypes tab and the Pokémon tab's By role section."""

import os
import unittest
from pathlib import Path

os.environ.setdefault("PTB_WARMUP", "0")
os.environ.setdefault("PTB_FORMAT", "gen9championsvgc2026regmc")

from src import archetypes as A  # noqa: E402

APP = str(Path(__file__).resolve().parent.parent / "app.py")

RAIN = ["Pelipper", "Archaludon", "Golisopod"]
TR = ["Hatterene", "Indeedee-F", "Torkoal"]
FILLER = ["Garchomp", "Incineroar", "Sneasler", "Kingambit", "Rillaboom", "Whimsicott", "Gholdengo", "Milotic"]


def three(i: int) -> list[str]:
    """Three fillers that rotate, so no filler is on every team of a core."""
    return [FILLER[(i + k) % len(FILLER)] for k in range(3)]


def record(i: int, p1: list[str], p2: list[str], winner: str = "p1", rain_side: str | None = "p1",
           tr_side: str | None = None) -> dict:
    weather = [[0, "RainDance", rain_side, "Pelipper"]] if rain_side else []
    field = [[1, "fieldstart", "Trick Room", tr_side, "Hatterene"]] if tr_side else []
    return {
        "id": f"x-{i}", "format": "gen9championsvgc2026regmc", "uploadtime": 1_790_000_000 + i * 60,
        "players": {"p1": {"name": f"a{i}", "rating": 1400}, "p2": {"name": f"b{i}", "rating": 1400}},
        "winner": winner, "forfeit": False, "turns": 7,
        "preview": {"p1": p1, "p2": p2}, "brought": {"p1": p1[:4], "p2": p2[:4]},
        "leads": {"p1": p1[:2], "p2": p2[:2]}, "mega": {"p1": None, "p2": None},
        "moves": {"p1": {}, "p2": {}},
        "turn1": {"p1": [[p1[0], "Protect", None]], "p2": [[p2[0], "Trick Room", None]]},
        "faints": [], "weather": weather, "field": field, "sheets": {},
    }


class TestCores(unittest.TestCase):
    def test_greedy_cores_and_assignment(self):
        teams = [tuple(sorted(RAIN + three(i))) for i in range(50)] + \
                [tuple(sorted(TR + three(i + 4))) for i in range(45)] + \
                [tuple(sorted(FILLER[:6]))]
        cores = A.find_cores(teams, min_teams=40)
        self.assertEqual([set(c) for c in cores[:2]], [set(RAIN), set(TR)])
        assign = A.Assigner(cores, [list(c) + ["Garchomp", "Incineroar", "Sneasler"] for c in cores])
        self.assertEqual(assign(tuple(sorted(RAIN + ["Kingambit", "Milotic", "Gholdengo"]))), 0)
        # missing one core member but four of the usual six: still the rain archetype
        self.assertEqual(assign(tuple(sorted(RAIN[:2] + ["Garchomp", "Incineroar", "Rillaboom", "Milotic"]))), 0)
        self.assertIsNone(assign(tuple(sorted(FILLER[2:8]))))

    def test_plan_names(self):
        self.assertEqual(A.plan_name({"Rain": 0.85, "Tailwind": 0.1}), "Rain")
        self.assertEqual(A.plan_name({"Psychic Terrain": 0.9, "Trick Room": 0.7, "Sun": 0.48}),
                         "Trick Room + Psychic Terrain")
        self.assertEqual(A.plan_name({"Grassy Terrain": 0.9}), "Goodstuffs")   # Rillaboom's terrain is no plan
        self.assertTrue(all(len(g) == 3 for g in A.guide("Sun + Trick Room")))
        self.assertEqual(A.guide("Goodstuffs")[0][0], "Goodstuffs")


class TestBuild(unittest.TestCase):
    def test_build_from_records(self):
        from src.dex import load_dex
        dex = load_dex("regmc")
        recs = []
        for i in range(60):
            rain = RAIN + three(i)
            tr = TR + three(i + 4)
            recs.append(record(i, rain, tr, winner="p1" if i % 3 else "p2", tr_side="p2"))
        old = A.MIN_TEAMS
        A.MIN_TEAMS = 20
        try:
            data = A.build(recs, dex)
        finally:
            A.MIN_TEAMS = old
        self.assertEqual(data["teams"], 120)
        by_core = {frozenset(a["core"]): a for a in data["archetypes"]}
        rain, tr = by_core[frozenset(RAIN)], by_core[frozenset(TR)]
        self.assertEqual(rain["name"], "Rain")
        self.assertEqual(tr["name"], "Trick Room")
        self.assertEqual(rain["plan_turn"]["Rain"], 0)
        self.assertEqual(tr["turn1"], {"Trick Room": 1.0})
        self.assertEqual(rain["won"], 40)
        self.assertEqual(tr["vs"][rain["id"]][:2], [60, 20])
        rows = A.vs_rows(rain, data)
        self.assertEqual(rows[0]["games"], 60)
        self.assertAlmostEqual(rows[0]["edge"], 40 / 60 - 0.5, places=2)

    def test_saved_data_for_the_current_formats(self):
        for fmt in ("gen9championsvgc2026regmc", "gen9championsvgc2026regmd"):
            data = A.load(fmt)
            self.assertIsNotNone(data, fmt)
            self.assertTrue(data["archetypes"], fmt)
            a = data["archetypes"][0]
            for key in ("title", "core", "members", "plans", "leads", "turn1", "roles", "vs", "tournament"):
                self.assertIn(key, a)


class TestRoles(unittest.TestCase):
    def test_role_board(self):
        from src.dex import load_dex
        from src.roles import role_board
        from src.usage import load_usage
        usage = load_usage("gen9championsvgc2026regmc")
        board = role_board(usage, load_dex("regmc"))
        fake_out = [n for n, _, _ in board["Fake Out support"]]
        self.assertIn("Incineroar", fake_out)
        self.assertIn("Incineroar", [n for n, _, _ in board["Intimidate"]])
        pcts = [pct for _, _, pct in board["Fake Out support"]]
        self.assertEqual(pcts, sorted(pcts, reverse=True))   # most used first
        singles = role_board(usage, load_dex("regmc"), doubles=False)
        self.assertNotIn("Fake Out support", singles)


class TestTabs(unittest.TestCase):
    def test_archetypes_tab_and_by_role(self):
        from streamlit.testing.v1 import AppTest
        for fmt in ("gen9championsvgc2026regmc", "gen9championsvgc2026regmd"):
            at = AppTest.from_file(APP, default_timeout=180)
            at.session_state["format"] = fmt
            at = at.run()
            at.session_state["main_tabs"] = "Archetypes"
            at = at.run()
            self.assertFalse(at.exception, [e.value for e in at.exception])
            md = " ".join(m.value for m in at.markdown)
            self.assertIn("archetypes", md)
            self.assertIn("Usually leads", md)
            self.assertIn("Turn 1:", md)
            # pick another archetype and load one of its real teams
            ids = at.selectbox(key="arch_pick").options
            at.selectbox(key="arch_pick").set_value(at.selectbox(key="arch_pick").options[1]).run()
            self.assertFalse(at.exception, [e.value for e in at.exception])
            self.assertTrue(ids)
            load = [b for b in at.button if (b.key or "").startswith("arch_load_")]
            if load:
                at = load[0].click().run()
                self.assertFalse(at.exception, [e.value for e in at.exception])
                self.assertTrue(at.session_state["s0_species"])
        at.session_state["main_tabs"] = "Pokémon"
        at = at.run()
        at.selectbox(key="poke_role").set_value("Intimidate").run()
        self.assertFalse(at.exception, [e.value for e in at.exception])


if __name__ == "__main__":
    unittest.main()
