#!/usr/bin/env python3
"""
Offline-test av prognoseloggen, treffsikkerheten og oddsforsøket.

Bruker bare fixtures: ingen nettverk, ingen modell og ingen filer pipelinen
skriver. Kjøres direkte: `cd NHL && python test_predictions.py`
"""
from __future__ import annotations

import re
import subprocess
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
        "odds_home": 2.05, "odds_draw": 3.9, "odds_away": 2.6, "status": "pending", "model": "A7",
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


def test_prediction_is_the_last_run_before_start():
    rows = []
    games = schedule(
        raw_game(1, "2026-12-03T01:00:00Z"),
        raw_game(2, "2026-12-05T09:00:00Z", "UTA", "WPG"),
    )
    pl.update(rows, games, NOW, predict=lambda g: (0.5, 0.2, 0.3), model_meta=META)
    assert [r["game_id"] for r in rows] == ["1"], "bare kampen innen horisonten"
    assert rows[0]["source"] == "live" and 0.5 < rows[0]["p_ml_home"] < 0.7
    pl.update(rows, games, NOW + timedelta(hours=3), predict=lambda g: (0.45, 0.2, 0.35), model_meta=META)
    assert rows[0]["p_home"] == 0.45, "fornyes fram til start"
    locked = dict(rows[0])
    pl.update(rows, games, NOW + timedelta(hours=18), predict=lambda g: (0.1, 0.2, 0.7), model_meta=META)
    assert rows[0] == locked, "endres aldri etter kampstart"


def test_a_failed_refresh_keeps_the_prediction():
    def down(game):
        raise RuntimeError("NHL-APIet svarer ikke")

    rows = []
    games = schedule(raw_game(1, "2026-12-03T01:00:00Z"))
    pl.update(rows, games, NOW, predict=lambda g: (0.5, 0.2, 0.3), model_meta=META)
    before = dict(rows[0])
    pl.update(rows, games, NOW + timedelta(hours=3), predict=down, model_meta=META)
    assert rows[0] == before


def test_a_delayed_daily_job_leaves_no_game_out():
    """30. nov. 21:10 → 2. des. 05:41: kampene 00–03 UTC 2. des. må være med."""
    rows = []
    games = schedule(raw_game(1, "2026-12-02T00:00:00Z"), raw_game(2, "2026-12-02T03:00:00Z", "UTA", "WPG"))
    late = datetime(2026, 11, 30, 21, 10, tzinfo=timezone.utc)
    pl.update(rows, games, late, predict=lambda g: (0.5, 0.2, 0.3), model_meta=META)
    assert len(rows) == 2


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


def test_the_bet_row_replaces_a_live_prediction():
    """Et nytt eller forfremmet spill skal vise samme tall som prognosen."""
    rows = []
    games = schedule(raw_game(1, "2026-12-03T01:00:00Z"))
    pl.update(rows, games, NOW, predict=lambda g: (0.40, 0.232, 0.368), model_meta=META)
    assert rows[0]["source"] == "live"
    pl.update(rows, games, NOW + timedelta(hours=8),
              ledger=[ledger_entry(created="2026-12-02T15:00:00")], model_meta=META)
    assert rows[0]["source"] == "bet_log" and rows[0]["p_home"] == 0.48 and pl.has_odds(rows[0])


def test_the_bet_row_wins_even_when_the_game_has_started():
    """Feilet prognosesteget i kjøringen som la inn spillet, rettes det i neste."""
    rows = []
    games = schedule(raw_game(1, "2026-12-03T01:00:00Z"))
    pl.update(rows, games, NOW, predict=lambda g: (0.40, 0.232, 0.368), model_meta=META)
    after = NOW + timedelta(hours=20)
    late = ledger_entry(created="2026-12-03T05:00:00")
    pl.update(rows, games, after, ledger=[late], model_meta=META)
    assert rows[0]["source"] == "live", "en rad fra etter start teller ikke"
    pl.update(rows, games, after, ledger=[ledger_entry()], model_meta=META)
    assert rows[0]["source"] == "bet_log" and rows[0]["p_home"] == 0.48


