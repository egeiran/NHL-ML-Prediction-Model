# live/nhl_stats.py
"""
Lagtall per kamp fra api-web.nhle.com, til ratingene bak A7. To kall per kamp:
keeperne fra `boxscore` og målene fra `play-by-play`. Sekvensielt, med pause
mellom kallene, og stopp når APIet sier nei.

Til 16. desember 2026 kom tallene fra to rapporter på api.nhle.com/stats/rest.
Siden har den svart 400 på alle spørringer med dato, sesong eller kamp-id. Radene
her har de samme feltene som rapportene, så kontrollene i utils/a7.py er de samme.
"""
from __future__ import annotations

import time
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import requests

BASE = "https://api-web.nhle.com/v1/gamecenter"
MIN_GAP = 0.3  # sekunder mellom kallene
TIMEOUT = 20
MAX_TRIES = 3
MAX_WAIT = 30.0
USER_AGENT = "python-requests"

_last = [0.0]


class StatsError(RuntimeError):
    """APIet svarte ikke, eller svarte noe vi ikke kan bruke."""


class Blocked(StatsError):
    """401 eller 403. Da spørres det ikke mer."""


def _get(path: str) -> Optional[Dict[str, Any]]:
    """Svaret, eller None når NHL ikke har siden (404)."""
    url = f"{BASE}/{path}"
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
            raise Blocked(f"{r.status_code} fra {url}")
        if r.status_code == 429 or r.status_code >= 500:
            if attempt == MAX_TRIES:
                raise StatsError(f"{r.status_code} fra {url}")
            try:
                pause = float(r.headers.get("Retry-After", ""))
            except (TypeError, ValueError):
                pause = 5.0 * attempt
            time.sleep(max(0.0, min(pause, MAX_WAIT)))
            continue
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            # Teksten sier hva APIet ikke godtok. Uten den sto det bare «400» i loggen.
            raise StatsError(f"{r.status_code} fra {url}: {str(r.text)[:200]}")
        try:
            body = r.json()
        except ValueError as exc:
            raise StatsError("svaret er ikke JSON") from exc
        if not isinstance(body, dict):
            raise StatsError(f"uventet svar fra {url}")
        return body
    raise StatsError("ga opp")  # nås ikke


def _shots(value: Any) -> int:
    """Skuddene i «redninger/skudd»."""
    return int(str(value).split("/")[1])


def _goal_rows(gid: int, plays: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Én rad per lag med målene det slapp inn, uten straffekonkurransen.
    `situationCode` er bortekeeper, bortespillere, hjemmespillere, hjemmekeeper.
    """
    team = {"H": plays["homeTeam"], "R": plays["awayTeam"]}
    conceded: Dict[str, List[str]] = {"H": [], "R": []}
    for p in plays["plays"]:
        if p["typeDescKey"] != "goal" or p["periodDescriptor"]["periodType"] == "SO":
            continue
        scorer = p["details"]["eventOwnerTeamId"]
        code = str(p["situationCode"])
        if scorer not in (team["H"]["id"], team["R"]["id"]) or len(code) != 4 or not code.isdigit():
            raise ValueError("mål uten lag eller situasjon")
        conceded["R" if scorer == team["H"]["id"] else "H"].append(code)
    rows = []
    for side, other, goalie in (("H", "R", 3), ("R", "H", 0)):
        empty = [c for c in conceded[side] if c[goalie] == "0"]
        rows.append({
            "gameId": gid, "teamId": team[side]["id"], "homeRoad": side,
            "opponentTeamAbbrev": team[other]["abbrev"],
            "goalsAgainst": len(conceded[side]), "goalsFor": len(conceded[other]),
            "goalsAgainstEmptyNet": len(empty),
            "goalsAgainst3On3": sum(c[1:3] == "33" and c[goalie] != "0" for c in conceded[side]),
        })
    return rows


def _goalie_rows(gid: int, box: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Én rad per keeper med skuddene mot."""
    return [{
        "gameId": gid, "playerId": g["playerId"], "homeRoad": side,
        "evShotsAgainst": _shots(g["evenStrengthShotsAgainst"]),
        "ppShotsAgainst": _shots(g["powerPlayShotsAgainst"]),
        "shShotsAgainst": _shots(g["shorthandedShotsAgainst"]),
        "shotsAgainst": g["shotsAgainst"],
    } for side, key in (("H", "homeTeam"), ("R", "awayTeam")) for g in box["playerByGameStats"][key]["goalies"]]


def fetch(game_ids: Iterable[Any],
          get: Optional[Callable[[str], Optional[Dict[str, Any]]]] = None,
          ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    (målradene, keeperradene) for de ferdige kampene i `game_ids`. En kamp som
    mangler, eller ikke er ferdig ført, får ingen rader: da venter den i
    utils/a7.py mens de andre går videre. Svarer ikke APIet, stopper alt.
    """
    goal_rows: List[Dict[str, Any]] = []
    goalie_rows: List[Dict[str, Any]] = []
    for gid in map(int, game_ids):
        box, plays = (get or _get)(f"{gid}/boxscore"), (get or _get)(f"{gid}/play-by-play")
        try:
            goals, goalies = _goal_rows(gid, plays), _goalie_rows(gid, box)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
            print(f"[WARN] kamp {gid} er ikke (ferdig) ført hos NHL: {type(exc).__name__}: {exc}")
            continue
        goal_rows += goals
        goalie_rows += goalies
    return goal_rows, goalie_rows
