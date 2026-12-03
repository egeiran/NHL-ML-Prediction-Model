# nhl/model_utils.py
"""Trening av M1 og modellene den sammenlignes med. Modellene i drift ligger i frozen_model.py."""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


def train_outcome_model(X_train, y_train, metadata: Optional[Dict[str, Any]] = None) -> Pipeline:
    """
    Multinomisk logistisk regresjon på standardiserte features.

    Erstatter Random Forest-en. På kronologisk test (trent t.o.m. 2016/17,
    testet på 2017–2020) slo én Elo-variabel i logistisk regresjon skogen
    tydelig på log loss (1,052 mot 1,064), og sannsynlighetene er kalibrerte
    uten justering. Skogen var overkonfident i halene – nettopp der
    value-spillene plukkes fra.
    """
    model = Pipeline(
        [
            ("scale", StandardScaler()),
            ("logreg", LogisticRegression(max_iter=2000)),
        ]
    )
    model.fit(X_train, y_train)
    model.nhl_meta_ = {
        "feature_columns": list(X_train.columns),
        "trained_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        **(metadata or {}),
    }
    return model


def train_random_forest(X_train, y_train) -> RandomForestClassifier:
    """
    Den gamle Random Forest-modellen (form + lag-id + Elo). Brukes ikke i
    produksjon lenger, bare til sammenligning i evaluate_elo.py.
    """
    model = RandomForestClassifier(
        n_estimators=500,
        max_depth=18,
        min_samples_leaf=2,
        max_features="sqrt",
        random_state=42,
        class_weight={0: 1.0, 1: 0.95, 2: 1.0},  # juster for ubalanserte klasser
        n_jobs=-1,  # bruk alle CPU-kjerner
    )
    model.fit(X_train, y_train)
    return model


def get_feature_importances(model, feature_names: List[str]):
    """
    Returnerer feature importance som liste av (feature, importance),
    sortert synkende. For logistisk regresjon: største absolutte koeffisient
    over klassene, på standardiserte features.
    """
    if hasattr(model, "feature_importances_"):
        importances = model.feature_importances_
    else:
        coef = model.named_steps["logreg"].coef_
        importances = abs(coef).max(axis=0)
    return sorted(
        zip(feature_names, importances), key=lambda x: x[1], reverse=True
    )
