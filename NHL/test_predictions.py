#!/usr/bin/env python3
"""
Offline-test av prognoseloggen, treffsikkerheten og oddsforsøket.

Bruker bare fixtures: ingen nettverk, ingen modell og ingen filer pipelinen
skriver. Kjøres direkte: `cd NHL && python test_predictions.py`
"""
from __future__ import annotations

import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

import accuracy  # noqa: E402
import bet_tracker as bt  # noqa: E402
import odds_retry  # noqa: E402
import predictions_log as pl  # noqa: E402

NOW = datetime(2026, 12, 2, 8, 0, tzinfo=timezone.utc)
META = {"ot_home": {"intercept": -0.016, "slope": 0.322}}


def raw_game(gid, start, home="STL", away="PIT", state="FUT", hg=None, ag=None, period=None,
             game_type=2, schedule_state="OK"):
    game = {
        "id": gid, "gameType": game_type, "startTimeUTC": start, "gameState": state,
        "gameScheduleState": schedule_state,
        "homeTeam": {"abbrev": home}, "awayTeam": {"abbrev": away},
    }
    if hg is not None:
        game["homeTeam"]["score"], game["awayTeam"]["score"] = hg, ag
    if period:
        game["gameOutcome"] = {"lastPeriodType": period}
    return game


def schedule(*games, day="2026-12-02"):
    rows = [pl._schedule_row(g, day) for g in games]
    return [r for r in rows if r]


def ledger_entry(start="2026-12-03T02:00:00+01:00", created="2026-12-02T07:00:00", **over):
    entry = {
        "event_id": "STL-PIT-2026-12-03", "date": "2026-12-03", "start_time": start,
        "home_abbr": "STL", "away_abbr": "PIT", "created_at": created,
        "model_home_win": 0.48, "model_draw": 0.232, "model_away_win": 0.288,
        "odds_home": 2.05, "odds_draw": 3.9, "odds_away": 2.6, "status": "pending",
    }
    entry.update(over)
    return entry


def test_winner_includes_overtime():
    rows = []
    games = schedule(
        raw_game(1, "2026-12-03T01:00:00Z", state="OFF", hg=3, ag=2, period="OT"),
        raw_game(2, "2026-12-03T01:00:00Z", "UTA", "WPG", state="OFF", hg=1, ag=2, period="SO"),
    )
    later = NOW + timedelta(days=1)
    pl.update(rows, games, later, ledger=[ledger_entry()], model_meta=META)
    by_id = {r["game_id"]: r for r in rows}
    assert by_id["1"]["winner"] == "home" and by_id["1"]["decided_in"] == "OT"
    assert by_id["2"]["winner"] == "away" and by_id["2"]["decided_in"] == "SO"
    # Kamp 2 sto ikke i noen logg: føres, men uten prognose.
    assert by_id["2"]["source"] == "missing" and not pl.has_prediction(by_id["2"])


def test_locks_within_the_horizon_and_never_changes():
    rows = []
    games = schedule(
        raw_game(1, "2026-12-03T01:00:00Z"),
        raw_game(2, "2026-12-04T09:00:00Z", "UTA", "WPG"),
    )
    pl.update(rows, games, NOW, predict=lambda g: (0.5, 0.2, 0.3), model_meta=META)
    assert [r["game_id"] for r in rows] == ["1"], "bare kampen innen 24 timer låses"
    locked = dict(rows[0])
    assert locked["source"] == "live" and 0.5 < locked["p_ml_home"] < 0.7
    pl.update(rows, games, NOW + timedelta(hours=3), predict=lambda g: (0.1, 0.2, 0.7), model_meta=META)
    assert rows[0] == locked, "en låst prognose endres aldri"


def test_game_without_odds_is_predicted_and_odds_fill_in_later():
    rows = []
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z")), NOW,
              predict=lambda g: (0.5, 0.2, 0.3), model_meta=META)
    row = rows[0]
    assert pl.market_pick(row) is None
    before = row["p_ml_home"]
    nt = [{"home_abbr": "STL", "away_abbr": "PIT", "startTime": "2026-12-03T02:00:00+01:00",
           "odds_home": 2.7, "odds_draw": 3.9, "odds_away": 2.1}]
    assert pl.fill_odds(rows, nt, NOW) == 1
    assert pl.market_pick(row) == "away" and row["p_ml_home"] == before
    # Odds etter kampstart er ikke et valg Norsk Tipping tok før kampen.
    row.update({"odds_home": None, "odds_draw": None, "odds_away": None})
    assert pl.fill_odds(rows, nt, NOW + timedelta(days=2)) == 0


