#!/usr/bin/env python3
"""
Prognoseloggen: én rad per grunnseriekamp, med det modellen sa før kampen og
hvem som vant.

    python predictions_log.py               # daglig jobb, etter bet_tracker.py
    python predictions_log.py --odds-only   # closing-jobben: bare manglende odds

Bet-loggene har bare kamper Norsk Tipping priset, og bare utfallet etter 60
minutter. Loggen her har alle NHL-kamper, og vinneren inkludert overtid. Den er
grunnlaget for treffsikkerheten på forsiden og i Resultater.

Regler:
  - Prognosen er den fra siste kjøring før kampstart. Fram til da regnes den på
    nytt hver kjøring, fra to døgn før, så en forsinket daglig jobb ikke gir
    kamper uten prognose. Etter kampstart endres den aldri.
  - Ligger kampen i en bet-logg, brukes sannsynlighetene derfra, så en kamp har
    ett sett tall. Det gjelder bare rader fra modellen som er i bruk: et spill
    lagt inn av modellen før et bytte, gir ikke prognosen etter byttet.
  - Kolonnen `model` sier hvem som regnet prognosen. Den er tom på rader fra før
    A7. M1 regnes ved siden av (kolonnene `*_m1`) i samme kjøring, men styrer
    ingenting.
  - Kamper uten låst prognose etterfylles ikke. De føres med source "missing",
    slik at dekningen («433 av 444 kamper») kan vises.
  - Oddsen kan fylles inn fram til kampstart når den manglet. Prognosen røres
    ikke.
  - Modellens lag er det med over 50 % sjanse for å vinne inkludert overtid.
    Norsk Tippings lag er det med lavest odds. Er oddsen lik, har de ikke noe lag.

Programmet og resultatene kommer fra NHLs kampprogram og kobles på kamp-id.
Endrer aldri bet_history.csv eller bet_shadow.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

from utils.seasons import season_of
from utils.team_alias import to_canonical, to_display
from utils.value_utils import ml_from_three_way, odds_complete, ot_home_share

BASE_DIR = Path(__file__).resolve().parent
LOG_PATH = BASE_DIR / "data" / "predictions.csv"
# Når loggen sist ble ført. Eksporten går også når loggen feilet, så
# generated_at i site-dataen sier ikke om prognosene er ferske.
RUN_PATH = BASE_DIR / "data" / "predictions_run.json"

# Modellen som er i bruk (utils/frozen_model.PRODUCTION).
MODEL = "A7"
# Byttet før modellkolonnen kom: Random Forest fram til datoen, M1 fra og med.
M1_FROM = "2026-10-18"

LOCK_HORIZON_HOURS = 48.0
REGULAR_SEASON = 2
# Dager programmet hentes fram i tid, så forsiden kan si når neste kamper er.
SCHEDULE_DAYS_AHEAD = 7
# En avlyst kamp får ny dato med samme id. Vi leser derfor programmet litt bakover.
LOOKBACK_DAYS = 10
# Så langt fra hverandre kan starttidene i en bet-rad og hos NHL ligge.
LEDGER_WINDOW = timedelta(hours=36)

FIELDS = [
    "season", "game_id", "date", "start_time", "home_abbr", "away_abbr",
    "p_home", "p_draw", "p_away", "p_ml_home", "home_b2b", "away_b2b",
    "odds_home", "odds_draw", "odds_away",
    "locked_at", "source",
    "status", "home_goals", "away_goals", "decided_in", "winner",
    "model", "p_home_m1", "p_draw_m1", "p_away_m1", "p_ml_home_m1",
]
M1_FIELDS = ("p_home_m1", "p_draw_m1", "p_away_m1", "p_ml_home_m1")
FLOATS = {
    "p_home", "p_draw", "p_away", "p_ml_home", "odds_home", "odds_draw", "odds_away",
    "p_home_m1", "p_draw_m1", "p_away_m1", "p_ml_home_m1",
}
INTS = {"home_b2b", "away_b2b", "home_goals", "away_goals"}

Row = Dict[str, Any]


# --- lagring ------------------------------------------------------------------

def load(path: Path = LOG_PATH) -> List[Row]:
    if not path.exists():
        return []
    rows: List[Row] = []
    with path.open(newline="", encoding="utf-8") as f:
        for raw in csv.DictReader(f):
            row: Row = {}
            for key in FIELDS:
                value = raw.get(key) or ""
                if key in FLOATS:
                    row[key] = float(value) if value else None
                elif key in INTS:
                    row[key] = int(value) if value else None
                else:
                    row[key] = value
            rows.append(row)
    return rows


def save(rows: Sequence[Row], path: Path = LOG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(rows, key=lambda r: (r["date"], r["start_time"], r["game_id"]))
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for row in ordered:
            writer.writerow({k: _fmt(row.get(k)) for k in FIELDS})


def last_run(path: Path = RUN_PATH) -> Optional[str]:
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("run_at")
    except (OSError, ValueError, AttributeError):
        return None


def _fmt(value: Any) -> Any:
    if value is None:
        return ""
    return round(value, 5) if isinstance(value, float) else value


# --- hjelpere -----------------------------------------------------------------

def _parse(ts: Any) -> Optional[datetime]:
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _day(value: str) -> Optional[date]:
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def has_prediction(row: Row) -> bool:
    return row.get("p_ml_home") is not None


def _model_on(day: str) -> str:
    """Modellen i bruk på rader fra før modellkolonnen kom."""
    return "M1" if str(day)[:10] >= M1_FROM else "RF"


def model_of(row: Row) -> Optional[str]:
    """Modellen som regnet prognosen: "A7", "M1", "RF" eller None uten prognose."""
    if not has_prediction(row):
        return None
    return row.get("model") or _model_on(row["date"])


def entry_model(entry: Row) -> str:
    """Modellen bak en bet-rad."""
    return entry.get("model") or _model_on(entry.get("created_at") or entry.get("date") or "")


def prob_by(row: Row, model: str) -> Optional[float]:
    """`model` sin sjanse for at hjemmelaget vinner inkl. overtid, eller None."""
    if model_of(row) == model:
        return row["p_ml_home"]
    return row.get("p_ml_home_m1") if model == "M1" else None


def pick(row: Row) -> Optional[str]:
    """Laget modellen tror vinner inkludert overtid: "home", "away" eller None."""
    p = row.get("p_ml_home")
    if p is None:
        return None
    return "home" if p >= 0.5 else "away"


def has_odds(row: Row) -> bool:
    return odds_complete(row.get("odds_home"), row.get("odds_draw"), row.get("odds_away"))


def market_pick(row: Row) -> Optional[str]:
    """
    Norsk Tippings favoritt: laget med lavest odds i 60-minuttersmarkedet. `None`
    uten odds, og når oddsen er lik – da har de ikke valgt noe lag.
    """
    if not has_odds(row) or row["odds_home"] == row["odds_away"]:
        return None
    return "home" if row["odds_home"] < row["odds_away"] else "away"


# --- kampprogram --------------------------------------------------------------

def fetch_schedule(first: date, last: date,
                   get_json: Optional[Callable[[str], Dict[str, Any]]] = None,
                   game_types: Sequence[int] = (REGULAR_SEASON,)) -> List[Row]:
    """
    Grunnseriekampene i tidsrommet (eller andre kamptyper). NHLs
    `schedule/{dato}` svarer med en uke om gangen, så hele sesongen er rundt 30
    kall og den daglige kjøringen tre.
    """
    if get_json is None:
        from live.nhl_api import BASE, get_json as _get_json

        def get_json(url: str) -> Dict[str, Any]:
            return _get_json(f"{BASE}/{url}")

    games: Dict[str, Row] = {}
    cursor = first
    while cursor <= last:
        payload = get_json(f"schedule/{cursor.isoformat()}")
        days = payload.get("gameWeek") or []
        for day in days:
            for raw in day.get("games") or []:
                game = _schedule_row(raw, day.get("date") or "", game_types)
                if game and first <= (_day(game["date"]) or first) <= last:
                    games[game["game_id"]] = game
        following = _day(payload.get("nextStartDate") or "")
        if following is None or following <= cursor:
            following = cursor + timedelta(days=7)
        cursor = following
    return sorted(games.values(), key=lambda g: (g["start_time"], g["game_id"]))


def _schedule_row(raw: Dict[str, Any], day: str,
                  game_types: Sequence[int] = (REGULAR_SEASON,)) -> Optional[Row]:
    if raw.get("gameType") not in game_types or not raw.get("id"):
        return None
    home, away = raw.get("homeTeam") or {}, raw.get("awayTeam") or {}
    if not home.get("abbrev") or not away.get("abbrev"):
        return None
    state = str(raw.get("gameState") or "").upper()
    schedule_state = str(raw.get("gameScheduleState") or "OK").upper()
    final = (
        state in {"OFF", "FINAL"}
        and home.get("score") is not None
        and away.get("score") is not None
        and home.get("score") != away.get("score")
    )
    return {
        "game_id": str(raw["id"]),
        "game_type": raw["gameType"],
        "date": str(raw.get("gameDate") or day)[:10],
        "start_time": str(raw.get("startTimeUTC") or ""),
        "home_abbr": to_display(home["abbrev"]),
        "away_abbr": to_display(away["abbrev"]),
        "final": final,
        # SUSP er ikke med: den kampen er i gang, bare avbrutt.
        "cancelled": schedule_state in {"PPD", "CNCL"},
        "home_goals": int(home["score"]) if final else None,
        "away_goals": int(away["score"]) if final else None,
        "decided_in": str((raw.get("gameOutcome") or {}).get("lastPeriodType") or "REG") if final else "",
    }


# --- oppdatering --------------------------------------------------------------

def _new_row(game: Row) -> Row:
    row: Row = {k: None if k in FLOATS or k in INTS else "" for k in FIELDS}
    row.update({k: game[k] for k in ("game_id", "date", "start_time", "home_abbr", "away_abbr")})
    row["season"] = season_of(game["date"])
    row["status"] = "scheduled"
    return row


def settle(rows: Iterable[Row], schedule: Sequence[Row]) -> int:
    """
    Fører resultatet. NHL teller straffevinneren som ett mål, så vinneren
    inkludert overtid er laget med flest mål – samme regel som strategy_ml.
    """
    by_id = {g["game_id"]: g for g in schedule}
    settled = 0
    for row in rows:
        game = by_id.get(row["game_id"])
        if row["status"] == "final" or not game or not game["final"]:
            continue
        row.update({
            "status": "final",
            "home_goals": game["home_goals"],
            "away_goals": game["away_goals"],
            "decided_in": game["decided_in"],
            "winner": "home" if game["home_goals"] > game["away_goals"] else "away",
        })
        settled += 1
    return settled


def _begun(row: Row, now: datetime) -> bool:
    """Om kampen er i gang, også når den er avbrutt og har fått en ny dato."""
    start = _parse(row["start_time"])
    return row["status"] == "scheduled" and start is not None and start <= now


def _follow_schedule(row: Row, game: Row, now: datetime) -> None:
    """
    Utsatt kamp: «postponed» til den står i programmet igjen. Flyttet kamp: ny
    dato på samme id, og oddsen fra den gamle datoen gjelder ikke lenger.
    """
    if game["cancelled"]:
        row["status"] = "postponed"
        return
    if _begun(row, now):
        return
    row["status"] = "scheduled"
    old, new = _parse(row["start_time"]), _parse(game["start_time"])
    if old and new and abs(new - old) > LEDGER_WINDOW:
        for key in ("odds_home", "odds_draw", "odds_away", "home_b2b", "away_b2b"):
            row[key] = None
    row["date"], row["start_time"] = game["date"], game["start_time"]


def _ledger_index(ledger: Iterable[Row]) -> Dict[tuple, List[Row]]:
    index: Dict[tuple, List[Row]] = {}
    for entry in ledger:
        key = (to_display(entry.get("home_abbr") or ""), to_display(entry.get("away_abbr") or ""))
        index.setdefault(key, []).append(entry)
    return index


def _ledger_match(index: Dict[tuple, List[Row]], game: Row) -> Optional[Row]:
    """
    Bet-raden for kampen. Bet-loggens dato er norsk og NHLs er nordamerikansk,
    så de sammenlignes på starttid: samme lag, samme bane og under 36 timer
    mellom. To slike kamper ligger aldri så tett.
    """
    start = _parse(game["start_time"])
    best, best_gap = None, LEDGER_WINDOW
    for entry in index.get((game["home_abbr"], game["away_abbr"]), []):
        other = _parse(entry.get("start_time"))
        if start is None or other is None:
            continue
        gap = abs(other - start)
        if gap < best_gap:
            best, best_gap = entry, gap
    return best


def match_bet(bet: Row, rows: Iterable[Row]) -> Optional[Row]:
    """Raden i prognoseloggen for ett spill, eller None. Samme regel som _ledger_match."""
    start = _parse(bet.get("start_time"))
    teams = (to_display(bet.get("home_abbr") or ""), to_display(bet.get("away_abbr") or ""))
    best, best_gap = None, LEDGER_WINDOW
    for row in rows:
        other = _parse(row["start_time"])
        if (row["home_abbr"], row["away_abbr"]) != teams or start is None or other is None:
            continue
        if abs(other - start) < best_gap:
            best, best_gap = row, abs(other - start)
    return best


def _ledger_probs(entry: Row):
    try:
        probs = tuple(float(entry[k]) for k in ("model_home_win", "model_draw", "model_away_win"))
    except (KeyError, TypeError, ValueError):
        return None
    return probs if all(p > 0 for p in probs) else None


def lock_from_ledger(row: Row, entry: Optional[Row], model_meta: Optional[Dict[str, Any]],
                     model: str = MODEL) -> bool:
    """
    Henter prognosen fra en bet-rad. Raden må være skrevet før kampstart –
    ellers er den ikke en prognose – og av `model`.
    """
    probs = _ledger_probs(entry) if entry else None
    created, start = _parse((entry or {}).get("created_at")), _parse(row["start_time"])
    if probs is None or created is None or start is None or created >= start:
        return False
    if entry_model(entry) != model:
        return False
    _set_probs(row, probs, model_meta, model)
    for side in ("home", "draw", "away"):
        row[f"odds_{side}"] = entry.get(f"odds_{side}")
    row["locked_at"], row["source"] = _utc(created), "bet_log"
    return True


def _set_probs(row: Row, probs: Sequence[float], model_meta: Optional[Dict[str, Any]],
               model: str = MODEL) -> None:
    _fill_probs(row, probs, model_meta, "")
    row["model"] = model


def _fill_probs(row: Row, probs: Sequence[float], model_meta: Optional[Dict[str, Any]], suffix: str) -> None:
    home, draw, away = probs
    row[f"p_home{suffix}"], row[f"p_draw{suffix}"], row[f"p_away{suffix}"] = home, draw, away
    row[f"p_ml_home{suffix}"] = ml_from_three_way(home, draw, away, ot_home_share(home, away, model_meta))[0]


def _numbers(row: Row) -> tuple:
    return row["model"], row["p_home"], row["p_draw"], row["p_away"]


def update(
    rows: List[Row],
    schedule: Sequence[Row],
    now: datetime,
    ledger: Iterable[Row] = (),
    predict: Optional[Callable[[Row], Optional[Sequence[float]]]] = None,
    model_meta: Optional[Dict[str, Any]] = None,
    back_to_back: Optional[Callable[[Row], Optional[Sequence[int]]]] = None,
    horizon_hours: float = LOCK_HORIZON_HOURS,
    predict_m1: Optional[Callable[[Row], Optional[Sequence[float]]]] = None,
    m1_meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, int]:
    """
    Én kjøring: før prognosene for kamper som starter innen horisonten, før opp
    ferdige kamper uten prognose, og avregn. `predict` gir (hjemme, OT/SO, borte)
    for en kamp, eller None. `predict_m1` er det samme fra M1.

    En kamp som er i gang, og har en prognose, røres ikke, med ett unntak: en
    bet-rad fra samme modell, skrevet før start, går foran en «live»-prognose.
    En bet-rad fra en tidligere modell brukes bare når kampen ellers ville stått
    uten prognose, og da er det den modellen som står på raden. `locked` teller
    kampene som fikk prognosen sin ført eller fornyet, `live` de av dem som
    modellen regnet nå.
    """
    counts = {"settled": 0, "locked": 0, "live": 0, "missing": 0, "failed": 0, "m1_failed": 0}
    metas = {MODEL: model_meta, "M1": m1_meta}
    by_id = {r["game_id"]: r for r in rows}
    index = _ledger_index(ledger)
    limit = now + timedelta(hours=horizon_hours)

    for game in schedule:
        row = by_id.get(game["game_id"])
        start = _parse(game["start_time"])
        if row is not None and row["status"] != "final":
            _follow_schedule(row, game, now)
        if start is None or game["cancelled"]:
            continue
        upcoming = not game["final"] and start > now and not (row and _begun(row, now))
        entry = _ledger_match(index, game)
        if row is not None and not upcoming and (has_prediction(row) or row["source"] == "missing"):
            # Feilet loggen i kjøringen som la inn spillet, står det en annen
            # prognose her enn spillet bygger på. Bet-raden er også fra før start.
            if row["source"] == "live":
                lock_from_ledger(row, entry, metas.get(model_of(row)), model_of(row))
            continue
        if upcoming and start > limit:
            continue
        candidate = row or _new_row(game)
        before = _numbers(candidate)
        locked = lock_from_ledger(candidate, entry, model_meta)
        if not locked and predict is not None and upcoming:
            try:
                probs = predict(game)
            except Exception as exc:
                print(f"  [WARN] {game['home_abbr']}-{game['away_abbr']}: {type(exc).__name__}: {exc}")
                counts["failed"] += 1
                probs = None
            if probs:
                _set_probs(candidate, probs, model_meta)
                candidate["locked_at"], candidate["source"] = _utc(now), "live"
                counts["live"] += 1
                locked = True
        if not locked and entry is not None and not has_prediction(candidate):
            other = entry_model(entry)
            locked = lock_from_ledger(candidate, entry, metas.get(other), other)
        if locked:
            counts["locked"] += 1
            # M1 følger tallene den står ved siden av: nye tall, ny M1. Feiler den,
            # skal ikke en gammel M1 bli stående ved siden av en ny A7.
            if (upcoming and candidate["model"] == MODEL
                    and (candidate["p_ml_home_m1"] is None or _numbers(candidate) != before)):
                candidate.update({k: None for k in M1_FIELDS})
                if predict_m1 is not None:
                    try:
                        _fill_probs(candidate, predict_m1(game), m1_meta, "_m1")
                    except Exception as exc:  # M1 er til sammenligning, skal ikke velte prognosen
                        print(f"  [WARN] M1 for {game['home_abbr']}-{game['away_abbr']}: {type(exc).__name__}: {exc}")
                        candidate.update({k: None for k in M1_FIELDS})
                        counts["m1_failed"] += 1
            if upcoming and back_to_back is not None:
                try:
                    flags = back_to_back(game)
                except Exception:  # vises bare som tekst, skal ikke velte prognosen
                    flags = None
                if flags:
                    candidate["home_b2b"], candidate["away_b2b"] = flags
        elif game["final"]:
            candidate["source"] = "missing"
            counts["missing"] += 1
        else:
            continue
        if row is None:
            rows.append(candidate)
            by_id[candidate["game_id"]] = candidate

    counts["settled"] = settle(rows, schedule)
    return counts


def fill_odds(rows: Iterable[Row], games: Iterable[Row], now: datetime, refresh: bool = False) -> int:
    """
    Fyller inn NT-oddsen på kamper som manglet den, fram til kampstart. Med
    `refresh` fornyes den også på «live»-rader. Den daglige kjøringen bruker det,
    så modellen og Norsk Tipping måles på tall fra samme kjøring.
    """
    index = _ledger_index(
        {**g, "start_time": g.get("startTime")} for g in games
        if odds_complete(g.get("odds_home"), g.get("odds_draw"), g.get("odds_away"))
    )
    filled = 0
    for row in rows:
        start = _parse(row["start_time"])
        if row["status"] != "scheduled" or not has_prediction(row):
            continue
        if has_odds(row) and not (refresh and row["source"] == "live"):
            continue
        if start is None or start <= now:
            continue
        game = _ledger_match(index, row)
        if game is None:
            continue
        for side in ("home", "draw", "away"):
            row[f"odds_{side}"] = float(game[f"odds_{side}"])
        filled += 1
    return filled


# --- kjøring ------------------------------------------------------------------

def schedule_window(rows: Sequence[Row], now: datetime) -> tuple:
    """
    Fra eldste åpne kamp (eller siste kjente dag) til en uke fram. Er
    loggen tom, starter vi ved sesongstart: grunnserien begynner aldri før
    15. september.
    """
    today = now.date()
    season_start = date(today.year if today.month >= 7 else today.year - 1, 9, 15)
    current = [r for r in rows if r["season"] == season_of(today.isoformat())]
    if not current:
        return season_start, today + timedelta(days=SCHEDULE_DAYS_AHEAD)
    open_days = [_day(r["date"]) for r in current if r["status"] == "scheduled"]
    last_day = max(_day(r["date"]) for r in current)
    first = min([d for d in open_days if d] + [last_day]) - timedelta(days=1)
    return max(season_start, min(first, today - timedelta(days=LOOKBACK_DAYS))), \
        today + timedelta(days=SCHEDULE_DAYS_AHEAD)


def _predictor(model, cache: Dict[str, Any]) -> Callable[[Row], Sequence[float]]:
    """`cache` deles av modellene, så de regnes på den samme raden."""
    from live.live_feature_builder import build_live_features
    from utils.value_utils import adjust_three_way_probs

    def predict(game: Row) -> Sequence[float]:
        if game["game_id"] not in cache:
            cache[game["game_id"]] = build_live_features(
                to_canonical(game["away_abbr"]), to_canonical(game["home_abbr"]), game_date=game["date"]
            )
        by_class = dict(zip(model.classes_, model.predict_proba(cache[game["game_id"]])[0]))
        return adjust_three_way_probs(*(float(by_class.get(c, 0.0)) for c in (0, 1, 2)))

    return predict


def _back_to_back(game: Row) -> Sequence[int]:
    from live.nhl_api import plays_on

    day = _day(game["date"])
    previous = (day - timedelta(days=1)).isoformat()
    return int(plays_on(game["home_abbr"], previous)), int(plays_on(game["away_abbr"], previous))


def _nt_games() -> List[Row]:
    """NT er valgfri her: uten odds låses prognosen likevel."""
    try:
        from live.nt_odds import get_nhl_matches_range

        return get_nhl_matches_range(2)
    except Exception as exc:
        print(f"  [WARN] Norsk Tipping utilgjengelig: {type(exc).__name__}: {exc}")
        return []


def _m1(features: Dict[str, Any]) -> Dict[str, Any]:
    """M1 til `update`, eller ingenting når fila mangler eller er ødelagt. Loggen går uansett."""
    from utils.frozen_model import load_model, model_metadata

    try:
        m1 = load_model("M1")
        return {"predict_m1": _predictor(m1, features), "m1_meta": model_metadata(m1)}
    except Exception as exc:
        print(f"::warning::M1 kan ikke lastes, prognosene føres uten: {type(exc).__name__}: {exc}")
        return {}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Oppdaterer prognoseloggen")
    parser.add_argument("--odds-only", action="store_true",
                        help="fyll bare inn manglende odds (trenger ikke modellen)")
    args = parser.parse_args(argv)
    now = datetime.now(timezone.utc)
    rows = load()

    if args.odds_only:
        filled = fill_odds(rows, _nt_games(), now) if rows else 0
        if filled:
            save(rows)
        print(f"Prognoseloggen: odds fylt inn på {filled} kamper")
        return 0

    import bet_tracker as bt
    from utils.frozen_model import load_model, model_metadata

    model, features = load_model(MODEL), {}
    first, last = schedule_window(rows, now)
    schedule = fetch_schedule(first, last)
    counts = update(
        rows, schedule, now,
        ledger=bt.load_history() + bt.load_shadow(),
        predict=_predictor(model, features), model_meta=model_metadata(model), back_to_back=_back_to_back,
        **_m1(features),
    )
    filled = fill_odds(rows, _nt_games(), now, refresh=True)
    save(rows)
    RUN_PATH.write_text(json.dumps({"run_at": _utc(now)}) + "\n", encoding="utf-8")
    print(
        f"Prognoseloggen: {counts['locked']} prognoser ført, {counts['settled']} avregnet, "
        f"{counts['missing']} ferdige uten prognose, odds fylt inn på {filled}"
    )
    if counts["m1_failed"]:
        print(f"::warning::M1 mangler på {counts['m1_failed']} kamper. A7 er ikke berørt.")
    return 1 if counts["failed"] and not counts["live"] else 0


if __name__ == "__main__":
    sys.exit(main())
