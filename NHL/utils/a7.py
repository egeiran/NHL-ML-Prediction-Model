"""
Ratingene bak A7, produksjonsmodellen. Kun stdlib.

To tall per lag, begge justert for motstander:

  ne   målforskjell per kamp, uten mål i tomt mål, 3 mot 3 og straffekonkurranse
  evs  skudd på mål når lagene er like mange: (egne − motstanderens) / alle

Oppdateringen er r ← r + K · (observert − (r_hjemme − r_borte + hjemmesnitt)).
Hjemmesnittet er ligaens løpende snitt av det observerte, og flyttes først når
døgnet er ferdig. Før lagets første kamp i en ny sesong ganges ratingen med c.
Sluttspillkamper oppdaterer ratingene, men brukes ikke i treningen. Samme regler
som i docs/model_research_2026-12.md.

Tilstanden (models/a7_ratings.json) har to bilder av ratingene: `base`, fra før
vinduet på en uke, og `current`. Hver oppdatering henter alle kampene etter base
på nytt og spiller dem av derfra. Da er den idempotent, og rettelser fra NHL i
vinduet kommer med av seg selv. Tall per kamp lagres ikke, bare kamp-id-ene.
"""
from __future__ import annotations

import copy
import json
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from utils.team_alias import to_canonical

STATE_PATH = Path(__file__).resolve().parent.parent / "models" / "a7_ratings.json"

METRICS = ("ne", "evs")
# (K, c): hvor fort ratingen flytter seg, og andelen som tas med til neste sesong.
PARAMS: Dict[str, Tuple[float, float]] = {"ne": (0.011, 0.65), "evs": (0.12, 0.50)}
# Hjemmesnittet er et vanlig snitt fram til 1 250 kamper, deretter glir det.
HOME_STEP = 0.0008
# Større ratinger enn dette har aldri forekommet (størst siden 2011: 1,11 og 0,28).
LIMIT = {"ne": 1.5, "evs": 0.5}

# Vinduet som hentes på nytt hver dag, så rettelser fra NHL kommer med.
WINDOW_DAYS = 7
# Så langt bak kampene kan ratingene være før sida sier fra.
STALE_AFTER_DAYS = 3
# En kamp som ikke er ferdig, eller ikke ferdig ført i rapportene, venter så lenge
# mens de andre går videre. Det er kortere enn vinduet, så base rekker den ikke igjen.
WAIT_DAYS = 6
# Flere enn dette på en gang er ikke enkeltkamper, men noe galt hos NHL eller oss.
MAX_ALONE = 3
# Så lenge huskes en kamp som ble utelatt, så helsesjekken kan si fra.
REMEMBER_DAYS = 14
NO_NUMBERS, NOT_PLAYED = "uten tall hos NHL", "ikke ferdigspilt"
MIN_TEAMS = 30

_RELOCATED = {"PHX": "ARI", "ATL": "WPG"}


class Odd(RuntimeError):
    """Noe stemmer ikke i tallene. Ratingene skal stå urørt."""


class Incomplete(Odd):
    """Kampen er ikke (ferdig) ført i rapportene ennå."""


def franchise(abbr: str) -> str:
    """Lagnøkkelen ratingene bruker: UTA og PHX er ARI, ATL er WPG."""
    canon = to_canonical(abbr)
    return _RELOCATED.get(canon, canon)


# --- ratinger -----------------------------------------------------------------

@dataclass(frozen=True)
class Game:
    game_id: int
    date: str  # nordamerikansk kampdato
    season: int
    home: str
    away: str
    ne: Optional[float]  # None oppdaterer ingenting
    evs: Optional[float]


