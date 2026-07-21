"""Вовлечённость.

Честная позиция: ER по чужому профилю недостижим без логина или платного API.
Проверено четырьмя способами — обычный HTTP, Playwright, сырой HTML страницы и
внешние агрегаторы: ни лайков, ни просмотров, ни превью постов в открытом
доступе нет.

Поэтому здесь два уровня:

1. Прокси-метрики, которые считаются по реальным числам для ВСЕЙ воронки.
   Это не ER, и они так и подписаны.
2. Настоящий ER для финалистов — снимается человеком глазами и кладётся в
   data/manual_er.csv. Пять профилей это пять минут, а риска ноль.

Так делает живой аналитик: воронку фильтрует автоматика, финалистов смотрит
человек.
"""

import csv
import statistics
from pathlib import Path

from . import config

MANUAL_CSV = config.DATA / "manual_er.csv"
HEADER = ["handle", "avg_likes", "avg_comments", "posts_sampled",
          "collected_at", "note"]

# Среднее по 6 постам ломается одним вирусным роликом. Такой ER надо не
# прятать, а помечать: 30% вовлечённости у нано-блогера почти всегда означает
# выброс в выборке, а не выдающуюся аудиторию.
SKEW_THRESHOLD = 15.0


def proxy_metrics(profile):
    """Сигналы, которые можно посчитать по открытым данным. ER это не заменяет."""
    followers = profile.get("followers") or 0
    posts = profile.get("posts") or 0
    following = profile.get("following") or 0
    return {
        # Блогер, который сам подписан на сопоставимое число аккаунтов,
        # чаще набирал аудиторию взаимными подписками, а не контентом.
        "following_ratio": round(following / followers, 4) if followers else None,
        # Много подписчиков при десятке постов - повод присмотреться.
        "followers_per_post": round(followers / posts, 1) if posts else None,
        "posts": posts,
    }


def summarize(profiles):
    """Разброс прокси-метрик по базе - для портрета."""
    ratios = [p["following_ratio"] for p in map(proxy_metrics, profiles)
              if p["following_ratio"] is not None]
    per_post = [p["followers_per_post"] for p in map(proxy_metrics, profiles)
                if p["followers_per_post"] is not None]
    if not ratios:
        return {}
    return {
        "following_ratio_median": round(statistics.median(ratios), 4),
        "following_ratio_max": max(ratios),
        "followers_per_post_median": round(statistics.median(per_post), 1),
        "suspicious_ratio_count": sum(1 for r in ratios if r > 0.5),
    }


def load_manual(path=None):
    """Прочитать ER, снятый вручную. Файла нет - это нормально."""
    path = Path(path or MANUAL_CSV)
    if not path.exists():
        return {}
    measured = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            name = (row.get("handle") or "").strip().lstrip("@").lower()
            if not name:
                continue
            try:
                measured[name] = {
                    "avg_likes": float(row["avg_likes"]),
                    "avg_comments": float(row.get("avg_comments") or 0),
                    "posts_sampled": int(row.get("posts_sampled") or 0),
                    "collected_at": (row.get("collected_at") or "").strip(),
                    "note": (row.get("note") or "").strip(),
                }
            except (KeyError, ValueError):
                continue
    return measured


def er_percent(measured, followers):
    """(лайки + комментарии) / подписчики * 100 - стандартный ER by followers."""
    if not followers or not measured:
        return None
    total = measured["avg_likes"] + measured["avg_comments"]
    return round(total / followers * 100, 2)


def attach(candidates, path=None):
    """Приклеить к кандидатам прокси-метрики и, если есть, измеренный ER."""
    measured = load_manual(path)
    enriched = []
    for candidate in candidates:
        record = {**candidate, **proxy_metrics(candidate)}
        hand = candidate["handle"].lower()
        if hand in measured:
            entry = measured[hand]
            value = er_percent(entry, candidate.get("followers"))
            record["er_measured"] = value
            record["er_source"] = (
                f"снято вручную по {entry['posts_sampled']} постам"
                + (f", {entry['collected_at']}" if entry["collected_at"] else "")
            )
            warnings = []
            if entry["note"]:
                warnings.append(entry["note"])
            if value is not None and value > SKEW_THRESHOLD:
                warnings.append(
                    f"ER {value}% нереалистично высок для этого размера — "
                    "среднее почти наверняка перекошено выбросом, "
                    "считать медиану по большей выборке"
                )
            if warnings:
                record["er_warnings"] = warnings
        enriched.append(record)
    return enriched


def write_template(candidates, path=None):
    """Заготовка под ручной замер: хендлы уже проставлены, остаётся вписать числа."""
    path = Path(path or MANUAL_CSV)
    if path.exists():
        return path
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(HEADER)
        for candidate in candidates:
            writer.writerow([candidate["handle"], "", "", "", ""])
    return path