M1_META = {"ot_home": {"intercept": -0.02, "slope": 0.3}}


def test_the_model_column_and_m1_beside_it():
    rows = []
    games = schedule(raw_game(1, "2026-12-03T01:00:00Z"))
    run = dict(model_meta=META, m1_meta=M1_META, predict_m1=lambda g: (0.4, 0.24, 0.36))
    pl.update(rows, games, NOW, predict=lambda g: (0.5, 0.2, 0.3), **run)
    row = rows[0]
    assert row["model"] == pl.model_of(row) == "A7" and row["p_home_m1"] == 0.4
    assert abs(row["p_ml_home_m1"] - pl.ml_from_three_way(
        0.4, 0.24, 0.36, pl.ot_home_share(0.4, 0.36, M1_META))[0]) < 1e-12
    assert (pl.prob_by(row, "A7"), pl.prob_by(row, "M1")) == (row["p_ml_home"], row["p_ml_home_m1"])
    assert pl.prob_by(row, "RF") is None

    def down(game):
        raise RuntimeError("uten Elo")

    # M1 velter aldri prognosen, og en gammel M1 blir ikke stående ved en ny A7.
    counts = pl.update(rows, games, NOW + timedelta(hours=3), predict=lambda g: (0.45, 0.2, 0.35),
                       **{**run, "predict_m1": down})
    assert (row["p_home"], counts["m1_failed"], counts["failed"]) == (0.45, 1, 0)
    assert [row[k] for k in pl.M1_FIELDS] == [None] * 4
    # Svarer den igjen, er den med. Også når den ryker halvveis, er alt borte.
    pl.update(rows, games, NOW + timedelta(hours=4), predict=lambda g: (0.45, 0.2, 0.35), **run)
    assert row["p_home_m1"] == 0.4
    pl.update(rows, games, NOW + timedelta(hours=5), predict=lambda g: (0.46, 0.2, 0.34),
              **{**run, "predict_m1": lambda g: (0.4, 0.24, "x")})
    assert [row[k] for k in pl.M1_FIELDS] == [None] * 4
    pl.update(rows, games, NOW + timedelta(hours=6), predict=lambda g: (0.47, 0.2, 0.33), **run)
    # Uten M1 i det hele tatt: samme regel.
    pl.update(rows, games, NOW + timedelta(hours=7), predict=lambda g: (0.48, 0.2, 0.32), model_meta=META)
    assert [row[k] for k in pl.M1_FIELDS] == [None] * 4
    pl.update(rows, games, NOW + timedelta(hours=8), predict=lambda g: (0.45, 0.2, 0.35), **run)
    locked = dict(row)
    pl.update(rows, games, NOW + timedelta(hours=18), predict=lambda g: (0.1, 0.2, 0.7), **run)
    assert row == locked, "M1 endres heller ikke etter kampstart"


def test_a_broken_m1_file_does_not_stop_the_log(tmp: Path):
    import contextlib
    import io

    from utils import frozen_model

    saved = dict(frozen_model.MODEL_FILES)
    try:
        assert set(pl._m1({})) == {"predict_m1", "m1_meta"}
        for content in (None, "{", '{"code": "M1"}', '{"code": "A7"}'):
            path = tmp / "m1.json"
            path.unlink(missing_ok=True)
            if content is not None:
                path.write_text(content, encoding="utf-8")
            frozen_model.MODEL_FILES["M1"] = path
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                assert pl._m1({}) == {}
            assert out.getvalue().startswith("::warning::M1")
    finally:
        frozen_model.MODEL_FILES.update(saved)
    rows = []
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z")), NOW, predict=lambda g: (0.5, 0.2, 0.3),
              model_meta=META, **{})
    assert rows[0]["model"] == "A7" and rows[0]["p_ml_home_m1"] is None