class Ratings:
    """Ratingene på et tidspunkt."""

    def __init__(self) -> None:
        self.r: Dict[str, Dict[str, float]] = {m: {} for m in METRICS}
        self.season: Dict[str, int] = {}
        self.home: Dict[str, List[float]] = {m: [0.0, 0] for m in METRICS}  # snitt, antall

    def copy(self) -> "Ratings":
        return copy.deepcopy(self)

    def value(self, metric: str, team: str, season: int) -> float:
        """Ratingen laget går inn i en kamp i `season` med. Nye lag starter på 0."""
        r = self.r[metric].get(team, 0.0)
        last = self.season.get(team)
        return r * PARAMS[metric][1] if last is not None and last != season else r

    def diff(self, home: str, away: str, season: int) -> Dict[str, float]:
        return {m: self.value(m, home, season) - self.value(m, away, season) for m in METRICS}

    def play_day(self, games: Iterable[Game]) -> List[Dict[str, float]]:
        """Alle kampene fra ett døgn. Gir differansen før hver kamp."""
        before: List[Dict[str, float]] = []
        seen: Dict[str, List[float]] = {m: [] for m in METRICS}
        for g in games:
            home, away = franchise(g.home), franchise(g.away)
            for team in (home, away):
                for m in METRICS:
                    self.r[m][team] = self.value(m, team, g.season)
                self.season[team] = g.season
            diff = {m: self.r[m][home] - self.r[m][away] for m in METRICS}
            before.append(diff)
            for m in METRICS:
                obs = getattr(g, m)
                if obs is None:
                    continue
                step = PARAMS[m][0] * (obs - (diff[m] + self.home[m][0]))
                self.r[m][home] += step
                self.r[m][away] -= step
                seen[m].append(obs)
        for m in METRICS:
            for obs in seen[m]:
                mean, n = self.home[m]
                n += 1
                self.home[m] = [mean + (obs - mean) * max(1.0 / n, HOME_STEP), n]
        return before

    def play(self, games: Sequence[Game]) -> List[Dict[str, float]]:
        """Kampene i rekkefølgen de står. Hvert døgn må ligge samlet."""
        out: List[Dict[str, float]] = []
        day: List[Game] = []
        for g in games:
            if day and g.date != day[0].date:
                out += self.play_day(day)
                day = []
            day.append(g)
        return out + self.play_day(day)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "home": {m: {"mean": self.home[m][0], "n": int(self.home[m][1])} for m in METRICS},
            "teams": {
                t: {**{m: self.r[m].get(t, 0.0) for m in METRICS}, "season": int(s)}
                for t, s in sorted(self.season.items())
            },
        }

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "Ratings":
        out = cls()
        for team, row in raw["teams"].items():
            out.season[team] = int(row["season"])
            for m in METRICS:
                out.r[m][team] = _finite(row[m], f"rating {m} {team}")
                if abs(out.r[m][team]) > LIMIT[m]:
                    raise Odd(f"{team} har {m} {out.r[m][team]:.2f}")
        for m in METRICS:
            out.home[m] = [_finite(raw["home"][m]["mean"], f"hjemmesnitt {m}"), int(raw["home"][m]["n"])]
        return out


