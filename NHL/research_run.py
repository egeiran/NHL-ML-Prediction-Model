#!/usr/bin/env python3
"""
Gjenskaper hovedtallene i docs/model_research_2026-12.md: A7 og A7n mot M1,
kravene fra forhåndsregistreringen og hva foreldede tall koster.

    NHL_RESEARCH_DATA=<mappe med games.pkl og modell/> python research_run.py
    ... python research_run.py --lagre pred.pkl   # prediksjonene per kamp, til train_a7.py --backtest
"""
from __future__ import annotations

import sys
import warnings

import numpy as np
import pandas as pd

import research_a7 as a7
import research_model as rm

warnings.filterwarnings("ignore")
A7N = rm.Spec("A7n", "Elo + EV-skudd", ("evs_po",), ("elo_diff", "home_b2b", "away_b2b"), joint=True)


def line(name, cand, ref):
    c = rm.compare(cand, ref)
    print(f"{name:26s} vektet {c['wd']:+.5f} [{c['wlo']:+.5f}, {c['whi']:+.5f}]  uvektet {c['d']:+.5f} "
          f"[{c['lo']:+.5f}, {c['hi']:+.5f}]  3-veis {c['wd3']:+.5f}  bedre {c['better']}/{c['seasons']}  "
          f"treff {c['acc']:.4f}  stigning {c['wslope']:.2f}")
    return c


def stale(lab, old, spec):
    """Koeffisienter og K/c fra ferske tall, features i testsesongen fra foreldede."""
    parts = []
    for S in rm.TEST:
        pick = lab.joint_choice(spec, S)
        X = lab.X(spec, S)
        Z = np.column_stack([old.metrics[m].F[:, pick[m]] for m in spec.metrics]
                            + [lab.frame[c].to_numpy(float) for c in spec.cols])
        tr = (lab.season < S) & (lab.season >= spec.first_train)
        w = np.ones(tr.sum())
        f, *_ = rm.softmax_fit(X[tr], lab.y3[tr], w, spec.C)
        p3 = f(Z[lab.season == S])
        q = rm.fit_q(f(X[tr]), lab.y[tr], lab.y3[tr], lab.season[tr], w)(p3)
        parts.append(lab._pack(S, p3, p3[:, 0] + p3[:, 1] * q))
    return pd.concat(parts, ignore_index=True)


def save(lab, path: str) -> None:
    """A7, M1 og nedskaleringene som ikke trenger annet enn det A7 bruker."""
    ne_evs, b2b = a7.A7.metrics, a7.A7.cols
    specs = [a7.A7, a7.M1,
             rm.Spec("A7e", "A7 + Elo", ne_evs, a7.M1.cols, joint=True),
             rm.Spec("A7p", "A7 som Poisson", ne_evs, b2b, kind="poisson", joint=True),
             rm.Spec("A7r", "A7, vektet trening", ne_evs, b2b, half_life=(2.0, 4.0, 8.0, None), joint=True)]
    pd.to_pickle({s.code: lab.run(s, rm.TEST) for s in specs}, path)


def main() -> None:
    games = rm.load_games()
    raw, po = a7.load_raw(), a7.load_raw("po_")
    lab = rm.Lab(games, a7.a7_metrics(games, raw, po))
    if sys.argv[1:2] == ["--lagre"]:
        return save(lab, sys.argv[2])
    ref = lab.run(a7.M1, rm.TEST)
    print(f"M1: {len(ref)} kamper, vinner {ref.ll_ml2.mean():.4f}, ordinær tid {ref.ll_reg3.mean():.4f}")
    for spec in (a7.A7, A7N):
        r = lab.run(spec, rm.TEST)
        full = line(f"{spec.code} alle", r, ref)
        for name, u in (("urørte sju", ref.season >= 20192020), ("siste tre", ref.season >= 20232024)):
            line(f"{spec.code} {name}", r[u], ref[u])
        for name, kw in (("én kamp gammel", {"skip_last": True}), ("1 døgn", {"delay_days": 1}),
                         ("3 døgn", {"delay_days": 3}), ("7 døgn", {"delay_days": 7}), ("14 døgn", {"delay_days": 14})):
            c = line(f"{spec.code} {name}", stale(lab, rm.Lab(games, a7.a7_metrics(games, raw, po, **kw)), spec), ref)
            print(f"{'':26s} beholdt {c['wd'] / full['wd']:.0%} av gevinsten")
        s = lab.run(spec, [20262027])
        m = lab.run(a7.M1, [20262027])
        print(f"{spec.code} 2026/27 (sluttsjekk): {(s.ll_ml2 - m.ll_ml2).mean():+.4f} på {len(s)} kamper")


if __name__ == "__main__":
    main()
