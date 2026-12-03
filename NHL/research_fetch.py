"""
Steg 1-data til forskningen: lagtall per kamp fra api.nhle.com/stats/rest.
Kjøres for hånd, én gang. Alt caches under NHL_RESEARCH_DATA/modell og hentes
aldri to ganger. Rådata skal ikke inn i repoet.

    NHL_RESEARCH_DATA=<mappe> python research_fetch.py maal keeper

100 rader per side er taket i APIet (limit=-1 og 1000 gir også 100).
"""
import json
import sys
import time
from urllib.parse import quote

import pandas as pd

import research_http as http

BASE = "https://api.nhle.com/stats/rest/en"
SEASONS = [int(f"{y}{y + 1}") for y in range(2010, 2027)]
LAST_DAY = "2026-12-01"  # fast sluttdato, så cachen ikke fryser et halvt døgn

JOBS = {
    "skudd": ("team/summaryshooting", [' and homeRoad="H"'], "teamId"),
    "maal": ("team/goalsagainstbystrength", [' and homeRoad="H"', ' and homeRoad="R"'], "teamId"),
    "keeper": ("goalie/savesByStrength", [""], "playerId"),
    "skuddtype": ("team/shottype", [' and homeRoad="H"', ' and homeRoad="R"'], "teamId"),
}


def pages(report, season, extra="", id_col="teamId", game_type=2):
    sort = quote(json.dumps([{"property": "gameId", "direction": "ASC"}, {"property": id_col, "direction": "ASC"}]))
    cond = f"seasonId={season} and gameTypeId={game_type}{extra}"
    if season == SEASONS[-1]:
        cond += f' and gameDate<="{LAST_DAY}"'
    rows, start, total = [], 0, None
    while total is None or start < total:
        d = http.get(f"{BASE}/{report}?isAggregate=false&isGame=true&sort={sort}&start={start}&limit=100"
                     f"&cayenneExp={quote(cond)}")
        total = d["total"]
        if not d["data"]:
            break
        rows += d["data"]
        start += 100
    if len(rows) != total:
        raise RuntimeError(f"{report} {season}{extra}: {len(rows)} rader, total {total}")
    return rows


def run(names):
    for name in names:
        report, extras, id_col = JOBS[name]
        for prefix, game_type, seasons in (("", 2, SEASONS), ("po_", 3, SEASONS[:-1])):
            t, frames = time.time(), []
            for season in seasons:
                for extra in extras:
                    df = pd.DataFrame(pages(report, season, extra, id_col, game_type))
                    df["season"] = season
                    frames.append(df)
            out = pd.concat(frames, ignore_index=True)
            out.to_pickle(http.OUT / f"{prefix}{name}.pkl")
            print(f"{prefix}{name}: {len(out)} rader, {time.time() - t:.0f} s, {http.STATS}", flush=True)


if __name__ == "__main__":
    run(sys.argv[1:] or ["maal", "keeper", "skudd"])
