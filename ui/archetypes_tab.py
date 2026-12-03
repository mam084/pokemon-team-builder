"""Archetypes tab: the team archetypes real players run (src/archetypes.py) and how each one is played -
its game plan, leads, turn-1 moves, who fills each role, how it does and against whom, and real teams."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.archetypes import MIN_VS_GAMES, guide, load, vs_rows
from src.dex import Dex
from src.usage import UsageData
from ui import core_report as R
from ui.common import jump_row, no_usage

THIN_TEAMS = 8000   # fewer teams than this: say archetypes are still forming


def _section(title: str, sub: str = "") -> None:
    from ui.pokemon_tab import _section as section
    section(title, sub)


def _cards(entries: list[tuple[str, str]], dex: Dex) -> None:
    from ui.pokemon_tab import _mini_cards
    st.markdown(_mini_cards(entries, dex), unsafe_allow_html=True)


@st.cache_data(show_spinner=False, max_entries=8)
def _data(format_id: str) -> dict | None:
    return load(format_id)


def _edge(a: dict) -> float | None:
    """Win rate above or below what the players' ratings predicted (rated games only)."""
    return (a["rated_won"] - a["rated_expected"]) / a["rated"] if a.get("rated", 0) >= 30 else None


def _open_from_table(ids: list[str]) -> None:
    rows = st.session_state.get("arch_table", {}).get("selection", {}).get("rows", [])
    if rows:
        st.session_state["arch_pick"] = ids[rows[0]]


def _pct(x: float) -> str:
    return f"{x:.0%}"


def _plan_line(plan: str, share: float, turn: int | None) -> str:
    when = ("" if turn is None else " (from the switch-in)" if turn == 0 else f" (usually turn {turn})")
    return f"**{plan}** in {_pct(share)} of games{when}"


def archetypes_tab(dex: Dex, usage: UsageData | None, team_size: int, fmt) -> None:
    if not fmt.is_doubles:
        st.info("Archetypes are built from doubles ladder replays. Pick a VGC format in the sidebar to see them.")
        return
    data = _data(fmt.id)
    if not data or not data.get("archetypes"):
        no_usage(fmt, "No archetypes for this format yet: they're built from the ladder's replays.")
        return
    arcs = data["archetypes"]
    covered = sum(a["teams"] for a in arcs)
    from src.replays import day_range
    st.markdown(f"**{len(arcs)} archetypes** cover {covered / data['teams']:.0%} of the {data['teams']:,} teams "
                f"on the ladder and in Bo3, {day_range(data['from'], data['to'])} (updated twice a day).")
    st.caption("An archetype is a core of three Pokémon many teams share; its game plan is what those teams "
               "actually set up in their games. The rest of the ladder is one-offs and rarer builds.")
    if data["teams"] < THIN_TEAMS:
        st.info(f"Only {data['teams']:,} teams so far: archetypes are still forming this early in a regulation, "
                "and they'll firm up as the replays come in.", icon=":material/hourglass_top:")

    # the overview: tap a row to open it below
    ids = [a["id"] for a in arcs]
    table = pd.DataFrame([{
        "Archetype": a["title"],
        "share of teams": a["share"] * 100,
        "vs ratings": (f"{e:+.1%}" if (e := _edge(a)) is not None else "—"),
        "tournaments": (f"{a['tournament']['wins']}–{a['tournament']['losses']}" if a["tournament"]["teams"] else "—"),
    } for a in arcs])
    table.index += 1
    st.dataframe(table, width="stretch", height=min(36 * len(table) + 38, 400), key="arch_table",
                 on_select=lambda: _open_from_table(ids), selection_mode="single-row",
                 column_config={
                     "share of teams": st.column_config.ProgressColumn(
                         "share of teams", min_value=0, max_value=float(table["share of teams"].max()),
                         format="%.1f%%"),
                     "vs ratings": st.column_config.TextColumn(
                         help="How much more (or less) its players won than their ratings predicted: skill "
                              "decides most games, so this is the archetype's own pull."),
                     "tournaments": st.column_config.TextColumn(help="Wins–losses of its Limitless team sheets."),
                 })
    st.caption("Tap a row to open it below.")

    pick = st.selectbox("Archetype", ids, key="arch_pick",
                        format_func=lambda i: next(a["title"] for a in arcs if a["id"] == i))
    arc = next((a for a in arcs if a["id"] == pick), arcs[0])
    show(arc, data, dex, usage, team_size)


