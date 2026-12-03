#!/usr/bin/env python3
"""
Eksporterer alt frontend trenger som statiske JSON-filer.

Frontend (Next.js) bygges som en statisk side på Vercel og har derfor ikke et
levende API å snakke med. Denne jobben kjører i den daglige GitHub Actions-
workflowen og legger ferdig beregnet data i `nhl-frontend/public/data/`:

  teams.json         - lagene som kan velges i matchup-panelet
  value-report.json  - dagens/kommende kamper med modellodds og EV
  portfolio.json     - porteføljens tidsserie, sammendrag og bets (inneværende sesong)
  portfolio-all.json - samme, for alle sesonger (analysen i lib/analysis.ts ser hele historikken)
  matchups.json      - forhåndsberegnet prediksjon for alle lagkombinasjoner
  elo.json           - Elo-ratings for de 32 aktive lagene (visningsforkortelser)
  predictions.json   - prognoseloggen for sesongen: hver kamp med modellens lag,
                       Norsk Tippings lag og vinneren, M1s tall ved siden av,
                       kommende kamper med regnestykke, og ratingene bak A7
  accuracy.json      - treffsikkerhet på vinner: modell, Norsk Tipping og
                       hjemmelaget på de samme kampene, modellbyttene og
                       tallene for hver modell
  shadow.json        - skyggeloggen (kampene som røk på EV-terskelen eller oddstaket)
  meta.json          - når dataen ble generert, hvilke filer som finnes og
                       pipelinens EV-/odds-terskler

Hver seksjon skrives uavhengig: feiler én av dem (f.eks. fordi NHL-APIet er
nede), beholdes forrige versjon av den fila og resten oppdateres som normalt.

Kjøres fra repo-roten (`python NHL/export_site_data.py`) eller fra NHL-mappa.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pandas as pd

import accuracy
import predictions_log
from bet_tracker import (
    ALLOW_DRAW_BETS,
    DEFAULT_DRAW_MIN_VALUE,
    DEFAULT_MAX_ODDS,
    DEFAULT_MIN_VALUE,
    build_portfolio_payload,
    load_history,
    load_shadow,
)
from live.live_feature_builder import build_live_features
from live.nhl_results import CURRENT_TEAMS
from report_service import (
    PREDICT_GAMES_NEEDED,
    build_team_summary,
    build_value_report,
    get_team_games,
    list_teams,
    predict_rows,
)
from utils import a7
from utils.elo import season_id
from utils.frozen_model import load_model
from utils.team_alias import to_canonical, to_display

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent
DEFAULT_OUTPUT_DIR = REPO_ROOT / "nhl-frontend" / "public" / "data"
ELO_RATINGS_PATH = BASE_DIR / "models" / "elo_ratings.json"

# Antall dager frem i tid value-boardet viser (frontend bruker samme horisont).
DEFAULT_DAYS_AHEAD = 3

# NHL har 32 aktive lag. Får vi data for langt færre, er NHL-APIet ustabilt –
# da er forrige eksport bedre enn en halv lagliste.
MIN_TEAMS_FOR_EXPORT = 24


def _output_dir() -> Path:
    configured = os.environ.get("NHL_EXPORT_DIR")
    return Path(configured).expanduser().resolve() if configured else DEFAULT_OUTPUT_DIR


def _days_ahead() -> int:
    raw = os.environ.get("NHL_EXPORT_DAYS", "")
    try:
        return max(0, min(int(raw), 10))
    except ValueError:
        return DEFAULT_DAYS_AHEAD


def write_json(path: Path, payload: Any, compact: bool = False) -> None:
    """Skriver JSON til disk. `compact` brukes for de største filene."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        if compact:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def build_matchups(teams: List[Dict[str, str]]) -> Dict[str, Any]:
    """
    Forhåndsberegner prediksjon for alle lagkombinasjoner (hjemme/borte).

    Kampdataen hentes én gang per lag fra NHL-APIet, og alle feature-radene
    sendes gjennom modellen i ett kall.
    """
    memo: Dict[str, Optional[List[Dict]]] = {}
    team_games: Dict[str, List[Dict]] = {}
    team_summaries: Dict[str, Dict[str, Any]] = {}

    for team in teams:
        abbr = team["abbreviation"]
        games = get_team_games(abbr, limit=PREDICT_GAMES_NEEDED, memo=memo)
        if not games:
            print(f"  [skip] {abbr}: ingen kampdata")
            continue
        team_games[abbr] = games
        team_summaries[abbr] = build_team_summary(abbr, games)

    abbrs = sorted(team_games)
    if len(abbrs) < MIN_TEAMS_FOR_EXPORT:
        raise RuntimeError(
            f"Fikk kampdata for bare {len(abbrs)} lag (krever {MIN_TEAMS_FOR_EXPORT})"
        )

    print(f"  Bygger matchups for {len(abbrs)} lag ({len(abbrs) * (len(abbrs) - 1)} kombinasjoner)")

    keys: List[str] = []
    feature_rows: List[pd.DataFrame] = []
    first_error: Optional[str] = None

    for home in abbrs:
        for away in abbrs:
            if home == away:
                continue
            try:
                feature_rows.append(
                    build_live_features(to_canonical(away), to_canonical(home))
                )
            except Exception as exc:  # pragma: no cover - hopper over ett lagpar
                # Feilen er som regel den samme for alle par (f.eks. manglende
                # Elo-ratings), så vi logger den én gang og tar den med videre.
                if first_error is None:
                    first_error = str(exc)
                    print(f"  [skip] {home} vs {away}: {exc}")
                continue
            keys.append(f"{home}-{away}")

    # Et lag uten brukbare kombinasjoner skal ikke kunne velges i frontend.
    usable = {abbr for key in keys for abbr in key.split("-")}
    if len(usable) < MIN_TEAMS_FOR_EXPORT:
        raise RuntimeError(
            f"Bare {len(usable)} lag fikk brukbare kombinasjoner "
            f"(krever {MIN_TEAMS_FOR_EXPORT})"
            + (f": {first_error}" if first_error else "")
        )

    features = pd.concat(feature_rows, ignore_index=True)
    predictions = predict_rows(features)
    for row, p in zip(predictions, _m1_rows(features)):
        row["prob_ml_home_m1"] = p

    return {
        "teams": {abbr: s for abbr, s in team_summaries.items() if abbr in usable},
        "matchups": dict(zip(keys, predictions)),
    }


