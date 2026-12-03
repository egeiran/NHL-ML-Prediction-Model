"""
Hovedkandidaten A7 fra docs/model_research_prereg.md: fra rådata til ratinger.
Forskningskode, ikke i produksjon.
"""
from __future__ import annotations

from typing import Dict, Sequence, Tuple

import numpy as np
import pandas as pd

from research_model import DATA, FIRST_STATS, Metric, Spec, default_grid, game_stats, rate

REPORTS = ("skudd", "maal", "keeper")
NE_GRID = default_grid((0.004, 0.006, 0.008, 0.011, 0.015, 0.02, 0.03), (0.35, 0.5, 0.65, 0.8))
EVS_GRID = default_grid((0.065, 0.09, 0.12, 0.16), (0.0, 0.2, 0.35, 0.5))


def load_raw(prefix: str = "", names: Sequence[str] = REPORTS) -> Dict[str, pd.DataFrame]:
    return {n: pd.read_pickle(DATA / "modell" / f"{prefix}{n}.pkl") for n in names}


def playoff_games(maal: pd.DataFrame, known: Sequence[int]) -> pd.DataFrame:
    """Sluttspillkampene fra målrapporten. Lagene er motstanderfeltet i de to radene."""
    m = maal.dropna(subset=["gameId"]).copy()
    m["gameId"] = m["gameId"].astype(int)
    h, r = m[m["homeRoad"] == "H"].set_index("gameId"), m[m["homeRoad"] == "R"].set_index("gameId")
    out = pd.DataFrame({
        "game_id": h.index, "date": pd.to_datetime(h["gameDate"].to_numpy()), "season": h["season"].to_numpy(),
        "home_team": r["opponentTeamAbbrev"].reindex(h.index).to_numpy(), "away_team": h["opponentTeamAbbrev"].to_numpy(),
        "home_goals": h["goalsFor"].to_numpy(), "away_goals": h["goalsAgainst"].to_numpy(),
    })
    out["outcome_code"], out["local_date"], out["po"] = 0, out["date"], 1
    for c in ("home_team", "away_team"):
        out[c] = out[c].replace({"UTA": "ARI"})
    return out[~out["game_id"].isin(set(known))]


def strength_columns(stats: pd.DataFrame) -> pd.DataFrame:
    """Null i målrapporten betyr 0 når laget ikke scoret i det hele tatt."""
    x = stats.copy()
    for side in ("home", "away"):
        zero = x[f"{side}_gtot"] == 0
        for c in [c for c in x if c.startswith(f"{side}_ga") and "On" in c] + [f"{side}_en", f"{side}_g5"]:
            x.loc[x[c].isna() & zero, c] = 0
        x[f"{side}_ne"] = x[f"{side}_gtot"] - x[f"{side}_ga3On3"] - x[f"{side}_en"].fillna(0)
    return x


def a7_observations(games: pd.DataFrame, raw: Dict[str, pd.DataFrame]) -> Tuple[np.ndarray, np.ndarray]:
    """(ne, evs) per kamp: målforskjell uten tomt mål, og andel skudd ved like mange spillere."""
    s = strength_columns(game_stats({k: raw[k] for k in REPORTS}, games))
    tie = games["outcome_code"].to_numpy() == 1
    gd = np.where(tie, 0, (games["home_goals"] - games["away_goals"]).clip(-4, 4)).astype(float)
    ne = (s["home_ne"] - s["away_ne"]).to_numpy(dtype=float)
    ne = np.where(np.isfinite(ne), ne, np.where(games["season"] < FIRST_STATS, gd, np.nan))
    evs = ((s["home_evs"] - s["away_evs"]) / (s["home_evs"] + s["away_evs"])).to_numpy(dtype=float)
    return ne, evs


def a7_timeline(games: pd.DataFrame, raw, po):
    """Grunnserie + sluttspill i tidsrekkefølge, med observasjonene."""
    extra = playoff_games(po["maal"], games["game_id"])
    full = pd.concat([games.assign(po=0), extra], ignore_index=True)
    full = full.sort_values(["local_date", "date", "game_id"]).reset_index(drop=True)
    both = {n: pd.concat([raw[n], po[n]], ignore_index=True) for n in REPORTS}
    ne, evs = a7_observations(full, both)
    return full, ne, evs


def a7_metrics(games: pd.DataFrame, raw, po, **kw) -> Dict[str, Metric]:
    full, ne, evs = a7_timeline(games, raw, po)
    reg = full["po"].to_numpy() == 0
    order = pd.Series(np.arange(reg.sum()), index=full.loc[reg, "game_id"]).reindex(games["game_id"]).to_numpy()
    return {
        "ne_po": Metric("ne_po", rate(full, ne, NE_GRID, **kw)[reg][order], NE_GRID, first=20062007),
        "evs_po": Metric("evs_po", rate(full, evs, EVS_GRID, **kw)[reg][order], EVS_GRID, first=20112012),
    }


A7 = Spec("A7", "ne + EV-skudd, sluttspill teller", ("ne_po", "evs_po"), ("home_b2b", "away_b2b"), joint=True)
M1 = Spec("M1", "Dagens modell", cols=("elo_diff", "home_b2b", "away_b2b"), first_train=20052006)