def test_ledger_row_wins_and_must_predate_the_game():
    rows = []
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z")), NOW,
              ledger=[ledger_entry()], predict=lambda g: (0.1, 0.2, 0.7), model_meta=META)
    assert rows[0]["source"] == "bet_log" and rows[0]["p_home"] == 0.48

    rows = []
    late = ledger_entry(created="2026-12-03T05:00:00")
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z", state="OFF", hg=2, ag=1)),
              NOW + timedelta(days=1), ledger=[late], model_meta=META)
    assert rows[0]["source"] == "missing", "en rad skrevet etter kampstart er ikke en prognose"


def test_ledger_row_waits_for_the_horizon():
    """Et skyggespill kan bli et ekte spill neste dag, med nye tall."""
    rows = []
    games = schedule(raw_game(1, "2026-12-04T09:00:00Z"))
    early = ledger_entry(start="2026-12-04T10:00:00+01:00", model_home_win=0.40, model_away_win=0.368)
    pl.update(rows, games, NOW, ledger=[early], model_meta=META)
    assert rows == []
    promoted = ledger_entry(start="2026-12-04T10:00:00+01:00", created="2026-12-03T08:30:00")
    pl.update(rows, games, NOW + timedelta(days=1, hours=1), ledger=[promoted], model_meta=META)
    assert rows[0]["p_home"] == 0.48


def test_ledger_match_handles_the_norwegian_date():
    """Samme lag møtes igjen: kampen kobles på tid, ikke på første treff."""
    entries = [
        ledger_entry(start="2026-11-20T01:00:00+01:00", model_home_win=0.4, model_away_win=0.368),
        ledger_entry(start="2026-12-03T02:00:00+01:00"),
    ]
    rows = []
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z")), NOW, ledger=entries, model_meta=META)
    assert rows[0]["p_home"] == 0.48
    assert pl.match_bet(entries[0], rows) is None
    assert pl.match_bet(entries[1], rows) is rows[0]


def test_utah_and_preseason():
    rows = []
    games = schedule(
        raw_game(1, "2026-12-03T01:00:00Z", "UTA", "WPG"),
        raw_game(2, "2026-12-03T01:00:00Z", "BOS", "MTL", game_type=1),
        raw_game(3, "2026-12-03T01:00:00Z", "NYR", "NJD", schedule_state="PPD"),
    )
    assert [g["game_id"] for g in games] == ["1", "3"], "bare grunnserien"
    pl.update(rows, games, NOW, ledger=[ledger_entry(home_abbr="ARI", away_abbr="WPG")],
              predict=lambda g: (0.5, 0.2, 0.3), model_meta=META)
    assert [r["home_abbr"] for r in rows] == ["UTA"], "utsatt kamp låses ikke"
    assert rows[0]["source"] == "bet_log"


def test_a_failing_game_does_not_stop_the_others():
    def predict(game):
        if game["game_id"] == "1":
            raise RuntimeError("NHL-APIet svarer ikke")
        return 0.5, 0.2, 0.3

    rows = []
    counts = pl.update(rows, schedule(
        raw_game(1, "2026-12-03T01:00:00Z"), raw_game(2, "2026-12-03T02:00:00Z", "UTA", "WPG"),
    ), NOW, predict=predict, model_meta=META)
    assert counts["failed"] == 1 and [r["game_id"] for r in rows] == ["2"]


def test_moved_game_keeps_its_prediction():
    rows = []
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z")), NOW,
              predict=lambda g: (0.5, 0.2, 0.3), model_meta=META)
    pl.update(rows, schedule(raw_game(1, "2026-12-05T01:00:00Z"), day="2026-12-04"), NOW, model_meta=META)
    assert rows[0]["date"] == "2026-12-04" and rows[0]["source"] == "live"