def _m1_rows(features: pd.DataFrame) -> List[Optional[float]]:
    """M1s sjanse per rad. Mangler Elo, er alle None: da har M1 ikke noe svar."""
    try:
        return [p["prob_ml_home"] for p in predict_rows(features, load_model("M1"))]
    except Exception as exc:  # eldre modell til sammenligning, skal ikke velte eksporten
        print(f"  [WARN] M1: {type(exc).__name__}: {exc}")
        return [None] * len(features)


def build_elo(generated_at: str) -> Dict[str, Any]:
    """
    Elo-ratings klare for visning.

    Modellens tilstandsfil (`models/elo_ratings.json`) er kanonisk: den bruker
    ARI for Utah og har fortsatt ratings for nedlagte franchiser (ATL, PHX).
    Frontend skal ikke ha aliaslogikk, så oversettelsen skjer her:
      - nøklene skrives med visningsforkortelse (ARI -> UTA)
      - bare de 32 aktive lagene er med
      - lagene ligger i rangert rekkefølge, høyest rating først
    `config` og `meta` følger med uendret, så Elo-skjermen kan vise
    parametrene og hvilken dato ratingene er oppdatert til.
    """
    payload = json.loads(ELO_RATINGS_PATH.read_text(encoding="utf-8"))
    raw_ratings = payload.get("ratings") or {}

    current = set(CURRENT_TEAMS)  # visningsforkortelser, inkl. UTA
    rated = {}
    for abbr, rating in raw_ratings.items():
        display = to_display(abbr)
        if display not in current:
            continue  # ATL, PHX og andre historiske lag
        rated[display] = float(rating)

    if len(rated) < MIN_TEAMS_FOR_EXPORT:
        raise RuntimeError(
            f"Bare {len(rated)} aktive lag har Elo-rating (krever {MIN_TEAMS_FOR_EXPORT})"
        )

    ranked = dict(sorted(rated.items(), key=lambda kv: kv[1], reverse=True))

    return {
        "generated_at": generated_at,
        "config": payload.get("config", {}),
        "meta": payload.get("meta", {}),
        # Sier fra at `ratings` bruker visningsforkortelser, ikke modellens
        # kanoniske nøkler. Frontend skal aldri mappe om selv.
        "display_keys": True,
        "ratings": ranked,
    }


