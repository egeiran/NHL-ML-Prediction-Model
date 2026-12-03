# live/nhl_stats.py
"""
Lagtall per kamp fra NHLs stats-API (api.nhle.com/stats/rest), til ratingene bak
A7. Sekvensielt, under to kall i sekundet, og stopp når APIet sier nei.

APIet gir 100 rader per side uansett hva man ber om. `total` sier hvor mange
rader som finnes, og svaret godtas bare når alle er hentet.
"""
from __future__ import annotations

import json
import time
from datetime import date
from typing import Any, Dict, List
from urllib.parse import quote

import requests

BASE = "https://api.nhle.com/stats/rest/en"
PAGE = 100
MIN_GAP = 0.6  # sekunder mellom kallene
TIMEOUT = 20
MAX_TRIES = 3
MAX_WAIT = 30.0
MAX_PAGES = 60  # en hel sesong er ca. 30
USER_AGENT = "python-requests"

GOALS = ("team/goalsagainstbystrength", "teamId")
GOALIES = ("goalie/savesByStrength", "playerId")

_last = [0.0]


class StatsError(RuntimeError):
    """APIet svarte ikke, eller svarte noe vi ikke kan bruke."""


class Blocked(StatsError):
    """401 eller 403. Da spørres det ikke mer."""


def _get(url: str) -> Dict[str, Any]:
    for attempt in range(1, MAX_TRIES + 1):
        wait = MIN_GAP - (time.monotonic() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.monotonic()
        try:
            r = requests.get(url, timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
        except requests.RequestException as exc:
            if attempt == MAX_TRIES:
                raise StatsError(f"nettfeil: {type(exc).__name__}") from exc
            time.sleep(2.0 * attempt)
            continue
        if r.status_code in (401, 403):
            raise Blocked(f"{r.status_code} fra {BASE}")
        if r.status_code == 429 or r.status_code >= 500:
            if attempt == MAX_TRIES:
                raise StatsError(f"{r.status_code} fra {BASE}")
            try:
                pause = float(r.headers.get("Retry-After", ""))
            except (TypeError, ValueError):
                pause = 5.0 * attempt
            time.sleep(max(0.0, min(pause, MAX_WAIT)))
            continue
        if r.status_code != 200:
            raise StatsError(f"{r.status_code} fra {BASE}")
        try:
            body = r.json()
        except ValueError as exc:
            raise StatsError("svaret er ikke JSON") from exc
        if not isinstance(body, dict) or not isinstance(body.get("data"), list) \
                or not isinstance(body.get("total"), int):
            raise StatsError("svaret mangler data eller total")
        return body
    raise StatsError("ga opp")  # nås ikke


def fetch(report: tuple, first: date, last: date, game_type: int, get=None) -> List[Dict[str, Any]]:
    """Alle radene i `report` for kampene fra og med `first` til og med `last`."""
    path, id_col = report
    sort = quote(json.dumps([{"property": "gameId", "direction": "ASC"}, {"property": id_col, "direction": "ASC"}]))
    cond = quote(f'gameTypeId={game_type} and gameDate>="{first.isoformat()}" and gameDate<="{last.isoformat()}"')
    rows: List[Dict[str, Any]] = []
    total = None
    for page in range(MAX_PAGES):
        body = (get or _get)(
            f"{BASE}/{path}?isAggregate=false&isGame=true&sort={sort}&start={page * PAGE}&limit={PAGE}"
            f"&cayenneExp={cond}"
        )
        if total is not None and body["total"] != total:
            raise StatsError(f"{path}: antallet endret seg underveis ({total} til {body['total']})")
        total = body["total"]
        rows += body["data"]
        if len(rows) >= total or not body["data"]:
            break
    if len(rows) != total:
        raise StatsError(f"{path}: {len(rows)} av {total} rader")
    return rows