def test_round_trip(tmp: Path):
    rows = []
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z", state="OFF", hg=4, ag=3, period="SO")),
              NOW + timedelta(days=1), ledger=[ledger_entry()], model_meta=META)
    path = tmp / "predictions.csv"
    pl.save(rows, path)
    again = pl.load(path)
    assert again[0]["winner"] == "home" and again[0]["home_goals"] == 4
    assert abs(again[0]["p_ml_home"] - rows[0]["p_ml_home"]) < 1e-4
    assert again[0]["home_b2b"] is None
    assert pl.load(tmp / "finnes-ikke.csv") == []


def test_schedule_walks_week_by_week():
    weeks = {
        "schedule/2026-12-01": {"gameWeek": [{"date": "2026-12-02", "games": [
            raw_game(1, "2026-12-03T01:00:00Z")]}], "nextStartDate": "2026-12-08"},
        "schedule/2026-12-08": {"gameWeek": [{"date": "2026-12-09", "games": [
            raw_game(2, "2026-12-10T01:00:00Z"), raw_game(1, "2026-12-03T01:00:00Z")]}]},
    }
    asked = []

    def get_json(url):
        asked.append(url)
        return weeks[url]

    first, last = pl._day("2026-12-01"), pl._day("2026-12-10")
    games = pl.fetch_schedule(first, last, get_json)
    assert asked == ["schedule/2026-12-01", "schedule/2026-12-08"]
    assert [g["game_id"] for g in games] == ["1", "2"]


def test_schedule_window():
    first, last = pl.schedule_window([], NOW)
    assert first.isoformat() == "2026-09-15" and last.isoformat() == "2026-12-09"
    row = {"season": "2026-27", "date": "2026-11-30", "status": "scheduled"}
    done = {"season": "2026-27", "date": "2026-12-01", "status": "final"}
    first, _ = pl.schedule_window([row, done], NOW)
    assert first.isoformat() == "2026-11-22", "leser ti dager bakover"
    row["date"] = "2026-10-20"
    first, _ = pl.schedule_window([row, done], NOW)
    assert first.isoformat() == "2026-10-19", "en gammel åpen kamp følges opp"


def result(pick_home: float, winner: str, odds=(2.0, 4.0, 3.0), decided="REG", day="2026-11-01"):
    home, away = odds[0], odds[2]
    return {
        "season": "2026-27", "date": day, "status": "final", "winner": winner, "decided_in": decided,
        "p_ml_home": pick_home, "odds_home": home, "odds_draw": odds[1], "odds_away": away,
    }


def test_accuracy_compares_on_the_same_games():
    rows = [
        result(0.6, "home"),
        result(0.6, "away"),
        result(0.45, "away"),                              # uenig med NT, modellen rett
        result(0.7, "home", odds=(None, None, None)),      # uten odds: ikke i `same`
        result(0.55, "home", decided="OT", day="2026-10-01"),
        {**result(0.5, "home"), "p_ml_home": None},        # uten prognose: bare i dekningen
    ]
    data = accuracy.build(rows)
    assert data["coverage"] == {"finished": 6, "predicted": 5}
    assert (data["all"]["model"]["hits"], data["all"]["model"]["n"]) == (4, 5)
    same = data["same"]
    assert same["n"] == same["model"]["n"] == same["nt"]["n"] == same["home"]["n"] == 4
    assert (same["model"]["hits"], same["nt"]["hits"], same["home"]["hits"]) == (3, 2, 2)
    assert same["disagree"] == {"n": 1, "model": accuracy.tally(1, 1)}
    assert data["regulation"]["n"] == 3
    assert data["before_change"]["n"] + data["since_change"]["n"] == same["n"]
    assert sum(p["n"] for p in data["calibration"]) == 5


def test_accuracy_without_games():
    data = accuracy.build([])
    assert data["same"]["n"] == 0 and data["same"]["model"]["low"] is None
    assert data["calibration"] == []


def test_wilson():
    low, high = accuracy.wilson(245, 433)
    assert 0.51 < low < 0.53 and 0.60 < high < 0.62


def test_pick_is_never_under_half():
    for home, away in ((0.389, 0.389), (0.382, 0.382), (0.2, 0.6), (0.6, 0.2)):
        row = {"p_ml_home": None}
        pl._set_probs(row, (home, 1 - home - away, away), META)
        p = row["p_ml_home"] if pl.pick(row) == "home" else 1 - row["p_ml_home"]
        assert p >= 0.5


