#!/usr/bin/env python3
"""
Offline-test av helsesjekken. Bare fixtures: ingen nettverk utenom en server på
localhost, og ingen filer pipelinen skriver.

Kjøres direkte: `cd NHL && python test_helsesjekk.py`
"""
from __future__ import annotations

import contextlib
import io
import json
import random
import re
import sys
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

import helsesjekk as h  # noqa: E402
import predictions_log as pl  # noqa: E402

NOW = datetime(2026, 12, 5, 13, 30, tzinfo=timezone.utc)


def ago(hours):
    return (NOW - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def job(hours, conclusion="success", title="Daily Bet Update", status="completed"):
    return {"status": status, "conclusion": conclusion, "createdAt": ago(hours), "displayTitle": title, "url": "u"}


def levels(found):
    return [level for level, _ in found]


def errors(found):
    return [text for level, text in found if level == h.ERROR]


# --- dagsjobben ---------------------------------------------------------------------

def test_a_good_recent_run():
    assert levels(h.check_runs([job(5), job(29)], NOW)) == [h.OK]
    # Den er i gang, eller ble avbrutt: forrige gjelder.
    assert levels(h.check_runs([job(0, None, status="in_progress"), job(2, "cancelled"), job(28)], NOW)) == [h.OK]


def test_a_late_run_is_not_a_missing_run():
    """30. nov. 21:06, 2. des. 05:37: 32 timer mellom to kjøringer som begge gikk bra."""
    assert levels(h.check_runs([job(32.5)], NOW)) == [h.OK]
    assert "37 timer" in errors(h.check_runs([job(37)], NOW))[0]


def test_failed_and_missing_runs():
    failed = h.check_runs([job(3, "failure"), job(27)], NOW)
    assert len(errors(failed)) == 1 and "failure" in failed[0][1]
    both = h.check_runs([job(3, "failure"), job(51)], NOW)
    assert len(errors(both)) == 2
    for runs in ([], [job(1, None, status="queued")], [job(3, "timed_out")]):
        assert errors(h.check_runs(runs, NOW))


def test_a_retry_is_not_todays_run():
    found = h.check_runs([job(2, title="Omkjøring"), job(40)], NOW)
    assert errors(found) and "40 timer" in errors(found)[0]
    found = h.check_runs([job(2, "failure", title="Omkjøring"), job(8)], NOW)
    assert sorted(levels(found)) == sorted([h.OK, h.WARN])


# --- filene -----------------------------------------------------------------------

def ratings(behind=0, stale=False):
    return {"through": "2026-12-04", "last_game": "2026-12-04", "days_behind": behind, "stale": stale}


def test_fresh_files():
    meta = {"generated_at": ago(6), "failed": []}
    assert set(levels(h.check_files(ago(6), meta, ratings(), NOW))) == {h.OK}
    assert len(errors(h.check_files(ago(40), meta, ratings(), NOW))) == 1
    assert len(errors(h.check_files(None, {}, ratings(), NOW))) == 2
    assert "matchups" in errors(h.check_files(ago(6), {**meta, "failed": ["matchups"]}, ratings(), NOW))[0]
    assert "4 dager" in errors(h.check_files(ago(6), meta, ratings(4, True), NOW))[0]
    assert levels(h.check_files(ago(6), meta, ratings(2), NOW)).count(h.WARN) == 1
    assert h.WARN not in levels(h.check_files(ago(6), meta, ratings(1), NOW)), "nattas kamper er med i morgen"
    one = {**ratings(), "waiting": {"2026020401": "2026-12-02"},
           "left_out": {"2026020333": {"date": "2026-11-25", "why": "uten tall hos NHL"}}}
    found = h.check_files(ago(6), meta, one, NOW)
    assert errors(found) == [] and levels(found).count(h.WARN) == 2
    assert any("2026020401" in t for _, t in found) and any("2026020333" in t and "utelatt" in t for _, t in found)


# --- prognosene -------------------------------------------------------------------

def game(gid, hours, **over):
    return {"game_id": gid, "game_type": 2, "date": "2026-12-05", "home_abbr": "STL", "away_abbr": "PIT",
            "start_time": ago(-hours), "final": False, "cancelled": False, **over}


def row(gid="1", p=0.54, m1=0.55, date="2026-12-05", **over):
    return {"game_id": gid, "date": date, "home_abbr": "STL", "away_abbr": "PIT", "model": "A7",
            "p_home": p - 0.11, "p_draw": 0.22, "p_away": 0.89 - p, "p_ml_home": p, "p_ml_home_m1": m1,
            "odds_home": 2.1, "odds_draw": 3.9, "odds_away": 2.7, "start_time": ago(-10), "locked_at": ago(5), **over}


def test_every_game_the_next_day_has_a_prediction():
    ok = h.check_games([game("1", 11), game("2", 30)], [row("1")], ago(5), NOW)
    assert levels(ok) == [h.OK], "kamp 2 er utenfor døgnet"
    assert "STL–PIT" in errors(h.check_games([game("1", 11)], [], ago(5), NOW))[0]
    assert errors(h.check_games([game("1", 11)], [row("1", p_ml_home=None)], ago(5), NOW))
    # Siste kjøring rakk den ikke: neste tar den. Det er ikke feil ennå.
    late = h.check_games([game("1", 23)], [], ago(30), NOW)
    assert errors(late) == [] and h.WARN in levels(late)
    assert levels(h.check_games([], [], ago(5), NOW)) == [h.OK]


def test_games_that_need_no_prediction():
    quiet = [game("1", 11, game_type=3), game("2", 11, cancelled=True), game("3", -2), game("4", -5, final=True),
             game("5", 11, game_type=1)]
    assert levels(h.check_games(quiet, [], ago(5), NOW)) == [h.OK]


def test_predictions_from_the_wrong_model():
    old = h.check_games([game("1", 11)], [row("1", model="M1")], ago(5), NOW)
    assert h.WARN in levels(old) and "M1" in old[0][1]
    blind = h.check_games([game("1", 11)], [row("1", m1=None)], ago(5), NOW)
    assert h.WARN in levels(blind) and errors(blind) == []


# --- tallene ----------------------------------------------------------------------

def week(n=45, seed=3, shift=0.0, m1_shift=0.0):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        p = min(0.81, max(0.24, rng.gauss(0.54, 0.1)))
        m1 = p + m1_shift + rng.choice((-1, 1)) * 0.04
        # Oddsen som gir omtrent samme svar, med 12 % margin.
        home, draw, away = (p - 0.11) * 1.12, 0.22 * 1.12, (0.89 - p) * 1.12
        out.append(row(str(i), p + shift, m1, odds_home=1 / home, odds_draw=1 / draw, odds_away=1 / away))
    return out


def test_normal_numbers_pass():
    found = h.check_numbers(week(), ago(5), NOW)
    assert set(levels(found)) == {h.OK} and len(found) == 3, found
    assert h.check_numbers([], ago(5), NOW)[0][0] == h.OK
    old = week()
    for r in old:
        r["date"] = "2026-11-20"
        r["p_home"] = float("nan")
    assert errors(h.check_numbers(old, ago(5), NOW)) == [], "gamle rader er ikke dagens tall"


def test_broken_numbers_are_found():
    nan = float("nan")
    for over in ({"p_ml_home": nan}, {"p_home": 0.0}, {"p_away": None}, {"p_draw": 0.4, "p_away": 0.17},
                 {"p_ml_home": 0.95}, {"p_home": 0.9, "p_draw": 0.22, "p_away": -0.12}, {"p_ml_home": 0.3}):
        assert errors(h.check_numbers([row(**over)], ago(5), NOW)), over
    extreme = row(p=0.93)
    extreme.update(p_home=0.80, p_draw=0.17, p_away=0.03)
    assert "utenfor" in errors(h.check_numbers([extreme], ago(5), NOW))[0]


def test_one_bad_old_game_does_not_keep_the_check_red():
    nan = float("nan")
    old = {"start_time": ago(40), "locked_at": ago(60), "date": "2026-12-03"}
    for over in ({"p_ml_home": nan}, {"p_ml_home": 0.95}, {"p": 0.75, "m1": 0.45}):
        assert errors(h.check_numbers([row(**over, **old)], ago(5), NOW)) == [], over
        assert errors(h.check_numbers([row(**over)], ago(5), NOW)), "kommende kamp"
        # Startet, men prognosen er fra siste kjøring (bet-raden like før).
        fresh = {**old, "start_time": ago(1), "locked_at": ago(5.5)}
        assert errors(h.check_numbers([row(**over, **fresh)], ago(5), NOW)), over
    # Snittene teller fortsatt hele uka.
    drift = week(shift=-0.15)
    for r in drift:
        r.update(old)
    assert "i snitt" in errors(h.check_numbers(drift, ago(5), NOW))[0]


def test_drift_is_found():
    assert "i snitt" in errors(h.check_numbers(week(shift=-0.15), ago(5), NOW))[0]
    far = errors(h.check_numbers(week(m1_shift=0.15), ago(5), NOW))
    assert any("M1 er i snitt" in t for t in far)
    same = week()
    for r in same:
        r["p_ml_home_m1"] = r["p_ml_home"]
    assert any("like i alle" in t for t in errors(h.check_numbers(same, ago(5), NOW)))
    assert any("prosentpoeng" in t for t in errors(h.check_numbers([row(p=0.75, m1=0.45)], ago(5), NOW)))


def test_limits_hold_for_every_week_so_far():
    """Spennet i 2026/27, fra replayet: ingen av ukene skal slå ut."""
    assert h.MEAN_HOME[0] < 0.508 and h.MEAN_HOME[1] > 0.559
    assert h.MAX_MEAN_GAP > 0.047 and h.MAX_GAP > 0.144
    assert h.P_RANGE[0] < 0.234 and h.P_RANGE[1] > 0.814


# --- sida -------------------------------------------------------------------------

def site_dir(tmp: Path, hours=6.0):
    for name in h.FILES:
        (tmp / name).write_text(json.dumps({"generated_at": ago(hours), "name": name}), encoding="utf-8")
    return tmp


def fake(tmp: Path, **over):
    def get(url):
        path = url[len(h.SITE):]
        if path in over:
            return over[path]
        return (200, (tmp / path.split("/")[-1]).read_bytes()) if path.startswith("/data/") else (200, b"<html>")

    return get


def test_site(tmp: Path):
    site_dir(tmp)
    assert levels(h.check_site(fake(tmp), tmp, NOW)) == [h.OK]
    for over, text in (({"/resultater": (404, b"")}, "/resultater svarer 404"), ({"/": (0, b"")}, "svarer ikke"),
                       ({"/data/elo.json": (500, b"")}, "elo.json svarer 500"),
                       ({"/data/elo.json": (200, b"<html>")}, "ikke JSON"),
                       ({"/data/accuracy.json": (200, b"{}")}, "andre data enn main: accuracy.json")):
        assert text in errors(h.check_site(fake(tmp, **over), tmp, NOW))[0]


def test_a_deploy_in_progress_is_a_warning(tmp: Path):
    site_dir(tmp, hours=0.5)
    found = h.check_site(fake(tmp, **{"/data/accuracy.json": (200, b"{}")}), tmp, NOW)
    assert levels(found) == [h.WARN]
    # portfolio.json har ikke tidspunkt: det nyeste av de andre gjelder.
    (tmp / "portfolio.json").write_text('{"bets": []}', encoding="utf-8")
    other = {"/data/portfolio.json": (200, b"{}")}
    assert levels(h.check_site(fake(tmp, **other), tmp, NOW)) == [h.WARN]
    for name in h.FILES:
        if name != "portfolio.json":
            (tmp / name).write_text(json.dumps({"generated_at": ago(3)}), encoding="utf-8")
    assert levels(h.check_site(fake(tmp, **other), tmp, NOW)) == [h.ERROR]
    # Én fersk fil unnskylder ikke en gammel som er feil.
    (tmp / "elo.json").write_text(json.dumps({"generated_at": ago(0.2)}), encoding="utf-8")
    assert levels(h.check_site(fake(tmp, **{"/data/accuracy.json": (200, b"{}")}), tmp, NOW)) == [h.ERROR]


def test_only_get_and_no_retry_on_404():
    asked = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append((self.command, self.path, self.headers["User-Agent"]))
            busy = self.path == "/opptatt" and len([a for a in asked if a[1] == "/opptatt"]) < 2
            self.send_response(503 if busy or self.path == "/nede" else 200 if self.path in ("/", "/opptatt") else 404)
            self.end_headers()
            self.wfile.write(b"hei")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        assert h.http_get(base + "/", pause=0) == (200, b"hei")
        assert h.http_get(base + "/borte", pause=0) == (404, b"")
        assert h.http_get(base + "/opptatt", pause=0) == (200, b"hei")
        assert h.http_get(base + "/nede", pause=0) == (503, b"")
    finally:
        server.shutdown()
        server.server_close()
    assert h.http_get(base + "/", tries=1) == (0, b"")
    assert [a[1] for a in asked] == ["/", "/borte", "/opptatt", "/opptatt", "/nede", "/nede", "/nede"]
    assert {a[2] for a in asked} == {h.USER_AGENT}


# --- samlet -----------------------------------------------------------------------

def test_collect_and_report(tmp: Path):
    site_dir(tmp)
    (tmp / "meta.json").write_text(json.dumps({"generated_at": ago(6), "failed": []}), encoding="utf-8")
    (tmp / "run.json").write_text(json.dumps({"run_at": ago(6)}), encoding="utf-8")
    (tmp / "runs.json").write_text(json.dumps([job(6)]), encoding="utf-8")
    before = sorted(p.name for p in tmp.iterdir())

    def down(path):
        raise RuntimeError("NHL svarer ikke")

    def run(**over):
        args = dict(get=fake(tmp), get_json=down, data_dir=tmp, log=tmp / "ingen.csv", run_path=tmp / "run.json")
        return h.collect(tmp / "runs.json", NOW, **{**args, **over})

    sections = dict(run())
    assert list(sections) == ["Dagsjobben", "Filene", "Prognosene", "Tallene", "Sida"]
    assert levels(sections["Prognosene"]) == [h.WARN], "at NHL er nede, er ikke vår feil"
    assert levels(sections["Dagsjobben"]) == [h.OK]
    # En sjekk som ryker, tar ikke de andre med seg.
    (tmp / "runs.json").write_text("", encoding="utf-8")
    broken = dict(run(get=lambda url: 1 / 0))
    assert errors(broken["Dagsjobben"]) and errors(broken["Sida"]) and broken["Tallene"]
    text, count = h.report(list(broken.items()), NOW)
    assert count >= 2 and text.startswith("## Helsesjekk 05.12.2026") and "- FEIL: " in text
    calm, none = h.report([("Sida", [(h.OK, "fint")])], NOW)
    assert none == 0 and "Alt er i orden" in calm
    assert sorted(p.name for p in tmp.iterdir()) == before, "skriver ingenting"


def test_exit_code(tmp: Path):
    saved = h.collect
    try:
        for found, code in (([(h.OK, "x")], 0), ([(h.WARN, "x")], 0), ([(h.ERROR, "x")], 1)):
            h.collect = lambda *a, f=found: [("Sida", f)]
            with contextlib.redirect_stdout(io.StringIO()):
                assert h.main(["--runs", str(tmp / "runs.json")]) == code
    finally:
        h.collect = saved


def test_the_workflow_can_only_read():
    text = (BASE_DIR.parent / ".github" / "workflows" / "helsesjekk.yml").read_text(encoding="utf-8")
    block = re.search(r"^permissions:\n((?:  .+\n)+)", text, re.M).group(1)
    assert [line.split("#")[0].strip() for line in block.splitlines()] == ["contents: read", "actions: read"]
    for word in ("write", "git push", "git commit", "gh workflow", "gh issue", "gh pr", "gh api", "secrets."):
        assert word not in text, word


def test_script_is_standard_library_only():
    """Jobben installerer ingenting."""
    out = __import__("subprocess").run(
        [sys.executable, "-c", "import sys; sys.path.insert(0, '.'); import helsesjekk; "
         "print([m for m in ('pandas','numpy','requests','sklearn') if m in sys.modules])"],
        cwd=BASE_DIR, capture_output=True, text=True)
    assert out.stdout.strip() == "[]", out.stdout + out.stderr


def test_log_columns_are_the_ones_the_check_reads():
    assert {"model", "p_ml_home", "p_ml_home_m1", "p_draw", "odds_draw"} <= set(pl.FIELDS)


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