def build_shadow() -> List[Dict[str, Any]]:
    """
    Skyggeloggen: kampene vi lot ligge fordi de røk på EV-terskelen eller
    oddstaket, ført videre med notionell innsats og samme avregning.

    Samme radform som `portfolio.json`s `bets[]` – `load_shadow` gjør den
    samme typekonverteringen. Er fila tom, er `[]` riktig svar.
    """
    return load_shadow()


def _rounded(p: Optional[float]) -> Optional[float]:
    return None if p is None else round(p, 4)


def _prediction_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """En rad fra prognoseloggen slik frontend leser den."""
    p = row["p_ml_home"]
    return {
        "game_id": row["game_id"],
        "date": row["date"],
        "start_time": row["start_time"],
        "home": row["home_abbr"],
        "away": row["away_abbr"],
        "p_ml_home": _rounded(p),
        "p_home": row["p_home"],
        "p_draw": row["p_draw"],
        "p_away": row["p_away"],
        # Modellen som regnet prognosen, og M1s tall for samme kamp når det er logget.
        "model": predictions_log.model_of(row),
        "p_ml_home_m1": _rounded(predictions_log.prob_by(row, "M1")),
        "home_b2b": row["home_b2b"],
        "away_b2b": row["away_b2b"],
        "pick": predictions_log.pick(row),
        "nt_pick": predictions_log.market_pick(row),
        "final": row["status"] == "final",
        "home_goals": row["home_goals"],
        "away_goals": row["away_goals"],
        "decided_in": row["decided_in"] or None,
        "winner": row["winner"] or None,
    }


# Eksempelet /modellen viser når ingen kommende kamp har et regnestykke: 0,4 mål
# og 5 prosentpoeng av skuddene bedre hjemme, mot et lag som spilte i går.
# 100 i Elo er M1s eksempel.
EXAMPLE_FEATURES = {"ne_diff": 0.4, "evs_diff": 0.1, "elo_diff": 100.0, "home_b2b": 0, "away_b2b": 1}

# Så mye kan prognosen i loggen avvike fra det modellen sier nå (bet-loggen har
# tre desimaler). Over dette er regnestykket ikke det som ga prosenten.
STEPS_TOLERANCE = 0.002


def _shot_points(rating: float) -> float:
    """
    Skuddratingen som prosentpoeng av skuddene. Ratingen er (egne − motstanderens)
    / alle, så et lag på 0,10 tar 55 % av skuddene mot et vanlig lag.
    """
    return 50.0 * rating


def prediction_steps(features: Dict[str, float]) -> Dict[str, float]:
    """
    Regnestykket bak en prosent, sett fra hjemmelaget: sjansen mellom to like
    lag (bare hjemmebane), så med målratingen, så med skuddandelen, så med
    back-to-back. `goals_diff` er mål per kamp og `shots_diff` prosentpoeng av
    skuddene ved like mange på isen, begge hjemme minus borte.
    """
    rested = {"home_b2b": 0, "away_b2b": 0}
    home, goals, shots, rest = (
        p["prob_ml_home"]
        for p in predict_rows(pd.DataFrame([
            {**features, **rested, "ne_diff": 0.0, "evs_diff": 0.0},
            {**features, **rested, "evs_diff": 0.0},
            {**features, **rested},
            features,
        ]))
    )
    return {
        "goals_diff": round(float(features["ne_diff"]), 2),
        "shots_diff": round(_shot_points(float(features["evs_diff"])), 1),
        "home_b2b": int(features["home_b2b"]),
        "away_b2b": int(features["away_b2b"]),
        "home": round(home, 4),
        "goals": round(goals, 4),
        "shots": round(shots, 4),
        "rest": round(rest, 4),
    }