# --- oddsforsøket --------------------------------------------------------------

def report_game(home="STL", away="PIT", start=None, value=0.25, odds_home=2.6):
    start = start or (datetime.now(timezone.utc) + timedelta(hours=6))
    return {
        "event_id": f"{home}-{away}-{start:%Y-%m-%d}", "date": f"{start:%Y-%m-%d}",
        "start_time": start.isoformat(), "home_abbr": home, "away_abbr": away,
        "odds_home": odds_home, "odds_draw": 3.9, "odds_away": 2.4,
        "model_home_win": 0.48, "model_draw": 0.23, "model_away_win": 0.29,
        "implied_home_prob": 0.38, "implied_draw_prob": 0.26, "implied_away_prob": 0.42,
        "value_home": value, "value_draw": -0.1, "value_away": -0.3,
        "best_value": "home", "best_value_delta": value,
    }


def with_open_gates(call):
    originals = bt.is_bettable_game_type, bt.has_enough_games
    bt.is_bettable_game_type = lambda *a: True
    bt.has_enough_games = lambda entry: True
    try:
        return call()
    finally:
        bt.is_bettable_game_type, bt.has_enough_games = originals


def record(report, history, shadow, retry):
    return with_open_gates(lambda: bt.record_new_bets(
        history, prefetched_report=report, shadow=shadow, min_value=0.15, max_odds=4.0, retry_run=retry))


def test_retry_never_touches_locked_rows():
    history, shadow = [], []
    record([report_game(value=0.05)], history, shadow, retry=False)
    assert len(history) == 0 and len(shadow) == 1
    frozen = dict(shadow[0])
    # Oddsen har krysset terskelen siden morgenen. En omkjøring lar raden stå.
    assert record([report_game(value=0.30, odds_home=2.9)], history, shadow, retry=True) == (0, 0)
    assert history == [] and shadow == [frozen]
    # Morgenkjøringen flytter den, som før.
    record([report_game(value=0.30, odds_home=2.9)], history, shadow, retry=False)
    assert len(history) == 1 and shadow == []


def test_retry_takes_new_games_once_and_only_soon():
    history, shadow = [], []
    far = datetime.now(timezone.utc) + timedelta(hours=40)
    report = [report_game(), report_game("UTA", "WPG", start=far)]
    assert record(report, history, shadow, retry=True) == (1, 0)
    assert [b["home_abbr"] for b in history] == ["STL"]
    frozen = [dict(b) for b in history]
    assert record(report, history, shadow, retry=True) == (0, 0)
    assert history == frozen


def nt_game(home="STL", away="PIT", hours=6, odds=(2.0, 3.9, 2.6)):
    start = NOW + timedelta(hours=hours)
    return {"eventId": None, "home_abbr": home, "away_abbr": away, "startTime": start.isoformat(),
            "odds_home": odds[0], "odds_draw": odds[1], "odds_away": odds[2]}


def test_retry_asks_only_when_a_priced_game_is_missing():
    ask = lambda games, ledger=(), ok=True: odds_retry.missing_games(games, list(ledger), NOW, lambda e: ok)  # noqa: E731
    assert len(ask([nt_game()])) == 1
    assert ask([]) == []
    assert ask([nt_game(odds=(None, None, None))]) == []
    assert ask([nt_game(hours=30)]) == [] and ask([nt_game(hours=-1)]) == []
    assert ask([nt_game()], ok=False) == [], "kamper vi ikke spiller, skal ikke gi omkjøring"
    start = NOW + timedelta(hours=6)
    logged = {"event_id": f"STL-PIT-{start:%Y-%m-%d}", "home_abbr": "STL", "away_abbr": "PIT",
              "start_time": start.isoformat(), "date": f"{start:%Y-%m-%d}"}
    assert ask([nt_game()], [logged]) == []


def test_retry_is_capped_per_day():
    runs = [
        {"job": "daily", "run_at": "2026-12-02T08:00:00Z"},
        {"job": "closing", "run_at": "2026-12-02T16:40:00Z"},
        {"job": "daily", "run_at": "2026-12-01T08:00:00Z"},
    ]
    assert odds_retry.daily_runs_today(runs, NOW) == 1
    assert odds_retry.MAX_DAILY_RUNS == 3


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