def test_bet_row_gets_m1_beside_it_once():
    """Bet-radens tall står stille. Da skal heller ikke M1 følge senere ratinger."""
    rows = []
    games = schedule(raw_game(1, "2026-12-03T01:00:00Z"))
    for hours, m1 in ((0, 0.40), (3, 0.44)):
        pl.update(rows, games, NOW + timedelta(hours=hours), ledger=[ledger_entry()], model_meta=META,
                  predict_m1=lambda g, p=m1: (p, 0.24, 0.76 - p), m1_meta=M1_META)
    assert rows[0]["source"] == "bet_log" and rows[0]["model"] == "A7" and rows[0]["p_home_m1"] == 0.40


def old_row(source="bet_log", **over):
    """Raden slik den leses fra en logg skrevet før modellkolonnen."""
    row = pl._new_row(schedule(raw_game(1, "2026-12-03T01:00:00Z"))[0])
    pl._set_probs(row, (0.48, 0.232, 0.288), M1_META, "M1")
    row.update({"source": source, "locked_at": "2026-12-02T07:00:00Z", "model": ""}, **over)
    return row


def test_swap_day_upcoming_game_is_taken_over():
    """Spillet er lagt inn av M1, kampen er ikke startet: prognosen blir A7s, spillet står."""
    entry = ledger_entry(model="", created="2026-12-01T07:00:00")
    rows = [old_row()]
    assert pl.model_of(rows[0]) == "M1" == pl.entry_model(entry)
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z")), NOW, ledger=[entry],
              predict=lambda g: (0.55, 0.2, 0.25), model_meta=META,
              predict_m1=lambda g: (0.48, 0.232, 0.288), m1_meta=M1_META)
    row = rows[0]
    assert (row["model"], row["source"], row["p_home"], row["p_home_m1"]) == ("A7", "live", 0.55, 0.48)
    # Neste dag, etter start: M1-spillet skal ikke skrive over A7s prognose.
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z")), NOW + timedelta(hours=20), ledger=[entry],
              predict=lambda g: (0.1, 0.2, 0.7), model_meta=META, m1_meta=M1_META)
    assert (row["model"], row["p_home"]) == ("A7", 0.55)


def test_swap_day_started_and_finished_games_keep_m1():
    entry = ledger_entry(model="", created="2026-12-01T07:00:00")
    later = NOW + timedelta(days=1)
    done = schedule(raw_game(1, "2026-12-03T01:00:00Z", state="OFF", hg=3, ag=2, period="OT"))
    rows = [old_row()]
    before = pl._numbers(rows[0])
    pl.update(rows, done, later, ledger=[entry], predict=lambda g: (0.1, 0.2, 0.7), model_meta=META, m1_meta=M1_META)
    assert pl._numbers(rows[0]) == before and pl.model_of(rows[0]) == "M1" and rows[0]["winner"] == "home"
    assert pl.prob_by(rows[0], "M1") == rows[0]["p_ml_home"]
    # Live-prognose fra M1, spill fra M1: spillets tall går foran, med M1s q.
    rows = [old_row(source="live", p_home=0.40)]
    pl.update(rows, done, later, ledger=[entry], model_meta=META, m1_meta=M1_META)
    assert rows[0]["source"] == "bet_log" and rows[0]["p_home"] == 0.48 and pl.model_of(rows[0]) == "M1"
    assert abs(rows[0]["p_ml_home"] - pl.ml_from_three_way(
        0.48, 0.232, 0.288, pl.ot_home_share(0.48, 0.288, M1_META))[0]) < 1e-12
    # Ferdig kamp uten prognose: fra bet-raden, merket med modellen som laget den.
    rows = []
    pl.update(rows, done, later, ledger=[entry], predict=lambda g: (0.1, 0.2, 0.7), model_meta=META, m1_meta=M1_META)
    assert rows[0]["p_home"] == 0.48 and rows[0]["model"] == "M1"


