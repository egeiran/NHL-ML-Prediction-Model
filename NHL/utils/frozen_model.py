"""
Modellene i produksjon: multinomisk logistisk regresjon med tallene frosset i
JSON. Samme grensesnitt som en scikit-learn-modell (`predict_proba`, `classes_`,
`nhl_meta_`), men plukker sine egne kolonner ved navn, så A7 og M1 kan regnes på
samme rad.

  A7  models/a7_model.json  målrating, skuddandel og back-to-back (produksjon)
  M1  models/m1_model.json  Elo og back-to-back, produksjon 18. oktober 2026 til A7

`train_a7.py` og `train_model.py` skriver filene, én gang i året.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

MODELS_DIR = Path(__file__).resolve().parent.parent / "models"
PRODUCTION = "A7"
MODEL_FILES = {"A7": MODELS_DIR / "a7_model.json", "M1": MODELS_DIR / "m1_model.json"}


class FrozenModel:
    def __init__(self, raw: Dict[str, Any]) -> None:
        self.code: str = raw["code"]
        self.features: List[str] = list(raw["features"])
        self.classes_ = np.array(raw["classes"])
        self._mean, self._scale = np.array(raw["mean"], float), np.array(raw["scale"], float)
        self._coef, self._intercept = np.array(raw["coef"], float), np.array(raw["intercept"], float)
        n, k = len(self.features), len(self.classes_)
        numbers = (self._mean, self._scale, self._coef, self._intercept)
        if [x.shape for x in numbers] != [(n,), (n,), (k, n), (k,)] or not all(np.isfinite(x).all() for x in numbers):
            raise ValueError(f"modellfila for {self.code} er ikke gyldig")
        self.nhl_meta_ = {
            "code": self.code,
            "version": raw["version"],
            "feature_columns": list(self.features),
            "trained_at": raw["trained_at"],
            "ot_home": raw["ot_home"],
            **raw.get("training", {}),
        }

    def predict_proba(self, X) -> np.ndarray:
        values = np.asarray(X[self.features], dtype=float)
        if not np.isfinite(values).all():
            raise ValueError(f"{self.code} mangler tall i {self.features}")
        z = (values - self._mean) / self._scale @ self._coef.T + self._intercept
        z -= z.max(axis=1, keepdims=True)
        p = np.exp(z)
        return p / p.sum(axis=1, keepdims=True)


def load_model(code: str = PRODUCTION, path: Optional[Path] = None) -> FrozenModel:
    raw = json.loads(Path(path or MODEL_FILES[code]).read_text(encoding="utf-8"))
    if raw["code"] != code:
        raise ValueError(f"ventet {code}, fila har {raw['code']}")
    return FrozenModel(raw)


def model_metadata(model) -> Dict[str, Any]:
    """Metadataene til modellen, eller tom dict."""
    return dict(getattr(model, "nhl_meta_", {}) or {})


def freeze(code: str, version: str, features: Sequence[str], mean, scale, coef, intercept,
           ot_home: Dict[str, Any], training: Dict[str, Any]) -> Dict[str, Any]:
    """JSON-formen av en ferdig trent modell."""
    numbers = lambda x: [float(v) for v in x]  # noqa: E731
    return {
        "code": code,
        "version": version,
        "features": list(features),
        "classes": [0, 1, 2],
        "mean": numbers(mean),
        "scale": numbers(scale),
        "coef": [numbers(row) for row in coef],
        "intercept": numbers(intercept),
        "ot_home": ot_home,
        "training": training,
        "trained_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def save(raw: Dict[str, Any], path: Optional[Path] = None) -> Path:
    FrozenModel(raw)
    path = Path(path or MODEL_FILES[raw["code"]])
    path.write_text(json.dumps(raw, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
