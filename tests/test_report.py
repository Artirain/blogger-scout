from scout import report

CANDIDATE = {
    "handle": "kris.swn",
    "url": "https://www.instagram.com/kris.swn/",
    "followers": 14_000,
    "posts": 126,
    "score": 96,
    "verdict": "fit",
    "confidence": "high",
    "why": "совпало по UGC и обзорам",
    "matched_markers": ["UGC", "обзоры"],
    "bio": "Обзоры / распаковки",
}
OFFER = {
    "handle": "kris.swn",
    "message": "текст оффера",
    "hook": "обзоры и распаковки",
    "tone_choice": "вы",
    "assumptions": [],
}


def test_results_md_shows_candidate_and_offer():
    text = report.results_md([CANDIDATE], [OFFER], [])
    assert "@kris.swn" in text
    assert "https://www.instagram.com/kris.swn/" in text
    assert "96/100" in text
    assert "текст оффера" in text
    assert "Обзоры / распаковки" in text


def test_results_md_surfaces_offer_rule_violations():
    flagged = {**OFFER, "problems": ["запрещённая формулировка: небольш"]}
    text = report.results_md([CANDIDATE], [flagged], [])
    assert "Автопроверка нашла нарушения" in text
    assert "вычитать вручную" in text


def test_results_md_stays_quiet_when_offer_is_clean():
    assert "Автопроверка" not in report.results_md([CANDIDATE], [OFFER], [])


def test_rejected_table_prefers_hard_filter_over_llm_opinion():
    rejected = [{
        "handle": "gone",
        "reason": "Profile isn't available",
        "why": "мнение модели",
        "score": 10,
    }]
    text = report.results_md([CANDIDATE], [OFFER], rejected)
    assert "Profile isn't available" in text
    assert "мнение модели" not in text


def test_rejected_table_falls_back_to_llm_reason():
    rejected = [{"handle": "shop", "score": 28, "why": "это выкуп, а не блогер"}]
    text = report.results_md([CANDIDATE], [OFFER], rejected)
    assert "это выкуп, а не блогер" in text
    assert "28/100" in text


def test_rejected_table_handles_missing_score():
    rejected = [{"handle": "x", "reject": "вне диапазона"}]
    text = report.results_md([CANDIDATE], [OFFER], rejected)
    assert "| @x | - | вне диапазона |" in text


def test_portrait_md_renders_stats_and_sections():
    text = report.portrait_md({
        "summary": "кто эти люди",
        "stats": {"count": 19, "followers_median": 44_000},
        "markers": ["UGC"],
        "anti_markers": ["магазин"],
        "search_queries": ["запрос"],
        "audience": {"who": "женщины"},
        "metrics_reading": "читаем так",
    })
    assert "кто эти люди" in text
    assert "| followers_median | 44000 |" in text
    assert "## Анти-признаки" in text
    assert "запрос" in text
    assert "читаем так" in text
