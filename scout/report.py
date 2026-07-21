import json


def portrait_md(portrait):
    stats = portrait.get("stats", {})
    lines = [
        "# Портрет идеального блогера",
        "",
        "Собран автоматически по базе бренда. Числа посчитаны в коде,",
        "формулировки — LLM поверх этих чисел.",
        "",
        "## Одним абзацем",
        "",
        portrait.get("summary", ""),
        "",
        "## Цифры базы",
        "",
        "| метрика | значение |",
        "| --- | --- |",
    ]
    for key, value in stats.items():
        lines.append(f"| {key} | {value} |")

    sections = [
        ("Позиционирование", "positioning"),
        ("Темы контента", "topics"),
        ("Тон", "tone"),
        ("Признаки кандидата", "markers"),
        ("Анти-признаки", "anti_markers"),
        ("Чего в данных не хватает", "data_gaps"),
        ("Поисковые запросы", "search_queries"),
    ]
    for title, key in sections:
        items = portrait.get(key) or []
        if not items:
            continue
        lines += ["", f"## {title}", ""]
        lines += [f"- {item}" for item in items]

    audience = portrait.get("audience") or {}
    if audience:
        lines += ["", "## Аудитория", ""]
        lines += [f"- **{k}**: {v}" for k, v in audience.items()]
    if portrait.get("metrics_reading"):
        lines += ["", "## Как читать разброс по подписчикам", "",
                  portrait["metrics_reading"]]
    if portrait.get("engagement_reading"):
        lines += ["", "## Вовлечённость", "",
                  portrait["engagement_reading"]]
    return "\n".join(lines) + "\n"


def results_md(candidates, offers, rejected):
    by_handle = {o["handle"].lower(): o for o in offers}
    lines = [
        "# Найденные блогеры и офферы",
        "",
        "Каждый профиль ниже был открыт реально — метрики сняты с живой",
        "страницы, а не сгенерированы. Ссылки кликабельны.",
        "",
    ]
    for index, candidate in enumerate(candidates, 1):
        lines += [
            f"## {index}. [@{candidate['handle']}]({candidate['url']})",
            "",
            f"- **Подписчиков:** {candidate['followers']:,}".replace(",", " "),
            f"- **Постов:** {candidate['posts']}",
            f"- **Оценка соответствия:** {candidate.get('score', '?')}/100 "
            f"({candidate.get('verdict', '?')}, уверенность "
            f"{candidate.get('confidence', '?')})",
            f"- **Почему подходит:** {candidate.get('why', '')}",
        ]
        if candidate.get("er_measured") is not None:
            lines.append(
                f"- **ER:** {candidate['er_measured']}% — по медиане поста: "
                f"{candidate.get('likes_median')} лайков против среднего "
                f"{candidate.get('likes_mean')}; "
                f"{candidate.get('er_source', '')}"
            )
            if candidate.get("er_peer"):
                peer = candidate["er_peer"]
                size = f"{peer['followers']:,}".replace(",", " ")
                lines.append(
                    f"  - **{candidate['er_verdict']}**: у эталонного "
                    f"@{peer['handle']} ({size} подписчиков) "
                    f"ER {peer['er']}%, отношение {candidate['er_ratio']}x"
                )
            for warning in candidate.get("er_warnings", []):
                lines.append(f"  - ⚠️ {warning}")
        else:
            lines.append(
                "- **ER:** не измерен. Без авторизации Instagram лайки и "
                "просмотры не отдаёт; прокси-сигналы — подписок к "
                f"подписчикам {candidate.get('following_ratio', '?')}, "
                f"подписчиков на пост {candidate.get('followers_per_post', '?')}"
            )
        if candidate.get("matched_markers"):
            lines.append("- **Совпало с портретом:** "
                         + ", ".join(candidate["matched_markers"]))
        if candidate.get("red_flags"):
            lines.append("- **Настораживает:** "
                         + ", ".join(candidate["red_flags"]))
        bio = (candidate.get("bio") or "").strip()
        if bio:
            quoted = "\n".join("> " + line for line in bio.splitlines())
            lines += ["", "**Bio с профиля:**", "", quoted]
        offer = by_handle.get(candidate["handle"].lower())
        if offer:
            lines += [
                "",
                f"**Оффер** (зацепка: {offer.get('hook', '')}; "
                f"обращение: {offer.get('tone_choice', '')})",
                "",
                "```",
                offer.get("message", ""),
                "```",
            ]
            if offer.get("assumptions"):
                lines.append("Предположения: "
                             + "; ".join(offer["assumptions"]))
            if offer.get("problems"):
                lines.append("**Автопроверка нашла нарушения правил:** "
                             + "; ".join(offer["problems"])
                             + " — оффер нужно вычитать вручную.")
        lines.append("")

    if rejected:
        lines += ["---", "", "## Кого отбраковали", "",
                  "Фильтр, который всё пропускает, — это не фильтр. Здесь "
                  "видно, кого инструмент выкинул и на каком основании.", "",
                  "| профиль | оценка | причина |", "| --- | --- | --- |"]
        for item in rejected:
            # Order matters: a hard filter (dead link, size) explains the
            # rejection better than the LLM's later opinion about fit.
            reason = (item.get("reject") or item.get("reason")
                      or item.get("why") or "не прошёл скоринг")
            score = item.get("score")
            score = f"{score}/100" if score is not None else "-"
            lines.append(f"| @{item['handle']} | {score} | {reason} |")
    return "\n".join(lines) + "\n"


def save_json(path, payload):
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