def _finite(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise Odd(f"{what} er ikke et tall: {value!r}")
    return float(value)


# --- observasjoner fra rapportene ----------------------------------------------

def _whole(row: Dict[str, Any], key: str) -> int:
    value = _finite(row.get(key), key)
    if value < 0 or value != int(value):
        raise Odd(f"{key} er {value!r} i kamp {row.get('gameId')}")
    return int(value)


def _side(row: Dict[str, Any]) -> str:
    side = row.get("homeRoad")
    if side not in ("H", "R"):
        raise Odd(f"homeRoad er {side!r} i kamp {row.get('gameId')}")
    return str(side)


def _index(rows: Iterable[Dict[str, Any]], key: str) -> Dict[int, List[Dict[str, Any]]]:
    """Radene per kamp. Samme lag eller keeper to ganger i en kamp er feil i svaret."""
    out: Dict[int, List[Dict[str, Any]]] = {}
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or not row.get("gameId") or not row.get(key):
            raise Odd(f"rad uten gameId eller {key}")
        ident = (int(row["gameId"]), int(row[key]))
        if ident in seen:
            raise Odd(f"duplikat i svaret: {ident}")
        seen.add(ident)
        out.setdefault(ident[0], []).append(row)
    return out


def _counted_goals(row: Dict[str, Any]) -> int:
    """Målene raden (motstanderen) slapp inn, uten tomt mål og 3 mot 3."""
    total = _whole(row, "goalsAgainst")
    skip = 0
    for key in ("goalsAgainst3On3", "goalsAgainstEmptyNet"):
        if row.get(key) is None:
            # Laget som holder nullen, har tomt i alle delene. Ellers er de ikke ført ennå.
            if total:
                raise Incomplete(f"{key} mangler i kamp {row.get('gameId')}, men det ble scoret {total}")
            continue
        skip += _whole(row, key)
    if skip > total:
        raise Odd(f"flere mål i delene enn i alt i kamp {row.get('gameId')}")
    return total - skip


def check_result(game: Dict[str, Any], goal_rows: Sequence[Dict[str, Any]]) -> None:
    """Lagene og målene i rapporten mot resultatet i programmet. Straffevinneren er ikke med i rapporten."""
    gid = game["game_id"]
    goals = {_side(r): r for r in goal_rows}
    if len(goal_rows) != 2 or set(goals) != {"H", "R"}:
        raise Incomplete(f"{len(goal_rows)} lagrader i kamp {gid}")
    for side, team in (("H", game["away_abbr"]), ("R", game["home_abbr"])):
        if franchise(goals[side].get("opponentTeamAbbrev") or "") != franchise(team):
            raise Odd(f"feil lag i kamp {gid}")
    score = [game["home_goals"], game["away_goals"]]
    if game["decided_in"] == "SO":
        score[0 if score[0] > score[1] else 1] -= 1
    against = {side: _whole(row, "goalsAgainst") for side, row in goals.items()}
    if [against["R"], against["H"]] != score:
        raise Incomplete(f"målene i kamp {gid} er {against['R']}–{against['H']}, resultatet {score[0]}–{score[1]}")
    for side, other in (("H", "R"), ("R", "H")):
        if _whole(goals[side], "goalsFor") != against[other]:
            raise Incomplete(f"målene stemmer ikke mellom radene i kamp {gid}")


def observe(gid: int, goal_rows: Sequence[Dict[str, Any]],
            goalie_rows: Sequence[Dict[str, Any]]) -> Tuple[float, float]:
    """(ne, evs) for én kamp, fra radene i de to rapportene."""
    goals = {_side(r): r for r in goal_rows}
    if len(goal_rows) != 2 or set(goals) != {"H", "R"}:
        raise Incomplete(f"{len(goal_rows)} lagrader i kamp {gid}")
    ne = float(_counted_goals(goals["R"]) - _counted_goals(goals["H"]))
    shots = {"H": 0, "R": 0}
    for row in goalie_rows:
        parts = [_whole(row, k) for k in ("evShotsAgainst", "ppShotsAgainst", "shShotsAgainst")]
        if sum(parts) != _whole(row, "shotsAgainst"):
            raise Incomplete(f"skuddene summerer ikke i kamp {gid}")
        shots[_side(row)] += parts[0]
    if min(shots.values()) <= 0:
        raise Incomplete(f"ingen skudd for et av lagene i kamp {gid}")
    home, away = shots["R"], shots["H"]  # skudd mot bortekeeperen er hjemmelagets
    return ne, (home - away) / (home + away)


# --- tilstand -----------------------------------------------------------------

def _day(value: Any) -> date:
    return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()


def load_state(path: Optional[Path] = None) -> Dict[str, Any]:
    state = json.loads(Path(path or STATE_PATH).read_text(encoding="utf-8"))
    for part in ("base", "current"):
        ratings = Ratings.from_dict(state[part])
        if len(ratings.season) < MIN_TEAMS:
            raise Odd(f"bare {len(ratings.season)} lag i {part}")
    _day(state["base"]["through"]), _day(state["through"])
    if {m: (p["k"], p["carry"]) for m, p in state["params"].items()} != PARAMS:
        raise Odd("ratingene er laget med en annen K eller c")
    return state


def save_state(state: Dict[str, Any], path: Optional[Path] = None) -> None:
    path = Path(path or STATE_PATH)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def make_state(base: Ratings, base_through: str, games: Sequence[Game], through: str,
               waiting: Optional[Dict[str, str]] = None, updated_at: str = "",
               skipped: Optional[Dict[str, str]] = None,
               left_out: Optional[Dict[str, Dict[str, str]]] = None) -> Dict[str, Any]:
    """Tilstanden når `games` (etter base, i rekkefølge) spilles av fra base."""
    current = base.copy()
    current.play(games)
    return {
        "model": "A7",
        "params": {m: {"k": k, "carry": c} for m, (k, c) in PARAMS.items()},
        "through": through,
        "updated_at": updated_at,
        "base": {"through": base_through, **base.to_dict()},
        "current": current.to_dict(),
        # Kampene mellom base og current. En kamp som er her, kan ikke bli borte.
        "window": {str(g.game_id): g.date for g in games},
        # Kamper som skulle vært med, men ikke er ferdige eller ikke ferdig ført.
        "waiting": waiting or {},
        # Kamper som er hoppet over for hånd (--hopp-over), så lenge de hentes på nytt.
        "skipped": skipped or {},
        # Kamper som ventet for lenge og er utelatt, med dato og grunn.
        "left_out": left_out or {},
    }


def window_start(state: Dict[str, Any]) -> date:
    """Første dag som må hentes. Er tilstanden gammel, blir vinduet lengre."""
    return _day(state["base"]["through"]) + timedelta(days=1)


def season_of_game(game_id: int) -> int:
    """2026020444 -> 20262027."""
    year = int(str(game_id)[:4])
    return int(f"{year}{year + 1}")


def _without(rows: Iterable[Dict[str, Any]], skipped: Dict[str, str]) -> List[Dict[str, Any]]:
    return [r for r in rows if not (isinstance(r, dict) and str(r.get("gameId")) in skipped)]


def _skipped(state: Dict[str, Any], schedule: Sequence[Dict[str, Any]], skip: Iterable[int],
             today: date) -> Dict[str, str]:
    """Kampene som er hoppet over for hånd, med dato: de nye og de som huskes."""
    known = {str(g["game_id"]): g["date"] for g in schedule}
    before = state.get("skipped") or {}
    return {gid: known.get(gid) or before.get(gid) or today.isoformat()
            for gid in {*before, *(str(int(x)) for x in skip)}}


def update_state(
    state: Dict[str, Any],
    schedule: Sequence[Dict[str, Any]],
    goal_rows: Sequence[Dict[str, Any]],
    goalie_rows: Sequence[Dict[str, Any]],
    today: date,
    updated_at: str = "",
    skip: Sequence[int] = (),
) -> Dict[str, Any]:
    """
    Ny tilstand fra hele vinduet. Ren funksjon av base og svarene, så to
    kjøringer på de samme svarene gir det samme. Reiser Odd på alt som ikke
    stemmer; da skal fila stå.

    En enkelt kamp som ikke er ferdig, eller ikke ferdig ført, stopper ikke de
    andre. Den venter i WAIT_DAYS dager. Kommer den ikke da, utelates den hvis
    andre kamper samme dag eller senere er ført; ellers er det rapportene det er
    noe galt med, og oppdateringen nekter. En kamp som alt er regnet med, skal
    ikke falle ut igjen.

    `schedule` er kampprogrammet (grunnserie og sluttspill), `today` den
    nordamerikanske datoen. `skip` er kamper som skal forbli uten tall, for hånd.
    De er borte før noe kontrolleres, og huskes så lenge de hentes på nytt.
    """
    start = window_start(state)
    cut = max(today - timedelta(days=WINDOW_DAYS + 1), start - timedelta(days=1)).isoformat()
    skipped = _skipped(state, schedule, skip, today)
    schedule = [g for g in schedule if str(g["game_id"]) not in skipped]
    goals = _index(_without(goal_rows, skipped), "teamId")
    goalies = _index(_without(goalie_rows, skipped), "playerId")
    by_id = {int(g["game_id"]): g for g in schedule}
    if len(by_id) != len(schedule):
        raise Odd(f"samme kamp to ganger i programmet: {_twice(g['game_id'] for g in schedule)}")
    unknown = sorted((set(goals) | set(goalies)) - set(by_id))
    if unknown:
        raise Odd(f"kamper i rapportene som ikke står i programmet: {unknown[:5]}")

    played: List[Game] = []
    late: Dict[int, Tuple[date, str]] = {}
    for gid, g in by_id.items():
        day = _day(g["date"])
        if g["cancelled"] or not start <= day <= today:
            continue
        if not g["final"]:
            if day < today and str(gid) not in state["window"]:
                late[gid] = (day, NOT_PLAYED)
            continue
        try:
            check_result(g, goals.get(gid, ()))
            ne, evs = observe(gid, goals.get(gid, ()), goalies.get(gid, ()))
        except Incomplete:
            if str(gid) in state["window"]:
                raise
            late[gid] = (day, NO_NUMBERS)
            continue
        played.append(Game(gid, g["date"], season_of_game(gid), g["home_abbr"], g["away_abbr"], ne, evs))
    played.sort(key=lambda g: (g.date, g.game_id))

    per_day = [(g.date, franchise(t)) for g in played for t in (g.home, g.away)]
    if len(per_day) != len(set(per_day)):
        day, team = _twice(per_day)[0]
        raise Odd(f"{team} har to kamper {day}: "
                  f"{[g.game_id for g in played if g.date == day and team in (franchise(g.home), franchise(g.away))]}")
    lost = sorted(set(state["window"]) - {str(g.game_id) for g in played} - set(skipped))
    if lost:
        raise Odd(f"kamper som alt er regnet med, mangler nå: {lost[:5]}")

    waiting = {str(gid): day.isoformat() for gid, (day, _) in late.items() if (today - day).days <= WAIT_DAYS}
    left_out = _left_out(state, late, waiting, played, set(by_id), skipped, today)
    through = _through(state["through"], schedule, played, waiting, left_out, start, today)

    base = Ratings.from_dict(state["base"])
    base.play([g for g in played if g.date <= cut])
    new = make_state(base, cut, [g for g in played if g.date > cut], through, waiting, updated_at,
                     {gid: day for gid, day in skipped.items() if day > cut}, left_out)
    Ratings.from_dict(new["current"])  # samme kontroll som ved lesing
    return new


def _twice(items: Iterable[Any]) -> List[Any]:
    seen, out = set(), []
    for x in items:
        if x in seen:
            out.append(x)
        seen.add(x)
    return out


def _left_out(state: Dict[str, Any], late: Dict[int, Tuple[date, str]], waiting: Dict[str, str],
              played: Sequence[Game], known: set, skipped: Dict[str, str], today: date) -> Dict[str, Dict[str, str]]:
    """
    Kampene som har ventet for lenge, og de som ble utelatt før. Nekter når det
    ikke er enkeltkamper. Det som fortsatt står i vinduet, vurderes på nytt hver
    gang: kommer tallene før base er forbi, er kampen med igjen.
    """
    limit = (today - timedelta(days=REMEMBER_DAYS)).isoformat()
    out = {gid: info for gid, info in (state.get("left_out") or {}).items()
           if info["date"] > limit and int(gid) not in known and gid not in skipped}
    for gid, (day, why) in late.items():
        if str(gid) in waiting:
            continue
        if why == NO_NUMBERS and not any(g.date >= day.isoformat() for g in played):
            raise Incomplete(f"kamp {gid} ({day}) er ikke ført, og ingen senere kamper heller")
        out[str(gid)] = {"date": day.isoformat(), "why": why}
    alone = sorted(gid for gid, info in out.items() if info["why"] == NO_NUMBERS)
    if len(alone) > MAX_ALONE:
        raise Incomplete(f"{len(alone)} kamper uten tall på {REMEMBER_DAYS} dager er ikke enkeltkamper: {alone}")
    return out


def _through(through: str, schedule: Iterable[Dict[str, Any]], played: Sequence[Game], waiting: Dict[str, str],
             left_out: Dict[str, Any], start: date, today: date) -> str:
    """
    Siste kampdag der alle kampene er med, og alle dagene før også. En enkelt
    kamp som venter eller er utelatt, holder ikke datoen igjen når andre kamper
    samme dag eller senere er ført.
    """
    included = {str(g.game_id) for g in played}
    last = max((g.date for g in played), default="")
    excused = set(left_out) | (set(waiting) if len(waiting) <= MAX_ALONE else set())
    complete: Dict[date, bool] = {}
    for g in schedule:
        day, gid = _day(g["date"]), str(g["game_id"])
        if g["cancelled"] or not start <= day <= today:
            continue
        complete[day] = complete.get(day, True) and (gid in included or (gid in excused and day.isoformat() <= last))
    for day in sorted(complete):
        if not complete[day]:
            break
        through = max(through, day.isoformat())
    return through


def age(state: Dict[str, Any], final_days: Iterable[str]) -> Dict[str, Any]:
    """
    Hvor langt ratingene er bak kampene som skulle vært med. `final_days` er
    kampdatoene til ferdige kamper. Dagene telles fra den første kampdagen som
    mangler, så en pause i programmet ikke ser ut som et etterslep. Enkeltkamper
    som venter eller er utelatt, står for seg og gjør ikke ratingene gamle.
    """
    through = state["through"]
    days = sorted({str(d)[:10] for d in final_days} | set(state["waiting"].values()))
    missing = [d for d in days if d > through]
    behind = (_day(missing[-1]) - _day(missing[0])).days + 1 if missing else 0
    return {
        "through": through,
        "last_game": max(days + [through]),
        "days_behind": behind,
        "stale_after_days": STALE_AFTER_DAYS,
        "stale": behind > STALE_AFTER_DAYS,
        "updated_at": state.get("updated_at") or None,
        "waiting": dict(state["waiting"]),
        "left_out": dict(state.get("left_out") or {}),
    }
