"""
Treffsikkerhet på vinner, regnet fra prognoseloggen (predictions_log.py).

Et treff er at laget modellen trodde mest på, vant kampen inkludert overtid.
Modellen, Norsk Tipping og «alltid hjemmelaget» måles alltid på nøyaktig de
samme kampene (`same`): kampene der modellen har en prognose og Norsk Tipping har
en favoritt, altså laget med lavest odds i 60-minuttersmarkedet. Kamper uten odds
eller med lik odds på lagene er ikke med.

Kun stdlib.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import predictions_log as pl

Row = Dict[str, Any]

# Dagens modell (logistisk, Elo + back-to-back) tok over denne dagen.
MODEL_CHANGE = "2026-10-18"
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


def build(rows: Sequence[Row], season: Optional[str] = None) -> Dict[str, Any]:
    """Alt sida trenger om treffsikkerhet i én sesong (nyeste hvis ikke oppgitt)."""
    season = season or max((r["season"] for r in rows), default="")
    final = [r for r in rows if r["season"] == season and r["status"] == "final"]
    predicted = [r for r in final if pl.has_prediction(r)]
    regulation = [r for r in predicted if r["decided_in"] == "REG"]
    return {
        "season": season,
        "coverage": {"finished": len(final), "predicted": len(predicted)},
        "all": {"model": _count(predicted, pl.pick), "home": _count(predicted, _home)},
        "same": compare(predicted),
        "regulation": compare(regulation),
        "model_change": MODEL_CHANGE,
        "before_change": compare([r for r in predicted if r["date"] < MODEL_CHANGE]),
        "since_change": compare([r for r in predicted if r["date"] >= MODEL_CHANGE]),
        "calibration": calibration(predicted),
    }
