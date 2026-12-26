#!/usr/bin/env python3
"""
Offline-test av ratingene bak A7: regnestykket, kontrollene, oppdateringen og
hentingen. Svarene fra NHL er bygd her, ingen av dem er ekte.

Kjøres direkte: `cd NHL && python test_a7.py`
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import random
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

import predictions_log as pl  # noqa: E402
import update_a7_ratings as up  # noqa: E402
from live import nhl_stats  # noqa: E402
from utils import a7  # noqa: E402

TEAMS = [f"T{i:02d}" for i in range(30)] + ["UTA", "ARI2"]
FIRST = date(2026, 11, 1)


# --- et lite NHL -----------------------------------------------------------------

def play(gid, day, home, away, goals=(3, 2), shots=(22, 18), decided="REG", kind=2, en=0, ot=0):
    """Én ferdig kamp: programraden, lagradene og keeperradene."""
    hg, ag = goals
    final = list(goals)
    if decided == "SO":
        final[0] += 1
    sched = {"game_id": str(gid), "game_type": kind, "date": day, "home_abbr": home, "away_abbr": away,
             "final": True, "cancelled": False, "home_goals": final[0], "away_goals": final[1],
             "decided_in": decided}

    def goal_row(side, team_id, opponent, against, scored):
        parts = {"goalsAgainst3On3": ot, "goalsAgainstEmptyNet": en} if against else \
            {"goalsAgainst3On3": None, "goalsAgainstEmptyNet": None}
        if against and side == "H":  # tomt mål og 3 mot 3 telles bare på bortelagets side her
            parts = {"goalsAgainst3On3": 0, "goalsAgainstEmptyNet": 0}
        return {"gameId": gid, "teamId": team_id, "homeRoad": side, "opponentTeamAbbrev": opponent,
                "goalsAgainst": against, "goalsFor": scored, "gameDate": day, "season": a7.season_of_game(gid), **parts}

    def goalie_row(side, player, ev):
        return {"gameId": gid, "playerId": player, "homeRoad": side, "evShotsAgainst": ev,
                "ppShotsAgainst": 3, "shShotsAgainst": 1, "shotsAgainst": ev + 4}

    goal_rows = [goal_row("H", 2 * gid, away, ag, hg), goal_row("R", 2 * gid + 1, home, hg, ag)]
    # Hjemmekeeperen fikk bortelagets skudd. To keepere for bortelaget.
    goalie_rows = [goalie_row("H", 3 * gid, shots[1]), goalie_row("R", 3 * gid + 1, shots[0] - 5),
                   goalie_row("R", 3 * gid + 2, 5)]
    return sched, goal_rows, goalie_rows


def league(days, seed=1, first=FIRST):
    """Fire kamper om dagen i `days` dager."""
    rng = random.Random(seed)
    out = {}
    for d in range(days):
        day = (first + timedelta(days=d)).isoformat()
        order = TEAMS[:]
        rng.shuffle(order)
        for i in range(4):
            gid = 2026020001 + 4 * d + i
            hg, ag = rng.randint(0, 5), rng.randint(0, 5)
            if hg == ag:
                hg += 1
            out[gid] = play(gid, day, order[2 * i], order[2 * i + 1], (hg, ag),
                            (rng.randint(12, 35), rng.randint(12, 35)))
    return out


def answers(games, first, last):
    """Svarene API-et ville gitt for tidsrommet."""
    mine = [g for g in games.values() if first.isoformat() <= g[0]["date"] <= last.isoformat()]
    return ([copy.deepcopy(g[0]) for g in mine], [copy.deepcopy(r) for g in mine for r in g[1]],
            [copy.deepcopy(r) for g in mine for r in g[2]])


def rows_for(games, ids):
    """Lagradene og keeperradene for kampene det spørres om, som `nhl_stats.fetch`."""
    mine = [games[int(i)] for i in ids]
    return [copy.deepcopy(r) for g in mine for r in g[1]], [copy.deepcopy(r) for g in mine for r in g[2]]


def seed():
    """Startpunkt: alle lagene kjent, ingen kamper i vinduet."""
    base = a7.Ratings()
    for i, t in enumerate(TEAMS):
        team = a7.franchise(t)
        base.season[team] = 20252026
        base.r["ne"][team], base.r["evs"][team] = (i - 15) / 30, (15 - i) / 100
    base.home = {"ne": [0.2, 5000], "evs": [0.02, 5000]}
    return a7.make_state(base, (FIRST - timedelta(days=1)).isoformat(), [], (FIRST - timedelta(days=1)).isoformat())


def run(state, games, today, **kw):
    return a7.update_state(state, *answers(games, a7.window_start(state), today), today, **kw)


def raises(kind, call):
    try:
        call()
    except kind as exc:
        return str(exc)
    raise AssertionError(f"ventet {kind.__name__}")


# --- ratingene --------------------------------------------------------------------

def test_the_update_by_hand():
    r = a7.Ratings()
    g = lambda gid, day, h, a, ne, evs, season=20262027: a7.Game(gid, day, season, h, a, ne, evs)  # noqa: E731
    before = r.play([g(1, "2026-10-10", "BOS", "NYR", 2.0, 0.1)])
    assert before == [{"ne": 0.0, "evs": 0.0}]
    assert abs(r.r["ne"]["BOS"] - 0.022) < 1e-15 and abs(r.r["evs"]["NYR"] + 0.012) < 1e-15
    assert r.home == {"ne": [2.0, 1], "evs": [0.1, 1]}
    # Forventet = differansen + hjemmesnittet. Snittet flyttes først når døgnet er ferdig.
    r.play([g(2, "2026-10-11", "NYR", "BOS", 1.0, 0.0), g(3, "2026-10-11", "TOR", "MTL", 1.0, 0.0)])
    assert abs(r.r["ne"]["BOS"] - (0.022 - 0.011 * (1.0 - (-0.044 + 2.0)))) < 1e-15
    assert abs(r.r["ne"]["TOR"] - 0.011 * (1.0 - 2.0)) < 1e-15, "begge kampene mot gårsdagens snitt"
    assert abs(r.home["ne"][0] - 4 / 3) < 1e-12 and r.home["ne"][1] == 3
    # Uten tall: ratingen står, men sesongen er spilt.
    ne = dict(r.r["ne"])
    r.play([g(4, "2026-10-12", "BOS", "TOR", None, None)])
    assert r.r["ne"] == ne and r.home["ne"][1] == 3


def test_home_mean_glides_after_1250_games():
    r = a7.Ratings()
    r.home["ne"] = [0.2, 5000]
    r.play([a7.Game(1, "2026-10-10", 20262027, "BOS", "NYR", 1.2, None)])
    assert abs(r.home["ne"][0] - (0.2 + 1.0 * 0.0008)) < 1e-15


def test_carry_over_is_the_same_before_and_in_the_first_game():
    r = a7.Ratings()
    r.r["ne"].update(BOS=1.0, NYR=0.0)
    r.r["evs"].update(BOS=0.2, NYR=0.0)
    r.season.update(BOS=20252026, NYR=20252026)
    assert r.diff("BOS", "NYR", 20252026) == {"ne": 1.0, "evs": 0.2}
    live = r.diff("BOS", "NYR", 20262027)
    assert live == {"ne": 0.65, "evs": 0.1}
    assert r.play([a7.Game(1, "2026-10-10", 20262027, "BOS", "NYR", 0.0, 0.0)]) == [live]
    assert r.value("ne", "BOS", 20262027) == r.r["ne"]["BOS"], "trekkes bare én gang"
    assert r.value("ne", "NYTT", 20262027) == 0.0


def test_franchises():
    assert [a7.franchise(t) for t in ("UTA", "PHX", "ARI", "ATL", "WPG", "BOS")] == \
        ["ARI", "ARI", "ARI", "WPG", "WPG", "BOS"]


def test_training_and_daily_run_use_the_same_ratings():
    """Historikken spilt av i ett, og dag for dag gjennom tilstanden."""
    games = league(20)
    state = seed()
    start = a7.Ratings.from_dict(state["base"])
    for d in range(20):
        state = run(state, games, FIRST + timedelta(days=d + 1))
    whole = start.copy()
    whole.play([a7.Game(gid, g[0]["date"], 20262027, g[0]["home_abbr"], g[0]["away_abbr"],
                        *a7.observe(gid, g[1], g[2])) for gid, g in sorted(games.items())])
    assert state["current"] == whole.to_dict()


# --- tallene fra rapportene ---------------------------------------------------------

def test_observation():
    _, goals, goalies = play(1, "2026-11-01", "BOS", "NYR", (5, 2), (30, 20), en=1, ot=0)
    assert a7.observe(1, goals, goalies) == (2.0, 0.2)  # ett av hjemmemålene i tomt mål
    _, goals, goalies = play(1, "2026-11-01", "BOS", "NYR", (3, 2), (30, 20), ot=1)
    assert a7.observe(1, goals, goalies)[0] == 0.0, "målet i 3 mot 3 teller ikke"


def test_null_means_zero_only_for_a_shutout():
    _, goals, goalies = play(1, "2026-11-01", "BOS", "NYR", (3, 0))
    assert goals[0]["goalsAgainstEmptyNet"] is None and a7.observe(1, goals, goalies)[0] == 3.0
    goals[1]["goalsAgainstEmptyNet"] = None
    assert "mangler" in raises(a7.Odd, lambda: a7.observe(1, goals, goalies))


def test_result_check():
    sched, goals, _ = play(1, "2026-11-01", "UTA", "NYR", (2, 2), decided="SO")
    a7.check_result(sched, goals)  # straffevinneren er ikke med i rapporten
    for change, kind in ((("home_goals", 4), a7.Incomplete), (("decided_in", "REG"), a7.Incomplete),
                         (("away_abbr", "BOS"), a7.Odd)):
        raises(kind, lambda c=change: a7.check_result({**sched, c[0]: c[1]}, goals))
    raises(a7.Incomplete, lambda: a7.check_result(sched, goals[:1]))
    raises(a7.Incomplete, lambda: a7.check_result(sched, [goals[0], {**goals[1], "goalsFor": 1}]))


def test_odd_numbers_are_refused():
    _, goals, goalies = play(1, "2026-11-01", "BOS", "NYR")
    for rows in ([{**goalies[0], "evShotsAgainst": 19}, *goalies[1:]], goalies[:1]):
        raises(a7.Incomplete, lambda r=rows: a7.observe(1, goals, r))
    for value in (None, -1, 2.5, "18", float("nan"), True):
        raises(a7.Odd, lambda v=value: a7.observe(1, goals, [{**goalies[0], "evShotsAgainst": v}, *goalies[1:]]))
    raises(a7.Odd, lambda: a7.observe(1, [goals[0], {**goals[1], "homeRoad": "X"}], goalies))
    raises(a7.Odd, lambda: a7.observe(1, [goals[0], {**goals[1], "goalsAgainstEmptyNet": 9}], goalies))


# --- oppdateringen ------------------------------------------------------------------

def test_twice_gives_the_same():
    games, state = league(12), seed()
    for d in range(1, 13):
        state = run(state, games, FIRST + timedelta(days=d))
    again = run(state, games, FIRST + timedelta(days=12))
    assert again == state
    assert state["through"] == "2026-11-12" and state["base"]["through"] == "2026-11-05"
    assert len(state["window"]) == 28 and state["waiting"] == state["skipped"] == state["left_out"] == {}


def test_four_missed_days_give_the_same():
    games, daily, gap = league(14), seed(), seed()
    for d in range(1, 15):
        daily = run(daily, games, FIRST + timedelta(days=d))
        if not 6 <= d <= 9:
            gap = run(gap, games, FIRST + timedelta(days=d))
    assert gap == daily
    assert run(seed(), games, FIRST + timedelta(days=14)) == daily, "også fra bunnen, med vindu på 14 dager"


def test_a_correction_in_the_window_is_absorbed():
    games, state = league(12), seed()
    today = FIRST + timedelta(days=12)
    state = run(state, games, today)
    late = max(gid for gid, g in games.items() if g[0]["date"] == "2026-11-08")
    home, away = games[late][0]["home_abbr"], games[late][0]["away_abbr"]
    games[late] = play(late, "2026-11-08", home, away, (4, 1), (40, 10))
    fixed = run(state, games, today)
    assert fixed["current"] != state["current"] and fixed["base"] == state["base"]
    assert fixed == run(seed(), games, today), "som om tallene var riktige fra start"
    # Utenfor vinduet hentes kampen ikke, og ingenting endrer seg.
    old = min(games)
    games[old] = play(old, "2026-11-01", games[old][0]["home_abbr"], games[old][0]["away_abbr"], (9, 0), (40, 10))
    assert run(fixed, games, today) == fixed


def test_odd_answers_stop_the_update():
    games, state = league(12), seed()
    today = FIRST + timedelta(days=12)
    state = run(state, games, today)
    before = json.dumps(state)
    sched, goals, goalies = answers(games, a7.window_start(state), today)
    gid = goals[0]["gameId"]
    cases = {
        "tomt": ([], [], []),
        "tomt program": ([], goals, goalies),
        "ingen lagrader": (sched, [], goalies),
        "ingen keeperrader": (sched, goals, []),
        "én kamp borte": (sched[1:], [r for r in goals if r["gameId"] != gid],
                          [r for r in goalies if r["gameId"] != gid]),
        "ett lag mangler": (sched, goals[1:], goalies),
        "duplikat": (sched, goals + goals[:1], goalies),
        "duplikat keeper": (sched, goals, goalies + goalies[:1]),
        "kamp ikke i programmet": (sched[1:], goals, goalies),
        "samme kamp to ganger": (sched + sched[:1], goals, goalies),
        "rad uten kamp": (sched, goals + [{"teamId": 1}], goalies),
        "ikke en rad": (sched, goals + ["x"], goalies),
        "tekst for tall": (sched, [{**goals[0], "goalsAgainst": "to"}, *goals[1:]], goalies),
        "feil lag": (sched, [{**goals[0], "opponentTeamAbbrev": "XXX"}, *goals[1:]], goalies),
        "annet resultat": ([{**sched[0], "home_goals": 11}, *sched[1:]], goals, goalies),
    }
    for name, svar in cases.items():
        try:
            a7.update_state(state, *svar, today)
        except a7.Odd:
            pass
        else:
            raise AssertionError(f"{name} ble godtatt")
    assert json.dumps(state) == before, "tilstanden endres aldri på stedet"


def test_two_games_for_a_team_on_one_day_is_odd():
    games, state = league(3), seed()
    first = games[min(games)][0]
    games[2026020999] = play(2026020999, first["date"], first["home_abbr"], "T99")
    assert "to kamper" in raises(a7.Odd, lambda: run(state, games, FIRST + timedelta(days=3)))


def day(n):
    """1 er FIRST."""
    return FIRST + timedelta(days=n - 1)


def daily(state, games, first, last):
    for n in range(first, last + 1):
        state = run(state, games, day(n))
    return state


def test_a_late_game_waits_while_the_others_go_on():
    games, whole = league(14), league(14)
    late = min(games) + 17  # 5. november
    games[late] = (games[late][0], [], [])
    state = daily(seed(), games, 1, 6)
    assert state["waiting"] == {str(late): "2026-11-05"} and str(late) not in state["window"]
    assert state["through"] == "2026-11-06", "én kamp holder ikke datoen igjen"
    state = daily(state, games, 7, 11)
    assert state["waiting"] == {str(late): "2026-11-05"} and state["through"] == "2026-11-11"
    assert a7.age(state, ["2026-11-11"])["stale"] is False
    assert a7.age(state, ["2026-11-11"])["waiting"] == {str(late): "2026-11-05"}
    # Kommer tallene på dag seks, er det som om de aldri manglet.
    assert run(state, whole, day(11)) == daily(seed(), whole, 1, 11)


def test_a_lone_bad_game_is_left_out_after_six_days():
    games, whole = league(24), league(24)
    late = min(games) + 17
    games[late] = (games[late][0], games[late][1], [])
    state = daily(seed(), games, 1, 12)  # sju dager etter
    assert state["waiting"] == {} and state["left_out"] == {str(late): {"date": "2026-11-05", "why": a7.NO_NUMBERS}}
    assert state["through"] == "2026-11-12" and a7.age(state, ["2026-11-12"])["stale"] is False
    assert run(state, games, day(12)) == state, "samme svar, samme tilstand"
    # Base er ikke forbi ennå: tallene tas med om de kommer nå.
    assert run(state, whole, day(12)) == daily(seed(), whole, 1, 12)
    # Så er den forbi. Kampen huskes, så helsesjekken kan si fra, og forsvinner så.
    later = daily(state, games, 13, 18)
    assert later["base"]["through"] >= "2026-11-05" and str(late) in later["left_out"]
    assert run(later, whole, day(18)) == later, "for sent: hentes ikke lenger"
    assert daily(later, games, 19, 20)["left_out"] == {}
    # Fire tapte dager gir det samme.
    gap = daily(seed(), games, 1, 7)
    assert run(gap, games, day(12)) == state
    del whole[late]
    alone = daily(seed(), whole, 1, 18)
    assert later["current"] == alone["current"], "de andre kampene er regnet som om den ikke fantes"


def test_an_outage_still_refuses():
    """Ingenting ført fra og med 5. november: kampene venter, så nekter den. Ratingene er gamle så lenge."""
    games = league(14)
    whole = dict(games)
    for gid, g in games.items():
        if g[0]["date"] >= "2026-11-05":
            games[gid] = (g[0], [], [])
    state = daily(seed(), games, 1, 11)
    assert state["through"] == "2026-11-04" and len(state["waiting"]) == 28
    assert a7.age(state, ["2026-11-11"])["stale"] is True
    assert "senere" in raises(a7.Incomplete, lambda: run(state, games, day(12)))
    # Halvparten av kampene mangler, dag etter dag: heller ikke enkeltkamper.
    half = {gid: (g[0], [], []) if g[0]["date"] >= "2026-11-05" and gid % 2 else g for gid, g in whole.items()}
    state = daily(seed(), half, 1, 12)
    assert len(state["left_out"]) == 2 and state["through"] == "2026-11-05", "mange venter: datoen står"
    assert "enkeltkamper" in raises(a7.Incomplete, lambda: run(state, half, day(13)))
    # Tilbake: alt er som om det aldri var borte.
    assert run(state, whole, day(14))["current"] == daily(seed(), whole, 1, 14)["current"]


def test_a_counted_game_that_loses_its_numbers_refuses():
    games = league(6)
    state = daily(seed(), games, 1, 6)
    gid = max(games)
    broken = {**games, gid: (games[gid][0], [], games[gid][2])}
    assert str(gid) in raises(a7.Incomplete, lambda: run(state, broken, day(7)))


def test_strength_columns_filled_in_late_are_waited_for():
    games = league(3)
    gid = max(games)
    sched, goals, goalies = games[gid]
    assert any(r["goalsAgainst"] for r in goals)
    bad = {**games, gid: (sched, [{**r, "goalsAgainstEmptyNet": None} for r in goals], goalies)}
    assert str(gid) in run(seed(), bad, day(4))["waiting"]


def test_skipped_by_hand_is_remembered():
    games, state = league(5), seed()
    bad = min(games) + 9
    games[bad] = (games[bad][0], [{**r, "opponentTeamAbbrev": "XXX"} for r in games[bad][1]], games[bad][2])
    raises(a7.Odd, lambda: run(state, games, day(7)))
    new = run(state, games, day(7), skip=[bad])
    assert new["skipped"] == {str(bad): "2026-11-03"} and new["through"] == "2026-11-05"
    again = run(new, games, day(8))
    assert again["skipped"] == new["skipped"] and again["current"] == new["current"]
    assert run(again, games, day(16))["skipped"] == {}, "ute av vinduet, ferdig"
    without = {gid: g for gid, g in games.items() if gid != bad}
    assert new["current"] == run(state, without, day(7))["current"]


def test_skipping_clears_every_error_about_one_game():
    games, state = league(5), seed()
    today = day(7)
    sched, goals, goalies = answers(games, FIRST, today)
    gid = goals[0]["gameId"]
    other = {**sched[0], "game_id": "2026020999"}
    cases = {
        "ukjent i rapportene": (gid, (sched[1:], goals, goalies)),
        "lagrad to ganger": (gid, (sched, goals + goals[:1], goalies)),
        "keeperrad to ganger": (gid, (sched, goals, goalies + [r for r in goalies if r["gameId"] == gid][:1])),
        "to ganger i programmet": (gid, (sched + sched[:1], goals, goalies)),
        "to kamper samme dag": (2026020999, (
            sched + [other], goals + [{**r, "gameId": 2026020999} for r in goals if r["gameId"] == gid],
            goalies + [{**r, "gameId": 2026020999} for r in goalies if r["gameId"] == gid])),
        "feil lag": (gid, (sched, [{**goals[0], "opponentTeamAbbrev": "XXX"}, *goals[1:]], goalies)),
        "tekst for tall": (gid, (sched, [{**goals[0], "goalsAgainst": "to"}, *goals[1:]], goalies)),
    }
    for name, (bad, svar) in cases.items():
        try:
            a7.update_state(state, *svar, today)
        except a7.Odd:
            pass
        else:
            raise AssertionError(f"{name} ble godtatt")
        new = a7.update_state(state, *svar, today, skip=[bad])
        assert list(new["skipped"]) == [str(bad)] and str(bad) not in new["window"], name
        assert a7.update_state(new, *svar, today) == new, name
    # Også når kampen alt er regnet med.
    counted = run(state, games, today)
    new = a7.update_state(counted, sched[1:], goals, goalies, today, skip=[gid])
    assert str(gid) not in new["window"]


def test_a_suspended_game_waits_and_is_left_out_with_a_warning():
    games = league(16)
    gid = min(games) + 9  # 3. november
    open_game = {**games, gid: ({**games[gid][0], "final": False}, [], [])}
    state = daily(seed(), open_game, 1, 6)
    assert state["waiting"] == {str(gid): "2026-11-03"} and state["through"] == "2026-11-06"
    # Ferdig etter fem dager, med samme dato: er med på sin plass.
    assert daily(state, games, 7, 8) == daily(seed(), games, 1, 8)
    # Aldri ferdig: utelatt, synlig, og base går videre.
    state = daily(state, open_game, 7, 13)
    assert state["left_out"] == {str(gid): {"date": "2026-11-03", "why": a7.NOT_PLAYED}}
    assert state["base"]["through"] > "2026-11-03" and a7.age(state, [])["left_out"] == state["left_out"]
    # Flere avbrutte kamper er ikke et problem med rapportene.
    many = dict(open_game)
    for other in range(min(games) + 8, min(games) + 12):
        many[other] = ({**games[other][0], "final": False}, [], [])
    assert len(daily(seed(), many, 1, 13)["left_out"]) == 4


def test_a_postponed_game_holds_nothing_back():
    games = league(12)
    gid = min(games) + 9
    sched = games[gid][0]
    ppd = {**games, gid: ({**sched, "final": False, "cancelled": True}, [], [])}
    state = daily(seed(), ppd, 1, 6)
    assert state["waiting"] == {} == state["left_out"] and state["through"] == "2026-11-06"
    future = {**games, gid: ({**sched, "final": False, "date": "2026-12-20"}, [], [])}
    state = daily(seed(), future, 1, 13)
    assert state["waiting"] == {} == state["left_out"] and state["through"] == "2026-11-12"
    # Spilt på den nye datoen.
    free = [t for t in TEAMS if t not in {x for g in games.values() if g[0]["date"] == "2026-11-12"
                                          for x in (g[0]["home_abbr"], g[0]["away_abbr"])}]
    moved = {**games, gid: play(gid, "2026-11-12", free[0], free[1])}
    assert str(gid) in run(daily(seed(), ppd, 1, 12), moved, day(13))["window"]


def test_the_updater_says_what_is_waiting_and_left_out(tmp: Path):
    games = league(12)
    late, gone = max(games), min(games) + 17
    for gid in (late, gone):
        games[gid] = (games[gid][0], [], [])
    path = tmp / "r.json"
    a7.save_state(seed(), path)
    text = []

    def report(ids):
        return rows_for(games, ids)

    def call():
        code = up.main([])
        text.append(sys.stdout.getvalue())
        return code

    assert with_updater(path, lambda first, last, game_types: answers(games, first, last)[0], report, call,
                        day=day(13)) == 0
    assert "Venter på 1 kamper" in text[0] and str(late) in text[0]
    assert f"Kamp {gone} (2026-11-05) er utelatt" in text[0] and text[0].count("::warning::") == 2


def test_playoffs_and_the_next_season():
    state = seed()
    games = {2026030111: play(2026030111, "2026-11-02", "T01", "T02", kind=3)}
    new = run(state, games, FIRST + timedelta(days=3))
    assert new["current"]["teams"]["T01"]["ne"] != state["current"]["teams"]["T01"]["ne"]
    # Sesongen leses av kamp-id-en: første kamp i 2027/28 trekker ratingen mot snittet.
    r = a7.Ratings.from_dict(new["current"])
    games[2027020001] = play(2027020001, "2026-11-04", "T01", "T02")
    after = a7.Ratings.from_dict(run(new, games, FIRST + timedelta(days=4))["current"])
    before = r.diff("T01", "T02", 20272028)["ne"]
    assert abs(before - 0.65 * (r.r["ne"]["T01"] - r.r["ne"]["T02"])) < 1e-15
    assert after.season["T01"] == 20272028


def test_utah_is_one_team():
    state = seed()
    games = {2026020001: play(2026020001, "2026-11-01", "UTA", "T01")}
    teams = run(state, games, FIRST + timedelta(days=1))["current"]["teams"]
    assert "UTA" not in teams and teams["ARI"]["season"] == 20262027
    assert len(teams) == len(TEAMS)


def test_age():
    state = {**seed(), "through": "2026-11-10"}
    assert a7.age(state, ["2026-11-10", "2026-11-08"])["days_behind"] == 0
    one = a7.age(state, ["2026-11-11"])
    assert (one["days_behind"], one["stale"], one["last_game"]) == (1, False, "2026-11-11")
    days = [f"2026-11-{d}" for d in (11, 12, 13, 14)]
    assert a7.age(state, days[:3])["stale"] is False and a7.age(state, days)["stale"] is True
    # Etter sommeren er det ikke ratingene som er gamle, men kampene som ikke har vært.
    assert a7.age({**state, "through": "2026-06-20"}, ["2026-10-07"])["days_behind"] == 1
    assert a7.age({**state, "waiting": {"1": "2026-11-12"}}, [])["days_behind"] == 1


# --- trening ----------------------------------------------------------------------

def frame(games):
    import pandas as pd

    return pd.DataFrame([{
        "game_id": gid, "date": pd.Timestamp(g[0]["date"]), "local_date": pd.Timestamp(g[0]["date"]),
        "season": a7.season_of_game(gid), "home_team": g[0]["home_abbr"], "away_team": g[0]["away_abbr"],
        "home_goals": g[0]["home_goals"], "away_goals": g[0]["away_goals"], "outcome_code": 0,
    } for gid, g in games.items() if g[0]["game_type"] == 2])


def test_training_stops_when_the_reports_have_holes():
    import train_a7

    games = league(12)
    games[2026030111] = play(2026030111, "2026-11-13", "T01", "T02", kind=3)
    _, goals, goalies = answers(games, FIRST, day(20))
    played = train_a7.timeline(frame(games), goals, goalies)
    assert len(played) == 49 and all(g.ne is not None for g in played)
    state = train_a7.seed_state(played)
    assert state["through"] == "2026-11-13" and {"waiting", "skipped", "left_out"} <= set(state)
    gid = max(g for g in games if g < 2026030000)
    cut = [r for r in goals if r["gameId"] != gid]
    assert str(gid) in raises(RuntimeError, lambda: train_a7.timeline(frame(games), cut, goalies))
    few = frame(games)
    assert "games.pkl" in raises(RuntimeError, lambda: train_a7.timeline(few[few.game_id != gid], goals, goalies))
    # Før 2010/11 finnes ikke rapportene, og det er greit.
    old = frame({2008020001: play(2008020001, "2008-11-01", "T01", "T02", (5, 0))})
    assert train_a7.timeline(old, [], [])[0].ne == 4.0


def test_the_seed_never_claims_days_without_numbers():
    import train_a7

    games = [a7.Game(i, day(i).isoformat(), 20262027, f"T{2 * i:02d}", f"T{2 * i + 1:02d}", 1.0, 0.1) for i in range(1, 6)]
    assert train_a7.seed_state(games)["through"] == "2026-11-05"
    blind = games + [a7.Game(6, "2026-11-06", 20262027, "T20", "T21", None, None)]
    assert "2026-11-05" in raises(RuntimeError, lambda: train_a7.seed_state(blind))


def test_training_on_a_part_never_becomes_m1():
    import train_model
    from utils import frozen_model

    assert train_model.out_path({}) == frozen_model.MODEL_FILES["M1"]
    assert train_model.out_path({"NHL_TRAIN_GAMES": "x.pkl"}) == frozen_model.MODEL_FILES["M1"]
    for env in ({"NHL_TRAIN_SKIP_API": "1"}, {"NHL_TRAIN_UNTIL_SEASON": "20242025"}):
        assert train_model.out_path(env) is None
        assert train_model.out_path({**env, "NHL_TRAIN_OUT": "/tmp/m1.json"}) == Path("/tmp/m1.json")


def test_ci_never_saves_or_uploads_a_model():
    flows = BASE_DIR.parent / ".github" / "workflows"
    text = (flows / "model-eval.yml").read_text(encoding="utf-8")
    assert "NHL_TRAIN_OUT: ${{ runner.temp }}" in text and "models/m1_model.json" not in text
    for path in flows.glob("*.yml"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if "git add" in line:
                assert "m1_model" not in line and "a7_model" not in line and "NHL/models " not in line, path.name


def test_backtest_shows_a7_and_m1_on_the_same_games():
    import pandas as pd

    import evaluate_models as em

    def results(seasons):
        rows = pd.DataFrame([{"game_id": 10 * s + i, "season": s, "p_ml": 0.6, "y_ml": int(i < 2), "ll_ml2": 0.6,
                              "ll_reg3": 1.0} for s in seasons for i in range(3)])
        return {"M1": rows, "M3": rows.assign(ll_ml2=0.5)}

    seasons = [20242025, 20252026]
    frozen = em.site_backtest(results(seasons), seasons, {
        **{k: 0 for k in ("log_loss", "log_loss_reg", "vs_m1")}, "first_season": 20242025, "last_season": 20252026,
        "n": 6, "home_hits": 4, "model_hits": 4, "calibration": [], "candidates": [],
        "per_season": [{"season": s, "n": 3} for s in seasons]})["models"]["A7"]
    a7_numbers = {**frozen, "candidates": []}
    # Neste sommer er 2026/27 komplett i CI, men A7 er ikke trent på nytt.
    later = [*seasons, 20262027]
    site = em.site_backtest(results(later), later, a7_numbers)
    assert site["models"]["M1"]["n"] == site["models"]["A7"]["n"] == 6
    assert site["models"]["M1"]["last_season"] == 20252026 and site["candidates"][0]["seasons"] == 2
    em.require_same_games(site)
    # En sesong mangler hos NHL, eller kampene er ikke de samme: fila skal ikke skrives.
    for broken in (results(seasons[:1]), {k: v.iloc[:-1] for k, v in results(seasons).items()}):
        have = sorted(int(s) for s in broken["M1"]["season"].unique())
        raises(RuntimeError, lambda b=broken, h=have: em.require_same_games(em.site_backtest(b, h, a7_numbers)))
    committed = json.loads((BASE_DIR.parent / "nhl-frontend/public/data/backtest.json").read_text(encoding="utf-8"))
    em.require_same_games(committed)


# --- fila -------------------------------------------------------------------------

def test_state_file_round_trip(tmp: Path):
    games = league(6)
    state = run(seed(), games, FIRST + timedelta(days=6))
    path = tmp / "r.json"
    a7.save_state(state, path)
    assert a7.load_state(path) == state
    for change in ({"params": {**state["params"], "ne": {"k": 0.02, "carry": 0.65}}},
                   {"current": {**state["current"], "teams": {}}}):
        path.write_text(json.dumps({**state, **change}), encoding="utf-8")
        raises(a7.Odd, lambda: a7.load_state(path))
    broken = copy.deepcopy(state)
    broken["current"]["teams"]["T01"]["ne"] = 4.0
    path.write_text(json.dumps(broken), encoding="utf-8")
    assert "T01" in raises(a7.Odd, lambda: a7.load_state(path))


def test_committed_files_are_usable():
    from utils import frozen_model

    state = a7.load_state()
    assert len(state["current"]["teams"]) >= 32 and "UTA" not in state["current"]["teams"]
    assert {a7.franchise(t) for t in pl_current_teams()} <= set(state["current"]["teams"])
    assert frozen_model.load_model().code == "A7" == frozen_model.PRODUCTION == pl.MODEL
    text = a7.STATE_PATH.read_text(encoding="utf-8")
    assert "goalsAgainst" not in text and "evShots" not in text, "ingen tall fra NHL i repoet"


def pl_current_teams():
    from live.nhl_results import CURRENT_TEAMS

    return CURRENT_TEAMS


def with_updater(path, schedule, report, call, day=None):
    """Kjører oppdateringen mot en egen fil og svarene i `schedule`/`report`."""
    saved = a7.STATE_PATH, pl.fetch_schedule, nhl_stats.fetch, up.datetime
    now = datetime.combine(day or FIRST + timedelta(days=7), datetime.min.time(), timezone.utc) + timedelta(hours=9)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now

    a7.STATE_PATH, pl.fetch_schedule, nhl_stats.fetch, up.datetime = path, schedule, report, Clock
    try:
        # ::error:: herfra skal ikke bli merknader på en grønn kjøring.
        with contextlib.redirect_stdout(io.StringIO()):
            return call()
    finally:
        a7.STATE_PATH, pl.fetch_schedule, nhl_stats.fetch, up.datetime = saved


def test_updater_writes_or_leaves_the_file_alone(tmp: Path):
    games = league(7)
    path = tmp / "r.json"
    a7.save_state(seed(), path)
    asked = []

    def schedule(first, last, game_types=(2,)):
        assert game_types == (2, 3)
        return answers(games, first, last)[0]

    def report(ids):
        asked.append(sorted(map(int, ids)))
        return rows_for(games, ids)

    def down(*args, **kwargs):
        raise nhl_stats.StatsError("503")

    empty = path.read_bytes()
    broken = {
        "programmet nede": (down, report),
        "rapportene nede": (schedule, down),
        "stengt ute": (schedule, lambda *a: (_ for _ in ()).throw(nhl_stats.Blocked("403"))),
        "tomme rapporter": (schedule, lambda *a: ([], [])),
        "tull": (schedule, lambda *a: ([{"hei": 1}], [{"hei": 1}])),
    }
    for name, (s, r) in broken.items():
        assert with_updater(path, s, r, lambda: up.main([])) == 1, name
        assert path.read_bytes() == empty, name
    assert with_updater(path, schedule, report, lambda: up.main([])) == 0
    assert asked == [sorted(games)], "hver ferdige kamp én gang"
    first = json.loads(path.read_text())
    assert first["through"] == "2026-11-07"
    assert with_updater(path, schedule, report, lambda: up.main([])) == 0
    assert json.loads(path.read_text()) == first
    # Tomt program med en tilstand som har kamper: noe er galt.
    written = path.read_bytes()
    assert with_updater(path, lambda *a, **k: [], report, lambda: up.main([])) == 1
    assert path.read_bytes() == written


def test_skipped_and_unfinished_games_are_not_fetched():
    """En kamp som er hoppet over, kan ha et svar som velter alt. Den hentes ikke, heller ikke neste dag."""
    games = league(3)
    first, second, open_game = sorted(games)[:3]
    sched = [{**g[0], "final": gid != open_game} for gid, g in games.items()]
    state, asked = {**seed(), "skipped": {str(first): "2026-11-01"}}, []

    def report(ids):
        asked.extend(map(int, ids))
        return rows_for(games, ids)

    now = datetime(2026, 11, 4, 9, tzinfo=timezone.utc)
    new = up.update(state, now, [second], lambda *a, **k: sched, report)
    assert set(asked) == set(games) - {first, second, open_game}
    assert set(new["skipped"]) == {str(first), str(second)} and str(open_game) in new["waiting"]


def test_no_games_is_not_an_error(tmp: Path):
    path = tmp / "r.json"
    a7.save_state(seed(), path)
    assert with_updater(path, lambda *a, **k: [], lambda ids: rows_for({}, ids), lambda: up.main([])) == 0
    assert json.loads(path.read_text())["current"] == seed()["current"]


# --- hentingen ----------------------------------------------------------------------

class Response:
    def __init__(self, body=None, status=200, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}
        self.text = json.dumps(body)

    def json(self):
        if self._body is None:
            raise ValueError("ikke JSON")
        return self._body


def with_requests(replies, call):
    """Bytter ut nettet. Ingen ventetid, men ventingen telles."""
    asked, slept = [], []

    def get(url, timeout=None, headers=None):
        asked.append((url, headers))
        reply = replies[min(len(asked), len(replies)) - 1]
        if isinstance(reply, Exception):
            raise reply
        return reply

    saved = nhl_stats.requests.get, nhl_stats.time.sleep
    nhl_stats.requests.get, nhl_stats.time.sleep = get, slept.append
    try:
        return call(), asked, slept
    finally:
        nhl_stats.requests.get, nhl_stats.time.sleep = saved


HOME, AWAY = {"id": 1, "abbrev": "NJD"}, {"id": 17, "abbrev": "DET"}


def goal(team, code, period="REG"):
    return {"typeDescKey": "goal", "situationCode": code, "periodDescriptor": {"periodType": period},
            "details": {"eventOwnerTeamId": team["id"]}}


def plays(*goals):
    return {"homeTeam": HOME, "awayTeam": AWAY, "plays": [{"typeDescKey": "faceoff"}, *goals]}


def goalie(player, ev, pp="1/2", sh="0/1"):
    shots = sum(int(x.split("/")[1]) for x in (ev, pp, sh))
    return {"playerId": player, "evenStrengthShotsAgainst": ev, "powerPlayShotsAgainst": pp,
            "shorthandedShotsAgainst": sh, "shotsAgainst": shots}


def box(home, away):
    return {"playerByGameStats": {"homeTeam": {"goalies": home}, "awayTeam": {"goalies": away}}}


BOX = box([goalie(1, "17/18"), goalie(2, "0/0", "0/0", "0/0")], [goalie(3, "20/22")])


def fetch(gid=2026020001):
    return nhl_stats.fetch([gid])


def test_fetch_reads_goals_and_shots():
    # Hjemme: 5 mot 5, i tomt mål (bortekeeperen ute) og 3 mot 3. Borte: med egen keeper
    # ute, i overtall og på straffeslag. Straffekonkurransen teller ikke.
    pbp = plays(goal(HOME, "1551"), goal(HOME, "0651"), goal(HOME, "1331", "OT"),
                goal(AWAY, "0651"), goal(AWAY, "1541"), goal(AWAY, "0101"), goal(HOME, "1010", "SO"))
    (goals, goalies), asked, slept = with_requests([Response(BOX), Response(pbp)], fetch)
    assert [u for u, _ in asked] == [f"https://api-web.nhle.com/v1/gamecenter/2026020001/{x}"
                                     for x in ("boxscore", "play-by-play")]
    assert {h["User-Agent"] for _, h in asked} == {"python-requests"} and slept and max(slept) <= nhl_stats.MIN_GAP
    by_side = {g["homeRoad"]: g for g in goals}
    fields = ("goalsAgainst", "goalsFor", "goalsAgainstEmptyNet", "goalsAgainst3On3", "opponentTeamAbbrev")
    assert [by_side["R"][k] for k in fields] == [3, 3, 1, 1, "NJD"]
    assert [by_side["H"][k] for k in fields] == [3, 3, 0, 0, "DET"]
    a7.check_result({"game_id": 2026020001, "home_abbr": "NJD", "away_abbr": "DET", "home_goals": 4,
                     "away_goals": 3, "decided_in": "SO"}, goals)
    assert a7.observe(2026020001, goals, goalies) == (1.0 - 3.0, (22 - 18) / (22 + 18))


def test_a_game_that_is_not_recorded_gets_no_rows():
    """Den ene kampen mangler. De andre skal med, så a7 kan la den vente."""
    good = [Response(BOX), Response(plays(goal(HOME, "1551")))]
    broken_goal = goal(HOME, "1551")
    del broken_goal["situationCode"]
    for bad in ([Response({}, status=404)] * 2, [Response({}), good[1]], [good[0], Response({})],
                [good[0], Response(plays(broken_goal))], [good[0], Response(plays(goal(HOME, "")))],
                [good[0], Response(plays(goal({"id": 99}, "1551")))], [Response(box([goalie(1, "17/18")], [{}])), good[1]]):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            (goals, goalies), _, _ = with_requests([*bad, *good], lambda: nhl_stats.fetch([2026020001, "2026020002"]))
        assert {r["gameId"] for r in goals + goalies} == {2026020002} and "kamp 2026020001" in out.getvalue()
    assert with_requests([good[0]], lambda: nhl_stats.fetch([]))[:2] == (([], []), [])


def test_fetch_stops_when_refused_and_retries_when_busy():
    for status in (401, 403):
        asked = []
        saved = nhl_stats.requests.get
        nhl_stats.requests.get = lambda url, **k: asked.append(url) or Response(status=status)
        try:
            raises(nhl_stats.Blocked, fetch)
        finally:
            nhl_stats.requests.get = saved
        assert len(asked) == 1, "ikke ett kall til"
    replies = [Response(status=429, headers={"Retry-After": "7"}), Response(BOX), Response(plays(goal(HOME, "1551")))]
    (goals, _), asked, slept = with_requests(replies, fetch)
    assert len(goals) == 2 and len(asked) == 3 and 7.0 in slept
    for bad in (Response(status=503), Response(status=429, headers={"Retry-After": "9999"}), Response(None), Response([])):
        raises(nhl_stats.StatsError, lambda b=bad: with_requests([b], fetch))
    # Grunnen NHL gir, skal stå i loggen.
    refused = Response({"message": "Unsupported request (GAME_DATE)"}, status=400)
    assert "GAME_DATE" in raises(nhl_stats.StatsError, lambda: with_requests([refused], fetch))


def test_game_day_is_north_american():
    assert up.game_day(datetime(2026, 12, 3, 3, 0, tzinfo=timezone.utc)) == date(2026, 12, 2)
    assert up.game_day(datetime(2026, 12, 3, 8, 0, tzinfo=timezone.utc)) == date(2026, 12, 3)


# --- live-radene ------------------------------------------------------------------

def test_live_row_uses_the_ratings():
    import math

    from live import live_feature_builder as lfb

    ratings = a7.Ratings.from_dict(a7.load_state()["current"])
    season = max(ratings.season.values())
    saved = lfb.plays_on, lfb._get_elo
    lfb.plays_on = lambda team, day: team == "UTA"
    try:
        day = f"{str(season)[:4]}-12-03"
        row = lfb.build_live_features("UTA", "VGK", game_date=day).iloc[0]
        expected = ratings.diff("VGK", "ARI", season)
        assert (row["ne_diff"], row["evs_diff"]) == (expected["ne"], expected["evs"])
        assert (row["home_b2b"], row["away_b2b"]) == (0, 1) and math.isfinite(row["elo_diff"])
        # Sesongen etter: trukket mot snittet før lagene har spilt, som i treningen.
        later = lfb.build_live_features("UTA", "VGK", game_date=f"{int(str(season)[:4]) + 1}-10-08").iloc[0]
        fresh = ratings.diff("VGK", "ARI", season + 10001)
        assert (later["ne_diff"], later["evs_diff"]) == (fresh["ne"], fresh["evs"])

        def no_elo():
            raise RuntimeError("uten Elo")

        lfb._get_elo = no_elo
        blind = lfb.build_live_features("UTA", "VGK", game_date=day).iloc[0]
        assert math.isnan(blind["elo_diff"]) and blind["ne_diff"] == row["ne_diff"]
        raises(RuntimeError, lambda: lfb.build_live_features("XXX", "VGK", game_date=day))
    finally:
        lfb.plays_on, lfb._get_elo = saved
        lfb._ELO_CACHE.pop("warned", None)


def test_live_row_without_ratings_is_an_error(tmp: Path):
    from live import live_feature_builder as lfb

    saved = a7.STATE_PATH, lfb.plays_on
    a7.STATE_PATH, lfb.plays_on = tmp / "finnes-ikke.json", lambda *a: False
    lfb._A7_CACHE.clear()
    try:
        raises(OSError, lambda: lfb.build_live_features("UTA", "VGK", game_date="2026-12-03"))
    finally:
        a7.STATE_PATH, lfb.plays_on = saved
        lfb._A7_CACHE.clear()


def main() -> int:
    cases = sorted((n, f) for n, f in globals().items() if n.startswith("test_") and callable(f))
    failures = 0
    for name, case in cases:
        try:
            if case.__code__.co_argcount:
                with tempfile.TemporaryDirectory() as tmp:
                    case(Path(tmp))
            else:
                case()
        except Exception as exc:
            failures += 1
            print(f"FEIL  {name}: {type(exc).__name__}: {exc}")
        else:
            print(f"OK    {name}")
    print("\nAlle tester passerte" if not failures else f"\n{failures} test(er) feilet")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
