# bet_tracker.py
"""
Daglig oppdatering av verdibets og enkel bankrulle-tracking.

Hovedfunksjoner:
  - update_daily_bets(): henter dagens beste value-bet per dag, lagrer til CSV.
  - settle_pending_bets(): sjekker ferdigspilte kamper og oppdaterer utfall/profit.
  - build_portfolio_payload(): gir data til graf (investert vs verdi).

To logger, samme radform og samme avregning:
  - data/bet_history.csv  spillene vi tar (EV > min_value og odds < max_odds)
  - data/bet_shadow.csv   spillene vi ikke tar, fordi de ryker på én av de to
                          tersklene. Notionell innsats, teller aldri i
                          porteføljen, men avregnes slik at vi kan måle om
                          tersklene ligger riktig.
Bare grunnserien spilles; se ALLOWED_GAME_TYPES.
"""
from __future__ import annotations

import csv
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from live.live_feature_builder import build_live_features, local_game_date
from live.nt_odds import get_nhl_matches_range
from live.nhl_api import get_scoreboard, regular_season_games_played
from utils.frozen_model import PRODUCTION, load_model
from utils.seasons import season_of  # noqa: F401  (re-eksport: bet_tracker.season_of)
from utils.team_alias import to_canonical, to_display
from utils.value_utils import (
    adjust_three_way_probs,
    expected_value,
    implied_probability,
    odds_complete,
    round_optional,
)

BASE_DIR = Path(__file__).resolve().parent
BET_HISTORY_PATH = BASE_DIR / "data" / "bet_history.csv"
BET_BELOW_THRESHOLD_PATH = BASE_DIR / "data" / "bet_below_threshold.csv"
BET_SHADOW_PATH = BASE_DIR / "data" / "bet_shadow.csv"
DEFAULT_STAKE = 100.0
DEFAULT_MIN_VALUE = float(os.environ.get("NHL_VALUE_MIN", "0.15"))
_MAX_ODDS_RAW = os.environ.get("NHL_MAX_ODDS")
DEFAULT_MAX_ODDS = float(_MAX_ODDS_RAW) if _MAX_ODDS_RAW else 4.0

# Uavgjort har egen, høyere terskel. Norsk Tipping holder OT/SO-oddsen praktisk
# talt fast – alle 26 slike spill i historikken lå mellom 3,80 og 3,95, median
# 3,90 – mens hjemme- og borteoddsen beveger seg med markedet. Samme EV-terskel
# betyr derfor to helt forskjellige ting: på hjemme/borte er den et markedssignal,
# på uavgjort er den bare en test av hvor høyt modellen tør å gå. Med odds 3,90
# krever EV > 0,15 at modellen sier p > 29,5 %, mot en basisrate på ~22 % – en
# påstand den ikke har vist evne til å innfri (19,2 % treff på de 26 spillene,
# 33,4 % predikert). EV > 0,30 tilsvarer p > 33,6 %, som er den styrken på
# påstanden som faktisk trengs for å ha kant. Se PROBLEMS.md funn 02.
DEFAULT_DRAW_MIN_VALUE = float(os.environ.get("NHL_DRAW_VALUE_MIN", "0.30"))
# OT/SO-spill legges inn på lik linje med hjemme/borte: ett utfall er ett utfall,
# og EV-terskelen er filteret som skal skille dem. De var tidligere skrudd av
# fordi 26 slike spill sto for -640 kr mot +675 kr på resten, og fordi
# calibrate_draw.py viser at ingen skalering av draw-proben gir dem en edge
# (best kalibrerte multiplikator: 291 av 4 436 testkamper over terskel, 23 %
# treff, ROI -10 %). Den advarselen står fortsatt; se PROBLEMS.md funn 02.
# Sett NHL_ALLOW_DRAW_BETS=0 for å ta dem ut igjen – da havner de i skyggeloggen.
ALLOW_DRAW_BETS = os.environ.get("NHL_ALLOW_DRAW_BETS", "1").strip().lower() in {"1", "true", "yes"}

# Bare grunnserien spilles (NHLs gameType 2). Elo rulles fram på nøyaktig det
# samme utvalget – update_elo_ratings.py henter med include_playoffs=False – så
# i preseason (1) og sluttspill (3) står ratingene stille mens lagene faktisk
# endrer seg. Modellen predikerer da på utdaterte features uten å vite det, og
# i sluttspillet 2026 kostet det -525 kr på 20 spill (-26 % ROI) mot +3,1 % i
# grunnserien. Sett NHL_ALLOW_ALL_GAME_TYPES=1 for å spille alt likevel.
ALLOWED_GAME_TYPES = {2}
ALLOW_ALL_GAME_TYPES = os.environ.get("NHL_ALLOW_ALL_GAME_TYPES", "").strip().lower() in {"1", "true", "yes"}
TYPE_NAMES = {1: "preseason", 2: "grunnserie", 3: "sluttspill"}

# Ingen spill før begge lagene har spilt så mange grunnseriekamper i sesongen.
# Tidlig i sesongen står Elo på fjorårets tall (regressert mot snittet), mens
# markedet allerede har priset inn sommerens overganger. På kronologisk test
# (evaluate_elo.py) slo modellen ikke engang basisratene når et av lagene hadde
# spilt under fem kamper, mot en klar gevinst senere i sesongen. 0 skrur sperren av.
MIN_GAMES_PLAYED = int(os.environ.get("NHL_MIN_GAMES_PLAYED", "5"))
# Omkjøring samme dag (odds_retry.py): bare kamper som starter før neste daglige
# kjøring og mangler i begge loggene. Uten sperren kunne en omkjøring flyttet en
# skyggerad til et ekte spill fordi oddsen krysset terskelen i løpet av dagen,
# eller låst morgendagens kamper før kveldens resultater er med i Elo.
RETRY_RUN = os.environ.get("NHL_RETRY_RUN", "").strip().lower() in {"1", "true", "yes"}
# Cron-tiden i daily-bet-update.yml.
DAILY_RUN_HOUR_UTC = 8

TEAM_ALIAS = {
    # Utah Mammoths -> fortsatt ARI i vår modell for bakoverkomp.
    "UTA": "ARI",
    "UTAH": "ARI",
}

