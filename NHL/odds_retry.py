#!/usr/bin/env python3
"""
Avgjør om den daglige jobben skal startes på nytt samme dag.

Norsk Tipping legger av og til ut oddsen etter morgenkjøringen, og da kommer
kampene ikke med i noen bet-logg (1. og 2. desember 2026). closing-odds.yml
kjører dette skriptet og starter «Daily Bet Update» med retry=true når

  - NT nå har komplette odds på en kamp som starter før neste daglige kjøring, og
  - kampen mangler i begge bet-loggene, og
  - kampen kan spilles (grunnserie, nok kamper spilt), og
  - ingen annen kjøring står i kø: GitHub holder bare én ventende kjøring per
    gruppe, så en omkjøring ville fortrengt den, og
  - jobben er startet på nytt færre enn MAX_RETRIES ganger siden forrige faste
    kjøretid.

Kjøringene leses fra stdin, slik `gh run list --json workflowName,displayTitle,
status,conclusion,createdAt` skriver dem. En omkjøring kjennes på tittelen
(`run-name` i daily-bet-update.yml), og en som ble fortrengt, teller ikke. Er de ikke lesbare, startes ingenting.

En omkjøring tar bare kamper som mangler i begge loggene, se
bet_tracker.RETRY_RUN. Kamper som er låst, røres ikke.

Skriver `retry=true|false` til GITHUB_OUTPUT. Sender ingenting selv.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

import bet_tracker as bt
from utils.value_utils import odds_complete

MAX_RETRIES = 2
DAILY_WORKFLOW = "Daily Bet Update"
RETRY_TITLE = "Omkjøring"
# Jobbene i bet-ledger-gruppa.
LEDGER_WORKFLOWS = {DAILY_WORKFLOW, "Closing Odds"}
WAITING = {"queued", "pending", "waiting", "requested"}


def blocked_by(runs: Iterable[Dict[str, Any]], now: datetime) -> Optional[str]:
    """Grunnen til at jobben ikke kan startes på nytt nå, eller None."""
    since = bt.next_daily_run(now) - timedelta(days=1)
    retries = 0
    for run in runs:
        if run.get("workflowName") not in LEDGER_WORKFLOWS:
            continue
        if run.get("status") in WAITING:
            return f"{run['workflowName']} står i kø"
        created = bt._parse_iso(run.get("createdAt"))
        if (
            run["workflowName"] == DAILY_WORKFLOW
            and str(run.get("displayTitle") or "").startswith(RETRY_TITLE)
            and run.get("conclusion") != "cancelled"
            and created is not None
            and created >= since
        ):
            retries += 1
    return f"startet på nytt {retries} ganger i dag" if retries >= MAX_RETRIES else None


def missing_games(
    nt_games: Sequence[Dict[str, Any]],
    ledger: Sequence[Dict[str, Any]],
    now: datetime,
    playable: Callable[[Dict[str, Any]], bool],
) -> List[Dict[str, Any]]:
    """Kampene NT priser nå, som starter før neste kjøring og mangler i bet-loggene."""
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
    try:
        reason = blocked_by(json.load(sys.stdin), now)
    except (ValueError, TypeError, AttributeError) as exc:
        reason = f"kjørelista er ikke lesbar ({exc})"
    retry = False
    if reason:
        print(f"Ingen omkjøring: {reason}")
    else:
        from live.nt_odds import get_nhl_matches_range

        games = missing_games(
            get_nhl_matches_range(1), bt.load_history() + bt.load_shadow(), now, playable
        )
        for g in games:
            print(f"  mangler: {g['home_abbr']}-{g['away_abbr']} {g['start_time']}")
        retry = bool(games)
        print(f"Omkjøring: {'ja' if retry else 'nei'}")
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as f:
            f.write(f"retry={'true' if retry else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
