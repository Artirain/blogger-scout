"""Instagram profile enrichment.

There is no public API for other people's profiles, and a plain HTTP GET
returns an empty JS shell. A real browser, however, gets the server-rendered
<head> before the login wall takes over - and that head carries followers,
following, posts and the full bio. That is what this module harvests.

Everything here is public data shown to a logged-out visitor. No login,
no session, no scraping of other people's private content.
"""

import json
import re
import time

from . import config

PROFILE_URL = "https://www.instagram.com/{handle}/"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

# "49K Followers, 271 Following, 2,390 Posts - ..."
COUNTS_RE = re.compile(
    r"([\d.,]+[KMkm]?)\s+Followers,\s*([\d.,]+[KMkm]?)\s+Following,"
    r"\s*([\d.,]+[KMkm]?)\s+Posts",
)
# '... (@handle) on Instagram: "bio text"'
BIO_RE = re.compile(r'on Instagram:\s*"(.*)"\s*$', re.S)
NAME_RE = re.compile(r"^(.*?)\s*\(@[\w.]+\)")


def parse_count(text):
    """'49K' -> 49000, '7,184' -> 7184, '1.2M' -> 1200000"""
    text = text.strip().replace(",", "")
    multiplier = 1
    if text[-1:].upper() in ("K", "M"):
        multiplier = 1_000 if text[-1].upper() == "K" else 1_000_000
        text = text[:-1]
    return int(float(text) * multiplier)


def parse_meta(handle, og_description, description, og_title):
    """Turn the raw <head> metas into a profile record."""
    counts = COUNTS_RE.search(og_description or description or "")
    if not counts:
        return None
    followers, following, posts = (parse_count(g) for g in counts.groups())
    name = ""
    if og_title:
        match = NAME_RE.match(og_title)
        name = (match.group(1) if match else og_title).strip()
    bio = ""
    if description:
        match = BIO_RE.search(description.strip())
        bio = match.group(1).strip() if match else ""
    return {
        "handle": handle,
        "url": PROFILE_URL.format(handle=handle),
        "name": name,
        "bio": bio,
        "followers": followers,
        "following": following,
        "posts": posts,
        # Real engagement rate needs likes/views per post, which a logged-out
        # visitor cannot see. These are the honest proxies we can measure.
        "following_ratio": round(following / followers, 4) if followers else None,
        "available": True,
    }


def _cache_path(handle):
    return config.CACHE / f"ig_{handle.lower()}.json"


def _read_cache(handle, max_age_days):
    path = _cache_path(handle)
    if not path.exists():
        return None
    if time.time() - path.stat().st_mtime > max_age_days * 86400:
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _write_cache(handle, record):
    _cache_path(handle).write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _scrape_one(page, handle):
    page.goto(
        PROFILE_URL.format(handle=handle),
        wait_until="domcontentloaded",
        timeout=45_000,
    )
    page.wait_for_timeout(2500)
    metas = page.evaluate(
        "Object.fromEntries([...document.querySelectorAll('meta')]"
        ".map(m => [m.name || m.getAttribute('property'), m.content]))"
    )
    record = parse_meta(
        handle,
        metas.get("og:description"),
        metas.get("description"),
        metas.get("og:title"),
    )
    if record:
        return record
    return {
        "handle": handle,
        "url": PROFILE_URL.format(handle=handle),
        "available": False,
        "reason": page.title(),
    }


def fetch_profiles(handles, max_age_days=7, pause=1.2, log=print):
    """Enrich handles, reusing one browser and a local cache.

    Returns (available_records, unavailable_records). A handle that no longer
    resolves is reported, not silently dropped - a base full of dead links is
    itself a finding.
    """
    from playwright.sync_api import sync_playwright

    found, missing, todo = [], [], []
    for handle in handles:
        cached = _read_cache(handle, max_age_days)
        if cached is None:
            todo.append(handle)
        elif cached.get("available"):
            found.append(cached)
        else:
            missing.append(cached)

    if todo:
        log(f"[instagram] fetching {len(todo)} profiles ({len(handles) - len(todo)} cached)")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=config.HEADLESS)
            page = browser.new_page(user_agent=UA, locale="en-US")
            for index, handle in enumerate(todo, 1):
                try:
                    record = _scrape_one(page, handle)
                except Exception as exc:
                    record = {
                        "handle": handle,
                        "url": PROFILE_URL.format(handle=handle),
                        "available": False,
                        "reason": f"error: {exc.__class__.__name__}",
                    }
                _write_cache(handle, record)
                (found if record.get("available") else missing).append(record)
                log(f"  {index}/{len(todo)} {handle}: "
                    f"{record.get('followers', record.get('reason'))}")
                page.wait_for_timeout(int(pause * 1000))
            browser.close()

    return found, missing
