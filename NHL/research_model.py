#!/usr/bin/env python3
"""
Forskningskode for docs/model_research_2026-12.md. Brukes ikke i produksjon.

Bygger på walk-forward-harnessen i evaluate_models.py: samme kamper, samme M1,
samme mål. Nytt her er
  - ratinger på lagtall per kamp fra NHLs stats-API (skuddforsøk, mål etter
    styrke, skuddtyper, redninger), alle punkt-i-tid
  - nøstet valg av hyperparametre: for testsesong S bare på sesonger før S
  - vektet, parret Δ mot M1 med bootstrap på spilledøgn

Rådata ligger utenfor repoet (--data). Se docs/model_research_prereg.md.
"""
from __future__ import annotations

import itertools
import json
import math
import os
import sys
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate_models as em  # noqa: E402

DATA = Path(os.environ.get("NHL_RESEARCH_DATA", "."))
FRANCHISE = {"PHX": "ARI", "ATL": "WPG"}
FIRST_STATS = 20102011
DEV_SEASONS = [20122013, 20132014, 20142015, 20152016, 20162017, 20172018, 20182019]
DEV = list(DEV_SEASONS)
TEST = [20152016, 20162017, 20172018, 20182019, 20192020, 20202021,
        20212022, 20222023, 20232024, 20242025, 20252026]
if os.environ.get("NHL_RESEARCH_STAGE") == "test":
    DEV = TEST  # sluttskåring: de samme skriptene på alle elleve sesongene
UNTOUCHED = [s for s in TEST if s >= 20192020]
HALF_LIFE = 3.0  # vekt i evalueringen, låst i forhåndsregistreringen
SEED = em.SEED


def season_start(season: int) -> int:
    return int(season) // 10000


