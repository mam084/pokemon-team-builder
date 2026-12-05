"""
guide_tab.py - the Guide tab: a plain-language primer on team building for new players.

Mostly text and independent of the team being built: what a good team needs, why, and in what order to
think about it. Sections are picked from a row at the top (so a reader can jump straight to one), with
Previous / Next at the bottom for reading straight through. Where a tab of the app helps with a step, the
section says which, in a short "In this app" line.
"""

from __future__ import annotations

import streamlit as st

# (title, body). Bodies are markdown. Keep each one readable on a phone: short paragraphs and lists.
SECTIONS: list[tuple[str, str]] = [
    ("Overview", """
Building a team is a series of small decisions that all serve one question: **how does this team win?**
This guide walks through the order most strong players think in. You don't need to read it all at once;
pick a section above.

**The short version**

1. **Pick a game plan** — what your team wants to do on turn 1 and turn 2.
2. **Build a core** of two or three Pokémon that make that plan work together.
3. **Fill the roles** the plan still needs: speed control, disruption, a way to deal damage, a way to stay safe.
4. **Patch the holes** — the types and strategies that beat you.
5. **Tune the sets**: items, abilities, natures, moves and Stat Points, each with a reason.
6. **Practice choosing four** from your six at team preview.
7. **Play, look at what lost, change one thing**, and repeat.

**The format in one paragraph.** Pokémon Champions VGC is doubles: two Pokémon on each side at once. You
register six, see your opponent's six at team preview, and bring four. Everything is level 50. Each team
can Mega Evolve once per battle, and no two Pokémon can share a species or an item. (Battle Stadium Singles
is one-on-one and you bring three; most of this guide still applies, and the differences are noted.)
"""),
    ("Game plan", """
Every good team has an answer to *"what am I trying to do?"* Without one you end up with six strong
Pokémon that don't help each other. The common plans:

- **Tailwind / hyper offense** — double your side's Speed for four turns and hit hard before the opponent
  can act. Fast, simple, punishing; weak if the Tailwind setter is stopped or the opponent stalls it out.
- **Trick Room** — reverse turn order for five turns so slow, bulky hitters move first. Very strong once
  it's up; the whole game is about getting it up and defending it.
- **Weather** — sun, rain, sand or snow powers up a set of Pokémon (faster, stronger moves, better
  abilities). Needs a setter and abusers that genuinely benefit, and a plan for when the opponent changes
  the weather.
- **Setup** — one Pokémon boosts its stats (Swords Dance, Dragon Dance, Calm Mind…) while its partner keeps
  it safe with redirection or Fake Out, then sweeps.
- **Balance / "good stuff"** — strong, flexible Pokémon with their own speed control and defensive tools.
  Adapts to anything, but has to out-play rather than out-plan.

Pick one main plan, and ideally a **back-up mode** for the matchups your main plan loses (a Tailwind team
with one Trick Room setter, or a Trick Room team with a fast Pokémon that doesn't need it).

> *In this app:* **Archetypes** shows the plans the meta is using and how they score; **Playbook** covers
> what beats each one.
"""),
    ("Cores", """
A **core** is two or three Pokémon that cover for each other and make the game plan work. Most teams are
built outward from one.

**What makes a good core**

- **Shared plan** — the setter and the Pokémon that benefits (a Trick Room setter plus a slow heavy hitter;
  a rain setter plus a Swift Swim attacker).
- **Complementary types** — what threatens one, the other resists or punishes. A Fire / Water / Grass
  triangle is the classic example.
- **Support plus damage** — one Pokémon makes space (Fake Out, redirection, Intimidate) while the other
  attacks freely.
- **Spread pressure** — two Pokémon that both hit both opponents make the opponent's Protect choices hard.

**Starting points.** If you have a favorite Pokémon, start there: ask what it needs to shine (speed
control? protection from a specific type? a teammate to remove its checks?) and pick the partner that
gives it. If you don't, start from a proven pair in the meta and change one piece.

> *In this app:* **Recommendations** suggests partners for what you already have and explains each pick;
> the **Pokémon** tab shows each one's common teammates.
"""),
    ("Roles", """
Beyond the core, check that the team covers the jobs doubles asks for. One Pokémon often does two or three
of them.

- **Speed control** — Tailwind, Trick Room, Icy Wind, Electroweb, Thunder Wave. Decides who moves first,
  which decides most games. Aim for at least two sources. (See *Speed control*.)
- **Fake Out** — makes one target flinch on your first turn in. Buys a free turn to set Tailwind, Trick
  Room or a boost, and stops the opponent from doing the same.
- **Redirection** — Follow Me and Rage Powder pull single-target attacks onto the user, protecting a
  setter or a sweeper.
- **Intimidate** — lowers both opponents' Attack on entry; switching it back in does it again. One of the
  best defensive tools in the format.
- **Spread damage** — moves that hit both foes (Earthquake, Rock Slide, Heat Wave, Dazzling Gleam…) wear
  down the whole field and punish passive play.
- **A strong single-target attacker** — something that can knock out a key threat in one or two hits.
- **Pivoting** — U-turn, Volt Switch, Parting Shot or just switching to reposition and reuse Intimidate or
  Fake Out.
- **Answers to setup** — Haze, Clear Smog, Encore, Taunt, Roar or simply enough damage to stop a boosted
  Pokémon.

Not every team needs every role, but if you can't name who does a job, ask whether your plan can live
without it.

> *In this app:* **Analysis** checks roles, speed tiers and type coverage for your six.
"""),
    ("Speed control", """
In doubles, **moving first usually means getting two attacks off before your opponent does**. Speed
control is how you make that happen, so most teams carry two or more sources.

| Tool | What it does | Notes |
|---|---|---|
| **Tailwind** | Doubles your side's Speed for 4 turns (including the turn it's used) | Fast and reliable; Taunt and Fake Out stop it |
| **Trick Room** | Slower Pokémon move first for 5 turns | Usually needs protection (Fake Out, redirection) while setting |
| **Icy Wind / Electroweb** | Damage both foes and lower their Speed | Flexible: works with or without other speed control |
| **Thunder Wave** | Paralysis halves Speed | Doesn't hit Electric types or Ground types |
| **Choice Scarf** | 1.5× Speed, but locked into one move | Surprises opponents; less flexible |
| **Priority moves** | Fake Out, Sucker Punch, Extreme Speed, Aqua Jet… | Move first regardless of Speed |

**Speed benchmarks.** Before you spend Stat Points on Speed, decide *what* you need to outspeed (a common
threat, your mirror match, or a Pokémon under Tailwind). Exactly enough Speed is better than maximum
Speed — the rest can go into bulk. On a Trick Room Pokémon, the opposite: a Speed-lowering nature and no
Speed points so it's as slow as possible.

> *In this app:* **Analysis** shows your speed tiers against the meta, and the set editor on the **Team**
> tab can find the exact Speed you need to outspeed a target.
"""),
    ("Weaknesses", """
A team loses most often to something it **can't touch, can't survive, or can't slow down**. Check for all
three.

**Type weaknesses.** Count how many of your six are weak to each type. Three or more sharing a weakness
(especially to a common spread move like Earthquake or Rock Slide) is a red flag. Resistances and
immunities matter just as much: a Ground immunity next to an Earthquake user lets your side attack freely.

**Strategy weaknesses.** Ask how your team handles each major plan:

- **Opposing Trick Room** — can you stop it (Taunt, Fake Out, Imprison) or punish it (fast hitters that
  knock out the setter; your own Trick Room to reverse it; slow Pokémon of your own)?
- **Opposing Tailwind** — your own speed control, priority, or enough bulk to survive a turn.
- **Weather** — a weather setter of your own to override it, or Pokémon that resist what the weather
  boosts.
- **Setup sweepers** — Haze, Encore, Taunt, Intimidate, or damage that stops them before they boost.
- **Redirection** — spread moves, Stalwart/Propeller Tail-style abilities, or Grass types against Rage
  Powder.

**Specific threats.** Look at the top Pokémon in the current meta and ask, for each: who on my team beats
it, and is that Pokémon likely to be in my four?

> *In this app:* **Matchups** scores your team against each common meta team, lists the biggest threats,
> and suggests swaps that fix them. **Compare versions** shows whether a change actually helped.
"""),
    ("Sets", """
Every part of a set should have a reason. A good habit: for each Pokémon, write one sentence on what it's
for, then make sure the item, ability, nature, moves and Stat Points all serve that sentence.

**Items** (no two Pokémon can hold the same one)

- **Mega Stone** — the strongest single power boost, but only one Pokémon can Mega Evolve per battle.
  Carrying two Megas is common so you can pick at team preview; three or more is usually too many.
- **Sitrus Berry** — the default for support Pokémon: heals a quarter of max HP when below half.
- **Focus Sash** — survives one hit from full HP. Great on frail leads that must get a move off.
- **Choice Band / Specs / Scarf** — big boost, locked into one move until you switch. Best on Pokémon that
  want to click the same attack repeatedly.
- **Life Orb** — more damage on every move at a cost of HP each attack.
- **Assault Vest** — big Special Defense boost; can only use attacking moves.
- **Type-resist berries** (Occa, Yache, Chople…) — halve one super-effective hit. Let a Pokémon survive its
  main counter.
- **Weakness Policy** — sharply raises attacking stats after taking a super-effective hit; pairs well with
  bulk and with partners that can hit it on purpose.

**Abilities** — usually there's an obvious best one; when there's a choice, pick the one that serves the
Pokémon's job (Intimidate on a support, a damage ability on an attacker).

**Natures** — raise the stat that matters most and lower the one you don't use (Attack on a special
attacker, Sp. Atk on a physical one, Speed on a Trick Room Pokémon).

**Stat Points** — you have 66 to spend, at most 32 in one stat. Spend with purpose:

- **Speed** — just enough to hit your benchmark (see *Speed control*), not automatically 32.
- **Bulk** — enough HP and defense to survive a specific common attack you care about.
- **Attack / Sp. Atk** — whatever is left, or enough to secure a key knock-out.

> *In this app:* the **Team** tab's set editor fills sets from what top players use and can tune a spread
> to survive hits or outspeed a target; **Damage calc** checks the numbers.
"""),
    ("Moves", """
Four moves is very little. Each slot should do something the other three don't.

- **Protect (or Detect) on almost everything.** In doubles it's the most important move in the game: it
  scouts what the opponent does, stalls out Tailwind and Trick Room turns, and keeps a threatened Pokémon
  alive while its partner deals with the threat. Leave it off only with a clear reason (Choice item,
  Assault Vest, a support with too many jobs).
- **One or two reliable attacks.** A strong move of the Pokémon's own type (it gets a same-type bonus),
  plus coverage for what that type can't hit.
- **Spread moves are worth less damage per target** (they deal 75% when they hit two Pokémon) but hitting
  both foes is often worth more than one bigger hit.
- **Support moves** that fit the plan: Tailwind, Trick Room, Fake Out, Follow Me, Helping Hand, Wide Guard
  (blocks spread moves), Taunt, Encore, screens.
- **Watch your partner.** Earthquake hits your own partner too — pair it with a Flying type, a Levitate
  user or someone who can Protect. Surf, Discharge and similar moves do the same.

If a move hasn't been clicked in your last ten games, it's a candidate to replace.
"""),
    ("Team preview", """
Building six is half the job; choosing **which four to bring and which two to lead** is the other half,
and it happens every game in under a minute and a half.

**Build with preview in mind.** A good six gives you a few dependable "modes" — for example, a Tailwind
mode and a Trick Room mode — so you can choose the four that fit the opponent instead of always bringing
the same ones.

**At preview, ask:**

1. **What's their plan?** Find their speed control, weather setter or setup sweeper.
2. **What's their biggest threat to me?** Make sure your four can handle it.
3. **Which of my modes beats theirs?** Bring the four that run it, plus a back-up for the obvious answer.
4. **Which Mega?** If you have two, pick the one that matches up better.
5. **Lead with what you want to do on turn 1** — set speed control, threaten big damage, or deny their
   setup with Fake Out. Keep a Pokémon in the back that can come in safely later.

**Common leads** pair a support (Fake Out, redirection, speed control) with an attacker, or two attackers
that pressure both opposing slots at once.

> *In this app:* **Battle plan** takes the opponent's six (pick or paste) and suggests what to bring, what
> to lead and what to click on turn 1.
"""),
    ("Testing", """
No team is done on the first try. The fastest way to improve it:

1. **Play a set of games** — at least ten, ideally against varied teams.
2. **Write down every loss in one line**: what beat you, and on which turn the game turned.
3. **Look for the pattern.** One loss to an odd Pokémon is noise; three losses to Trick Room is a hole.
4. **Change one thing at a time** — a move, an item, a Stat Point spread, or one Pokémon — so you know what
   made the difference.
5. **Re-check after each change** that you didn't open a new hole while fixing the old one.

**Common signs and fixes**

- *"I keep moving second"* → more speed control, or retune Speed to a real benchmark.
- *"My setter dies before it sets up"* → Focus Sash, Fake Out or redirection support, or a bulkier setter.
- *"One Pokémon is never in my four"* → it isn't pulling its weight; replace it with a role you're missing.
- *"I lose the late game"* → too many frail attackers; add bulk, Intimidate or recovery.
- *"I win when I lead well, lose otherwise"* → simplify the team so more leads work.

> *In this app:* **Compare versions** (on the **Matchups** tab) puts two versions of your team side by
> side, and **My teams** (on the **Team** tab) keeps each version so you can go back.
"""),
    ("Glossary", """
- **Bring 6, pick 4** — register six, choose four after seeing the opponent's six (Singles: pick 3).
- **Core** — two or three Pokémon built to work together.
- **Coverage** — moves of other types that hit what your main attacks can't.
- **Fake Out** — priority move that makes the target flinch; only works on the user's first turn out.
- **Intimidate** — ability that lowers both opponents' Attack when the Pokémon comes in.
- **Lead** — the two Pokémon you send out first.
- **Mega Evolution** — a one-per-battle transformation from a Mega Stone, with higher stats and often a
  new ability.
- **Meta** — the Pokémon and teams most people are using right now.
- **Pivot** — a Pokémon or move (U-turn, Volt Switch, Parting Shot) that switches out to reposition.
- **Priority** — moves that go before normal moves regardless of Speed.
- **Redirection** — Follow Me / Rage Powder: draw single-target attacks to the user.
- **Speed control** — anything that changes turn order: Tailwind, Trick Room, Speed drops, paralysis.
- **Spread move** — hits both opponents (sometimes your partner too) at 75% power.
- **Stat Points (SP)** — Champions' stat investment: 66 total, at most 32 in one stat.
- **STAB** — same-type attack bonus: 1.5× damage when a Pokémon uses a move of its own type.
- **Speed benchmark** — a specific Speed number you tune to beat a specific Pokémon.
- **Win condition** — the Pokémon or situation that actually takes the last knock-outs.
"""),
]

TITLES = [t for t, _ in SECTIONS]
KEY = "guide_section"


def _go(i: int) -> None:
    st.session_state[KEY] = TITLES[i]


def guide_tab() -> None:
    st.subheader("Team-building guide")
    st.caption("How to build a competitive team from scratch, in plain language. Pick a section to jump to it.")
    choice = st.pills("Jump to", TITLES, key=KEY, default=TITLES[0], label_visibility="collapsed")
    title = choice if choice in TITLES else TITLES[0]   # clicking the selected pill again clears it
    i = TITLES.index(title)
    with st.container(border=True, key="guide_body"):
        st.markdown(f"### {title}")
        st.markdown(SECTIONS[i][1].strip())
    b = st.columns(2)
    if i > 0:
        b[0].button(f"← {TITLES[i - 1]}", key="guide_prev", on_click=_go, args=(i - 1,), width="stretch")
    if i < len(TITLES) - 1:
        b[1].button(f"{TITLES[i + 1]} →", key="guide_next", on_click=_go, args=(i + 1,), width="stretch")


__all__ = ["guide_tab", "SECTIONS"]