# Notionell innsats på spill vi ikke tar, men følger (skyggeloggen).
# Samme beløp som ekte spill, så tallene er direkte sammenlignbare.
NOTIONAL_STAKE = DEFAULT_STAKE

# Odds, modellsannsynlighet, implisert sannsynlighet og EV for ALLE tre utfall.
# `odds`/`model_prob`/`implied_prob`/`value` over er fortsatt det spilte utfallet;
# disse er hele markedsbildet på spilletidspunktet, så kalibrering og EV-analyse
# kan gjøres på utfall vi ikke spilte. Navnene er de samme som
# report_service.build_value_report bruker, så det finnes bare ett navnesett.
OUTCOME_FIELDS = [
    "odds_home",
    "odds_draw",
    "odds_away",
    "model_home_win",
    "model_draw",
    "model_away_win",
    "implied_home_prob",
    "implied_draw_prob",
    "implied_away_prob",
    "value_home",
    "value_draw",
    "value_away",
]

# Oddsen rett før kampstart, hentet av record_closing_odds.py. Sammenlignet med
# oddsen vi fikk (closing line value) viser de mye raskere enn ROI om modellen
# finner priser markedet senere retter seg etter.
CLOSING_ODDS_FIELDS = ["close_odds_home", "close_odds_draw", "close_odds_away"]
CLOSING_FIELDS = [*CLOSING_ODDS_FIELDS, "close_odds_at"]

BET_FIELDS = [
    "season",
    "date",
    "event_id",
    "start_time",
    "home_abbr",
    "away_abbr",
    "selection",
    "odds",
    "model_prob",
    "implied_prob",
    "value",
    "stake",
    "status",
    "payout",
    "profit",
    "actual_outcome",
    "created_at",
    "updated_at",
    # Nye kolonner legges bakerst: gamle rader mangler dem og får tom verdi,
    # og kolonnerekkefølgen for de historiske feltene står urørt.
    *OUTCOME_FIELDS,
    *CLOSING_FIELDS,
    # Modellen som ga sannsynlighetene (A7). Tom på rader fra før kolonnen kom.
    "model",
]


def normalize_probs(*probs: Optional[float]) -> Tuple[float, ...]:
    clean = [p if p is not None else 0.0 for p in probs]
    total = sum(clean)
    if total <= 0:
        return tuple(0.0 for _ in clean)
    return tuple(p / total for p in clean)


def _parse_iso(dt: Optional[str]) -> Optional[datetime]:
    if not dt:
        return None
    try:
        return datetime.fromisoformat(dt.replace("Z", "+00:00"))
    except Exception:
        return None


def normalize_event_id(
    raw_event_id: Any,
    home_abbr: Optional[str],
    away_abbr: Optional[str],
    start_time: Optional[str],
    date_str: Optional[str] = None,
) -> str:
    """
    Sikrer stabil event_id:
      - numeric ids får fjernet .0
      - ellers faller vi tilbake til H-A-YYYY-MM-DD når mulig
    """
    raw_str = str(raw_event_id).strip() if raw_event_id is not None else ""
    if raw_str:
        try:
            as_float = float(raw_str)
            if as_float.is_integer():
                return str(int(as_float))
            # Ikke-heltallige tall-id'er er ustabile -> vi lager vår egen nedenfor
            raw_str = ""
        except Exception:
            return raw_str

    parsed_start = _parse_iso(start_time)
    date_part = (date_str or "")[:10]
    if not date_part and parsed_start:
        date_part = parsed_start.strftime("%Y-%m-%d")

    if home_abbr and away_abbr and date_part:
        return f"{home_abbr}-{away_abbr}-{date_part}"
    if home_abbr and away_abbr and start_time:
        return f"{home_abbr}-{away_abbr}-{start_time}"

    return raw_str or str(raw_event_id or "").strip()


def current_season() -> str:
    return season_of(date.today().isoformat())