def eval_weights(seasons: np.ndarray) -> np.ndarray:
    return 0.5 ** ((2025 - seasons // 10000) / HALF_LIFE)


# --- data ---------------------------------------------------------------------

def load_games(path: Optional[Path] = None) -> pd.DataFrame:
    games = pd.read_pickle(path or DATA / "games.pkl")
    return games.sort_values(["date", "game_id"]).drop_duplicates("game_id").reset_index(drop=True)


def game_stats(raw: Dict[str, pd.DataFrame], games: pd.DataFrame) -> pd.DataFrame:
    """
    Én rad per kamp med differanser hjemme − borte. Kamper uten tall får NaN.
    `raw` er rapportene slik APIet ga dem.
    """
    out = games[["game_id"]].copy().set_index("game_id")
    sk = raw["skudd"].dropna(subset=["gameId"]).copy()
    sk["gameId"] = sk["gameId"].astype(int)
    sk = sk.set_index("gameId")
    ok = (sk["satFor"] + sk["satAgainst"]) > 0
    sk = sk[ok]
    out["sat_for"], out["sat_ag"] = sk["satFor"], sk["satAgainst"]
    out["usat_for"], out["usat_ag"] = sk["usatFor"], sk["usatAgainst"]
    for k in ("Ahead", "Behind", "Close", "Tied"):
        out[f"sat_{k.lower()}"] = sk[f"sat{k}"]
        out[f"usat_{k.lower()}"] = sk[f"usat{k}"]

    m = raw["maal"].dropna(subset=["gameId"]).copy()
    m["gameId"] = m["gameId"].astype(int)
    for side, code in (("home", "H"), ("away", "R")):
        x = m[m["homeRoad"] == code].set_index("gameId")
        # Mål *mot* laget i raden, altså scoret av motstanderen.
        opp = "away" if side == "home" else "home"
        out[f"{opp}_g5"] = x["goalsAgainst5On5"]
        # 5On4 i denne rapporten = motstanderen hadde 5, laget hadde 4? Avklares i datakontrollen.
        for c in ("3On3", "3On4", "3On5", "4On3", "4On4", "4On5", "5On3", "5On4"):
            out[f"{opp}_ga{c}"] = x[f"goalsAgainst{c}"]
        out[f"{opp}_en"] = x["goalsAgainstEmptyNet"]
        out[f"{opp}_ea"] = x["goalsAgainstExtraAttacker"]
        out[f"{opp}_ps"] = x["goalsAgainstPenaltyShots"]
        out[f"{opp}_gtot"] = x["goalsAgainst"]

    if "keeper" in raw:
        k = raw["keeper"].dropna(subset=["gameId"]).copy()
        k["gameId"] = k["gameId"].astype(int)
        for side, code in (("home", "H"), ("away", "R")):
            opp = "away" if side == "home" else "home"
            x = k[k["homeRoad"] == code].groupby("gameId")[
                ["evShotsAgainst", "ppShotsAgainst", "shShotsAgainst", "evGoalsAgainst", "ppGoalsAgainst",
                 "shGoalsAgainst", "shotsAgainst", "saves", "goalsAgainst"]].sum()
            out[f"{opp}_evs"], out[f"{opp}_pps"], out[f"{opp}_shs"] = x["evShotsAgainst"], x["ppShotsAgainst"], x["shShotsAgainst"]
            out[f"{opp}_evg"], out[f"{opp}_ppg"], out[f"{opp}_shg"] = x["evGoalsAgainst"], x["ppGoalsAgainst"], x["shGoalsAgainst"]
            out[f"{opp}_sa"], out[f"{opp}_ga"] = x["shotsAgainst"], x["goalsAgainst"]
    if "skuddtype" in raw:
        s = raw["skuddtype"].dropna(subset=["gameId"]).copy()
        s["gameId"] = s["gameId"].astype(int)
        for side, code in (("home", "H"), ("away", "R")):
            x = s[s["homeRoad"] == code].set_index("gameId")
            for c in [c for c in x.columns if c.startswith("shotsOnNet") or c.startswith("goals")]:
                out[f"{side}_{c}"] = x[c]
    return out.reset_index()


# --- ratinger -----------------------------------------------------------------

@dataclass(frozen=True)
class Cfg:
    k: float
    c: float
    boost: float = 0.0


def default_grid(ks: Sequence[float], cs: Sequence[float] = (0.35, 0.5, 0.65, 0.8),
                 boosts: Sequence[float] = (0.0,)) -> List[Cfg]:
    return [Cfg(k, c, b) for k, c, b in itertools.product(ks, cs, boosts)]


def rate(games: pd.DataFrame, obs: np.ndarray, cfgs: Sequence[Cfg], tau: float = 10.0,
         delay_days: int = 0, skip_last: bool = False) -> np.ndarray:
    """
    Rating per lag på et måltall (hjemme − borte), for alle konfigurasjoner på én gang.
    Returnerer r_hjemme − r_borte før kampen, (n_kamper × n_cfg).

    Ligaens hjemmesnitt (H) er et løpende snitt som bare oppdateres etter at
    døgnet er ferdig. Kamper uten tall (NaN) oppdaterer ingenting.

    Til produksjonssimuleringen: `delay_days` gir ratingene slik de sto så mange
    døgn tidligere, `skip_last` gir hvert lag ratingen fra før dets forrige kamp.
    """
    n, m = len(games), len(cfgs)
    k = np.array([x.k for x in cfgs])
    c = np.array([x.c for x in cfgs])
    b = np.array([x.boost for x in cfgs])
    home = games["home_team"].replace(FRANCHISE).to_numpy()
    away = games["away_team"].replace(FRANCHISE).to_numpy()
    season = games["season"].to_numpy()
    day = games["local_date"].to_numpy()
    ids = {t: i for i, t in enumerate(sorted(set(home) | set(away)))}
    hi = np.array([ids[t] for t in home])
    ai = np.array([ids[t] for t in away])
    r = np.zeros((len(ids), m))
    last = np.zeros(len(ids), dtype=int)
    gp = np.zeros(len(ids), dtype=int)
    out = np.empty((n, m))
    H, nh = 0.0, 0
    pending: List[float] = []
    cur_day = None
    use_boost = bool(b.any())
    snaps: List[Tuple] = []  # (døgn, ratinger, siste sesong) ved inngangen til døgnet
    prev_r = np.zeros_like(r)
    prev_last = np.zeros(len(ids), dtype=int)
    for i in range(n):
        if day[i] != cur_day:
            for o in pending:
                nh += 1
                H += (o - H) * max(1.0 / nh, 0.0008)
            pending = []
            cur_day = day[i]
            if delay_days:
                snaps.append((cur_day, r.copy(), last.copy()))
                cut = cur_day - np.timedelta64(delay_days, "D")
                while len(snaps) > 1 and snaps[1][0] <= cut:
                    snaps.pop(0)
                # Tilstanden ved inngangen til første døgn etter `cut` eller på `cut`.
        h, a, s = hi[i], ai[i], season[i]
        for t in (h, a):
            if last[t] != s:
                if last[t]:
                    r[t] = r[t] * c
                last[t] = s
                gp[t] = 0
        if delay_days:
            cut = cur_day - np.timedelta64(delay_days, "D")
            snap = next((x for x in snaps if x[0] > cut), snaps[-1]) if snaps[0][0] < cut else snaps[0]
            rs, ls = snap[1], snap[2]
            vh = rs[h] if ls[h] == s or not ls[h] else rs[h] * c
            va = rs[a] if ls[a] == s or not ls[a] else rs[a] * c
            out[i] = vh - va
            base = r[h] - r[a]
        elif skip_last:
            vh = prev_r[h] if prev_last[h] == s or not prev_last[h] else prev_r[h] * c
            va = prev_r[a] if prev_last[a] == s or not prev_last[a] else prev_r[a] * c
            out[i] = vh - va
            base = r[h] - r[a]
            prev_r[h], prev_r[a] = r[h].copy(), r[a].copy()
            prev_last[h] = prev_last[a] = s
        else:
            out[i] = base = r[h] - r[a]
        o = obs[i]
        if o == o:
            err = o - (base + H)
            if use_boost:
                r[h] += k * (1 + b * math.exp(-gp[h] / tau)) * err
                r[a] -= k * (1 + b * math.exp(-gp[a] / tau)) * err
            else:
                r[h] += k * err
                r[a] -= k * err
            pending.append(o)
        gp[h] += 1
        gp[a] += 1
    return out


@dataclass
class Metric:
    """Et måltall med alle konfigurasjonene regnet, og hvilken som velges per testsesong."""
    name: str
    F: np.ndarray
    cfgs: Sequence[object]
    first: int = 20112012
    best: Dict[int, int] = field(default_factory=dict)

    def choose(self, frame: pd.DataFrame, seasons: Sequence[int]) -> "Metric":
        """Lavest kvadratfeil på målforskjell i ordinær tid, bare på sesonger før S."""
        y = (frame["reg_home"] - frame["reg_away"]).clip(-4, 4).to_numpy(dtype=float)
        ses = frame["season"].to_numpy()
        for S in seasons:
            mask = (ses >= self.first) & (ses < S) & np.isfinite(self.F).all(axis=1)
            yy = y[mask] - y[mask].mean()
            X = self.F[mask] - self.F[mask].mean(axis=0)
            sxx = (X ** 2).sum(axis=0)
            sxy = (X * yy[:, None]).sum(axis=0)
            gain = np.where(sxx > 0, sxy ** 2 / np.maximum(sxx, 1e-12), -1.0)
            self.best[S] = int(np.argmax(gain))
        return self

    def col(self, S: int) -> np.ndarray:
        return self.F[:, self.best[S]]


def elo_metric(games: pd.DataFrame, boosts: Sequence[float] = (0.0,)) -> Metric:
    """Elo med nøstet K, sesongregresjon, OT-score og målforskjell (logistisk oppdatering)."""
    cfgs, cols = [], []
    for k, reg, ot, mov in itertools.product((4.0, 6.0, 8.0), (0.6, 0.7, 0.85), (0.6, 0.75), (0.0, 1.0)):
        for bst in boosts:
            cfg = (em.TuneConfig(k, 50.0, reg, ot, mov), bst)
            cfgs.append(cfg)
            cols.append(em.fast_elo_diff(games, cfg[0]) if not bst else _elo_boost(games, cfg[0], bst))
    return Metric("elo_tuned", np.column_stack(cols), cfgs, first=20062007)


def _elo_boost(ordered: pd.DataFrame, cfg, boost: float, tau: float = 10.0) -> np.ndarray:
    """Som em.fast_elo_diff, men K er større i lagets første kamper hver sesong."""
    home, away = ordered["home_team"].to_numpy(), ordered["away_team"].to_numpy()
    season = ordered["season"].to_numpy()
    hg, ag = ordered["home_goals"].to_numpy(float), ordered["away_goals"].to_numpy(float)
    ot = ordered["outcome_code"].to_numpy() == 1
    R: Dict[str, float] = {}
    L: Dict[str, int] = {}
    G: Dict[str, int] = {}
    out = np.empty(len(ordered))
    for i in range(len(ordered)):
        h, a, s = home[i], away[i], season[i]
        for t in (h, a):
            x = R.get(t, 1500.0)
            if t in L and L[t] != s:
                x = 1500.0 + cfg.season_regression * (x - 1500.0)
            if L.get(t) != s:
                G[t] = 0
            R[t], L[t] = x, s
        rh, ra = R[h], R[a]
        out[i] = rh - ra
        e = 1 / (1 + 10 ** (-((rh + cfg.home_advantage) - ra) / 400))
        won = hg[i] > ag[i]
        act = (cfg.ot_win_score if won else 1 - cfg.ot_win_score) if ot[i] else float(won)
        k = cfg.k_factor
        if cfg.mov_scale:
            gd = min(abs(hg[i] - ag[i]), 4.0)
            wa = (rh + cfg.home_advantage - ra) * (1 if won else -1)
            k *= (1 + cfg.mov_scale * (math.log1p(gd) - math.log(2))) * 2.2 / (wa * 0.001 + 2.2)
        d = k * (act - e)
        R[h] = rh + d * (1 + boost * math.exp(-G[h] / tau))
        R[a] = ra - d * (1 + boost * math.exp(-G[a] / tau))
        G[h] += 1
        G[a] += 1
    return out


# --- modeller -----------------------------------------------------------------

@dataclass
class Spec:
    code: str
    label: str
    metrics: Sequence[str] = ()
    cols: Sequence[str] = ("home_b2b", "away_b2b")
    first_train: int = FIRST_STATS
    half_life: object = None  # None = uvektet, tall = fast, sekvens = nøstet valg
    kind: str = "logit"
    C: float = 1.0
    transform: Optional[Callable] = None
    joint: bool = False  # velg K og c for alle måltallene samlet, ikke hvert for seg


def softmax_fit(X, y, w, C=1.0):
    mu, sd = np.average(X, axis=0, weights=w), None
    sd = np.sqrt(np.average((X - mu) ** 2, axis=0, weights=w))
    sd[sd == 0] = 1.0
    model = LogisticRegression(C=C, max_iter=3000)
    model.fit((X - mu) / sd, y, sample_weight=w)
    return lambda Z: model.predict_proba((Z - mu) / sd), model, mu, sd


def fit_q(p3, y_ml, outcome, season, w):
    mask = (outcome == 1) & (season >= em.FIRST_OT_SEASON)
    if mask.sum() < 200:
        return lambda p: np.full(len(p), 0.507)
    s = np.log(p3[mask, 0] / p3[mask, 2]).reshape(-1, 1)
    fit = LogisticRegression(C=1e6, max_iter=1000).fit(s, y_ml[mask], sample_weight=w[mask])
    return lambda p: fit.predict_proba(np.log(p[:, 0] / p[:, 2]).reshape(-1, 1))[:, 1]


class Lab:
    def __init__(self, games: pd.DataFrame, metrics: Dict[str, Metric], extra: Optional[pd.DataFrame] = None):
        self.games = games
        frame = em.build_frame(games, em.TuneConfig())  # gir M1-features og hvile/reise
        # build_frame kutter før 2005/06; ratingene er regnet på hele `games`.
        pos = pd.Series(np.arange(len(games)), index=games["game_id"])
        self.pos = frame["game_id"].map(pos).to_numpy()
        self.frame = frame
        if extra is not None:
            self.frame = frame.merge(extra, on="game_id", how="left")
        self.metrics = metrics
        for m in metrics.values():
            m.F = m.F[self.pos]
            m.choose(self.frame, sorted(set(DEV_SEASONS + TEST + [20262027])))
        self.y3 = self.frame["outcome_code"].to_numpy()
        self.y = self.frame["ml2"].to_numpy()
        self.season = self.frame["season"].to_numpy()
        self.cache: Dict[Tuple, Tuple[np.ndarray, np.ndarray]] = {}
        self._joint: Dict[Tuple, Dict[str, int]] = {}

    def joint_choice(self, spec: Spec, S: int) -> Dict[str, int]:
        """
        Koordinatvis valg av K og c: for hvert måltall konfigurasjonen som gir lavest
        kvadratfeil på målforskjell sammen med de andre. Bare sesonger før S.
        """
        key = (tuple(spec.metrics), tuple(spec.cols), S)
        if key in self._joint:
            return self._joint[key]
        mask = (self.season < S) & (self.season >= max(self.metrics[m].first for m in spec.metrics))
        y = (self.frame["reg_home"] - self.frame["reg_away"]).clip(-4, 4).to_numpy(dtype=float)[mask]
        base = np.column_stack([np.ones(mask.sum())] + [self.frame[c].to_numpy(dtype=float)[mask] for c in spec.cols])
        Fs = {m: np.nan_to_num(self.metrics[m].F[mask]) for m in spec.metrics}
        best = {m: self.metrics[m].best[S] for m in spec.metrics}
        for _ in range(4):
            changed = False
            for m in spec.metrics:
                others = np.column_stack([base] + [Fs[o][:, best[o]] for o in spec.metrics if o != m])
                Q, _r = np.linalg.qr(others)
                yy = y - Q @ (Q.T @ y)
                X = Fs[m] - Q @ (Q.T @ Fs[m])
                sxx = (X ** 2).sum(axis=0)
                sxy = X.T @ yy
                # Positiv virkning kreves: et måltall skal ikke snu fortegn av flaks.
                gain = np.where((sxx > 1e-9) & (sxy > 0), sxy ** 2 / np.maximum(sxx, 1e-12), -1.0)
                j = int(np.argmax(gain))
                changed |= j != best[m]
                best[m] = j
            if not changed:
                break
        self._joint[key] = best
        return best

    def X(self, spec: Spec, S: int) -> np.ndarray:
        if spec.joint and spec.metrics:
            pick = self.joint_choice(spec, S)
            parts = [self.metrics[m].F[:, pick[m]] for m in spec.metrics]
        else:
            parts = [self.metrics[m].col(S) for m in spec.metrics]
        parts += [self.frame[c].to_numpy(dtype=float) for c in spec.cols]
        X = np.column_stack(parts)
        X = np.where(np.isfinite(X), X, 0.0)
        if spec.transform:
            X = spec.transform(self, spec, X)
        return X

    def weights(self, S: int, hl) -> np.ndarray:
        if not hl:
            return np.ones(len(self.season))
        return 0.5 ** ((season_start(S) - 1 - self.season // 10000) / hl)

    def predict(self, spec: Spec, S: int, hl, sel: Optional[int] = None) -> Tuple[np.ndarray, np.ndarray]:
        """Tren på sesonger < S, gi (p3, p_ml) for S. `sel` = sesongen hyperparametrene hører til."""
        key = (spec.code, S, hl, sel)
        if key in self.cache:
            return self.cache[key]
        X = self.X(spec, sel or S)
        tr = (self.season < S) & (self.season >= spec.first_train)
        te = self.season == S
        w = self.weights(S, hl)[tr]
        if spec.kind == "logit":
            f, *_ = softmax_fit(X[tr], self.y3[tr], w, spec.C)
            p3tr, p3 = f(X[tr]), f(X[te])
        elif spec.kind == "hgb":
            from sklearn.ensemble import HistGradientBoostingClassifier
            mdl = HistGradientBoostingClassifier(max_iter=120, learning_rate=0.04, max_leaf_nodes=8,
                                                 min_samples_leaf=120, l2_regularization=5.0, random_state=SEED)
            mdl.fit(X[tr], self.y3[tr], sample_weight=w)
            p3tr, p3 = mdl.predict_proba(X[tr]), mdl.predict_proba(X[te])
        elif spec.kind == "poisson":
            p3tr, p3 = self._poisson(X, tr, te, w)
        else:
            raise ValueError(spec.kind)
        q = fit_q(p3tr, self.y[tr], self.y3[tr], self.season[tr], w)(p3)
        out = (p3, p3[:, 0] + p3[:, 1] * q)
        self.cache[key] = out
        return out

    def _poisson(self, X, tr, te, w):
        from scipy.stats import poisson
        from sklearn.linear_model import PoissonRegressor
        mu = np.average(X[tr], axis=0, weights=w)
        sd = np.sqrt(np.average((X[tr] - mu) ** 2, axis=0, weights=w))
        sd[sd == 0] = 1
        Z = (X - mu) / sd
        rh, ra = self.frame["reg_home"].to_numpy(), self.frame["reg_away"].to_numpy()
        mh = PoissonRegressor(alpha=1e-4, max_iter=1000).fit(Z[tr], rh[tr], sample_weight=w)
        ma = PoissonRegressor(alpha=1e-4, max_iter=1000).fit(Z[tr], ra[tr], sample_weight=w)
        g = np.arange(13)

        def dist(lh, la, dm):
            ph, pa = poisson.pmf(g[None], lh[:, None]), poisson.pmf(g[None], la[:, None])
            ch = np.cumsum(pa, axis=1)
            p_home = (ph[:, 1:] * ch[:, :-1]).sum(axis=1)
            p_draw = (ph * pa).sum(axis=1) * dm
            cah = np.cumsum(ph, axis=1)
            p_away = (pa[:, 1:] * cah[:, :-1]).sum(axis=1)
            p = np.column_stack([p_home, p_draw, p_away])
            return p / p.sum(axis=1, keepdims=True)
        raw = dist(mh.predict(Z[tr]), ma.predict(Z[tr]), 1.0)
        dm = np.average(self.y3[tr] == 1, weights=w) / np.average(raw[:, 1], weights=w)
        return dist(mh.predict(Z[tr]), ma.predict(Z[tr]), dm), dist(mh.predict(Z[te]), ma.predict(Z[te]), dm)

    def run(self, spec: Spec, seasons: Sequence[int]) -> pd.DataFrame:
        parts = []
        for S in seasons:
            hl = spec.half_life
            if isinstance(hl, (tuple, list)):
                hl = self._pick_hl(spec, S)
            p3, p = self.predict(spec, S, hl)
            parts.append(self._pack(S, p3, p))
        return pd.concat(parts, ignore_index=True)

    def _pick_hl(self, spec: Spec, S: int):
        """Halveringstid i treningen: lavest log loss i de fire sesongene før S."""
        val = [v for v in sorted(set(self.season)) if spec.first_train + 2 * 10001 <= v < S][-4:]
        best, best_ll = None, np.inf
        for hl in spec.half_life:
            tot = n = 0.0
            for v in val:
                _, p = self.predict(spec, v, hl, sel=S if v not in self.metrics_seasons() else v)
                y = self.y[self.season == v]
                tot += em.ll2(p, y).sum()
                n += len(y)
            if n and tot / n < best_ll:
                best, best_ll = hl, tot / n
        return best

    def metrics_seasons(self):
        for m in self.metrics.values():
            return set(m.best)
        return set(DEV + TEST)

    def _pack(self, S, p3, p) -> pd.DataFrame:
        t = self.frame[self.season == S]
        return pd.DataFrame({
            "game_id": t["game_id"].to_numpy(), "season": S, "local_date": t["local_date"].to_numpy(),
            "min_gp": t["min_gp"].to_numpy(), "y_ml": t["ml2"].to_numpy(), "outcome_code": t["outcome_code"].to_numpy(),
            "p_ml": p, "p_home": p3[:, 0], "p_draw": p3[:, 1], "p_away": p3[:, 2],
            "ll_ml2": em.ll2(p, t["ml2"].to_numpy()), "ll_reg3": em.ll3(p3, t["outcome_code"].to_numpy()),
        })


# --- måling -------------------------------------------------------------------

def day_bootstrap(diff: np.ndarray, w: np.ndarray, days: np.ndarray, rounds: int = 4000,
                  seed: int = SEED, level: float = 0.95) -> Tuple[float, float]:
    _, inv = np.unique(days, return_inverse=True)
    num = np.bincount(inv, weights=diff * w)
    den = np.bincount(inv, weights=w)
    rng = np.random.default_rng(seed)
    n = len(num)
    out = np.empty(rounds)
    for start in range(0, rounds, 500):
        idx = rng.integers(0, n, size=(min(500, rounds - start), n))
        out[start:start + len(idx)] = num[idx].sum(axis=1) / den[idx].sum(axis=1)
    a = (1 - level) / 2
    return float(np.quantile(out, a)), float(np.quantile(out, 1 - a))


def slope(p, y, w=None) -> float:
    z = np.log(np.clip(p, 1e-6, 1 - 1e-6) / np.clip(1 - p, 1e-6, 1)).reshape(-1, 1)
    return float(LogisticRegression(C=1e6, max_iter=1000).fit(z, y, sample_weight=w).coef_[0][0])


def compare(cand: pd.DataFrame, ref: pd.DataFrame, weighted: bool = True, level: float = 0.95) -> Dict[str, float]:
    r = ref.set_index("game_id")
    c = cand.set_index("game_id").loc[r.index]
    d = (c["ll_ml2"] - r["ll_ml2"]).to_numpy()
    d3 = (c["ll_reg3"] - r["ll_reg3"]).to_numpy()
    days = r["local_date"].to_numpy()
    ew = eval_weights(r["season"].to_numpy())
    one = np.ones(len(d))
    lo, hi = day_bootstrap(d, one, days, level=level)
    wlo, whi = day_bootstrap(d, ew, days, level=level)
    d3w = float(np.average(d3, weights=ew))
    per = pd.Series(d).groupby(r["season"].to_numpy()).mean()
    y, p = c["y_ml"].to_numpy(), c["p_ml"].to_numpy()
    return {
        "n": len(d), "ll": float(c["ll_ml2"].mean()), "d": float(d.mean()), "lo": lo, "hi": hi,
        "wd": float(np.average(d, weights=ew)), "wlo": wlo, "whi": whi,
        "d3": float(d3.mean()), "wd3": d3w, "better": int((per < 0).sum()), "seasons": int(len(per)),
        "acc": float(((p >= 0.5) == (y == 1)).mean()), "wacc": float(np.average((p >= 0.5) == (y == 1), weights=ew)),
        "slope": slope(p, y), "wslope": slope(p, y, ew),
    }


def log_variant(code: str, label: str, stage: str, res: Dict[str, float]) -> None:
    """Hver skåring føres, også de mislykkede."""
    with open(DATA / "modell" / "variantlogg.jsonl", "a", encoding="utf-8") as f:
        stage = os.environ.get("NHL_RESEARCH_STAGE", stage)
        f.write(json.dumps({"code": code, "label": label, "stage": stage, **res}) + "\n")
