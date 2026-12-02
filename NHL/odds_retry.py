#!/usr/bin/env python3
"""
Avgjør om den daglige jobben skal startes på nytt samme dag.

Norsk Tipping legger av og til ut oddsen etter morgenkjøringen, og da kommer
kampene ikke med i noen bet-logg (1. og 2. desember 2026). closing-odds.yml
kjører dette skriptet og starter «Daily Bet Update» med retry=true når

  - NT nå har komplette odds på en kamp som starter innen 24 timer, og
  - kampen mangler i begge bet-loggene, og
  - kampen kan spilles (grunnserie, nok kamper spilt), og
  - den daglige jobben har gått færre enn MAX_DAILY_RUNS ganger i dag (UTC).

En omkjøring tar bare kamper som mangler i begge loggene, se
bet_tracker.RETRY_RUN. Kamper som er låst, røres ikke.

Skriver `retry=true|false` til GITHUB_OUTPUT. Sender ingenting selv.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Sequence

import bet_tracker as bt
from utils import odds_log
from utils.value_utils import odds_complete

# Morgenkjøringen pluss to omkjøringer.
MAX_DAILY_RUNS = 3


def daily_runs_today(runs: Iterable[Dict[str, Any]], now: datetime) -> int:
    today = now.astimezone(timezone.utc).strftime("%Y-%m-%d")
    return sum(
        1 for r in runs
        if r.get("job") == "daily" and str(r.get("run_at") or "").startswith(today)
    )


def missing_games(
    nt_games: Sequence[Dict[str, Any]],
    ledger: Sequence[Dict[str, Any]],
    now: datetime,
    playable: Callable[[Dict[str, Any]], bool],
) -> List[Dict[str, Any]]:
    """Kampene NT priser nå, som starter innen fristen og mangler i bet-loggene."""
    known = bt._existing_events(ledger)
    out = []
    for game in nt_games:
        if not game.get("home_abbr") or not game.get("away_abbr"):
            continue
        if not odds_complete(game.get("odds_home"), game.get("odds_draw"), game.get("odds_away")):
            continue
        start = bt._parse_iso(game.get("startTime"))
        if start is None or not bt.within_retry_window(start, now):
            continue
        entry = {
            "event_id": game.get("eventId"),
            "home_abbr": game["home_abbr"],
            "away_abbr": game["away_abbr"],
            "start_time": start.isoformat(),
            "date": start.strftime("%Y-%m-%d"),
        }
        if not bt._event_keys(entry) & known and playable(entry):
            out.append(entry)
    return out


def playable(entry: Dict[str, Any]) -> bool:
    return bt.is_bettable_game_type(
        entry["date"], entry["home_abbr"], entry["away_abbr"]
    ) and bt.has_enough_games(entry)


def main() -> int:
    now = datetime.now(timezone.utc)
    runs = daily_runs_today(odds_log.read_runs(), now)
    retry = False
    if runs >= MAX_DAILY_RUNS:
        print(f"Daglig jobb har gått {runs} ganger i dag – ingen omkjøring")
    else:
        from live.nt_odds import get_nhl_matches_range

        games = missing_games(
            get_nhl_matches_range(1), bt.load_history() + bt.load_shadow(), now, playable
        )
        for g in games:
            print(f"  mangler: {g['home_abbr']}-{g['away_abbr']} {g['start_time']}")
        retry = bool(games)
        print(f"Daglig jobb i dag: {runs}. Omkjøring: {'ja' if retry else 'nei'}")
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as f:
            f.write(f"retry={'true' if retry else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