def test_swap_day_without_a7_falls_back_to_the_bet_row():
    def down(game):
        raise RuntimeError("ratingene mangler")

    entry = ledger_entry(model="", created="2026-12-01T07:00:00")
    rows = []
    counts = pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z")), NOW, ledger=[entry], predict=down,
                       model_meta=META, m1_meta=M1_META)
    assert (rows[0]["model"], rows[0]["source"], counts["failed"]) == ("M1", "bet_log", 1)
    # Står det alt en prognose, beholdes den heller enn å byttes.
    rows = [old_row()]
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z")), NOW, ledger=[entry], predict=down,
              model_meta=META, m1_meta=M1_META)
    assert pl.model_of(rows[0]) == "M1" and rows[0]["p_home"] == 0.48


def test_old_bet_rows_know_their_model():
    assert pl.entry_model({"created_at": "2026-10-17T07:00:00"}) == "RF"
    assert pl.entry_model({"created_at": "2026-10-18T07:00:00", "model": ""}) == "M1"
    assert pl.entry_model({"created_at": "2026-12-05T07:00:00", "model": "A7"}) == "A7"
    assert pl.model_of({"date": "2026-10-17", "p_home": 0.4, "p_draw": 0.2, "p_away": 0.4, "p_ml_home": 0.5}) == "RF"
    assert pl.model_of({"date": "2026-12-01", "p_home": None, "p_ml_home": None}) is None


def test_log_from_before_the_model_column_is_read_and_widened(tmp: Path):
    """Dagsjobben legger til kolonnene selv. Verdiene i de gamle radene står."""
    path = tmp / "predictions.csv"
    rows = [old_row()]
    pl.save(rows, path)
    lines = path.read_text(encoding="utf-8").splitlines()
    cut = lines[0].split(",").index("model")
    path.write_text("\n".join(",".join(x.split(",")[:cut]) for x in lines) + "\n", encoding="utf-8")
    loaded = pl.load(path)
    assert loaded[0]["model"] == "" and loaded[0]["p_ml_home_m1"] is None and pl.model_of(loaded[0]) == "M1"
    pl.save(loaded, path)
    after = path.read_text(encoding="utf-8").splitlines()
    assert after[0] == ",".join(pl.FIELDS) and after[1].split(",")[:cut] == lines[1].split(",")[:cut]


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


def test_postponed_game_is_not_tonight():
    rows = []
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z")), NOW,
              predict=lambda g: (0.5, 0.2, 0.3), model_meta=META)
    later = NOW + timedelta(hours=8)
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z", schedule_state="PPD")), later, model_meta=META)
    assert rows[0]["status"] == "postponed"
    played = {"season": "2026-27", "date": "2027-01-30", "status": "final"}
    first, _ = pl.schedule_window([*rows, played], NOW + timedelta(days=60))
    assert first.isoformat() == "2027-01-21", "holder ikke vinduet åpent"
    # Ny dato, samme id.
    pl.update(rows, schedule(raw_game(1, "2027-01-15T01:00:00Z"), day="2027-01-14"),
              NOW + timedelta(days=40), model_meta=META)
    assert rows[0]["status"] == "scheduled" and rows[0]["date"] == "2027-01-14"
    pl.update(rows, schedule(raw_game(1, "2027-01-15T01:00:00Z"), day="2027-01-14"),
              NOW + timedelta(days=43, hours=12), predict=lambda g: (0.3, 0.2, 0.5), model_meta=META)
    assert rows[0]["p_home"] == 0.3, "prognosen fornyes før den nye datoen"


