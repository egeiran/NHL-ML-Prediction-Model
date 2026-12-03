# train_model.py
"""
Trener M1 (Elo og back-to-back) og fryser den i models/m1_model.json. M1 var
produksjonsmodellen fra 18. oktober 2026 til A7 tok over, og regnes fortsatt
ved siden av den (predictions_log.py). A7 trenes av train_a7.py.

Data: game.csv (2000–2020) skjøtet med ferdigspilte grunnseriekamper fra
NHL-APIet (2020/21 og framover). Elo bygges over hele historikken fra 2000, så
ratingene er innkjørt når treningsvinduet starter. Treningen starter i 2005/06:
før det fantes uavgjort, og OT/SO-klassen betydde noe annet. Siste sesong er
siste komplette, som i A7, så de to er like ferske.

Først rapporteres en ærlig kronologisk test – trent på alt før siste komplette
sesong, testet på den. Deretter trenes den endelige modellen og fryses.

Miljøvariabler:
  NHL_TRAIN_SKIP_API=1     bare game.csv (lokal test uten nettverk)
  NHL_TRAIN_GAMES          games.pkl fra train_a7.py --lag-games, i stedet for APIet
  NHL_TRAIN_UNTIL_SEASON   siste sesong som tas med, f.eks. 20242025 når
                           2025/26 skal backtestes uten lekkasje.
  NHL_TRAIN_OUT            skriv modellen hit i stedet. Uten den lagres ingenting
                           når SKIP_API eller UNTIL_SEASON er satt: en modell
                           trent på et utsnitt skal ikke bli M1.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
from sklearn.metrics import log_loss

from utils import frozen_model
from utils.elo import EloConfig
from utils.feature_engineering import get_feature_columns
from utils.game_history import build_feature_history, load_games
from utils.model_utils import get_feature_importances, train_outcome_model

FIRST_TRAIN_SEASON = 20052006
# 3-mot-3 i OT fra 2015/16. Før det var OT 4-mot-4 og langt flere kamper gikk
# til straffer, så hvem som vinner OT/SO fulgte en annen mekanikk.
FIRST_OT_SEASON = 20152016
# Fem fulle sesonger siden 2020/21 gir ~7 500 kamper. Får vi under dette, er
# APIet nede, og da skal vi ikke stille trene på 2020-data.
MIN_API_GAMES = 1000
LABELS = ["Hjemmeseier", "OT/SO", "Borteseier"]


def complete_seasons(frame) -> list:
    """Komplette sesonger har 1 230–1 312 kamper (868 i koronasesongen). Den pågående har færre."""
    counts = frame["season"].value_counts()
    return sorted(int(s) for s, n in counts.items() if n >= 800)


def chronological_report(frame, feature_cols) -> dict:
    """Trener på alt før siste komplette sesong og tester på den."""
    complete = complete_seasons(frame)
    if len(complete) < 2:
        print("For få sesonger til en kronologisk test.")
        return {}
    test_season = complete[-1]
    train = frame[frame["season"] < test_season]
    test = frame[frame["season"] == test_season]

    model = train_outcome_model(train[feature_cols], train["outcome_code"])
    proba = model.predict_proba(test[feature_cols])
    base = np.bincount(train["outcome_code"], minlength=3) / len(train)
    base_proba = np.tile(base, (len(test), 1))

    ll_model = log_loss(test["outcome_code"], proba, labels=[0, 1, 2])
    ll_base = log_loss(test["outcome_code"], base_proba, labels=[0, 1, 2])

    print(f"\n=== Kronologisk test: trent t.o.m. {train['season'].max()}, testet på {test_season} ===")
    print(f"Kamper: {len(train)} trening, {len(test)} test")
    print(f"Log loss modell:     {ll_model:.4f}")
    print(f"Log loss basisrater: {ll_base:.4f}  (gevinst {ll_base - ll_model:+.4f})")
    print("Kalibrering (snitt predikert vs faktisk):")
    y = test["outcome_code"].to_numpy()
    for cls, label in enumerate(LABELS):
        print(f"  {label:12s} {proba[:, cls].mean():.3f} vs {(y == cls).mean():.3f}")
    return {
        "test_season": int(test_season),
        "test_log_loss": round(float(ll_model), 4),
        "test_base_log_loss": round(float(ll_base), 4),
    }


def fit_ot_home_share(model, frame, feature_cols) -> dict:
    """
    q = P(hjemmelaget vinner | OT/SO), logistisk på s = log(pH / pA) fra
    3-veis-modellen. Gir P(vinner inkl. overtid) = pH + pOT · q (se
    utils/value_utils.ml_from_three_way). Lagres i modellfila.
    """
    from sklearn.linear_model import LogisticRegression

    ot = frame[(frame["outcome_code"] == 1) & (frame["season"] >= FIRST_OT_SEASON)]
    ot = ot[ot["home_goals"] != ot["away_goals"]]
    if len(ot) < 200:
        print(f"For få OT/SO-kamper ({len(ot)}) til å tilpasse q – bruker basisraten.")
        return {}
    proba = model.predict_proba(ot[feature_cols])
    classes = list(model.classes_)
    s = np.log(proba[:, classes.index(0)] / proba[:, classes.index(2)]).reshape(-1, 1)
    y = (ot["home_goals"] > ot["away_goals"]).astype(int).to_numpy()
    fit = LogisticRegression(C=1e6, max_iter=1000).fit(s, y)
    params = {
        "intercept": round(float(fit.intercept_[0]), 5),
        "slope": round(float(fit.coef_[0][0]), 5),
        "n": int(len(ot)),
        "home_win_rate": round(float(y.mean()), 4),
        "first_season": FIRST_OT_SEASON,
    }
    print(
        f"OT/SO-vinner (q): {len(ot)} kamper fra {FIRST_OT_SEASON}, hjemmeseier {y.mean():.3f}, "
        f"intercept {params['intercept']:+.3f}, slope {params['slope']:+.3f}"
    )
    return params


def out_path(env=os.environ) -> Optional[Path]:
    """Hvor modellen skal lagres, eller None når den ikke skal det."""
    out = env.get("NHL_TRAIN_OUT", "").strip()
    if out:
        return Path(out)
    if env.get("NHL_TRAIN_SKIP_API") == "1" or env.get("NHL_TRAIN_UNTIL_SEASON", "").strip():
        return None
    return frozen_model.MODEL_FILES["M1"]


def main() -> int:
    skip_api = os.environ.get("NHL_TRAIN_SKIP_API") == "1"
    games_path = os.environ.get("NHL_TRAIN_GAMES", "").strip()
    until_raw = os.environ.get("NHL_TRAIN_UNTIL_SEASON", "").strip()
    until_season = int(until_raw) if until_raw else None

    if games_path:
        games, n_api = pd.read_pickle(games_path), 0
        if until_season is not None:
            games = games[games["season"] <= until_season].reset_index(drop=True)
        print(f"Loading games from {games_path}...")
    else:
        print("Loading games (game.csv + NHL API)...")
        try:
            games, n_api = load_games(
                include_api=not skip_api,
                until_season=until_season,
                min_api_games=0 if skip_api else MIN_API_GAMES,
            )
        except RuntimeError as exc:
            print(f"[FEIL] {exc}")
            return 1

    print("Computing Elo + back-to-back (chronological, no leakage)...")
    frame, _, _ = build_feature_history(games, EloConfig())
    frame = frame[frame["season"] >= FIRST_TRAIN_SEASON].reset_index(drop=True)
    feature_cols = get_feature_columns()
    report = chronological_report(frame, feature_cols)

    frame = frame[frame["season"] <= complete_seasons(frame)[-1]]
    print(
        f"\nTraining rows: {len(frame)} "
        f"({frame['season'].min()}–{frame['season'].max()}), features: {feature_cols}"
    )
    model = train_outcome_model(frame[feature_cols], frame["outcome_code"])
    scale, logreg = model.named_steps["scale"], model.named_steps["logreg"]
    ot_home = fit_ot_home_share(model, frame, feature_cols)

    print("\nKoeffisient-størrelse (standardiserte features):")
    for feat, imp in get_feature_importances(model, feature_cols):
        print(f"  {feat:12s} {imp:.3f}")

    path = out_path()
    if path is None:
        print("\nTrent på et utsnitt: models/m1_model.json er ikke rørt (NHL_TRAIN_OUT lagrer et annet sted).")
        return 0
    frozen_model.save(frozen_model.freeze(
        "M1", "m1-v1", feature_cols, scale.mean_, scale.scale_, logreg.coef_, logreg.intercept_,
        ot_home=ot_home,
        training={
            "n_games": int(len(frame)),
            "first_season": int(frame["season"].min()),
            "last_season": int(frame["season"].max()),
            "through": frame["date"].max().strftime("%Y-%m-%d"),
            **report,
        },
    ), path)
    print(f"\nSaved {path}. Training complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