def elo_steps(features: Dict[str, float]) -> Optional[Dict[str, float]]:
    """M1s regnestykke: hjemmebane, så Elo, så back-to-back. None når M1 ikke har svar."""
    rested = {"home_b2b": 0, "away_b2b": 0}
    home, elo, rest = _m1_rows(pd.DataFrame([
        {**features, **rested, "elo_diff": 0.0},
        {**features, **rested},
        features,
    ]))
    if home is None or elo is None or rest is None:
        return None
    return {
        "elo_diff": round(float(features["elo_diff"]), 1),
        "home_b2b": int(features["home_b2b"]),
        "away_b2b": int(features["away_b2b"]),
        "home": home,
        "elo": elo,
        "rest": rest,
    }


def _end_on(steps: Optional[Dict[str, float]], p: Optional[float], before: str) -> Optional[Dict[str, float]]:
    """
    Regnestykket, justert så det ender på nøyaktig den prosenten sida viser.
    `None` når det gir noe annet enn loggen. `before` er steget før back-to-back.
    """
    if steps is None or p is None or abs(steps["rest"] - p) > STEPS_TOLERANCE:
        return None
    if not (steps["home_b2b"] or steps["away_b2b"]):
        steps[before] = p
    steps["rest"] = p
    return steps


def attach_steps(upcoming: List[Dict[str, Any]]) -> None:
    """
    Legger `steps` (modellen i bruk) og `steps_m1` på kommende kamper. `None` når
    regnestykket ikke gir prosenten i loggen, f.eks. fordi prognosen er fra før
    nye ratinger.
    """
    for row in upcoming:
        row["steps"] = row["steps_m1"] = None
        try:
            features = build_live_features(
                to_canonical(row["away"]), to_canonical(row["home"]), game_date=row["date"]
            ).iloc[0].to_dict()
            row["steps"] = _end_on(prediction_steps(features), row["p_ml_home"], "shots")
            row["steps_m1"] = _end_on(elo_steps(features), row.get("p_ml_home_m1"), "elo")
        except Exception as exc:  # pynt på /modellen, skal ikke velte forsiden
            print(f"  [WARN] regnestykket for {row['home']}-{row['away']}: {type(exc).__name__}: {exc}")


def example_steps() -> Optional[Dict[str, float]]:
    try:
        return prediction_steps(dict(EXAMPLE_FEATURES))
    except Exception as exc:
        print(f"  [WARN] eksempelet til regnestykket: {type(exc).__name__}: {exc}")
        return None


# Dager tilbake i kampprogrammet, for å se om ratingene henger etter.
RATINGS_LOOKBACK_DAYS = 10
GAME_TYPES = (2, 3)  # grunnserie og sluttspill: det som teller i ratingene


