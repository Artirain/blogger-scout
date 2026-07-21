"""Finding new candidates.

The rule this module exists to enforce: an LLM never gets to *name* a blogger.
Asked for "5 similar profiles", a model happily invents plausible handles that
404. So the LLM only produces search queries; the handles come out of a real
web search, and every one of them is then opened for real. Whatever cannot be
opened does not reach the output.
"""

import re
import time
import urllib.parse
import urllib.request

from . import instagram, llm

DDG_URL = "https://html.duckduckgo.com/html/?q="
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36"

HANDLE_RE = re.compile(r"instagram\.com(?:%2F|/)([A-Za-z0-9_.]{3,30})", re.I)
RESERVED = {
    "p", "reel", "reels", "explore", "stories", "tv", "accounts", "directory",
    "about", "developer", "legal", "privacy", "web", "profilecard", "graphql",
}


class Blocked(Exception):
    """The engine served its anti-bot page instead of results."""


def is_blocked(html):
    """The block page is a normal 200 with a short body. Treating it as
    "nothing found" is how a search step degrades silently - the run looks
    successful and quietly builds on two queries out of eight."""
    return "anomaly" in html.lower() and len(html) < 30_000


def _fetch(query, site):
    url = DDG_URL + urllib.parse.quote(f"site:{site} {query}")
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(request, timeout=45) as response:
        html = response.read().decode("utf-8", "ignore")
    if is_blocked(html):
        raise Blocked(query)
    return html


def _parse(html):
    handles = []
    for match in HANDLE_RE.finditer(html):
        handle = match.group(1).strip(".")
        if handle.lower() not in RESERVED and handle not in handles:
            handles.append(handle)
    return handles


def search(query, site="instagram.com", pause=15.0, retries=2, log=print):
    """One query, with backoff. Raises Blocked if the engine keeps refusing."""
    for attempt in range(retries + 1):
        try:
            handles = _parse(_fetch(query, site))
            time.sleep(pause)
            return handles
        except Blocked:
            if attempt == retries:
                raise
            wait = 60 * (attempt + 1)
            log(f"[search] заблокировано, жду {wait}s и повторяю")
            time.sleep(wait)
        except Exception as exc:
            log(f"[search] ошибка {type(exc).__name__}, пропускаю запрос")
            time.sleep(pause)
            return []


def collect_handles(queries, known, limit=40, log=print):
    """Run every query from the portrait, pool the results, drop the ones the
    brand already works with."""
    known_lower = {k.lower() for k in known}
    pooled = {}
    used, blocked = 0, 0
    for query in queries:
        try:
            hits = search(query, log=log)
        except Blocked:
            blocked += 1
            log(f"[search] {query!r} -> ЗАБЛОКИРОВАНО, запрос не отработал")
            continue
        used += 1
        log(f"[search] {query!r} -> {len(hits)} handles")
        for handle in hits:
            if handle.lower() in known_lower:
                continue
            # A handle found by several independent queries is a stronger
            # signal than one found by a single lucky phrasing.
            pooled[handle] = pooled.get(handle, 0) + 1
    log(f"[search] отработало запросов: {used}/{len(queries)}"
        + (f", заблокировано: {blocked}" if blocked else ""))
    if blocked and not pooled:
        raise Blocked("поисковик заблокировал все запросы")
    ranked = sorted(pooled.items(), key=lambda kv: -kv[1])
    return [handle for handle, _ in ranked[:limit]]


def verify(handles, stats, margin=3.0, log=print):
    """Open every candidate for real, then keep only living profiles whose
    size is in the same league as the base."""
    found, missing = instagram.fetch_profiles(handles, log=log)
    low = max(1_000, int(stats["followers_min"] / margin))
    high = int(stats["followers_max"] * margin)
    kept, rejected = [], []
    for profile in found:
        if low <= profile["followers"] <= high:
            kept.append(profile)
        else:
            rejected.append({
                **profile,
                "reject": f"подписчиков {profile['followers']}, "
                          f"вне диапазона базы {low}-{high}",
            })
    log(f"[verify] alive {len(found)}, dead {len(missing)}, in range {len(kept)}")
    return kept, rejected + missing


def score(candidates, portrait, engine=None):
    import json

    prompt = llm.load_prompt(
        "score.md",
        portrait=json.dumps(portrait, ensure_ascii=False, indent=2),
        candidates="\n\n".join(
            f"@{c['handle']} | {c['followers']} подписчиков | {c['posts']} постов | "
            f"подписок {c['following']}\nимя: {c.get('name') or '(нет)'}\n"
            f"bio: {(c.get('bio') or '').strip() or '(пустое)'}"
            for c in candidates
        ),
    )
    scores = llm.call_json(prompt, engine=engine, timeout=420)
    by_handle = {s["handle"].lstrip("@").lower(): s for s in scores}
    merged = []
    for candidate in candidates:
        assessment = by_handle.get(candidate["handle"].lower(), {})
        merged.append({**candidate, **assessment, "handle": candidate["handle"]})
    return sorted(merged, key=lambda c: -c.get("score", 0))