def show(a: dict, data: dict, dex: Dex, usage: UsageData | None, team_size: int) -> None:
    st.markdown(f"<div class='box-title'>{a['title']}</div>", unsafe_allow_html=True)
    st.markdown(f"{a['share']:.1%} of teams · {a['teams']:,} teams from {a['players']:,} players · "
                f"{a['games']:,} games")
    jump_row(["How it's played", "Who fills each role", "How it does", "Real teams"])
    _cards([(n, _pct(s)) for n, s in list(a["members"].items())[:6]], dex)
    rest = list(a["members"].items())[6:]
    if rest:
        st.caption("Also: " + " · ".join(f"{n} {_pct(s)}" for n, s in rest))

    # how it's played: what the plan does and how it's piloted, then what its players actually do
    _section("How it's played")
    for plan, what, how in guide(a["name"]):
        st.markdown(f"**{plan}.** {what} {how}")
    facts = []
    plans = [(p, s) for p, s in a["plans"].items() if s >= 0.1]
    if plans:
        facts.append("Sets up " + "; ".join(_plan_line(p, s, a["plan_turn"].get(p)) for p, s in plans[:4]) + ".")
    if a["leads"]:
        facts.append("Usually leads " + "; ".join(f"**{' + '.join(lead)}** ({_pct(s)} of games, won {_pct(w)})"
                                                for lead, s, w in a["leads"]) + ".")
    if a["turn1"]:
        facts.append("Turn 1: " + " · ".join(f"{m} {_pct(s)}" for m, s in a["turn1"].items()) + " of games.")
    if a["megas"]:
        facts.append("Mega Evolves " + "; ".join(f"**{m}** in {_pct(s)} of games" for m, s in a["megas"].items()) + ".")
    if a["brought"]:
        facts.append("Most often brings " + "; ".join(f"{', '.join(b)} ({_pct(s)})" for b, s in a["brought"]) + ".")
    facts.append(f"Games last about {a['turns']:.0f} turns.")
    st.markdown("\n".join(f"- {f}" for f in facts))

    # roles
    if a.get("roles"):
        _section("Who fills each role", "share of its teams")
        rows = [f"**{role}:** " + ", ".join(f"{n} {_pct(s)}" for n, s in fillers) for role, fillers in a["roles"].items()]
        st.markdown("\n".join(f"- {r}" for r in rows))
        st.caption("Roles come from each Pokémon's usual sets (at least 30% of them run the move, ability or item). "
                   "The **By role** section of the Pokémon tab lists every Pokémon for a role.")

    # results and matchups
    _section("How it does")
    results = []
    if a["rated"]:
        results.append(f"**Ladder & Bo3:** {R.vs_ratings(a['rated_won'], a['rated'], a['rated_expected'])}.")
    t = a["tournament"]
    if t["teams"]:
        w, l = t["wins"], t["losses"]
        results.append(f"**Tournaments:** {t['teams']:,} team sheets went {w:,}–{l:,} ({w / max(w + l, 1):.0%}).")
    if results:
        st.markdown("\n".join(f"- {x}" for x in results))
    vs = [r for r in vs_rows(a, data) if r["edge"] is not None]
    if len(vs) >= 2:
        k = min(3, len(vs) // 2)
        c = st.columns(2)
        with c[0]:
            st.markdown("**Does best against**")
            st.markdown("\n".join(f"- {r['against']}: won {_pct(r['win'])} of {r['games']:,} ({r['edge']:+.0%} vs ratings)"
                                  for r in vs[:k]))
        with c[1]:
            st.markdown("**Struggles against**")
            st.markdown("\n".join(f"- {r['against']}: won {_pct(r['win'])} of {r['games']:,} ({r['edge']:+.0%} vs ratings)"
                                  for r in reversed(vs[-k:])))
        st.caption(f"Head-to-heads with at least {MIN_VS_GAMES} games. These are associations: who plays each "
                   "archetype matters too, which the ratings only partly account for.")

    # real teams to load
    proven = []
    for s in a["samples"]:
        proven.append((f"Ladder{' Bo3' if s['bo3'] else ''} win, {s['rating']} rated, "
                       f"{s['date'][5:].replace('-', '/')}: " + ", ".join(s["team"]), s["team"]))
    from src.similar_teams import ordinal
    for s in t.get("best", []):
        place = f"{ordinal(s['placing'])} of {s['players']}" if s.get("placing") and s.get("players") else "Tournament"
        proven.append((f"{place} ({s['wins']}–{s['losses']}), {s['date'][5:].replace('-', '/')}: "
                       + ", ".join(s["team"]), s["team"]))
    if proven and usage is not None:
        _section("Real teams")
        i = st.selectbox("Real team", range(len(proven)), key=f"arch_team_{a['id']}", label_visibility="collapsed",
                         format_func=lambda j: proven[j][0])
        st.button("Load this team", key=f"arch_load_{a['id']}", width="stretch", on_click=_load,
                  args=(proven[i][1], dex, usage),
                  help="Replaces your team. Each Pokémon gets the set the builder would give it.")


def _load(team: list[str], dex: Dex, usage: UsageData) -> None:
    from src.builder import core_set
    first = next((n for n in team if dex.get_species(n) is not None), None)
    if first is None:
        return
    R.load_real(team, first, core_set(first, dex, usage), dex, usage)


__all__ = ["archetypes_tab"]
