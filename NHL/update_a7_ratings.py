#!/usr/bin/env python3
"""
Holder ratingene bak A7 (models/a7_ratings.json) à jour. Kjøres av dagsjobben før
bet_tracker.py.

Henter alle kampene etter `base` på nytt, vanligvis en uke, lenger når tilstanden
er gammel: kampprogrammet fra api-web.nhle.com og to rapporter fra api.nhle.com.
Alt kontrolleres mot programmet (utils/a7.py). Stemmer noe ikke, skrives
ingenting, og steget feiler: dagsjobben går videre på gårsdagens ratinger og blir
rød til slutt. Sida sier selv fra når ratingene er mer enn tre dager bak.

    python update_a7_ratings.py                       # daglig
    python update_a7_ratings.py --hopp-over 2026020444

En enkelt kamp som ikke er ført, venter i seks dager og utelates så med en
advarsel. `--hopp-over` er for alt annet som gjelder én kamp, og som stopper
oppdateringen: den blir stående uten tall. Kjøres lokalt og committes. Neste
dagsjobb husker den så lenge kampen er i vinduet.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence

import predictions_log
from live import nhl_stats
from utils import a7

GAME_TYPES = (2, 3)  # grunnserie og sluttspill


def game_day(now: datetime) -> date:
    """Nordamerikansk dato, samme skille som live_feature_builder."""
    return (now.astimezone(timezone.utc) - timedelta(hours=5)).date()


def update(state: Dict[str, Any], now: datetime, skip: Sequence[int] = (),
           fetch_schedule=None, fetch_report=None) -> Dict[str, Any]:
    """Ny tilstand. Henter bare; skriver ingenting."""
    today, start = game_day(now), a7.window_start(state)
    schedule = (fetch_schedule or predictions_log.fetch_schedule)(start, today, game_types=GAME_TYPES)
    goal_rows: List[Dict[str, Any]] = []
    goalie_rows: List[Dict[str, Any]] = []
    for kind in GAME_TYPES:
        # Uten ferdige kamper av typen er det ingenting å hente.
        if any(g["game_type"] == kind and g["final"] for g in schedule):
            goal_rows += (fetch_report or nhl_stats.fetch)(nhl_stats.GOALS, start, today, kind)
            goalie_rows += (fetch_report or nhl_stats.fetch)(nhl_stats.GOALIES, start, today, kind)
    return a7.update_state(
        state, schedule, goal_rows, goalie_rows, today,
        updated_at=now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), skip=skip,
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Oppdaterer ratingene bak A7")
    parser.add_argument("--hopp-over", type=int, nargs="*", default=[], metavar="KAMP-ID")
    args = parser.parse_args(argv)
    try:
        state = a7.load_state()
        new = update(state, datetime.now(timezone.utc), args.hopp_over)
    except Exception as exc:
        print(f"::error::A7-ratingene er ikke oppdatert, forrige fil står: {type(exc).__name__}: {exc}")
        return 1
    a7.save_state(new)
    gained = len(set(new["window"]) - set(state["window"]))
    print(f"A7-ratingene t.o.m. {new['through']} (før: {state['through']}), {gained} nye kamper, "
          f"vindu fra {new['base']['through']}")
    if new["skipped"]:
        print(f"::warning::Hoppet over for hånd: {sorted(new['skipped'])}")
    if new["waiting"]:
        print(f"::warning::Venter på {len(new['waiting'])} kamper (ikke ferdige, eller ikke ført): {new['waiting']}")
    for gid, info in sorted(new["left_out"].items()):
        print(f"::warning::Kamp {gid} ({info['date']}) er utelatt fra ratingene: {info['why']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