def test_moved_game_drops_the_old_odds():
    rows = []
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z")), NOW,
              ledger=[ledger_entry()], model_meta=META)
    rows[0].update({"home_b2b": 1, "away_b2b": 0})
    moved = schedule(raw_game(1, "2026-12-05T20:00:00Z"), day="2026-12-05")
    pl.update(rows, moved, NOW + timedelta(hours=8), model_meta=META)
    assert not pl.has_odds(rows[0]) and rows[0]["home_b2b"] is None and rows[0]["date"] == "2026-12-05"
    # En liten forskyvning samme kveld er samme kamp.
    rows = []
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z")), NOW,
              ledger=[ledger_entry()], model_meta=META)
    pl.update(rows, schedule(raw_game(1, "2026-12-03T02:30:00Z")), NOW + timedelta(hours=8), model_meta=META)
    assert pl.has_odds(rows[0]) and rows[0]["start_time"] == "2026-12-03T02:30:00Z"


def test_suspended_game_keeps_the_prediction_from_before_start():
    rows = []
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z")), NOW,
              predict=lambda g: (0.5, 0.2, 0.3), model_meta=META)
    before = dict(rows[0])
    later = NOW + timedelta(days=1)
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z", schedule_state="SUSP")), later, model_meta=META)
    resumed = schedule(raw_game(1, "2026-12-05T01:00:00Z"), day="2026-12-04")
    for hours in (1, 5):
        pl.update(rows, resumed, later + timedelta(hours=hours),
                  predict=lambda g: (0.1, 0.2, 0.7), model_meta=META)
        assert rows[0] == before
    done = schedule(raw_game(1, "2026-12-05T01:00:00Z", state="OFF", hg=2, ag=1), day="2026-12-04")
    pl.update(rows, done, later + timedelta(days=2), model_meta=META)
    assert rows[0]["winner"] == "home" and rows[0]["p_home"] == 0.5


def test_a_hole_in_the_schedule_changes_nothing():
    rows = []
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z")), NOW,
              predict=lambda g: (0.5, 0.2, 0.3), model_meta=META)
    around = schedule(raw_game(8, "2026-12-01T01:00:00Z", "UTA", "WPG"), day="2026-11-30") \
        + schedule(raw_game(9, "2026-12-08T01:00:00Z", "UTA", "WPG"), day="2026-12-07")
    pl.update(rows, around, NOW + timedelta(hours=3), model_meta=META)
    assert rows[0]["status"] == "scheduled"


def test_odds_follow_the_model_run():
    rows = []
    pl.update(rows, schedule(raw_game(1, "2026-12-03T01:00:00Z")), NOW,
              predict=lambda g: (0.5, 0.2, 0.3), model_meta=META)
    nt = lambda home, away: [{"home_abbr": "STL", "away_abbr": "PIT", "odds_home": home,  # noqa: E731
                              "odds_draw": 3.9, "odds_away": away, "startTime": "2026-12-03T02:00:00+01:00"}]
    pl.fill_odds(rows, nt(2.40, 2.45), NOW, refresh=True)
    pl.fill_odds(rows, nt(2.70, 2.10), NOW + timedelta(hours=9))
    assert pl.market_pick(rows[0]) == "home", "closing-jobben fyller bare hull"
    pl.fill_odds(rows, nt(2.70, 2.10), NOW + timedelta(hours=12), refresh=True)
    assert pl.market_pick(rows[0]) == "away", "den daglige kjøringen fornyer"


def test_a_total_outage_is_not_hidden_by_bet_rows():
    def down(game):
        raise RuntimeError("NHL-APIet svarer ikke")

    counts = pl.update([], schedule(
        raw_game(1, "2026-12-03T01:00:00Z"), raw_game(2, "2026-12-03T02:00:00Z", "UTA", "WPG"),
    ), NOW, ledger=[ledger_entry()], predict=down, model_meta=META)
    assert (counts["locked"], counts["live"], counts["failed"]) == (1, 0, 1)


