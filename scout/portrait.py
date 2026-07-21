import statistics

from . import engagement, llm


def compute_stats(profiles):
    """Numbers are computed here, not by the LLM. An LLM asked to do
    arithmetic over 30 profiles will quietly get it wrong, and the whole
    portrait then rests on a wrong median."""
    followers = sorted(p["followers"] for p in profiles)
    posts = sorted(p["posts"] for p in profiles)
    quartiles = statistics.quantiles(followers, n=4) if len(followers) > 3 else []
    return {
        "count": len(profiles),
        "followers_min": followers[0],
        "followers_p25": int(quartiles[0]) if quartiles else None,
        "followers_median": int(statistics.median(followers)),
        "followers_p75": int(quartiles[2]) if quartiles else None,
        "followers_max": followers[-1],
        "posts_median": int(statistics.median(posts)),
        "nano_share": round(
            sum(1 for f in followers if f < 10_000) / len(followers), 2
        ),
        "micro_share": round(
            sum(1 for f in followers if 10_000 <= f < 100_000) / len(followers), 2
        ),
        "macro_share": round(
            sum(1 for f in followers if f >= 100_000) / len(followers), 2
        ),
        **engagement.summarize(profiles),
    }


def format_stats(stats):
    labels = {
        "count": "профилей в базе",
        "followers_min": "подписчики: минимум",
        "followers_p25": "подписчики: 25-й перцентиль",
        "followers_median": "подписчики: медиана",
        "followers_p75": "подписчики: 75-й перцентиль",
        "followers_max": "подписчики: максимум",
        "posts_median": "постов: медиана",
        "nano_share": "доля нано (<10K)",
        "micro_share": "доля микро (10-100K)",
        "macro_share": "доля макро (100K+)",
        "following_ratio_median": "подписок к подписчикам: медиана (прокси, не ER)",
        "following_ratio_max": "подписок к подписчикам: максимум",
        "followers_per_post_median": "подписчиков на пост: медиана",
        "suspicious_ratio_count": "профилей с долей подписок выше 0.5",
    }
    return "\n".join(f"- {labels.get(k, k)}: {v}" for k, v in stats.items())


def format_profiles(profiles):
    blocks = []
    for p in sorted(profiles, key=lambda x: -x["followers"]):
        bio = (p.get("bio") or "").strip() or "(bio пустое)"
        blocks.append(
            f"@{p['handle']} | {p['followers']} подписчиков | "
            f"{p['posts']} постов | подписок {p['following']}\n"
            f"имя: {p.get('name') or '(нет)'}\n"
            f"bio: {bio}"
        )
    return "\n\n".join(blocks)


def build(profiles, engine=None):
    stats = compute_stats(profiles)
    prompt = llm.load_prompt(
        "portrait.md",
        count=stats["count"],
        stats=format_stats(stats),
        profiles=format_profiles(profiles),
    )
    portrait = llm.call_json(prompt, engine=engine, timeout=420)
    portrait["stats"] = stats
    return portrait
