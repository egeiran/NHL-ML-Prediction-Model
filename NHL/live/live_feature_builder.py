# live/live_feature_builder.py
import math
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import pandas as pd

from live.nhl_api import plays_on
from live.nhl_results import CURRENT_TEAMS
from utils import a7
from utils.elo import (
    build_elo_feature_values,
    load_last_seasons,
    load_ratings,
    resolve_ratings_path,
    season_id,
)
from utils.feature_engineering import LIVE_FEATURE_COLUMNS
from utils.team_alias import to_canonical, to_display

ELO_RATINGS_PATH = "models/elo_ratings.json"

# Nordamerikanske kamper starter mellom ca. 12:00 og 22:30 lokal tid. Trekker vi
# fem timer fra starttiden i UTC, havner alle på riktig lokal kampdato – også
# vestkystkampene som starter etter midnatt UTC.
_NA_OFFSET = timedelta(hours=5)


def local_game_date(start_time: Optional[str]) -> Optional[str]:
    """Nordamerikansk kampdato (YYYY-MM-DD) for en ISO-starttid, eller None."""
    if not start_time:
        return None
    try:
        dt = datetime.fromisoformat(str(start_time).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return (dt.astimezone(timezone.utc) - _NA_OFFSET).strftime("%Y-%m-%d")


# Elo-ratings caches, men lastes på nytt hvis fila er oppdatert (mtime endres)
# slik at et langtkjørende API plukker opp ferske tall uten omstart.
_ELO_CACHE = {}


def _get_elo():
    # Fila slås opp via elo-modulen slik at den finnes uansett arbeidskatalog.
    resolved = resolve_ratings_path(ELO_RATINGS_PATH)
    try:
        mtime = os.path.getmtime(resolved)
    except OSError:
        mtime = None
    # Sjekk på "ratings" i tillegg til mtime: mangler fila er mtime None både
    # før og etter, og cachen ville aldri blitt fylt.
    if "ratings" not in _ELO_CACHE or _ELO_CACHE.get("mtime") != mtime:
        ratings, config = load_ratings(str(resolved))
        if not ratings:
            # M1 er trent på Elo. Uten ratings får alle lag base-rating, og
            # prognosene blir stille feil. Da er det bedre å ikke ha noen.
            raise RuntimeError(
                f"Elo-ratings mangler eller er tomme ({resolved}). "
                "Kjør update_elo_ratings.py."
            )
        _ELO_CACHE["ratings"] = ratings
        _ELO_CACHE["config"] = config
        _ELO_CACHE["last_season"] = load_last_seasons(str(resolved))
        _ELO_CACHE["mtime"] = mtime
    return _ELO_CACHE["ratings"], _ELO_CACHE["config"]


def _get_last_seasons():
    _get_elo()
    return _ELO_CACHE.get("last_season") or {}


# Samme regel for ratingene bak A7.
_A7_CACHE = {}


def _get_a7() -> a7.Ratings:
    try:
        mtime = os.path.getmtime(a7.STATE_PATH)
    except OSError:
        mtime = None
    if "ratings" not in _A7_CACHE or _A7_CACHE.get("mtime") != mtime:
        _A7_CACHE["ratings"] = a7.Ratings.from_dict(a7.load_state()["current"])
        _A7_CACHE["mtime"] = mtime
    return _A7_CACHE["ratings"]


def _a7_team(abbr: str, ratings: a7.Ratings) -> str:
    """Lagnøkkelen i ratingene. Et nytt lag starter på 0; en ukjent kode er en feil."""
    team = a7.franchise(abbr)
    if team not in ratings.season and to_display(team) not in CURRENT_TEAMS:
        raise RuntimeError(f"{abbr} har ingen rating")
    return team


def build_live_features(
    away_abbr: str,
    home_abbr: str,
    game_date: Optional[str] = None,
) -> pd.DataFrame:
    """
    En rad med nøyaktig de samme features som treningsdataen brukte, for begge
    modellene: `ne_diff` og `evs_diff` (A7), `elo_diff` (M1) og back-to-back.

    `game_date` er nordamerikansk kampdato (se local_game_date). Den avgjør
    back-to-back (spilte laget grunnseriekamp dagen før?) og hvilken sesong
    ratingene skal gjelde for. Uten dato (egendefinerte matchups) regnes
    ingen av lagene som slitne, og sesongen er dagens.

    Mangler Elo, er `elo_diff` NaN. Da har M1 ikke noe svar, men A7 har det.
    """
    home_canon = to_canonical(home_abbr)
    away_canon = to_canonical(away_abbr)

    if game_date:
        day = datetime.strptime(game_date[:10], "%Y-%m-%d").date()
        previous_day = (day - timedelta(days=1)).isoformat()
        # Sesongprogrammet i NHL-APIet bruker visningsforkortelsen (UTA).
        home_b2b = int(plays_on(to_display(home_canon), previous_day))
        away_b2b = int(plays_on(to_display(away_canon), previous_day))
        season = season_id(day)
    else:
        home_b2b = away_b2b = 0
        season = season_id(datetime.now(timezone.utc).date())

    # Ratingene slås opp på kanonisk forkortelse (ARI). Lag som ikke har spilt i
    # kampens sesong ennå, får ratingen trukket mot snittet, som i treningen.
    ratings = _get_a7()
    diff = ratings.diff(_a7_team(home_canon, ratings), _a7_team(away_canon, ratings), season)

    try:
        elo_ratings, elo_config = _get_elo()
        elo_diff = build_elo_feature_values(
            home_canon,
            away_canon,
            elo_ratings,
            elo_config,
            season=season,
            last_season=_get_last_seasons(),
        )["elo_diff"]
    except (RuntimeError, OSError, ValueError) as exc:
        if not _ELO_CACHE.get("warned"):
            print(f"  [WARN] Elo mangler, så M1 regnes ikke: {exc}")
            _ELO_CACHE["warned"] = True
        elo_diff = math.nan

    row = {
        "ne_diff": diff["ne"],
        "evs_diff": diff["evs"],
        "elo_diff": elo_diff,
        "home_b2b": home_b2b,
        "away_b2b": away_b2b,
    }
    return pd.DataFrame([row], columns=LIVE_FEATURE_COLUMNS)