def _read_csv(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    rows: List[Dict[str, Any]] = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            row: Dict[str, Any] = dict(raw)
            # Utfallsfeltene mangler på historiske rader. De skal bli None
            # (ukjent), ikke 0.0 – 0.0 ville lest som "odds/EV var null".
            for field in (*OUTCOME_FIELDS, *CLOSING_ODDS_FIELDS):
                row[field] = round_optional(row.get(field), 5)
            row["close_odds_at"] = row.get("close_odds_at") or ""
            row["model"] = row.get("model") or ""
            row["stake"] = float(row.get("stake") or 0.0)
            row["odds"] = float(row.get("odds") or 0.0)
            row["model_prob"] = float(row.get("model_prob") or 0.0)
            row["implied_prob"] = float(row.get("implied_prob") or 0.0)
            row["value"] = float(row.get("value") or 0.0)
            row["payout"] = float(row.get("payout") or 0.0)
            if not row.get("season"):
                row["season"] = season_of(row.get("date"))
            row["profit"] = float(row.get("profit") or 0.0)
            rows.append(row)
    return rows


def _write_csv(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=BET_FIELDS)
        writer.writeheader()
        for row in rows:
            formatted = {field: row.get(field, "") for field in BET_FIELDS}
            formatted["implied_prob"] = round_optional(formatted.get("implied_prob"), 5)
            formatted["value"] = round_optional(formatted.get("value"), 5)
            # Manglende utfallsfelt (gamle rader) blir None -> tom celle.
            for field in (*OUTCOME_FIELDS, *CLOSING_ODDS_FIELDS):
                formatted[field] = round_optional(formatted.get(field), 5)
            writer.writerow(formatted)


def load_history(path: Path = BET_HISTORY_PATH) -> List[Dict[str, Any]]:
    return _read_csv(path)


def save_history(rows: Sequence[Dict[str, Any]], path: Path = BET_HISTORY_PATH) -> None:
    _write_csv(path, rows)


def load_shadow(path: Path = BET_SHADOW_PATH) -> List[Dict[str, Any]]:
    """Spill vi bevisst ikke tar, men følger videre for å måle beslutningen."""
    return _read_csv(path)


def save_shadow(rows: Sequence[Dict[str, Any]], path: Path = BET_SHADOW_PATH) -> None:
    _write_csv(path, rows)


def load_below_threshold(path: Path = BET_BELOW_THRESHOLD_PATH) -> List[Dict[str, Any]]:
    return _read_csv(path)


def save_below_threshold(
    rows: Sequence[Dict[str, Any]],
    path: Path = BET_BELOW_THRESHOLD_PATH,
) -> None:
    _write_csv(path, rows)


def _flatten_scoreboard_games(scoreboard: Dict[str, Any]) -> List[Dict[str, Any]]:
    if "gamesByDate" in scoreboard and scoreboard["gamesByDate"]:
        games: List[Dict[str, Any]] = []
        for day in scoreboard["gamesByDate"]:
            games.extend(day.get("games", []))
        return games
    return scoreboard.get("games", []) or []


def _canon(abbr: Optional[str]) -> Optional[str]:
    if not abbr:
        return None
    abbr_up = str(abbr).upper()
    return TEAM_ALIAS.get(abbr_up, abbr_up)


def _date_distance(a: Optional[str], b: Optional[str]) -> int:
    """Antall døgn mellom to YYYY-MM-DD. Stort tall når en av dem ikke kan leses."""
    try:
        da = datetime.strptime(str(a)[:10], "%Y-%m-%d").date()
        db = datetime.strptime(str(b)[:10], "%Y-%m-%d").date()
    except Exception:
        return 10_000
    return abs((da - db).days)


def _find_scoreboard_game(
    game_date: str, home_abbr: str, away_abbr: str
) -> Optional[Dict[str, Any]]:
    """
    Rå kampobjekt fra scoreboardet, eller None hvis kampen ikke står der.

    Scoreboardet svarer med et vindu på ±5 dager, ikke én dag. Det er nødvendig –
    vår dato er norsk, NHLs er nordamerikansk, så en kamp kl. 01:00 hos oss står
    på gårsdagen hos dem – men det betyr også at flere kamper mellom de samme
    lagene kan ligge i svaret. Vi tar den nærmeste i tid, ikke den første i
    lista: en sluttspillåpning mot et lag man møtte i grunnserien uka før ville
    ellers blitt lest som grunnseriekamp, og spilt.
    """
    try:
        sb = get_scoreboard(game_date)
    except Exception:
        return None

    target_home = _canon(home_abbr)
    target_away = _canon(away_abbr)
    treff = []
    for game in _flatten_scoreboard_games(sb):
        if _canon(game.get("homeTeam", {}).get("abbrev")) != target_home:
            continue
        if _canon(game.get("awayTeam", {}).get("abbrev")) != target_away:
            continue
        treff.append(game)

    if not treff:
        return None
    return min(treff, key=lambda g: _date_distance(g.get("gameDate"), game_date))


def _game_type_from_id(game_id: Any) -> Optional[int]:
    """
    NHL-kampid er SSSSTTNNNN, der TT er kamptypen (02 grunnserie, 03 sluttspill).
    Reserve for de tilfellene scoreboardet ikke tar med `gameType`-feltet.
    """
    raw = str(game_id or "").strip()
    if len(raw) == 10 and raw.isdigit():
        return int(raw[4:6])
    return None


def lookup_game_type(game_date: str, home_abbr: str, away_abbr: str) -> Optional[int]:
    """NHLs gameType: 1 preseason, 2 grunnserie, 3 sluttspill. None = ukjent."""
    game = _find_scoreboard_game(game_date, home_abbr, away_abbr)
    if game is None:
        return None
    game_type = game.get("gameType")
    if game_type is None:
        game_type = _game_type_from_id(game.get("id"))
    try:
        return int(game_type)
    except (TypeError, ValueError):
        return None


def is_bettable_game_type(
    game_date: Optional[str], home_abbr: Optional[str], away_abbr: Optional[str]
) -> bool:
    """
    Om kampen er av en type vi spiller. Se ALLOWED_GAME_TYPES.

    Vet vi det ikke, spiller vi ikke. Det finnes ingen kalendergrense å gjette
    på: preseason 2025-26 gikk til 4. oktober mens grunnserien startet 7., og
    2026-27 starter allerede 29. september. Ethvert månedsskille ville sluppet
    gjennom preseason noen år og stengt grunnserie andre.

    Å feile lukket koster nesten ingenting: `get_json` retryer tre ganger, og er
    NHL-APIet nede for alvor, feiler feature-byggingen uansett – da finnes det
    ingen kandidater å ta stilling til. Prisen er en kamp vi lar ligge, mot
    alternativet: å spille sluttspill fordi APIet var stille.
    """
    if ALLOW_ALL_GAME_TYPES:
        return True
    if not game_date or not home_abbr or not away_abbr:
        return False
    return lookup_game_type(game_date, home_abbr, away_abbr) in ALLOWED_GAME_TYPES


def games_played_before(entry: Dict[str, Any]) -> Optional[Tuple[int, int]]:
    """
    (hjemmelag, bortelag): grunnseriekamper spilt i sesongen før kampen.
    None hvis NHL-APIet ikke svarer.
    """
    game_date = local_game_date(entry.get("start_time")) or entry.get("date")
    home, away = entry.get("home_abbr"), entry.get("away_abbr")
    if not game_date or not home or not away:
        return None
    try:
        return (
            regular_season_games_played(to_display(to_canonical(home)), game_date),
            regular_season_games_played(to_display(to_canonical(away)), game_date),
        )
    except Exception as exc:  # pragma: no cover - nettverksfeil
        print(f"  [WARN] fant ikke antall kamper for {home}-{away}: {exc}")
        return None


def has_enough_games(entry: Dict[str, Any]) -> bool:
    """
    Om begge lagene har spilt minst MIN_GAMES_PLAYED grunnseriekamper denne
    sesongen. Vet vi det ikke, spiller vi ikke – samme prinsipp som kamptypen.
    """
    if MIN_GAMES_PLAYED <= 0:
        return True
    played = games_played_before(entry)
    return played is not None and min(played) >= MIN_GAMES_PLAYED


def _lookup_result(game_date: str, home_abbr: str, away_abbr: str) -> Optional[Dict[str, Any]]:
    target_home = _canon(home_abbr)
    target_away = _canon(away_abbr)

    sb = get_scoreboard(game_date)
    for game in _flatten_scoreboard_games(sb):
        home = _canon(game.get("homeTeam", {}).get("abbrev"))
        away = _canon(game.get("awayTeam", {}).get("abbrev"))
        if home != target_home or away != target_away:
            continue

        state = (game.get("gameState") or "").upper()
        if state not in {"OFF", "FINAL"}:
            return {"finished": False}

        home_goals = game.get("homeTeam", {}).get("score")
        away_goals = game.get("awayTeam", {}).get("score")
        if home_goals is None or away_goals is None:
            return {"finished": False}

        outcome_info = game.get("gameOutcome") or {}
        last_period_type = str(outcome_info.get("lastPeriodType") or "").upper()
        period_info = game.get("periodDescriptor") or {}
        period_type = str(period_info.get("periodType") or "").upper()
        period_number = game.get("period")
        ot_in_use = bool(game.get("otInUse"))
        so_in_use = bool(game.get("shootoutInUse"))

        ended_in_extra = (
            last_period_type in {"OT", "SO"}
            or period_type in {"OT", "SO"}
            or ot_in_use
            or so_in_use
            or (isinstance(period_number, int) and period_number > 3)
        )

        if ended_in_extra:
            outcome = "draw"  # 3-veis marked: uavgjort ved full tid selv om OT/SO avgjør vinner
        elif home_goals > away_goals:
            outcome = "home"
        elif away_goals > home_goals:
            outcome = "away"
        else:
            outcome = "draw"

        return {
            "finished": True,
            "outcome": outcome,
            "home_goals": home_goals,
            "away_goals": away_goals,
        }
    return None


def _choose_best_per_day(
    games: Sequence[Dict[str, Any]],
    min_value: float = 0.0,
    max_odds: Optional[float] = None,
) -> List[Dict[str, Any]]:
    best: Dict[str, Dict[str, Any]] = {}
    for g in games:
        if not odds_complete(
            g.get("odds_home"),
            g.get("odds_draw"),
            g.get("odds_away"),
        ):
            continue
        delta = g.get("best_value_delta")
        if delta is None or delta <= min_value:
            continue
        if max_odds is not None:
            selection = g.get("best_value") or g.get("selection")
            selection_key = str(selection).lower() if selection else ""
            odds_lookup = {
                "home": g.get("odds_home"),
                "draw": g.get("odds_draw"),
                "away": g.get("odds_away"),
            }
            try:
                odds = float(odds_lookup.get(selection_key))
            except (TypeError, ValueError):
                odds = None
            if odds is None or odds >= max_odds:
                continue
        date_key = g.get("date") or g.get("start_time", "")[:10]
        if not date_key:
            continue

        existing = best.get(date_key)
        if existing is None or (delta > existing.get("best_value_delta", -1)):
            best[date_key] = g
    return list(best.values())


def _build_value_report(days: int = 1) -> List[Dict[str, Any]]:
    """
    Lager et value-report tilsvarende /value-report endepunktet.
    Returnerer liste med dicts for enkel serialisering.
    """
    model = load_model()
    games = get_nhl_matches_range(days)
    report: List[Dict[str, Any]] = []

    for game in games:
        home_abbr = game.get("home_abbr")
        away_abbr = game.get("away_abbr")
        if not home_abbr or not away_abbr:
            continue

        feature_row = build_live_features(
            away_abbr,
            home_abbr,
            game_date=local_game_date(game.get("startTime")),
        )
        probs = model.predict_proba(feature_row)[0]
        class_prob_map = dict(zip(model.classes_, probs))

        home_prob, draw_prob, away_prob = normalize_probs(
            float(class_prob_map.get(0, 0.0)),
            float(class_prob_map.get(1, 0.0)),
            float(class_prob_map.get(2, 0.0)),
        )
        home_prob, draw_prob, away_prob = adjust_three_way_probs(
            home_prob,
            draw_prob,
            away_prob,
        )

        raw_imp_home = implied_probability(game.get("odds_home"))
        raw_imp_draw = implied_probability(game.get("odds_draw"))
        raw_imp_away = implied_probability(game.get("odds_away"))

        odds_home = game.get("odds_home")
        odds_draw = game.get("odds_draw")
        odds_away = game.get("odds_away")

        best_value = None
        best_value_delta = None
        odds_ok = odds_complete(odds_home, odds_draw, odds_away)
        value_home = expected_value(home_prob, odds_home) if odds_ok else None
        value_draw = expected_value(draw_prob, odds_draw) if odds_ok else None
        value_away = expected_value(away_prob, odds_away) if odds_ok else None

        available = {
            "home": value_home,
            "draw": value_draw,
            "away": value_away,
        }
        available = {k: v for k, v in available.items() if v is not None}

        if available and odds_ok:
            best_value, best_value_delta = max(available.items(), key=lambda kv: kv[1])

        raw_start = game.get("startTime") or ""
        start_dt = _parse_iso(raw_start)
        date_str = start_dt.strftime("%Y-%m-%d") if start_dt else ""

        event_id = normalize_event_id(
            game.get("eventId"),
            home_abbr,
            away_abbr,
            raw_start,
            date_str,
        )

        report.append({
            "event_id": event_id,
            "date": date_str,
            "start_time": start_dt.isoformat() if start_dt else raw_start,
            "home": game.get("home"),
            "away": game.get("away"),
            "home_abbr": home_abbr,
            "away_abbr": away_abbr,
            "model": getattr(model, "code", ""),
            "odds_home": odds_home,
            "odds_draw": odds_draw,
            "odds_away": odds_away,
            "model_home_win": round(home_prob, 3),
            "model_draw": round(draw_prob, 3),
            "model_away_win": round(away_prob, 3),
            "implied_home_prob": round_optional(raw_imp_home, 5),
            "implied_draw_prob": round_optional(raw_imp_draw, 5),
            "implied_away_prob": round_optional(raw_imp_away, 5),
            "value_home": round_optional(value_home, 5),
            "value_draw": round_optional(value_draw, 5),
            "value_away": round_optional(value_away, 5),
            "best_value": best_value,
            "best_value_delta": best_value_delta,
            "odds_complete": odds_ok,
        })

    return report


def _build_bet_entry(
    game: Dict[str, Any], stake: float, selection: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    selection = selection or game.get("best_value") or game.get("selection")
    if not selection:
        return None

    raw_start = game.get("start_time") or ""
    start_dt = _parse_iso(raw_start)
    start_time = start_dt.isoformat() if start_dt else (raw_start if isinstance(raw_start, str) else "")

    date_str = game.get("date") or ""
    if not date_str and start_dt:
        date_str = start_dt.strftime("%Y-%m-%d")
    elif not date_str and isinstance(raw_start, str) and len(raw_start) >= 10:
        date_str = raw_start[:10]

    home_abbr = (game.get("home_abbr") or game.get("home") or "") or None
    away_abbr = (game.get("away_abbr") or game.get("away") or "") or None
    if isinstance(home_abbr, str) and home_abbr:
        home_abbr = home_abbr.upper()
    if isinstance(away_abbr, str) and away_abbr:
        away_abbr = away_abbr.upper()

    event_id = normalize_event_id(game.get("event_id"), home_abbr, away_abbr, start_time, date_str)
    season = season_of(date_str)

    odds_lookup = {
        "home": game.get("odds_home"),
        "draw": game.get("odds_draw"),
        "away": game.get("odds_away"),
    }
    model_lookup = {
        "home": game.get("model_home_win"),
        "draw": game.get("model_draw"),
        "away": game.get("model_away_win"),
    }
    implied_lookup = {
        "home": game.get("implied_home_prob"),
        "draw": game.get("implied_draw_prob"),
        "away": game.get("implied_away_prob"),
    }
    value_lookup = {
        "home": game.get("value_home"),
        "draw": game.get("value_draw"),
        "away": game.get("value_away"),
    }

    odds = odds_lookup.get(selection)
    if odds is None:
        return None

    now_iso = datetime.utcnow().isoformat()
    return {
        "season": season,
        "date": date_str,
        "event_id": event_id,
        "start_time": start_time,
        "home_abbr": home_abbr,
        "away_abbr": away_abbr,
        "selection": selection,
        "odds": float(odds),
        "model_prob": float(model_lookup.get(selection) or 0.0),
        "implied_prob": float(round_optional(implied_lookup.get(selection), 5) or 0.0),
        "value": float(round_optional(value_lookup.get(selection), 5) or 0.0),
        "stake": float(stake),
        "status": "pending",
        "payout": 0.0,
        "profit": 0.0,
        "actual_outcome": "",
        "created_at": now_iso,
        "updated_at": now_iso,
        # Hele markedsbildet, ikke bare det spilte utfallet (PROBLEMS.md funn 02).
        "odds_home": round_optional(odds_lookup.get("home"), 5),
        "odds_draw": round_optional(odds_lookup.get("draw"), 5),
        "odds_away": round_optional(odds_lookup.get("away"), 5),
        "model_home_win": round_optional(model_lookup.get("home"), 5),
        "model_draw": round_optional(model_lookup.get("draw"), 5),
        "model_away_win": round_optional(model_lookup.get("away"), 5),
        "implied_home_prob": round_optional(implied_lookup.get("home"), 5),
        "implied_draw_prob": round_optional(implied_lookup.get("draw"), 5),
        "implied_away_prob": round_optional(implied_lookup.get("away"), 5),
        "value_home": round_optional(value_lookup.get("home"), 5),
        "value_draw": round_optional(value_lookup.get("draw"), 5),
        "value_away": round_optional(value_lookup.get("away"), 5),
        # Fylles av record_closing_odds.py rett før kampstart.
        **{field: None for field in CLOSING_ODDS_FIELDS},
        "close_odds_at": "",
        # Rapporter sendt inn fra frontend (API-modus) er alltid regnet av modellen i bruk.
        "model": game.get("model") or PRODUCTION,
    }


def min_value_for(
    selection: Optional[str],
    min_value: float = DEFAULT_MIN_VALUE,
    draw_min_value: Optional[float] = None,
) -> float:
    """EV-terskelen som gjelder for ett utfall. Uavgjort har sin egen."""
    if str(selection).lower() != "draw":
        return min_value
    return DEFAULT_DRAW_MIN_VALUE if draw_min_value is None else draw_min_value


def _qualifying_selection(
    game: Dict[str, Any],
    min_value: float,
    draw_min_value: Optional[float],
    max_odds: Optional[float],
) -> Optional[str]:
    """
    Utfallet vi spiller på: det med høyest EV blant dem som klarer sin *egen*
    terskel. None hvis ingen gjør det.

    Vi kan ikke bare se på `best_value`. Har uavgjort høyest EV, men ikke høyt
    nok til sin strengere terskel, ville et fullgodt hjemmespill i samme kamp
    blitt kastet sammen med det. Hvert utfall vurderes derfor for seg.
    """
    odds_lookup = {
        "home": game.get("odds_home"),
        "draw": game.get("odds_draw"),
        "away": game.get("odds_away"),
    }
    value_lookup = {
        "home": game.get("value_home"),
        "draw": game.get("value_draw"),
        "away": game.get("value_away"),
    }

    qualifying = []
    for selection, value in value_lookup.items():
        if value is None:
            continue
        if selection == "draw" and not ALLOW_DRAW_BETS:
            continue
        if float(value) <= min_value_for(selection, min_value, draw_min_value):
            continue
        odds = odds_lookup.get(selection)
        if odds is None:
            continue
        if max_odds is not None and float(odds) >= max_odds:
            continue
        qualifying.append((float(value), selection))

    if not qualifying:
        return None
    return max(qualifying)[1]


def _build_candidate_entry(game: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Spill vi ikke tar. De føres med notionell innsats og vanlig "pending"-status
    slik at settle_pending_bets avregner dem – da kan vi svare på om terskelene
    ligger riktig. De havner i skyggeloggen og teller aldri med i porteføljen.
    """
    entry = _build_bet_entry(game, NOTIONAL_STAKE)
    if not entry:
        return None
    return entry


def settle_pending_bets(
    history: List[Dict[str, Any]], errors: Optional[List[str]] = None
) -> int:
    """
    Oppdaterer resultater for alle bets som har gått ferdig.
    Returnerer antall oppdaterte rader.

    Et oppslag som feiler (429, brudd) velter ikke kjøringen: raden blir stående
    som pending og prøves igjen neste gang. Datoen hoppes over resten av
    kjøringen, så vi ikke hamrer på et API som allerede sier stopp. Feilene
    legges i `errors` når listen er gitt.
    """
    today = date.today()
    updated = 0
    failed_dates = set()

    for row in history:
        if row.get("status") != "pending":
            continue

        game_date_str = row.get("date")
        try:
            game_date = datetime.strptime(game_date_str, "%Y-%m-%d").date()
        except Exception:
            continue

        if game_date > today:
            continue  # kamp ikke spilt ennå
        if game_date_str in failed_dates:
            continue

        try:
            res = _lookup_result(game_date_str, row.get("home_abbr"), row.get("away_abbr"))
        except Exception as exc:
            failed_dates.add(game_date_str)
            message = f"fant ikke resultatene for {game_date_str}: {exc}"
            print(f"  [WARN] {message}")
            if errors is not None:
                errors.append(message)
            continue
        if not res or not res.get("finished"):
            continue

        outcome = res.get("outcome")
        row["actual_outcome"] = outcome

        won = outcome == row.get("selection")
        if won:
            row["payout"] = round(row["stake"] * row["odds"], 2)
            row["profit"] = round(row["payout"] - row["stake"], 2)
            row["status"] = "won"
        else:
            row["payout"] = 0.0
            row["profit"] = -row["stake"]
            row["status"] = "lost"

        row["updated_at"] = datetime.utcnow().isoformat()
        updated += 1

    return updated


def record_closing_odds(
    rows: List[Dict[str, Any]],
    games: Sequence[Dict[str, Any]],
    now: datetime,
    window_hours: float = 3.0,
) -> int:
    """
    Fører oddsen fra `games` (Norsk Tipping, samme form som
    get_nhl_matches_range) inn som sluttodds på åpne rader som starter innen
    `window_hours`. Kjøres flere ganger før kampstart, overskrives verdien –
    siste kjøring før start er den som står. Returnerer antall rader oppdatert.
    """
    by_event: Dict[str, Dict[str, Any]] = {}
    for g in games:
        if not odds_complete(g.get("odds_home"), g.get("odds_draw"), g.get("odds_away")):
            continue
        start = _parse_iso(g.get("startTime"))
        date_str = start.strftime("%Y-%m-%d") if start else ""
        key = normalize_event_id(
            g.get("eventId"), g.get("home_abbr"), g.get("away_abbr"), g.get("startTime"), date_str
        )
        by_event[key] = g

    updated = 0
    for row in rows:
        if row.get("status") != "pending":
            continue
        start = _parse_iso(row.get("start_time"))
        if start is None or start.tzinfo is None:
            continue
        hours_left = (start - now).total_seconds() / 3600
        if not 0 < hours_left <= window_hours:
            continue
        game = next((by_event[k] for k in _event_keys(row) if k in by_event), None)
        if game is None:
            continue
        for outcome in ("home", "draw", "away"):
            row[f"close_odds_{outcome}"] = round_optional(game.get(f"odds_{outcome}"), 5)
        row["close_odds_at"] = now.isoformat()
        updated += 1
    return updated


def closing_line_value(row: Dict[str, Any]) -> Optional[float]:
    """
    Oddsen vi fikk delt på sluttoddsen, minus 1. Positivt betyr at markedet
    flyttet seg i vår retning etter at spillet ble lagt inn.
    """
    selection = str(row.get("selection") or "").lower()
    close = row.get(f"close_odds_{selection}")
    try:
        odds, close = float(row.get("odds") or 0), float(close)
    except (TypeError, ValueError):
        return None
    if odds <= 0 or close <= 0:
        return None
    return odds / close - 1.0


def next_daily_run(now: datetime) -> datetime:
    """Neste planlagte daglige kjøring, strengt etter `now`."""
    now = now.astimezone(timezone.utc)
    run = now.replace(hour=DAILY_RUN_HOUR_UTC, minute=0, second=0, microsecond=0)
    return run if run > now else run + timedelta(days=1)


def within_retry_window(start: datetime, now: datetime) -> bool:
    """Om kampen starter før neste daglige kjøring kan ta den."""
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    return now < start < next_daily_run(now)


def _event_keys(row: Dict[str, Any]) -> set:
    """
    Nøklene én kamp kan gjenkjennes på. Både den rå event_id-en og den
    normaliserte, siden eldre rader ble skrevet før normaliseringen fantes.

    Utfallet er bevisst ikke med: én kamp gir én kandidat, og den hører hjemme
    i én av loggene – ikke i porteføljen på hjemmeseier og samtidig i
    skyggeloggen på uavgjort.
    """
    raw_event_id = row.get("event_id")
    norm_event_id = normalize_event_id(
        raw_event_id,
        row.get("home_abbr"),
        row.get("away_abbr"),
        row.get("start_time"),
        row.get("date"),
    )
    return {str(raw_event_id), str(norm_event_id)}


def _existing_events(rows: Sequence[Dict[str, Any]]) -> set:
    events = set()
    for row in rows:
        events |= _event_keys(row)
    return events


def record_new_bets(
    history: List[Dict[str, Any]],
    days_ahead: int = 1,
    stake_per_bet: float = DEFAULT_STAKE,
    min_value: float = DEFAULT_MIN_VALUE,
    max_odds: Optional[float] = DEFAULT_MAX_ODDS,
    prefetched_report: Optional[List[Dict[str, Any]]] = None,
    take_all_prefetched: bool = True,
    shadow: Optional[List[Dict[str, Any]]] = None,
    draw_min_value: Optional[float] = None,
    retry_run: bool = RETRY_RUN,
) -> Tuple[int, int]:
    """
    Klassifiserer dagens kamper i to logger.

    For hver kamp med komplette odds vurderes alle tre utfall mot sin egen
    EV-terskel (uavgjort har en høyere, se DEFAULT_DRAW_MIN_VALUE) og mot
    `max_odds`. Klarer ett eller flere det, spilles det beste av dem og raden
    havner i `history`. Klarer ingen det, føres utfallet med høyest EV i
    `shadow` med samme innsats og felter – da avregnes det som et ekte spill,
    og «var terskelen riktig plassert?» blir et spørsmål med tall bak.

    Kamptyper vi ikke spiller (sluttspill, preseason) hoppes helt over: de
    havner ikke i skyggeloggen heller, fordi det ikke er terskelen som
    diskvalifiserer dem, men at modellen mangler ferske Elo-ratings der.
    Det samme gjelder kamper der et av lagene har spilt færre enn
    MIN_GAMES_PLAYED grunnseriekamper i sesongen.

    Med `retry_run` (omkjøring samme dag) tas bare kamper som starter før neste
    daglige kjøring og ikke står i noen av loggene. Låste rader røres ikke.

    Returnerer (antall ekte spill, antall skyggespill).
    """
    report = prefetched_report if prefetched_report is not None else _build_value_report(days_ahead)
    if take_all_prefetched:
        candidates = [
            g
            for g in report
            if g.get("best_value_delta") is not None
            and odds_complete(
                g.get("odds_home"),
                g.get("odds_draw"),
                g.get("odds_away"),
            )
        ]
    else:
        # Terskelen settes ikke her: klassifiseringen under skal se også de
        # kampene som ryker på EV eller odds, ellers blir skyggeloggen tom.
        candidates = _choose_best_per_day(report, min_value=float("-inf"), max_odds=None)

    history_events = _existing_events(history)
    shadow_events = _existing_events(shadow) if shadow is not None else set()
    created = 0
    shadowed = 0

    for game in candidates:
        # None = ingen utfall klarte sin terskel. Da skygges kampen på det
        # utfallet modellen likte best, så vi måler beslutningen vi tok.
        selection = _qualifying_selection(game, min_value, draw_min_value, max_odds)
        entry = _build_bet_entry(game, stake_per_bet, selection=selection)
        if not entry:
            continue

        if not is_bettable_game_type(
            entry.get("date"), entry.get("home_abbr"), entry.get("away_abbr")
        ):
            # Sier fra hvilke kamper som falt ut, og hvorfor. Uten linja ville
            # et stille NHL-API sett ut som en dag uten value-bets.
            game_type = lookup_game_type(
                entry.get("date"), entry.get("home_abbr"), entry.get("away_abbr")
            )
            grunn = TYPE_NAMES.get(game_type, "ukjent kamptype (ikke funnet hos NHL)")
            print(
                f"  [hopper over] {entry.get('date')} "
                f"{entry.get('home_abbr')}-{entry.get('away_abbr')}: {grunn}"
            )
            continue

        if not has_enough_games(entry):
            print(
                f"  [hopper over] {entry.get('date')} "
                f"{entry.get('home_abbr')}-{entry.get('away_abbr')}: tidlig i sesongen "
                f"(krever {MIN_GAMES_PLAYED} spilte grunnseriekamper per lag)"
            )
            continue

        events = _event_keys(entry)

        if retry_run:
            start = _parse_iso(entry.get("start_time"))
            if events & (history_events | shadow_events) or start is None:
                continue
            if not within_retry_window(start, datetime.now(timezone.utc)):
                continue

        if selection is None:
            if shadow is not None and not (events & (shadow_events | history_events)):
                shadow.append(entry)
                shadow_events |= events
                shadowed += 1
            continue

        if events & history_events:
            continue

        # Oddsen kan ha krysset terskelen siden forrige kjøring – eller et annet
        # utfall i samme kamp kan ha gjort det. Da tar vi spillet på ekte, og
        # skyggeraden skal bort, ellers telles kampen i begge loggene.
        if shadow is not None and events & shadow_events:
            removed = [
                r for r in shadow
                if (_event_keys(r) & events) and r.get("status") == "pending"
            ]
            if removed:
                shadow[:] = [r for r in shadow if r not in removed]
                shadow_events -= events
                shadow_events |= _existing_events(shadow)
                shadowed = max(0, shadowed - len(removed))
            else:
                # Skyggeraden er allerede avregnet; kampen er spilt. Ikke rør.
                continue

        history.append(entry)
        history_events |= events
        created += 1

    return created, shadowed


def update_daily_bets(
    history_path: Path = BET_HISTORY_PATH,
    below_threshold_path: Path = BET_BELOW_THRESHOLD_PATH,
    shadow_path: Path = BET_SHADOW_PATH,
    days_ahead: int = 3,
    stake_per_bet: float = DEFAULT_STAKE,
    min_value: float = DEFAULT_MIN_VALUE,
    max_odds: Optional[float] = DEFAULT_MAX_ODDS,
    prefetched_report: Optional[List[Dict[str, Any]]] = None,
    take_all_prefetched: bool = True,
    draw_min_value: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Hovedinngangen som kan kjøres i cron/GitHub Actions.
    take_all_prefetched=True legger til alle kamper over min_value (samme som API/frontend).

    `below_threshold_path` leses fortsatt, men skrives ikke: skyggeloggen dekker
    nå både «under EV-terskel» og «odds for høye», og fila står som arkiv over
    radene som ble ført før sammenslåingen.
    """
    history = load_history(history_path)
    shadow = load_shadow(shadow_path)
    settle_errors: List[str] = []
    settled = settle_pending_bets(history, settle_errors)
    # Skyggespillene avregnes med samme logikk, så tallene er sammenlignbare.
    shadow_settled = settle_pending_bets(shadow, settle_errors)
    report = prefetched_report if prefetched_report is not None else _build_value_report(days_ahead)
    created, shadowed = record_new_bets(
        history,
        days_ahead=days_ahead,
        stake_per_bet=stake_per_bet,
        min_value=min_value,
        max_odds=max_odds,
        prefetched_report=report,
        take_all_prefetched=take_all_prefetched,
        shadow=shadow,
        draw_min_value=draw_min_value,
    )
    below_created = 0
    below_threshold = load_below_threshold(below_threshold_path)
    save_history(history, history_path)
    save_shadow(shadow, shadow_path)
    portfolio = build_portfolio_payload(history)

    return {
        "created": created,
        "below_threshold_created": below_created,
        "shadow_created": shadowed,
        "settled": settled,
        "shadow_settled": shadow_settled,
        "settle_errors": settle_errors,
        "history": history,
        "below_threshold": below_threshold,
        "shadow": shadow,
        "portfolio": portfolio,
        "shadow_portfolio": build_portfolio_payload(shadow),
    }


def _group_by_date(history: Sequence[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for row in history:
        grouped.setdefault(row.get("date", ""), []).append(row)
    return grouped


def available_seasons(history: Sequence[Dict[str, Any]]) -> List[str]:
    """Sesonger som faktisk har spill, eldste først."""
    return sorted({row.get("season") or season_of(row.get("date")) for row in history} - {""})


def resolve_season(history: Sequence[Dict[str, Any]], season: Optional[str] = None) -> Optional[str]:
    """
    Hvilken sesong som skal vises. Uten eksplisitt valg brukes nyeste sesong som
    har spill – ellers ville sida stått tom hele sommeren, før første kamp i
    den nye sesongen er spilt.
    """
    if season:
        return season
    seasons = available_seasons(history)
    return seasons[-1] if seasons else None


def filter_season(
    history: Sequence[Dict[str, Any]], season: Optional[str]
) -> List[Dict[str, Any]]:
    if not season:
        return list(history)
    return [
        row for row in history
        if (row.get("season") or season_of(row.get("date"))) == season
    ]


def build_portfolio_payload(
    history: Sequence[Dict[str, Any]],
    season: Optional[str] = None,
    all_seasons: bool = False,
) -> Dict[str, Any]:
    """
    Lager time series med realisert resultat og åpen innsats til bruk i graf.
    Verdier som øker kun når gevinster realiseres (stake telles ikke som påfyll).
    "Invested" per dag = innsats lagt inn den dagen (ikke kumulert).
    Profit vises basert på kampens dato (date), ikke avregningstidspunkt (updated_at).
    """
    seasons = available_seasons(history)
    selected_season = None if all_seasons else resolve_season(history, season)
    all_history = list(history)
    history = filter_season(history, selected_season)

    grouped = _group_by_date(history)

    all_dates = sorted({d for d in grouped.keys() if d})

    running_profit = 0.0  # realisert resultat (payout - stake)
    cumulative_payout = 0.0
    series: List[Dict[str, Any]] = []

    for d in all_dates:
        day_bets = grouped.get(d, [])
        day_stake = sum(b.get("stake", 0.0) for b in day_bets)
        
        # Beregn profit basert på kampens dato (date), ikke updated_at
        day_settled_bets = [b for b in day_bets if b.get("status") != "pending"]
        day_payout = sum(b.get("payout", 0.0) for b in day_settled_bets)
        day_profit = sum(b.get("profit", 0.0) for b in day_settled_bets)
        day_won_count = sum(1 for b in day_settled_bets if b.get("status") == "won")
        day_settled_count = len(day_settled_bets)

        running_profit += day_profit
        cumulative_payout += day_payout

        open_stake = sum(
            b.get("stake", 0.0)
            for b in history
            if b.get("status") == "pending" and (b.get("date") or "") <= d
        )
        open_bets_count = sum(
            1
            for b in history
            if b.get("status") == "pending" and (b.get("date") or "") <= d
        )

        series.append({
            "date": d,
            # "invested" = innsats den dagen (ikke kumulert)
            "invested": round(day_stake, 2),
            # value = realisert resultat (stake legges ikke til), flatt til avregning
            "value": round(running_profit, 2),
            "settled_return": round(cumulative_payout, 2),
            "open_stake": round(open_stake, 2),
            # Antall spill den dagen (for visning i grafen)
            "bets_placed": len(day_bets),
            "bets_won": day_won_count,
            "bets_settled": day_settled_count,
            "open_bets": open_bets_count,
        })

    pending_count = sum(1 for b in history if b.get("status") == "pending")
    total_staked = sum(b.get("stake", 0.0) for b in history)
    settled_return_total = sum(
        b.get("payout", 0.0) for b in history if b.get("status") != "pending"
    )
    open_stake_now = series[-1]["open_stake"] if series else 0.0
    profit_now = series[-1]["value"] if series else 0.0  # realisert resultat
    roi = (profit_now / total_staked) if total_staked else 0.0
    won_count = sum(1 for b in history if b.get("status") == "won")
    settled_count = len(history) - pending_count
    win_rate = (won_count / settled_count) if settled_count else 0.0

    all_time_profit = sum(
        b.get("profit", 0.0) for b in all_history if b.get("status") != "pending"
    )

    return {
        "season": selected_season,
        "seasons": seasons,
        "all_time": {
            "total_bets": len(all_history),
            "profit": round(all_time_profit, 2),
        },
        "timeseries": series,
        "summary": {
            "total_bets": len(history),
            "open_bets": pending_count,
            "total_staked": round(total_staked, 2),
            "settled_return": round(settled_return_total, 2),
            "current_value": round(profit_now, 2) if series else 0.0,
            "open_stake": round(open_stake_now, 2),
            "profit": round(profit_now, 2),
            "roi": round(roi, 3),
            "win_rate": round(win_rate, 3),
        },
        "bets": history,
    }


if __name__ == "__main__":
    result = update_daily_bets()
    print(
        f"Oppdatert: {result['created']} nye bets, {result['settled']} avregnet. "
        f"Skygge (under terskel / for høye odds): {result['shadow_created']} nye, "
        f"{result['shadow_settled']} avregnet, "
        f"resultat {result['shadow_portfolio']['summary']['profit']:+.0f} kr."
    )
    print("Siste status:")
    for ts in result["portfolio"]["timeseries"][-3:]:
        print(ts)
    # Annotasjon i Actions: jobben går videre, men stillheten skal synes.
    for message in result["settle_errors"]:
        print(f"::warning::Avregning utsatt, prøves igjen neste kjøring – {message}")
