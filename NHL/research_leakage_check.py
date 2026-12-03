#!/usr/bin/env python3
"""
Lekkasjetest for forskningsmodellen (research_model.py).

For utvalgte døgn fjernes alle tall fra døgnet og framover, senere kamper tas
bort, og målene i døgnets egne kamper byttes med tilfeldige. Ratingene før
kampene det døgnet skal være identiske. Det samme gjelder valget av K og c.

    NHL_RESEARCH_DATA=<mappe med games.pkl og modell/> python research_leakage_check.py
"""
from __future__ import annotations

import sys
import warnings

import numpy as np
import pandas as pd

import research_a7 as a7
import research_model as rm

warnings.filterwarnings("ignore")


def truncated(games, raw, po, day, rng):
    g = games[games["local_date"] <= day].copy()
    today = (g["local_date"] == day).to_numpy()
    n = int(today.sum())
    g.loc[today, "home_goals"] = rng.integers(0, 9, n)
    g.loc[today, "away_goals"] = rng.integers(0, 9, n)
    g.loc[today, "outcome_code"] = rng.integers(0, 3, n)
    cut = lambda d: {k: v[pd.to_datetime(v["gameDate"]) < day] for k, v in d.items()}
    return g.reset_index(drop=True), cut(raw), cut(po)


def sample_days(games, seed=1):
    """Sesongåpninger, lagenes første kamper, midt i sesongen, siste døgn, bobla."""
    days = set()
    for s, x in games[games["season"] >= 20112012].groupby("season"):
        d = np.sort(x["local_date"].unique())
        days |= {d[0], d[1], d[4], d[len(d) // 2], d[-1]}
    days.add(np.datetime64("2020-08-02"))
    days.add(np.datetime64("2020-08-09"))
    rng = np.random.default_rng(seed)
    allowed = np.sort(games.loc[games["season"] >= 20112012, "local_date"].unique())
    return sorted(days | set(rng.choice(allowed, 25, replace=False)))


def main() -> int:
    games = rm.load_games()
    raw, po = a7.load_raw("", ("skudd", "maal", "keeper")), a7.load_raw("po_", ("skudd", "maal", "keeper"))
    full = a7.a7_metrics(games, raw, po)
    rng = np.random.default_rng(7)
    checked = 0
    for day in sample_days(games):
        day = pd.Timestamp(day)
        g, r, p = truncated(games, raw, po, day, rng)
        part = a7.a7_metrics(g, r, p)
        here = (g["local_date"] == day).to_numpy()
        there = games["game_id"].isin(g.loc[here, "game_id"]).to_numpy()
        for name in full:
            a = pd.DataFrame(full[name].F[there], index=games.loc[there, "game_id"])
            b = pd.DataFrame(part[name].F[here], index=g.loc[here, "game_id"])
            if not np.allclose(a.to_numpy(), b.loc[a.index].to_numpy(), atol=1e-9):
                print(f"LEKKASJE {name} {day.date()}: {np.abs(a.to_numpy() - b.loc[a.index].to_numpy()).max()}")
                return 1
        checked += int(here.sum())
    print(f"ok: {checked} kamper, {len(sample_days(games))} døgn, {sum(m.F.shape[1] for m in full.values())} konfigurasjoner")

    # Back-to-back: samme svar når senere kamper mangler.
    import evaluate_models as em
    f_all = em.build_frame(games, em.TuneConfig()).set_index("game_id")
    for day in sample_days(games)[::6]:
        g = games[games["local_date"] <= day].reset_index(drop=True)
        f = em.build_frame(g, em.TuneConfig()).set_index("game_id")
        for c in ("home_b2b", "away_b2b", "elo_diff"):
            assert np.allclose(f[c], f_all.loc[f.index, c]), c

    # Valget av K og c for S skal ikke se S eller senere.
    lab = rm.Lab(games, a7.a7_metrics(games, raw, po))
    for S in (20152016, 20192020, 20222023, 20252026):
        day = pd.Timestamp(games.loc[games["season"] == S, "local_date"].min())
        g, r, p = truncated(games, raw, po, day, rng)
        small = rm.Lab(g, a7.a7_metrics(g, r, p))
        a, b = lab.joint_choice(a7.A7, S), small.joint_choice(a7.A7, S)
        assert a == b, (S, a, b)
    print("ok: K og c velges likt uten data fra testsesongen og senere")

    # Trening: ingen testkamp i treningssettet, og sannsynlighetene tåler at framtida fjernes.
    S = 20212022
    later = games["season"] > S
    short = rm.Lab(games[~later].reset_index(drop=True), a7.a7_metrics(games[~later].reset_index(drop=True), raw, po))
    p1 = lab.predict(a7.A7, S, None)[1]
    p2 = short.predict(a7.A7, S, None)[1]
    assert np.allclose(p1, p2, atol=1e-6), np.abs(p1 - p2).max()
    print("ok: prediksjonene for 2021/22 er like uten senere sesonger")
    return 0


if __name__ == "__main__":
    sys.exit(main())
