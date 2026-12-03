#!/usr/bin/env python3
"""
Helsesjekk av dagsjobben, prognosene og sida. Kjøres av helsesjekk.yml, utenom
dagsjobben: en jobb som ikke går, kan ikke si fra om det selv.

Leser bare. Skriver ingenting, starter ingenting og åpner ingen saker. Feil gir
kode 1 og en oppsummering i jobbsammendraget. Advarsler vises, men feiler ikke.

  1. Dagsjobben: siste kjøring gikk bra, og den er fersk
  2. Filene: prognoseloggen, eksporten og ratingene er ferske
  3. Prognosene: alle kampene det neste døgnet har en
  4. Tallene: sannsynlighetene er innenfor det som har forekommet, og A7, M1 og
     Norsk Tipping er ikke langt fra hverandre
  5. Sida: sidene svarer, og datafilene er de samme som på main

    gh run list --workflow daily-bet-update.yml --branch main --limit 20 \\
        --json status,conclusion,createdAt,displayTitle,url > runs.json
    python helsesjekk.py --runs runs.json

Kun stdlib.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

import predictions_log as pl  # noqa: E402
from utils import a7  # noqa: E402

DATA_DIR = BASE_DIR.parent / "nhl-frontend" / "public" / "data"
SITE = "https://nhl-ml-prediction-model.vercel.app"
PAGES = ("/", "/resultater", "/modellen")
FILES = ("predictions.json", "accuracy.json", "backtest.json", "portfolio.json", "matchups.json", "elo.json")
NHL_API = "https://api-web.nhle.com/v1/"
USER_AGENT = "python-urllib"
TIMEOUT = 20

# GitHub starter planlagte jobber timer for sent (08:00 har blitt 05:41 dagen etter).
# Prognosene dekker to døgn fram, og sida kaller tallene gamle etter 36 timer.
MAX_AGE_HOURS = 36.0
COVER_HOURS = 24.0
# Så lenge kan sida henge etter main mens den bygges.
DEPLOY_MINUTES = 60.0
RATINGS_LOOKBACK_DAYS = 10

# Grensene er vide rundt det som forekom i 2026/27 (444 kamper, sju dager om gangen).
P_RANGE = (0.10, 0.90)        # enkeltkamp: 0,23–0,81
DRAW_RANGE = (0.12, 0.32)
MEAN_HOME = (0.46, 0.61)      # snitt over ei uke: 0,508–0,559
MAX_MEAN_GAP = 0.09           # snittavvik over ei uke: 0,026–0,047 mot M1 og mot NT
MAX_GAP = 0.25                # enkeltkamp: 0,132 mot M1, 0,144 mot NT
MIN_GAMES = 20
# Bet-radene er skrevet like før prognoseloggen, i samme kjøring.
RUN_HOURS = 2.0

ERROR, WARN, OK = "feil", "advarsel", "ok"
Finding = Tuple[str, str]


def _parse(text: Any) -> Optional[datetime]:
    try:
        out = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return out if out.tzinfo else out.replace(tzinfo=timezone.utc)


def _hours(text: Any, now: datetime) -> Optional[float]:
    then = _parse(text)
    return None if then is None else (now - then).total_seconds() / 3600


def _pct(x: float) -> str:
    return f"{100 * x:.1f} %".replace(".", ",")


# --- 1. dagsjobben --------------------------------------------------------------

def check_runs(runs: Sequence[Dict[str, Any]], now: datetime) -> List[Finding]:
    """`runs` fra `gh run list`. Avbrutte kjøringer teller ikke som et svar."""
    if not runs:
        return [(ERROR, "Fant ingen kjøringer av dagsjobben.")]
    done = sorted((r for r in runs if r.get("status") == "completed" and r.get("conclusion") not in ("cancelled", "skipped")),
                  key=lambda r: r["createdAt"])
    # En omkjøring tar bare kampene som manglet odds. Den er ikke dagens kjøring.
    daily = [r for r in done if r.get("displayTitle") != "Omkjøring"]
    if not daily:
        return [(ERROR, "Ingen av de siste kjøringene av dagsjobben er ferdige.")]
    out: List[Finding] = []
    last = daily[-1]
    if last["conclusion"] != "success":
        out.append((ERROR, f"Siste dagsjobb ({last['createdAt']}) endte med «{last['conclusion']}»: {last.get('url', '')}"))
    good = [r for r in daily if r["conclusion"] == "success"]
    age = _hours(good[-1]["createdAt"], now) if good else None
    if age is None:
        out.append((ERROR, "Ingen av de siste dagsjobbene gikk bra."))
    elif age > MAX_AGE_HOURS:
        out.append((ERROR, f"Siste dagsjobb som gikk bra, er {age:.0f} timer gammel (grensen er {MAX_AGE_HOURS:.0f})."))
    elif not out:
        out.append((OK, f"Siste dagsjobb gikk bra, for {age:.0f} timer siden."))
    retries = [r for r in done if r.get("displayTitle") == "Omkjøring" and r["createdAt"] > last["createdAt"]]
    if retries and retries[-1]["conclusion"] != "success":
        out.append((WARN, f"Siste omkjøring endte med «{retries[-1]['conclusion']}»: {retries[-1].get('url', '')}"))
    return out


# --- 2. filene --------------------------------------------------------------------

def check_files(run_at: Optional[str], meta: Dict[str, Any], ratings: Dict[str, Any], now: datetime) -> List[Finding]:
    """Prognoseloggen, eksporten og ratingene (a7.age)."""
    out: List[Finding] = []
    for what, when in (("Prognoseloggen", run_at), ("Dataene til sida", meta.get("generated_at"))):
        age = _hours(when, now)
        if age is None:
            out.append((ERROR, f"{what}: mangler tidspunkt."))
        elif age > MAX_AGE_HOURS:
            out.append((ERROR, f"{what} er {age:.0f} timer gammel (grensen er {MAX_AGE_HOURS:.0f})."))
        else:
            out.append((OK, f"{what} ble oppdatert for {age:.0f} timer siden."))
    if meta.get("failed"):
        out.append((ERROR, f"Eksporten feilet for {', '.join(meta['failed'])}. Sida viser forrige fil."))
    if ratings["stale"]:
        out.append((ERROR, f"Ratingene bak A7 er {ratings['days_behind']} dager bak kampene (t.o.m. {ratings['through']}, "
                           f"siste kamp {ratings['last_game']})."))
    elif ratings["days_behind"] > 1:
        out.append((WARN, f"Ratingene bak A7 er {ratings['days_behind']} dager bak (t.o.m. {ratings['through']})."))
    else:
        out.append((OK, f"Ratingene bak A7 er med t.o.m. {ratings['through']}."))
    for gid, day in sorted((ratings.get("waiting") or {}).items()):
        out.append((WARN, f"Kamp {gid} ({day}) er ikke med i ratingene ennå: ikke ferdig, eller uten tall hos NHL."))
    for gid, info in sorted((ratings.get("left_out") or {}).items()):
        out.append((WARN, f"Kamp {gid} ({info['date']}) er utelatt fra ratingene: {info['why']}."))
    return out


# --- 3. prognosene --------------------------------------------------------------

def check_games(schedule: Iterable[Dict[str, Any]], rows: Iterable[Dict[str, Any]], run_at: Optional[str],
                now: datetime) -> List[Finding]:
    """Hver grunnseriekamp som starter det neste døgnet, skal ha en prognose fra A7."""
    by_id = {r["game_id"]: r for r in rows}
    run = _parse(run_at)
    soon = []
    for g in schedule:
        start = _parse(g["start_time"])
        if g["game_type"] != pl.REGULAR_SEASON or g["cancelled"] or g["final"] or start is None:
            continue
        if now < start <= now + timedelta(hours=COVER_HOURS):
            soon.append((start, g))
    out: List[Finding] = []
    for start, g in sorted(soon, key=lambda x: x[0]):
        name = f"{g['home_abbr']}–{g['away_abbr']} ({start:%d.%m. %H:%M} UTC)"
        row = by_id.get(g["game_id"])
        if row is None or not pl.has_prediction(row):
            # Utenfor horisonten til siste kjøring: neste kjøring tar den, hvis den kommer i tide.
            late = run is not None and start > run + timedelta(hours=pl.LOCK_HORIZON_HOURS)
            out.append((WARN if late else ERROR, f"{name} mangler prognose."))
        elif pl.model_of(row) != pl.MODEL:
            out.append((WARN, f"{name} har prognose fra {pl.model_of(row)}, ikke {pl.MODEL}."))
        elif row.get("p_ml_home_m1") is None:
            out.append((WARN, f"{name} mangler tallet fra M1."))
    if not out:
        out.append((OK, f"{len(soon)} kamper det neste døgnet, alle har en prognose." if soon
                    else "Ingen kamper det neste døgnet."))
    return out


# --- 4. tallene -----------------------------------------------------------------

def _market(row: Dict[str, Any]) -> Optional[float]:
    """Norsk Tippings sjanse for hjemmelaget inkl. OT, uten margin og med overtid delt likt."""
    odds = [row.get(f"odds_{k}") for k in ("home", "draw", "away")]
    if not all(isinstance(o, float) and math.isfinite(o) and o > 1 for o in odds):
        return None
    home, draw, away = (1 / o for o in odds)
    return (home + draw / 2) / (home + draw + away)


def _current(row: Dict[str, Any], run_at: Optional[str], now: datetime) -> bool:
    """Kampen er ikke startet, eller prognosen er fra siste kjøring."""
    start, locked, run = _parse(row.get("start_time")), _parse(row.get("locked_at")), _parse(run_at)
    if start is not None and start > now:
        return True
    return locked is not None and run is not None and locked >= run - timedelta(hours=RUN_HOURS)


def check_numbers(rows: Iterable[Dict[str, Any]], run_at: Optional[str], now: datetime) -> List[Finding]:
    """
    Prognosene fra A7. Snittene er over sju dager. Feil i en enkelt kamp gjelder
    bare kommende kamper og dem fra siste kjøring: en gammel rad kan ikke rettes,
    og skal ikke holde sjekken rød ei uke.
    """
    since = (now - timedelta(days=7)).date().isoformat()
    mine = [r for r in rows if pl.model_of(r) == pl.MODEL and r["date"] >= since]
    out: List[Finding] = []
    sane = []
    for r in mine:
        name = f"{r['home_abbr']}–{r['away_abbr']} {r['date']}"
        single = out if _current(r, run_at, now) else []
        p = [r.get(k) for k in ("p_home", "p_draw", "p_away", "p_ml_home")]
        if not all(isinstance(x, float) and math.isfinite(x) and 0 < x < 1 for x in p):
            single.append((ERROR, f"{name}: ugyldige tall {p}."))
            continue
        home, draw, away, ml = p
        if abs(home + draw + away - 1) > 0.005 or not home <= ml <= home + draw + 0.001:
            single.append((ERROR, f"{name}: tallene henger ikke sammen ({home:.3f}/{draw:.3f}/{away:.3f}, vinner {ml:.3f})."))
        elif not P_RANGE[0] <= ml <= P_RANGE[1] or not DRAW_RANGE[0] <= draw <= DRAW_RANGE[1]:
            single.append((ERROR, f"{name}: hjemmeseier {_pct(ml)}, overtid {_pct(draw)} er utenfor det som forekommer."))
        sane.append(r)
    if len(sane) >= MIN_GAMES:
        mean = sum(r["p_ml_home"] for r in sane) / len(sane)
        if not MEAN_HOME[0] <= mean <= MEAN_HOME[1]:
            out.append((ERROR, f"Hjemmelaget får i snitt {_pct(mean)} over {len(sane)} kamper. Ventet er rundt 54 %."))
        else:
            out.append((OK, f"Hjemmelaget får i snitt {_pct(mean)} over {len(sane)} kamper."))
    for label, other in (("M1", lambda r: r.get("p_ml_home_m1")), ("Norsk Tipping", _market)):
        pairs = [(r, other(r)) for r in sane]
        gaps = [(abs(r["p_ml_home"] - q), r) for r, q in pairs if isinstance(q, float) and math.isfinite(q)]
        for gap, r in gaps:
            if gap > MAX_GAP and _current(r, run_at, now):
                out.append((ERROR, f"{r['home_abbr']}–{r['away_abbr']} {r['date']}: A7 og {label} er {100 * gap:.0f} "
                                   "prosentpoeng fra hverandre."))
        if len(gaps) < MIN_GAMES:
            continue
        mean = sum(g for g, _ in gaps) / len(gaps)
        if mean > MAX_MEAN_GAP:
            out.append((ERROR, f"A7 og {label} er i snitt {100 * mean:.1f} prosentpoeng fra hverandre."))
        elif label == "M1" and max(g for g, _ in gaps) < 0.001:
            out.append((ERROR, "A7 og M1 er like i alle kampene. Da er den ene regnet feil."))
        else:
            out.append((OK, f"A7 og {label} er i snitt {100 * mean:.1f} prosentpoeng fra hverandre."))
    if not out:
        out.append((OK, f"{len(mine)} prognoser den siste uka, for få til å måle snittene."))
    return out


# --- 5. sida --------------------------------------------------------------------

def check_site(get: Callable[[str], Tuple[int, bytes]], data_dir: Path, now: datetime, site: str = SITE) -> List[Finding]:
    out: List[Finding] = []
    for page in PAGES:
        status, _ = get(site + page)
        if status != 200:
            out.append((ERROR, f"{page} svarer {status or 'ikke'}."))
    behind, stamps = [], {}
    for name in FILES:
        status, body = get(f"{site}/data/{name}")
        if status != 200:
            out.append((ERROR, f"/data/{name} svarer {status or 'ikke'}."))
            continue
        try:
            live = json.loads(body)
        except ValueError:
            out.append((ERROR, f"/data/{name} er ikke JSON."))
            continue
        main = json.loads((data_dir / name).read_text(encoding="utf-8"))
        stamps[name] = _hours(main.get("generated_at"), now)
        if live != main:
            behind.append(name)
    if behind:
        # Er main nettopp oppdatert, kan sida være under bygging. portfolio.json har
        # ikke tidspunkt selv, men skrives sammen med de andre.
        newest = min((a for a in stamps.values() if a is not None), default=math.inf)
        ages = [newest if stamps[name] is None else stamps[name] for name in behind]
        building = max(ages) * 60 < DEPLOY_MINUTES
        out.append((WARN if building else ERROR, f"Sida har andre data enn main: {', '.join(behind)}."))
    if not out:
        out.append((OK, f"{len(PAGES)} sider og {len(FILES)} datafiler svarer, og dataene er de på main."))
    return out


# --- kjøring --------------------------------------------------------------------

def http_get(url: str, tries: int = 3, pause: float = 3.0) -> Tuple[int, bytes]:
    """(status, innhold). Status 0 når serveren ikke svarer. Bare GET."""
    for attempt in range(1, tries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Cache-Control": "no-cache"})
            with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
                return answer.status, answer.read()
        except urllib.error.HTTPError as exc:
            if attempt == tries or (exc.code < 500 and exc.code != 429):
                return exc.code, b""
        except (urllib.error.URLError, OSError):
            if attempt == tries:
                return 0, b""
        time.sleep(pause * attempt)
    return 0, b""


def nhl_json(path: str) -> Dict[str, Any]:
    status, body = http_get(NHL_API + path)
    if status != 200:
        raise RuntimeError(f"NHL svarer {status or 'ikke'}")
    return json.loads(body)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def guarded(call: Callable[[], List[Finding]], level: str = ERROR) -> List[Finding]:
    """En sjekk som ikke lar seg gjøre, er et funn. De andre går uansett."""
    try:
        return call()
    except Exception as exc:
        return [(level, f"Sjekken lot seg ikke gjøre: {type(exc).__name__}: {exc}")]


def collect(runs_path: Path, now: datetime, get=http_get, get_json=nhl_json, data_dir: Path = DATA_DIR,
            log: Optional[Path] = None, run_path: Optional[Path] = None) -> List[Tuple[str, List[Finding]]]:
    rows = pl.load(log or pl.LOG_PATH)
    run_at = pl.last_run(run_path or pl.RUN_PATH)
    schedule: List[Dict[str, Any]] = []
    nhl: List[Finding] = []
    try:
        schedule = pl.fetch_schedule(
            now.date() - timedelta(days=RATINGS_LOOKBACK_DAYS), now.date() + timedelta(days=2), get_json, (2, 3))
    except Exception as exc:
        nhl = [(WARN, f"NHL svarte ikke, så kampene det neste døgnet er ikke sjekket ({type(exc).__name__}).")]
    final_days = [r["date"] for r in rows if r["status"] == "final"] + [g["date"] for g in schedule if g["final"]]
    return [
        ("Dagsjobben", guarded(lambda: check_runs(read_json(runs_path), now))),
        ("Filene", guarded(lambda: check_files(
            run_at, read_json(data_dir / "meta.json"), a7.age(a7.load_state(), final_days), now))),
        ("Prognosene", nhl or guarded(lambda: check_games(schedule, rows, run_at, now))),
        ("Tallene", guarded(lambda: check_numbers(rows, run_at, now))),
        ("Sida", guarded(lambda: check_site(get, data_dir, now))),
    ]


def report(sections: Sequence[Tuple[str, List[Finding]]], now: datetime) -> Tuple[str, int]:
    """Sammendraget og antall feil."""
    errors = sum(level == ERROR for _, found in sections for level, _ in found)
    warnings = sum(level == WARN for _, found in sections for level, _ in found)
    lines = [f"## Helsesjekk {now:%d.%m.%Y %H:%M} UTC", "",
             f"**{errors} feil, {warnings} advarsler.**" if errors or warnings else "**Alt er i orden.**"]
    for name, found in sections:
        lines += ["", f"### {name}", ""]
        for wanted, mark in ((ERROR, "FEIL"), (WARN, "Advarsel"), (OK, "OK")):
            lines += [f"- {mark}: {text}" for level, text in found if level == wanted]
    return "\n".join(lines) + "\n", errors


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Helsesjekk (leser bare)")
    parser.add_argument("--runs", type=Path, required=True, help="kjøringene av dagsjobben, fra gh run list --json")
    args = parser.parse_args(argv)
    now = datetime.now(timezone.utc)
    sections = collect(args.runs, now)
    text, errors = report(sections, now)
    print(text)
    for _, found in sections:
        for level, message in found:
            if level == ERROR:
                print(f"::error::{message}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
