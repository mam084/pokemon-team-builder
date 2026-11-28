"""
start_here.py - the first thing a new visitor sees: what the app does that others don't, and three steps.

Shown while the team is empty, until the visitor hides it (remembered in their browser, ui/team_store.py).
Also: the feedback link at the bottom of every page.
"""

from __future__ import annotations

import streamlit as st

from ui.team_store import store

HIDDEN = "start_here_hidden"
# A Google Form, so players can answer without any account (responses land in the owner's Google Forms).
FEEDBACK_URL = ("https://docs.google.com/forms/d/e/1FAIpQLSfBbe2_8h75Ffej-NZ6lX_S_XoqZHQTw6YwJMhuP3OOQi905A/"
                "viewform")
GITHUB_FEEDBACK_URL = "https://github.com/mam084/pokemon-team-builder/issues/new?template=feedback.yml"

PITCH = ("A team builder for Pokémon Champions VGC that learns from real results: win chances from "
         "tournament matches, plays measured against players who didn't make them, and game plans from the "
         "team you're facing.")
STEPS = [
    ("Make a team", "Build three teams around one Pokémon you like (below), paste yours, or load the example. "
                    "New here? The **Guided tour** does it with you, step by step."),
    ("See how it does", "**Matchups**: your win chance against each meta team, the biggest threats, and swaps "
                        "that fix them. **Compare versions** shows what a change did."),
    ("Plan a game", "**Battle plan**: pick or paste the six you're facing for what to bring, lead and click on "
                    "turn 1. **Playbook**: what wins against Trick Room, Tailwind, weather and setup."),
]


def hide() -> None:
    store().set_pref(HIDDEN, True)


def card_showing(team) -> bool:
    """Is the Start here card on the page? While the team is empty, unless the visitor hid it or the tour is on.
    Shown before the browser's saved preferences arrive, so a new visitor's page doesn't jump when the card
    pops in a moment later; only someone who hid it sees it briefly."""
    if team:
        return False
    s = store()
    from ui import tour
    return not ((s.ready and s.pref(HIDDEN, False)) or tour.active())


def start_here(team, dex) -> None:
    """The Start here card, while the team is empty and the visitor hasn't hidden it."""
    if not card_showing(team):
        return
    # Hiding waits for the saved list to load: writing before then would overwrite "My teams" with an empty list.
    s = store()
    from ui import tour
    from ui.sidebar import load_example
    with st.container(border=True, key="start_here"):
        st.markdown(f"**Start here.** {PITCH}")
        steps = "".join(f"<li><b>{title}.</b> {_html(text)}</li>" for title, text in STEPS)
        st.markdown(f'<ol class="start-steps">{steps}</ol>', unsafe_allow_html=True)
        b = st.container(key="button_row_start").columns(3)
        b[0].button("Guided tour", key="start_tour", type="primary", width="stretch",
                    on_click=tour.start, help="Two minutes: build a real team and see every tab, step by step.")
        b[1].button("Example team", key="start_example", width="stretch",
                    on_click=load_example, args=(dex,))
        b[2].button("Hide", key="start_hide", width="stretch", on_click=hide, disabled=not s.ready,
                    help="It stays hidden in this browser. The tour is also at the bottom of every page.")


def _html(text: str) -> str:
    """The steps' **bold** as <b>, for the HTML list (markdown isn't read inside it)."""
    import re
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)


def feedback_url() -> str:
    """The Google Form (no account needed); `feedback_url` in the app's secrets can point elsewhere."""
    try:
        return st.secrets.get("feedback_url", FEEDBACK_URL)
    except Exception:   # no secrets file
        return FEEDBACK_URL


def footer(team_size: int = 0) -> None:
    st.divider()
    from ui import tour
    if not tour.active():
        st.button("Take the guided tour", key="footer_tour", on_click=tour.start, args=(team_size,),
                  help="Build a team and see every tab, step by step.")
    st.caption(f"Something confusing, wrong or missing? [Send feedback]({feedback_url()}). "
               "Usage data: Smogon and Pokémon Showdown replays; tournament teams: Limitless. "
               "The app keeps anonymous counts of visits and which tabs are opened, nothing about who visited; "
               "your teams stay in your browser and the page link. "
               "An unofficial fan tool, not affiliated with Nintendo, Game Freak, Creatures or The Pokémon "
               "Company; Pokémon and its names are their trademarks.")


__all__ = ["start_here", "card_showing", "footer", "feedback_url", "HIDDEN", "PITCH"]