def test_equal_odds_is_no_favourite():
    row = {"odds_home": 2.4, "odds_draw": 3.9, "odds_away": 2.4}
    assert pl.market_pick(row) is None and pl.has_odds(row)
    data = accuracy.build([result(0.6, "home", odds=(2.4, 3.9, 2.4)), result(0.6, "home")])
    assert data["all"]["model"]["n"] == 2 and data["same"]["n"] == 1
    assert data["same"]["disagree"]["n"] == 0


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


def test_accuracy_per_model():
    """Alt som var logget, telles samlet. Hver modell for seg, og de to på de samme kampene."""
    rows = [
        {**result(0.6, "home", day="2026-10-10"), "p_home": 0.5, "p_draw": 0.2, "p_away": 0.3},   # RF
        result(0.6, "home", day="2026-11-01"), result(0.6, "away", day="2026-11-02"),              # M1
        {**result(0.7, "home", day="2026-12-04"), "model": "A7", "p_ml_home_m1": 0.6},
        {**result(0.7, "away", day="2026-12-05"), "model": "A7", "p_ml_home_m1": 0.4},
        {**result(0.7, "home", day="2026-12-05"), "model": "A7", "p_ml_home_m1": None},
    ]
    rows = [{"p_home": 0.5, "p_draw": 0.2, "p_away": 0.3, **r} for r in rows]
    data = accuracy.build(rows)
    assert (data["all"]["model"]["hits"], data["all"]["model"]["n"]) == (4, 6)
    assert data["model_changes"] == [
        {"date": "2026-10-18", "from": "RF", "to": "M1"}, {"date": "2026-12-04", "from": "M1", "to": "A7"}]
    assert data["model_change"] == "2026-10-18"
    by = {m["code"]: m for m in data["models"]}
    assert list(by) == ["RF", "M1", "A7"]
    assert (by["M1"]["first"], by["M1"]["last"]) == ("2026-11-01", "2026-11-02")
    assert (by["M1"]["in_use"]["n"], by["M1"]["logged"]["n"], by["M1"]["all"]["hits"]) == (2, 4, 3)
    assert (by["A7"]["in_use"]["n"], by["A7"]["all"]["hits"]) == (3, 2)
    duel = data["head_to_head"]
    assert duel["n"] == 2 and duel["models"] == ["A7", "M1"]
    assert (duel["hits"]["A7"]["hits"], duel["hits"]["M1"]["hits"]) == (1, 2)
    assert duel["disagree"]["n"] == 1 and duel["disagree"]["A7"]["hits"] == 0
    assert duel["log_loss"]["A7"] > duel["log_loss"]["M1"]


def test_a_later_season_has_no_swap():
    """A7 tok over i 2026/27. I 2027/28 er det ikke noe bytte på åpningsdagen."""
    old = {**result(0.6, "home", day="2026-12-04"), "model": "A7", "p_home": 0.5, "p_draw": 0.2, "p_away": 0.3}
    new = {**old, "season": "2027-28", "date": "2027-10-05"}
    data = accuracy.build([old, new])
    assert data["season"] == "2027-28" and data["model_changes"] == []
    assert [c["to"] for c in accuracy.build([old, new], "2026-27")["model_changes"]] == ["M1", "A7"]


def test_no_a7_rows_means_one_change():
    data = accuracy.build([{**result(0.6, "home"), "p_home": 0.5, "p_draw": 0.2, "p_away": 0.3}])
    assert [c["to"] for c in data["model_changes"]] == ["M1"]
    assert data["head_to_head"]["n"] == 0 and data["head_to_head"]["log_loss"] == {"A7": None, "M1": None}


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
    now = datetime.now(timezone.utc)
    start = start or now + (bt.next_daily_run(now) - now) / 2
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
    far = bt.next_daily_run(datetime.now(timezone.utc)) + timedelta(hours=1)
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
    assert ask([nt_game(hours=25)]) == [] and ask([nt_game(hours=-1)]) == []
    assert ask([nt_game()], ok=False) == [], "kamper vi ikke spiller, skal ikke gi omkjøring"
    start = NOW + timedelta(hours=6)
    logged = {"event_id": f"STL-PIT-{start:%Y-%m-%d}", "home_abbr": "STL", "away_abbr": "PIT",
              "start_time": start.isoformat(), "date": f"{start:%Y-%m-%d}"}
    assert ask([nt_game()], [logged]) == []


