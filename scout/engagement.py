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
import math
import re
import statistics
from pathlib import Path

from . import config

MANUAL_CSV = config.DATA / "manual_er.csv"
BASE_CSV = config.DATA / "base_er.csv"
HEADER = ["handle", "likes", "comments", "collected_at", "note"]

# Один вирусный ролик ломает среднее: у блогера с 5.6K подписчиков шесть постов
# 21/12400/212/45/45/63 дают среднее 2131 и «ER 37%». Медиана тех же постов -
# 54. Поэтому ER считается по медиане, а среднее остаётся рядом как индикатор:
# если оно сильно выше медианы, в выборке выброс, и это видно в отчёте.
SKEW_RATIO = 2.0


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


def parse_numbers(cell):
    """'535;579;274' или '535, 579, 274' -> [535.0, 579.0, 274.0]"""
    values = []
    for chunk in re.split(r"[;,\s]+", (cell or "").strip()):
        if chunk:
            try:
                values.append(float(chunk))
            except ValueError:
                continue
    return values


def load_manual(path=None):
    """Прочитать замер, снятый вручную. Файла нет - это нормально."""
    path = Path(path or MANUAL_CSV)
    if not path.exists():
        return {}
    measured = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            name = (row.get("handle") or "").strip().lstrip("@").lower()
            likes = parse_numbers(row.get("likes"))
            if not name or not likes:
                continue
            measured[name] = {
                "likes": likes,
                "comments": parse_numbers(row.get("comments")),
                "collected_at": (row.get("collected_at") or "").strip(),
                "note": (row.get("note") or "").strip(),
            }
    return measured


def er_percent(measured, followers):
    """ER by followers, посчитанный по МЕДИАНЕ поста.

    Медиана, а не среднее: в выборке из шести постов один вирусный ролик
    поднимает среднее на порядок и превращает обычного блогера в звезду.
    Медиана показывает, как заходит типичный пост, а это и есть то, что
    интересует бренд перед бартером.
    """
    if not followers or not measured:
        return None
    likes = statistics.median(measured["likes"])
    comments = statistics.median(measured["comments"]) if measured["comments"] else 0
    return round((likes + comments) / followers * 100, 2)


def benchmark(profiles, path=None):
    """ER эталонной базы: замер по выборке профилей, с которыми бренд уже работает.

    Нужен потому, что абсолютный ER ничего не значит без размера аккаунта.
    По этой базе: 4.2% при 11K подписчиков и 0.24% при 147K — разница в
    17 раз, и это норма, а не аномалия. Сравнивать кандидата надо с эталоном
    его весовой категории.
    """
    measured = load_manual(path or BASE_CSV)
    by_handle = {p["handle"].lower(): p for p in profiles}
    rows = []
    for handle, entry in measured.items():
        profile = by_handle.get(handle)
        if not profile or not profile.get("followers"):
            continue
        rows.append({
            "handle": profile["handle"],
            "followers": profile["followers"],
            "likes_median": round(statistics.median(entry["likes"])),
            "er": er_percent(entry, profile["followers"]),
        })
    return sorted(rows, key=lambda r: -r["followers"])


def nearest_benchmark(followers, rows):
    """Эталонный профиль, ближайший по размеру. Близость по порядку величины:
    аккаунт на 72K сравнивается с 49K, а не с 11K."""
    if not followers or not rows:
        return None
    return min(rows, key=lambda r: abs(math.log10(r["followers"] / followers)))


def attach(candidates, path=None, bench=None):
    """Приклеить к кандидатам прокси-метрики, измеренный ER и сравнение с эталоном."""
    measured = load_manual(path)
    bench = bench or []
    enriched = []
    for candidate in candidates:
        record = {**candidate, **proxy_metrics(candidate)}
        hand = candidate["handle"].lower()
        if hand in measured:
            entry = measured[hand]
            likes = entry["likes"]
            record["er_measured"] = er_percent(entry, candidate.get("followers"))
            record["likes_median"] = round(statistics.median(likes))
            record["likes_mean"] = round(statistics.mean(likes))
            record["er_source"] = (
                f"снято человеком по {len(likes)} постам"
                + (f", {entry['collected_at']}" if entry["collected_at"] else "")
            )
            warnings = []
            if entry["note"]:
                warnings.append(entry["note"])
            median = statistics.median(likes)
            if median and statistics.mean(likes) / median > SKEW_RATIO:
                warnings.append(
                    f"выборка перекошена: среднее {round(statistics.mean(likes))} "
                    f"против медианы {round(median)} — в выборке вирусный пост, "
                    "ER считается по медиане и отражает типичный пост"
                )
            peer = nearest_benchmark(candidate.get("followers"), bench)
            if peer and peer["er"] and record["er_measured"] is not None:
                ratio = record["er_measured"] / peer["er"]
                record["er_peer"] = peer
                record["er_ratio"] = round(ratio, 2)
                if ratio >= 0.8:
                    verdict = "в норме для своего размера"
                elif ratio >= 0.5:
                    verdict = "ниже нормы для своего размера"
                else:
                    verdict = "СИЛЬНО ниже нормы для своего размера"
                record["er_verdict"] = verdict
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
