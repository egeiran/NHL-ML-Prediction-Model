"""
Høflig, sekvensiell henting fra NHLs API med disk-cache.

Maks ca. 2 kall i sekundet, backoff på 429/5xx, stopper ved 401/403 eller
gjentatte feil. Et svar som ligger i cachen hentes aldri på nytt.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests

OUT = Path(os.environ.get("NHL_RESEARCH_DATA", ".")) / "modell"
CACHE = OUT / "cache"
ALLOWED = {"api-web.nhle.com", "api.nhle.com"}
MIN_GAP = 0.55
_last = [0.0]
_session = requests.Session()
_session.headers["User-Agent"] = "python-requests"
STATS = {"net": 0, "cache": 0}


class Blocked(RuntimeError):
    pass


def cache_path(url: str) -> Path:
    h = hashlib.sha1(url.encode()).hexdigest()
    return CACHE / h[:2] / f"{h}.json.gz"


def get(url: str, allow_404: bool = False):
    if urlsplit(url).hostname not in ALLOWED:
        raise ValueError(f"ikke tillatt vert: {url}")
    p = cache_path(url)
    if p.exists():
        STATS["cache"] += 1
        with gzip.open(p, "rt", encoding="utf-8") as f:
            return json.load(f)["body"]
    for attempt in range(6):
        wait = MIN_GAP - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            r = _session.get(url, timeout=60, allow_redirects=True)
        except requests.RequestException as exc:
            print(f"  nettfeil ({type(exc).__name__}), venter", file=sys.stderr)
            time.sleep(5 * 2 ** attempt)
            continue
        STATS["net"] += 1
        if r.status_code in (401, 403):
            raise Blocked(f"{r.status_code} {url}")
        if r.status_code == 404 and allow_404:
            body = None
        elif r.status_code == 429 or r.status_code >= 500:
            ra = r.headers.get("Retry-After")
            pause = float(ra) if ra and ra.isdigit() else 10 * 2 ** attempt
            print(f"  {r.status_code}, venter {pause:.0f} s", file=sys.stderr)
            time.sleep(min(pause, 300))
            continue
        elif r.status_code != 200:
            raise RuntimeError(f"{r.status_code} {url} {r.text[:200]}")
        else:
            body = r.json()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as f:
            json.dump({"url": url, "at": time.time(), "body": body}, f)
        tmp.rename(p)
        return body
    raise Blocked(f"ga opp etter 6 forsøk: {url}")