def test_retry_stops_at_the_next_daily_run():
    late = datetime(2026, 12, 3, 1, 40, tzinfo=timezone.utc)
    tonight, tomorrow = (datetime(2026, 12, 3, h, 0, tzinfo=timezone.utc) for h in (3, 23))
    assert bt.next_daily_run(late).isoformat() == "2026-12-03T08:00:00+00:00"
    assert bt.next_daily_run(NOW).isoformat() == "2026-12-03T08:00:00+00:00"
    assert bt.within_retry_window(tonight, late)
    assert not bt.within_retry_window(tomorrow, late), "morgendagens kamper venter på kveldens resultater"


def run_row(created, title="Omkjøring", status="completed", name="Daily Bet Update", conclusion="success"):
    return {"workflowName": name, "displayTitle": title, "status": status,
            "conclusion": conclusion, "createdAt": created}


def test_retry_is_capped_per_day():
    night = datetime(2026, 12, 3, 1, 40, tzinfo=timezone.utc)
    runs = [
        run_row("2026-12-02T08:20:00Z", title="Daily Bet Update"),
        run_row("2026-12-02T12:00:00Z", title="Daily Bet Update"),
        run_row("2026-12-02T16:45:00Z"),
        run_row("2026-12-02T19:45:00Z", conclusion="cancelled"),
        run_row("2026-12-01T20:00:00Z"),
        run_row("2026-12-02T16:40:00Z", title="Closing Odds", name="Closing Odds", status="in_progress"),
        run_row("2026-12-02T17:00:00Z", title="Tests", name="Tests", status="queued"),
    ]
    assert odds_retry.blocked_by(runs, night) is None
    assert odds_retry.blocked_by(runs + [run_row("2026-12-02T22:45:00Z")], night), "taket gjelder over midnatt"


def test_retry_never_pushes_out_a_waiting_run():
    for name in ("Daily Bet Update", "Closing Odds"):
        for status in ("queued", "pending", "waiting"):
            runs = [run_row("2026-12-02T16:39:00Z", title=name, status=status, name=name, conclusion="")]
            assert odds_retry.blocked_by(runs, NOW)


def test_only_the_bet_step_sees_the_retry_flag():
    """Satt på hele jobben ville eksporttestene kjørt i omkjøringsmodus og feilet."""
    text = (BASE_DIR.parent / ".github" / "workflows" / "daily-bet-update.yml").read_text(encoding="utf-8")
    lines = text.splitlines()
    hits = [i for i, line in enumerate(lines) if "NHL_RETRY_RUN:" in line]
    assert len(hits) == 1, hits
    steps = [line.strip() for line in lines[: hits[0]] if line.strip().startswith("- name:")]
    assert steps and steps[-1] == "- name: Run daily bet update", steps[-1:] or "satt på jobben"


def test_workflows_add_no_ignored_files():
    """`git add` stopper hele committen hvis én av filene er ignorert."""
    root = BASE_DIR.parent
    found = []
    for workflow in sorted((root / ".github" / "workflows").glob("*.yml")):
        for line in re.findall(r"^\s*git add (.+)$", workflow.read_text(encoding="utf-8"), re.M):
            found += [a for a in line.split() if not a.startswith("-")]
    assert "NHL/data/predictions_run.json" in found and "NHL/models/a7_ratings.json" in found
    plain = sorted({a for a in found if "*" not in a})
    out = subprocess.run(["git", "check-ignore", *plain], cwd=root, capture_output=True, text=True)
    assert out.returncode == 1, (out.stdout or out.stderr).strip()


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
