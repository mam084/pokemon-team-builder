"""
UI smoke tests: drive the Streamlit app headlessly through the flows that
edit the team, since those are the easiest to break (widget state can only be
changed from callbacks once a widget has rendered).
"""

import os
import unittest

os.environ.setdefault("PTB_WARMUP", "0")   # no background warm-up competing with the tests
os.environ.setdefault("PTB_FORMAT", "gen9championsvgc2026regmc")  # as tests/__init__.py, for `discover -s tests`
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def fresh() -> AppTest:
    return AppTest.from_file(APP, default_timeout=120).run()


def click(at: AppTest, key: str | None = None, label: str | None = None) -> AppTest:
    buttons = list(at.button) + list(at.sidebar.button)
    button = next(b for b in buttons if (key and b.key == key) or (label and b.label == label))
    return button.click().run()


TABS = ["Team", "Analysis", "Matchups", "Battle plan", "Playbook", "Damage calc", "Recommendations", "Pokémon",
        "Archetypes", "Guide"]


def open_tab(at: AppTest, name: str) -> AppTest:
    """Only the open tab is built, so open it as a user would."""
    at.session_state["main_tabs"] = name
    return at.run()


class TestApp(unittest.TestCase):
    def assertClean(self, at: AppTest):
        self.assertFalse(at.exception, [e.value for e in at.exception])

    def test_example_team_renders_every_tab(self):
        at = click(fresh(), label="Example team")
        self.assertClean(at)
        self.assertEqual(at.session_state["s0_species"], "Garchomp")
        self.assertFalse(at.error, [e.value for e in at.error])  # the example team is legal
        team = [at.session_state[f"s{i}_species"] for i in range(6)]
        for name in TABS[1:] + ["Team"]:
            at = open_tab(at, name)
            self.assertClean(at)
            self.assertFalse(at.error, (name, [e.value for e in at.error]))
        at = open_tab(at, "Analysis")
        md = " ".join(m.value for m in at.markdown)
        self.assertIn("On paper:", md)               # the example team gets a breakdown of its rating
        self.assertIn("Toughest meta teams", md)
        # only the open tab is built, and the team (held in the Team tab's widgets) must survive
        self.assertEqual([at.session_state[f"s{i}_species"] for i in range(6)], team)
        self.assertEqual(at.session_state["s1_move0"], "Poltergeist")

    def test_pokemon_tab_build_around_and_real_team(self):
        at = open_tab(fresh(), "Pokémon")
        at.selectbox(key="poke_name").set_value("Feraligatr-Mega")
        at = at.run()
        self.assertClean(at)
        md = " ".join(m.value for m in at.markdown)
        self.assertIn("Usually paired with", md)
        self.assertIn("After one Dragon Dance", md)
        self.assertIn("The meta", md)
        self.assertTrue(any("Little data on Feraligatr-Mega" in c.value for c in at.caption))
        at = at.button(key="poke_build").click().run()      # empty team: the builder on the Team screen
        self.assertClean(at)
        self.assertEqual(at.session_state["main_tabs"], "Team")
        self.assertEqual(at.session_state["build_core"], "Feraligatr")
        thin = [c.value for c in at.caption if "Little data on Feraligatr-Mega" in c.value]
        self.assertTrue(thin and "tournament team" in thin[0] and "Pokémon tab" in thin[0])
        at = open_tab(at, "Pokémon")
        at = at.button(key="poke_proven_load").click().run()
        self.assertClean(at)
        self.assertEqual(at.session_state["s0_species"], "Feraligatr")
        self.assertNotEqual(at.session_state["s5_species"], "—")

    def test_builder_set_choice_and_short_cards(self):
        at = fresh()
        at.session_state["build_core"] = "Garchomp"
        at = at.run()
        self.assertClean(at)
        self.assertFalse(any("Little data" in c.value for c in at.caption))   # plenty of data on Garchomp
        pick = at.selectbox(key="build_core_set_Garchomp")
        self.assertEqual(pick.options[0], "Most common on real team sheets")   # AppTest shows the labels
        self.assertTrue(any("Choice Scarf" in x for x in pick.options))
        pick.set_value(1)
        at = at.run()
        self.assertClean(at)
        at = next(b for b in at.button if b.label == "Build teams around Garchomp").click().run()
        self.assertClean(at)
        self.assertEqual(len(at.session_state["built_teams"]), 3)
        core = at.session_state["built_teams"][0].sets[0]
        self.assertEqual(core.species, "Garchomp")

    def test_choices_survive_other_tabs_and_core_changes(self):
        """Damage calc, Playbook and the builder's Must include are kept when you leave and come back."""
        at = click(fresh(), label="Example team")
        at = open_tab(at, "Damage calc")
        self.assertClean(at)
        at.checkbox(key="calc_crit").check()
        at = at.run()
        at = open_tab(open_tab(at, "Analysis"), "Damage calc")
        self.assertClean(at)
        self.assertTrue(at.checkbox(key="calc_crit").value)
        at = open_tab(at, "Playbook")
        seg = at.session_state["playbook_style"] if "playbook_style" in at.session_state else None
        if seg is not None:   # needs the shipped playbook data
            styles = at.get("segmented_control")[0].options
            if len(styles) > 1:
                at.session_state["playbook_style"] = styles[1]
                at = open_tab(open_tab(at, "Team"), "Playbook")
                self.assertClean(at)
                self.assertEqual(at.session_state["playbook_style"], styles[1])
        at = open_tab(at, "Recommendations")
        at.session_state["build_core"] = "Garchomp"
        at = at.run()
        at.multiselect(key="build_lock").set_value(["Incineroar"])
        at = at.run()
        at.session_state["build_core"] = "Gliscor"
        at = open_tab(open_tab(at.run(), "Team"), "Recommendations")
        self.assertClean(at)
        self.assertEqual(at.multiselect(key="build_lock").value, ["Incineroar"])
        self.assertEqual(at.session_state["build_mode"], "popular")
        self.assertEqual(at.segmented_control(key="build_mode").options, ["Popular picks", "Off-meta", "Hidden gems"])

    def test_guided_tour(self):
        """Start from the landing card, let the tour build and load a team, walk every step to the end."""
        from ui.tour import STEPS
        at = click(fresh(), key="start_tour")
        self.assertClean(at)
        self.assertEqual(at.session_state["tour_step"], 0)
        self.assertFalse(any(b.key == "start_example" for b in at.button))   # the card steps aside
        at = click(at, key="tour_next")
        self.assertEqual((at.session_state["tour_step"], at.session_state["main_tabs"]), (1, "Team"))
        # the tour builds Hidden gems around the example's lead, not Popular picks around the most used
        self.assertEqual((at.session_state["build_mode"], at.session_state["build_core"]), ("hidden", "Garchomp"))
        at = click(at, key="tour_do")                                         # Build teams for me
        self.assertClean(at)
        self.assertEqual(at.session_state["tour_step"], 2)
        self.assertEqual(at.session_state["built_for"], ("Garchomp", "hidden"))
        self.assertEqual(len(at.session_state["built_teams"]), 3)
        at = click(at, key="tour_do")                                         # Load Team 1 for me
        self.assertClean(at)
        self.assertEqual(at.session_state["tour_step"], 3)
        self.assertNotEqual(at.session_state["s5_species"], "—")
        for i in range(3, len(STEPS) - 1):
            at = click(at, key="tour_next")
            self.assertClean(at)
            self.assertFalse(at.error, (i, [e.value for e in at.error]))
            self.assertEqual(at.session_state["main_tabs"], STEPS[i + 1].tab)
        at = click(at, key="tour_next")                                       # Finish
        self.assertClean(at)
        self.assertNotIn("tour_step", at.session_state)
        self.assertTrue(any(b.key == "footer_tour" for b in at.button))       # restart from the footer

    def test_quick_picks_fill_their_six(self):
        """Tapping the common Pokemon adds them to their six; untapping removes only that one."""
        at = fresh()
        at = next(b for b in at.button if b.label and "Example" in b.label).click().run()
        at = open_tab(at, "Battle plan")
        at.selectbox(key="detail_pick").set_value("A team you're facing (enter its six)…")
        at = at.run()
        common = list(at.pills(key="opp_quick").options)
        self.assertGreaterEqual(len(common), 6)
        at.pills(key="opp_quick").set_value(common[:3])
        at = at.run()
        self.assertClean(at)
        self.assertEqual(list(at.multiselect(key="opp_team").value), common[:3])
        at.pills(key="opp_quick").set_value(common[:2])
        at = at.run()
        self.assertEqual(list(at.multiselect(key="opp_team").value), common[:2])

    def test_matchup_against_a_team_you_enter(self):
        at = fresh()
        at = next(b for b in at.button if b.label and "Example" in b.label).click().run()
        at = open_tab(at, "Battle plan")
        at.selectbox(key="detail_pick").set_value("A team you're facing (enter its six)…")
        at = at.run()
        self.assertClean(at)
        at.multiselect(key="opp_team").set_value(["Torkoal", "Indeedee-F", "Froslass", "Charizard", "Kingambit",
                                                  "Pelipper"])
        at = at.run()
        self.assertClean(at)
        self.assertEqual(set(at.selectbox(key="opp_mega").options), {"Froslass", "Charizard"})
        md = " ".join(m.value for m in at.markdown)
        self.assertIn("Your team vs their team", md)
        self.assertRegex(md, r"\*\*(Usual lead|Lead):\*\*")
        self.assertIn("Turn 1: what players click", md)
        self.assertIn("Against their Psychic Terrain** (Indeedee-F)", md)
        self.assertIn("Against their Snow** (Froslass-Mega)", md)       # Froslass Mega Evolves (the first stone)
        self.assertNotIn("Against their Sun** (Charizard", md)          # so Charizard has no Drought
        at.selectbox(key="opp_mega").set_value("Charizard")
        at = at.run()
        md = " ".join(m.value for m in at.markdown)
        self.assertIn("Charizard-Mega-Y", md)
        self.assertNotIn("Against their Snow", md)

    def test_add_from_recommendations_and_remove(self):
        at = open_tab(fresh(), "Recommendations")
        add = next(b for b in at.button if b.key and b.key.startswith("rec_add_"))
        at = add.click().run()
        self.assertClean(at)
        self.assertNotEqual(at.session_state["s0_species"], "—")
        at = click(open_tab(at, "Team"), key="s0_rm")
        self.assertClean(at)
        self.assertEqual(at.session_state["s0_species"], "—")

    def test_species_change_and_preset(self):
        at = click(fresh(), label="Example team")
        species = next(s for s in at.selectbox if s.key == "s0_species")
        at = species.set_value("Pelipper").run()
        self.assertClean(at)
        preset = next(s for s in at.selectbox if s.key == "s0_preset")
        at = preset.set_value(1).run()  # picking a common set loads it at once, then the menu resets
        self.assertClean(at)
        self.assertEqual(at.session_state["s0_species"], "Pelipper")
        self.assertIsNone(at.session_state["s0_preset"])

    def test_quick_picks_fill_the_slot(self):
        at = click(fresh(), key="start_example")  # the in-page example button (the sidebar is hidden on a phone)
        self.assertClean(at)
        self.assertEqual(at.session_state["s0_species"], "Garchomp")
        at = click(at, key="s5_rm")
        at = click(at, key="s5_quick0")  # a top pick for the team, straight into that slot
        self.assertClean(at)
        self.assertNotEqual(at.session_state["s5_species"], "—")
        self.assertEqual(at.session_state["slot_tab_index"], 5)

    def test_singles_format(self):
        at = click(fresh(), label="Example team")
        at = at.sidebar.selectbox[0].set_value("gen9championsbssregmc").run()
        self.assertClean(at)

    def test_cards_open_slots_and_spread_pills(self):
        at = click(fresh(), key="start_example")
        at = click(at, key="tp_edit3")  # tapping a team card opens that Pokémon's editor
        self.assertClean(at)
        self.assertEqual(at.session_state["slot_tabs"], at.session_state["s3_species"])
        self.assertEqual(at.session_state["slot_tab_index"], 3)
        at = next(p for p in at.button_group if p.key == "s0_spread").set_value("Fast attacker").run()
        self.assertClean(at)
        sps = {s: at.session_state[f"s0_sp_{s}"] for s in ["hp", "atk", "def", "spa", "spd", "spe"]}
        self.assertEqual(sum(sps.values()), 66)
        self.assertEqual(sps["spe"], 32)
        self.assertIsNone(at.session_state["s0_spread"])


if __name__ == "__main__":
    unittest.main()