def build_ratings(final_days: List[str], now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """
    Ratingene bak A7, med visningsforkortelser, og hvor langt de er bak kampene
    som skulle vært med. `None` når fila ikke kan leses.
    """
    try:
        state = a7.load_state()
    except Exception as exc:
        print(f"  [WARN] ratingene bak A7: {type(exc).__name__}: {exc}")
        return None
    ratings = a7.Ratings.from_dict(state["current"])
    season = season_id((now or datetime.now(timezone.utc)).date())
    teams = {
        abbr: {
            "goals": round(ratings.value("ne", a7.franchise(abbr), season), 2),
            "shots": round(_shot_points(ratings.value("evs", a7.franchise(abbr), season)), 1),
        }
        for abbr in sorted(CURRENT_TEAMS)
    }
    return {**a7.age(state, final_days), "teams": teams}


def build_predictions(generated_at: str, now: Optional[datetime] = None) -> Dict[str, Any]:
    """
    Sesongens prognoser. Ferdige kamper uten prognose er ikke med i `rows`, men
    teller i dekningen i accuracy.json. `next_days` er antall kamper per
    nordamerikansk dag den neste uka, så forsiden kan si når det spilles neste
    gang. Svarer ikke NHL, står lista tom.
    """
    now = now or datetime.now(timezone.utc)
    rows = predictions_log.load()
    season = max((r["season"] for r in rows), default="")
    current = [r for r in rows if r["season"] == season and predictions_log.has_prediction(r)]
    finished = sorted(
        (r for r in current if r["status"] == "final"),
        key=lambda r: (r["start_time"], r["game_id"]),
    )
    upcoming = sorted(
        (r for r in current if r["status"] == "scheduled"),
        key=lambda r: (r["start_time"], r["game_id"]),
    )
    next_days: Dict[str, Dict[str, Any]] = {}
    try:
        today = now.date()
        schedule = predictions_log.fetch_schedule(
            today - timedelta(days=RATINGS_LOOKBACK_DAYS),
            today + timedelta(days=predictions_log.SCHEDULE_DAYS_AHEAD),
            game_types=GAME_TYPES,
        )
    except Exception as exc:
        print(f"  [WARN] kampprogrammet utilgjengelig: {exc}")
        schedule = []
    yesterday = (now.date() - timedelta(days=1)).isoformat()
    for game in schedule:
        if game["final"] or game["cancelled"] or game["date"] < yesterday:
            continue
        if game["game_type"] != predictions_log.REGULAR_SEASON:
            continue
        day = next_days.setdefault(
            game["date"], {"date": game["date"], "games": 0, "first": game["start_time"], "last": game["start_time"]}
        )
        day["games"] += 1
        day["first"] = min(day["first"], game["start_time"])
        day["last"] = max(day["last"], game["start_time"])
    coming = [_prediction_row(r) for r in upcoming]
    attach_steps(coming)
    return {
        "generated_at": generated_at,
        "updated_at": predictions_log.last_run() or generated_at,
        "season": season,
        "rows": [_prediction_row(r) for r in finished],
        "upcoming": coming,
        "example": example_steps(),
        "example_m1": elo_steps(dict(EXAMPLE_FEATURES)),
        "model": predictions_log.MODEL,
        "ratings": build_ratings(
            [r["date"] for r in finished] + [g["date"] for g in schedule if g["final"]], now
        ),
        "next_days": sorted(next_days.values(), key=lambda d: d["date"]),
    }


def build_accuracy(generated_at: str) -> Dict[str, Any]:
    return {"generated_at": generated_at, **accuracy.build(predictions_log.load())}


def attach_predictions(payload: Dict[str, Any], rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Legger modellens lag og vinneren inkludert overtid på hvert spill, så et
    tapt spill og en riktig vinner kan skilles. `None` når kampen ikke står i
    prognoseloggen (sesongen 2025/26).
    """
    for bet in payload["bets"]:
        row = predictions_log.match_bet(bet, rows)
        bet["game_id"] = row["game_id"] if row else None
        bet["pick"] = predictions_log.pick(row) if row else None
        bet["winner"] = (row["winner"] or None) if row else None
        bet["home_goals"] = row["home_goals"] if row else None
        bet["away_goals"] = row["away_goals"] if row else None
        bet["decided_in"] = (row["decided_in"] or None) if row else None
    return payload


def build_strategy_ml(generated_at: str) -> Dict[str, Any]:
    """
    Skyggestrategien på vinner inkl. OT (strategy_ml.py), med dagens portefølje
    i samme periode ved siden av, så /marked kan stille dem mot hverandre.
    """
    import strategy_ml
    from bet_tracker import closing_line_value
    from utils import odds_log

    rows = strategy_ml.load()
    first = min((r.get("date") or "" for r in rows), default="")
    same_period = None
    if first:
        history = [b for b in load_history() if (b.get("date") or "") >= first]
        settled = [b for b in history if b.get("status") in {"won", "lost"}]
        staked = sum(float(b.get("stake") or 0) for b in settled)
        profit = sum(float(b.get("profit") or 0) for b in settled)
        clv = [v for v in (closing_line_value(b) for b in history) if v is not None]
        same_period = {
            "from": first,
            "bets": len(history),
            "settled": len(settled),
            "profit": round(profit, 2),
            "roi": round(profit / staked, 5) if staked else None,
            "clv_nt": round(sum(clv) / len(clv), 5) if clv else None,
            "clv_n": len(clv),
        }
    board = strategy_ml.market_board(
        odds_log.iter_records("nt"), odds_log.iter_records("sharp"), rows, datetime.now(timezone.utc)
    )
    return strategy_ml.export_payload(rows, generated_at, odds_log.read_runs(), same_period, board)


def main() -> int:
    output_dir = _output_dir()
    days = _days_ahead()
    generated_at = datetime.now(timezone.utc).isoformat()

    print(f"Eksporterer statisk data til {output_dir} (days={days})")

    written: List[str] = []
    failed: List[str] = []

    def run(name: str, filename: str, build: Callable[[], Any], compact: bool = False) -> None:
        try:
            payload = build()
        except Exception as exc:
            print(f"[WARN] {name} feilet, beholder eksisterende fil: {exc}")
            failed.append(name)
            return
        write_json(output_dir / filename, payload, compact=compact)
        written.append(filename)
        print(f"  Skrev {filename}")

    try:
        teams = list_teams()
    except Exception as exc:
        print(f"[WARN] Kunne ikke laste lag/modell: {exc}")
        teams = []

    matchups: Dict[str, Any] = {}

    def build_matchups_section() -> Dict[str, Any]:
        nonlocal matchups
        matchups = build_matchups(teams)
        return {"generated_at": generated_at, **matchups}

    def build_teams_section() -> List[Dict[str, str]]:
        # Lagene med ferske data er de eneste som kan predikeres, så de er også
        # de eneste vi tilbyr i frontend. Feilet matchup-eksporten, lar vi
        # forrige teams.json stå – den er konsistent med forrige matchups.json.
        if not matchups.get("teams"):
            raise RuntimeError("matchups feilet – beholder forrige teams.json")
        return [t for t in teams if t["abbreviation"] in matchups["teams"]]

    run("matchups", "matchups.json", build_matchups_section, compact=True)
    run("teams", "teams.json", build_teams_section)
    run("value-report", "value-report.json", lambda: build_value_report(days, verbose=True))
    run(
        "portfolio",
        "portfolio.json",
        lambda: attach_predictions(build_portfolio_payload(load_history()), predictions_log.load()),
    )
    run("predictions", "predictions.json", lambda: build_predictions(generated_at), compact=True)
    run("accuracy", "accuracy.json", lambda: build_accuracy(generated_at))
    # Analysen i lib/analysis.ts skal se hele historikken, ikke bare
    # inneværende sesong. Uten denne fila analyserte de
    # 18 spill fra 28. september 2026, mens teksten og fasiten
    # (docs/blalinja/stake_truth.json) gjaldt alle.
    run(
        "portfolio-all",
        "portfolio-all.json",
        lambda: build_portfolio_payload(load_history(), all_seasons=True),
    )
    run("elo", "elo.json", lambda: build_elo(generated_at))
    run("shadow", "shadow.json", build_shadow)
    run("strategy-ml", "strategy-ml.json", lambda: build_strategy_ml(generated_at))

    write_json(
        output_dir / "meta.json",
        {
            "generated_at": generated_at,
            "days_ahead": days,
            "files": sorted(written),
            "failed": sorted(failed),
            # Pipelinens egne terskler. Frontend bruker dem som default og kan
            # si fra når brukerens innstilling avviker – og forklare hvorfor
            # OT/SO-raden er merket UTELATT.
            "value_min": DEFAULT_MIN_VALUE,
            # Uavgjort har egen terskel fordi NT holder OT/SO-oddsen fast.
            "draw_value_min": DEFAULT_DRAW_MIN_VALUE,
            "max_odds": DEFAULT_MAX_ODDS,
            "allow_draw_bets": ALLOW_DRAW_BETS,
        },
    )
    print("  Skrev meta.json")

    if failed and not written:
        print("[ERROR] Ingen seksjoner kunne eksporteres")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
