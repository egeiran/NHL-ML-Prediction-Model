#!/usr/bin/env python3
"""
Trener A7, produksjonsmodellen, og skriver tre filer i models/:

  a7_model.json     koeffisienter, skalering og q for overtid
  a7_ratings.json   ratingene per lag, startpunktet for update_a7_ratings.py
  a7_backtest.json  treff og kalibrering fra walk-forward-testen (--backtest)

Kjøres for hånd, én gang i året etter at sesongen er ferdig. Dagsjobben trener
aldri. Rådataene ligger utenfor repoet (NHL_RESEARCH_DATA eller --data):

  games.pkl                   kamphistorikken, fra `--lag-games`
  modell/{maal,keeper}.pkl    lagtall per kamp i grunnserien, fra research_fetch.py
  modell/po_{maal,keeper}.pkl det samme for sluttspillet

    NHL_RESEARCH_DATA=<mappe> python research_fetch.py maal keeper
    NHL_RESEARCH_DATA=<mappe> python train_a7.py --lag-games
    NHL_RESEARCH_DATA=<mappe> python train_a7.py
    NHL_RESEARCH_DATA=<mappe> python research_run.py --lagre <mappe>/pred.pkl
    NHL_RESEARCH_DATA=<mappe> python train_a7.py --backtest <mappe>/pred.pkl

Treningen bruker alle komplette sesonger fra 2010/11, uten vekting. K og c står
fast (utils/a7.py); velges de på nytt, må begge filene lages på nytt sammen.
Se docs/model_research_2026-12.md for hvordan de ble valgt.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import timedelta
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from utils import a7, frozen_model
from utils.feature_engineering import A7_FEATURE_COLUMNS
from utils.game_history import add_back_to_back

FIRST_TRAIN_SEASON = 20102011  # første sesong med lagtall
FIRST_OT_SEASON = 20152016  # 3 mot 3, samme som train_model.py
MIN_COMPLETE = 800
BACKTEST_PATH = frozen_model.MODELS_DIR / "a7_backtest.json"


# --- ratinghistorikken --------------------------------------------------------

def _rows(data: Path, name: str) -> List[Dict]:
    raw = pd.concat([pd.read_pickle(data / "modell" / f"{p}{name}.pkl") for p in ("", "po_")], ignore_index=True)
    raw = raw.dropna(subset=["gameId"])
    return raw.astype(object).where(raw.notna(), None).to_dict("records")


def timeline(games: pd.DataFrame, goal_rows: List[Dict], goalie_rows: List[Dict]) -> List[a7.Game]:
    """
    Alle kampene i tidsrekkefølge, med tall der de finnes. Før 2010/11 er det
    bare resultatet: målforskjellen (0 i overtid, klippet ved 4) og ingen skudd.
    """
    goals, goalies = a7._index(goal_rows, "teamId"), a7._index(goalie_rows, "playerId")
    out: List[Tuple[Tuple, a7.Game]] = []
    known = {int(gid) for gid in games["game_id"]}
    first = games.loc[games["season"] >= FIRST_TRAIN_SEASON]
    missing = first.loc[~first["game_id"].isin(list(goals))]
    if len(missing):
        raise RuntimeError(f"{len(missing)} kamper mangler i rapportene, første {missing['local_date'].min():%Y-%m-%d} "
                           f"({int(missing['game_id'].iloc[0])}). Hent dem (research_fetch.py, LAST_DAY) først.")
    # Det som ikke står i games.pkl, regnes som sluttspill. En seriekamp der ville
    # oppdatert ratingene, men manglet i treningen.
    extra = [gid for gid in goals if gid not in known and str(gid)[4:6] != "03"]
    if extra:
        raise RuntimeError(f"{len(extra)} seriekamper i rapportene mangler i games.pkl: {sorted(extra)[:3]}")
    for g in games.itertuples(index=False):
        ne = evs = None
        if g.game_id in goals:
            ne, evs = a7.observe(int(g.game_id), goals[g.game_id], goalies.get(g.game_id, ()))
        elif g.season < FIRST_TRAIN_SEASON:
            diff = int(g.home_goals) - int(g.away_goals)
            ne = 0.0 if g.outcome_code == 1 else float(max(-4, min(4, diff)))
        day = g.local_date.strftime("%Y-%m-%d")
        out.append(((day, g.date, int(g.game_id)),
                    a7.Game(int(g.game_id), day, int(g.season), g.home_team, g.away_team, ne, evs)))
    for gid, rows in goals.items():
        if gid in known:
            continue
        side = {r["homeRoad"]: r for r in rows}
        day = str(side["H"]["gameDate"])[:10]
        ne, evs = a7.observe(gid, rows, goalies.get(gid, ()))
        out.append(((day, pd.Timestamp(day), gid), a7.Game(
            gid, day, int(side["H"]["season"]), side["R"]["opponentTeamAbbrev"], side["H"]["opponentTeamAbbrev"], ne, evs)))
    return [g for _, g in sorted(out, key=lambda x: x[0])]


def feature_frame(games: pd.DataFrame, played: Sequence[a7.Game]) -> pd.DataFrame:
    """Grunnseriekampene med A7s features slik de sto før kampen."""
    diffs = a7.Ratings().play(played)
    rows = pd.DataFrame({
        "game_id": [g.game_id for g in played],
        "ne_diff": [d["ne"] for d in diffs],
        "evs_diff": [d["evs"] for d in diffs],
    })
    frame = add_back_to_back(games).merge(rows, on="game_id", how="left", validate="one_to_one")
    frame["home_won"] = (frame["home_goals"] > frame["away_goals"]).astype(int)
    return frame


# --- modell -------------------------------------------------------------------

def complete_seasons(frame: pd.DataFrame) -> List[int]:
    counts = frame["season"].value_counts()
    return sorted(int(s) for s, n in counts.items() if n >= MIN_COMPLETE)


def fit(frame: pd.DataFrame, last_season: int) -> Dict:
    train = frame[(frame["season"] >= FIRST_TRAIN_SEASON) & (frame["season"] <= last_season)]
    X = train[A7_FEATURE_COLUMNS].to_numpy(dtype=float)
    mean, scale = X.mean(axis=0), X.std(axis=0)
    model = LogisticRegression(max_iter=3000).fit((X - mean) / scale, train["outcome_code"].to_numpy())
    p3 = model.predict_proba((X - mean) / scale)
    ot = ((train["outcome_code"] == 1) & (train["season"] >= FIRST_OT_SEASON)).to_numpy()
    won = train["home_won"].to_numpy()[ot]
    q = LogisticRegression(C=1e6, max_iter=1000).fit(np.log(p3[ot, 0] / p3[ot, 2]).reshape(-1, 1), won)
    return frozen_model.freeze(
        "A7", "a7-v1", A7_FEATURE_COLUMNS, mean, scale, model.coef_, model.intercept_,
        ot_home={
            "intercept": float(q.intercept_[0]), "slope": float(q.coef_[0][0]), "n": int(ot.sum()),
            "home_win_rate": round(float(won.mean()), 4), "first_season": FIRST_OT_SEASON,
        },
        training={
            "n_games": int(len(train)), "first_season": FIRST_TRAIN_SEASON, "last_season": last_season,
            "through": train["local_date"].max().strftime("%Y-%m-%d"),
        },
    )


def seed_state(played: Sequence[a7.Game]) -> Dict:
    """Ratingtilstanden etter siste kamp med tall, med base fra før vinduet."""
    through = max(g.date for g in played if g.ne is not None and g.evs is not None)
    late = [g.game_id for g in played if g.date > through]
    if late:
        raise RuntimeError(f"{len(late)} kamper etter {through} er uten tall: {late[:3]}")
    cut = (a7._day(through) - timedelta(days=a7.WINDOW_DAYS + 1)).isoformat()
    base = a7.Ratings()
    base.play([g for g in played if g.date <= cut])
    return a7.make_state(base, cut, [g for g in played if g.date > cut], through,
                         updated_at=f"{through}T00:00:00Z")


# --- backtest -----------------------------------------------------------------

# Det som er prøvd oppå A7, og som sida kan vise. Kodene er de i model_research_variants.csv.
CANDIDATES = {
    "A7e": "Elo i tillegg",
    "B9_600": "Keeperen som antas å starte",
    "B12_25": "Åpningslagets produksjon forrige sesong",
    "A7h": "Løpende hjemmefordel",
    "A7r": "Nyere kamper teller mest i treningen",
    "A7p": "Poisson på mål",
    "C2": "Gradient boosting på de samme tallene",
}


def backtest(pred_path: Path) -> Dict:
    """Tallene fra walk-forward-testen, der K og c er valgt på nytt for hver sesong."""
    import evaluate_models as em
    import research_model as rm

    pred = pd.read_pickle(pred_path)
    a, m1 = pred["A7"].set_index("game_id"), pred["M1"].set_index("game_id")
    a = a.loc[m1.index]
    seasons = sorted(int(s) for s in m1["season"].unique())

    def one(r: pd.DataFrame) -> Dict:
        return {**em.site_model(r["p_ml"].to_numpy(), r["y_ml"].to_numpy()),
                "log_loss": round(float(r["ll_ml2"].mean()), 4),
                "log_loss_reg": round(float(r["ll_reg3"].mean()), 4)}

    def against(r: pd.DataFrame, ref: pd.DataFrame) -> Dict:
        c = rm.compare(r.reset_index(), ref.reset_index())
        return {"delta": round(c["d"], 4), "low": round(c["lo"], 4), "high": round(c["hi"], 4),
                "sure": bool(c["hi"] < 0), "better": c["better"], "seasons": c["seasons"]}

    out = {
        "source": "Walk-forward i docs/model_research_2026-12.md. Frosset: CI har ikke lagtallene.",
        "first_season": seasons[0], "last_season": seasons[-1],
        **one(a),
        "vs_m1": against(a, m1),
        "per_season": [
            {"season": s, "n": int((m1["season"] == s).sum()),
             "hits": int(((a["p_ml"] >= 0.5) == (a["y_ml"] == 1))[a["season"] == s].sum()),
             "log_loss": round(float(a.loc[a["season"] == s, "ll_ml2"].mean()), 4)}
            for s in seasons
        ],
        "candidates": [
            {"code": code, "label": label, "ref": "A7", **against(pred[code].set_index("game_id").loc[a.index], a)}
            for code, label in CANDIDATES.items() if code in pred
        ],
        # Samme kamper, så sida kan stille dem mot hverandre uten å regne.
        "m1": one(m1),
    }
    return out


# --- kjøring ------------------------------------------------------------------

def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Trener A7")
    parser.add_argument("--data", type=Path, default=Path(os.environ.get("NHL_RESEARCH_DATA", ".")))
    parser.add_argument("--lag-games", action="store_true", help="hent kamphistorikken og skriv games.pkl")
    parser.add_argument("--backtest", type=Path, help="prediksjonene fra research_run.py --lagre")
    args = parser.parse_args(argv)

    if args.lag_games:
        from utils.game_history import load_games

        games, n_api = load_games(include_api=True, min_api_games=1000)
        games.to_pickle(args.data / "games.pkl")
        print(f"games.pkl: {len(games)} kamper, {n_api} fra APIet")
        return 0
    if args.backtest:
        result = backtest(args.backtest)
        BACKTEST_PATH.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"a7_backtest.json: {result['model_hits']} av {result['n']}, {result['vs_m1']}")
        return 0

    games = pd.read_pickle(args.data / "games.pkl").sort_values(["date", "game_id"]).drop_duplicates("game_id")
    played = timeline(games, _rows(args.data, "maal"), _rows(args.data, "keeper"))
    frame = feature_frame(games.reset_index(drop=True), played)
    last = complete_seasons(frame)[-1]
    model = fit(frame, last)
    frozen_model.save(model)
    state = seed_state(played)
    a7.save_state(state)
    print(f"A7 trent på {model['training']['n_games']} kamper, {FIRST_TRAIN_SEASON}–{last}; "
          f"ratinger t.o.m. {state['through']} ({len(state['current']['teams'])} lag)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
