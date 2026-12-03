"""
Treffsikkerhet på vinner, regnet fra prognoseloggen (predictions_log.py).

Et treff er at laget modellen trodde mest på, vant kampen inkludert overtid.
Modellen, Norsk Tipping og «alltid hjemmelaget» måles alltid på nøyaktig de
samme kampene (`same`): kampene der modellen har en prognose og Norsk Tipping har
en favoritt, altså laget med lavest odds i 60-minuttersmarkedet. Kamper uten odds
eller med lik odds på lagene er ikke med.

Tallene for sesongen teller alt som var logget før hver kamp, uansett hvilken
modell som regnet det. Byttene står i `model_changes`, og `models` har tallene
for hver modell for seg.

Kun stdlib.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import predictions_log as pl
from utils.seasons import season_of

Row = Dict[str, Any]

# M1 (logistisk, Elo + back-to-back) tok over for Random Forest denne dagen.
# Byttet til A7 leses av loggen: første kampdag med en A7-prognose.
MODEL_CHANGE = pl.M1_FROM
MODEL_ORDER = ("RF", "M1", "A7")
CALIBRATION_EDGES = (0.50, 0.55, 0.60, 0.65, 0.70, 1.01)


def wilson(hits: int, n: int, z: float = 1.96) -> Tuple[Optional[float], Optional[float]]:
    """95 %-intervall for en andel. (None, None) uten observasjoner."""
    if n <= 0:
        return None, None
    p = hits / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return center - half, center + half


def tally(hits: int, n: int) -> Dict[str, Any]:
    low, high = wilson(hits, n)
    return {
        "hits": hits,
        "n": n,
        "low": None if low is None else round(low, 4),
        "high": None if high is None else round(high, 4),
    }


def _count(rows: Sequence[Row], choose) -> Dict[str, Any]:
    return tally(sum(choose(r) == r["winner"] for r in rows), len(rows))


def _home(_: Row) -> str:
    return "home"


def compare(rows: Sequence[Row]) -> Dict[str, Any]:
    """Modellen, Norsk Tipping og hjemmelaget på de samme kampene."""
    same = [r for r in rows if pl.market_pick(r)]
    apart = [r for r in same if pl.pick(r) != pl.market_pick(r)]
    return {
        "n": len(same),
        "model": _count(same, pl.pick),
        "nt": _count(same, pl.market_pick),
        "home": _count(same, _home),
        "disagree": {"n": len(apart), "model": _count(apart, pl.pick)},
    }


def calibration(rows: Iterable[Row]) -> List[Dict[str, Any]]:
    """Sjansen modellen ga laget sitt mot hvor ofte det laget vant."""
    points = []
    confident = [(max(r["p_ml_home"], 1 - r["p_ml_home"]), pl.pick(r) == r["winner"]) for r in rows]
    for low, high in zip(CALIBRATION_EDGES, CALIBRATION_EDGES[1:]):
        bucket = [(p, hit) for p, hit in confident if low <= p < high]
        if bucket:
            points.append({
                "p": round(sum(p for p, _ in bucket) / len(bucket), 4),
                "won": round(sum(hit for _, hit in bucket) / len(bucket), 4),
                "n": len(bucket),
            })
    return points


def model_changes(rows: Sequence[Row], season: str) -> List[Dict[str, str]]:
    """
    Byttene i sesongen, eldste først. Datoen er første kampdag med den nye
    modellen, lest av hele loggen: i senere sesonger er det ikke noe bytte.
    """
    changes = [{"date": MODEL_CHANGE, "from": "RF", "to": "M1"}]
    first = min((r["date"] for r in rows if pl.model_of(r) == "A7"), default=None)
    if first:
        changes.append({"date": first, "from": "M1", "to": "A7"})
    return [c for c in changes if season_of(c["date"]) == season]


def _log_loss(rows: Sequence[Row]) -> Optional[float]:
    if not rows:
        return None
    return round(-sum(
        math.log(r["p_ml_home"] if r["winner"] == "home" else 1 - r["p_ml_home"]) for r in rows
    ) / len(rows), 4)


def _seen_by(rows: Iterable[Row], model: str) -> List[Row]:
    """Kampene der `model` har et logget tall, med det tallet som prognosen."""
    out = []
    for r in rows:
        p = pl.prob_by(r, model)
        if p is not None:
            out.append({**r, "p_ml_home": p})
    return out


def by_model(rows: Sequence[Row]) -> List[Dict[str, Any]]:
    """
    Én post per modell som er logget. `in_use` er kampene der den ga prognosen på
    sida, `logged` er alle kampene den har tall på.
    """
    out = []
    for code in MODEL_ORDER:
        mine, logged = [r for r in rows if pl.model_of(r) == code], _seen_by(rows, code)
        if not logged:
            continue
        out.append({
            "code": code,
            "first": min((r["date"] for r in mine), default=None),
            "last": max((r["date"] for r in mine), default=None),
            "in_use": compare(mine),
            "logged": compare(logged),
            "all": _count(logged, pl.pick),
            "log_loss": _log_loss(logged),
            "calibration": calibration(logged),
        })
    return out


def head_to_head(rows: Sequence[Row], new: str = "A7", old: str = "M1") -> Dict[str, Any]:
    """To modeller på nøyaktig de samme kampene: de der begge tallene er logget."""
    both = [r for r in rows if pl.prob_by(r, new) is not None and pl.prob_by(r, old) is not None]
    a, b = _seen_by(both, new), _seen_by(both, old)
    apart = [(x, y) for x, y in zip(a, b) if pl.pick(x) != pl.pick(y)]
    return {
        "n": len(both),
        "models": [new, old],
        "hits": {new: _count(a, pl.pick), old: _count(b, pl.pick)},
        "log_loss": {new: _log_loss(a), old: _log_loss(b)},
        "disagree": {"n": len(apart), new: _count([x for x, _ in apart], pl.pick)},
    }


def build(rows: Sequence[Row], season: Optional[str] = None) -> Dict[str, Any]:
    """Alt sida trenger om treffsikkerhet i én sesong (nyeste hvis ikke oppgitt)."""
    season = season or max((r["season"] for r in rows), default="")
    current = [r for r in rows if r["season"] == season]
    final = [r for r in current if r["status"] == "final"]
    predicted = [r for r in final if pl.has_prediction(r)]
    regulation = [r for r in predicted if r["decided_in"] == "REG"]
    return {
        "season": season,
        "coverage": {"finished": len(final), "predicted": len(predicted)},
        "all": {"model": _count(predicted, pl.pick), "home": _count(predicted, _home)},
        "same": compare(predicted),
        "regulation": compare(regulation),
        "model_changes": model_changes(rows, season),
        "models": by_model(predicted),
        "head_to_head": head_to_head(predicted),
        "model_change": MODEL_CHANGE,
        "before_change": compare([r for r in predicted if r["date"] < MODEL_CHANGE]),
        "since_change": compare([r for r in predicted if r["date"] >= MODEL_CHANGE]),
        "calibration": calibration(predicted),
    }
