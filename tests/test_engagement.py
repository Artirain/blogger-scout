import pytest

from scout import engagement

PROFILE = {"handle": "a", "followers": 10_000, "following": 500, "posts": 200}
CSV = (
    "handle,likes,comments,collected_at,note\n"
    "@A,280;300;320,20,2026-07-21,\n"
    "b,100;100,,,\n"
    "broken,,1,,\n"
    ",5;5,5,,\n"
)


def test_proxy_metrics_computed_from_real_numbers():
    metrics = engagement.proxy_metrics(PROFILE)
    assert metrics["following_ratio"] == 0.05
    assert metrics["followers_per_post"] == 50.0
    assert metrics["posts"] == 200


def test_proxy_metrics_survive_zero_posts():
    metrics = engagement.proxy_metrics({"followers": 100, "following": 1, "posts": 0})
    assert metrics["followers_per_post"] is None


def test_proxy_metrics_survive_zero_followers():
    metrics = engagement.proxy_metrics({"followers": 0, "following": 5, "posts": 5})
    assert metrics["following_ratio"] is None


def test_summarize_flags_suspicious_ratios():
    profiles = [
        {"followers": 1_000, "following": 900, "posts": 10},
        {"followers": 10_000, "following": 100, "posts": 100},
    ]
    summary = engagement.summarize(profiles)
    assert summary["suspicious_ratio_count"] == 1
    assert summary["following_ratio_max"] == 0.9


def test_summarize_returns_empty_without_data():
    assert engagement.summarize([]) == {}


@pytest.mark.parametrize(
    "cell,expected",
    [
        ("535;579;274", [535, 579, 274]),
        ("535, 579, 274", [535, 579, 274]),
        ("535 579", [535, 579]),
        ("", []),
        ("нечисло;10", [10]),
        (None, []),
    ],
)
def test_parse_numbers(cell, expected):
    assert engagement.parse_numbers(cell) == expected


def test_load_manual_parses_and_skips_rows_without_likes(tmp_path):
    path = tmp_path / "manual_er.csv"
    path.write_text(CSV, encoding="utf-8")
    measured = engagement.load_manual(path)
    assert set(measured) == {"a", "b"}
    assert measured["a"]["likes"] == [280, 300, 320]
    assert measured["a"]["collected_at"] == "2026-07-21"
    assert measured["b"]["comments"] == []


def test_load_manual_returns_empty_when_missing(tmp_path):
    assert engagement.load_manual(tmp_path / "nope.csv") == {}


def test_er_percent_uses_median_not_mean():
    """Вирусный пост не должен превращать обычного блогера в звезду."""
    viral = {"likes": [21, 12_400, 212, 45, 45, 63], "comments": [20]}
    assert engagement.er_percent(viral, 5_618) == 1.32


def test_er_percent_matches_mean_when_no_outlier():
    steady = {"likes": [280, 300, 320], "comments": [20]}
    assert engagement.er_percent(steady, 10_000) == 3.2


def test_er_percent_without_followers():
    assert engagement.er_percent({"likes": [1], "comments": []}, 0) is None


def test_attach_adds_proxies_median_and_mean(tmp_path):
    path = tmp_path / "manual_er.csv"
    path.write_text(CSV, encoding="utf-8")
    result = engagement.attach([PROFILE], path)[0]
    assert result["following_ratio"] == 0.05
    assert result["er_measured"] == pytest.approx(3.2)
    assert result["likes_median"] == 300
    assert result["likes_mean"] == 300
    assert "3 постам" in result["er_source"]


def test_attach_carries_note_as_warning(tmp_path):
    path = tmp_path / "manual_er.csv"
    path.write_text(
        "handle,likes,comments,collected_at,note\n"
        "a,300;310;290,20,2026-07-21,лайки на одном посте скрыты\n",
        encoding="utf-8",
    )
    result = engagement.attach([PROFILE], path)[0]
    assert "лайки на одном посте скрыты" in result["er_warnings"]


def test_attach_flags_skewed_sample_on_its_own(tmp_path):
    """Перекос ловится сравнением среднего с медианой, без пометки человека."""
    path = tmp_path / "manual_er.csv"
    path.write_text(
        "handle,likes,comments,collected_at,note\n"
        "a,21;12400;212;45;45;63,20,2026-07-21,\n",
        encoding="utf-8",
    )
    result = engagement.attach([PROFILE], path)[0]
    assert result["likes_median"] == 54
    assert result["likes_mean"] == 2131
    assert any("выборка перекошена" in w for w in result["er_warnings"])


def test_attach_leaves_steady_sample_unflagged(tmp_path):
    path = tmp_path / "manual_er.csv"
    path.write_text(
        "handle,likes,comments,collected_at,note\n"
        "a,300;310;290,20,2026-07-21,\n",
        encoding="utf-8",
    )
    assert "er_warnings" not in engagement.attach([PROFILE], path)[0]


BASE_CSV = (
    "handle,likes,comments,collected_at,note\n"
    "big,300;400;350,,2026-07-21,\n"
    "small,400;500;450,,2026-07-21,\n"
    "hidden,,,2026-07-21,счётчики скрыты\n"
)
BASE_PROFILES = [
    {"handle": "big", "followers": 100_000},
    {"handle": "small", "followers": 10_000},
    {"handle": "hidden", "followers": 7_000},
]


def _bench(tmp_path):
    path = tmp_path / "base_er.csv"
    path.write_text(BASE_CSV, encoding="utf-8")
    return engagement.benchmark(BASE_PROFILES, path)


def test_benchmark_skips_profiles_without_measured_likes(tmp_path):
    rows = _bench(tmp_path)
    assert [r["handle"] for r in rows] == ["big", "small"]


def test_benchmark_computes_er_per_profile(tmp_path):
    rows = {r["handle"]: r for r in _bench(tmp_path)}
    assert rows["big"]["er"] == 0.35
    assert rows["small"]["er"] == 4.5


def test_nearest_benchmark_matches_by_order_of_magnitude(tmp_path):
    rows = _bench(tmp_path)
    assert engagement.nearest_benchmark(80_000, rows)["handle"] == "big"
    assert engagement.nearest_benchmark(12_000, rows)["handle"] == "small"


def test_nearest_benchmark_without_rows():
    assert engagement.nearest_benchmark(1_000, []) is None


def test_attach_calls_candidate_normal_when_it_matches_peer(tmp_path):
    path = tmp_path / "manual_er.csv"
    path.write_text(
        "handle,likes,comments,collected_at,note\n"
        "a,300;300;300,,2026-07-21,\n",
        encoding="utf-8",
    )
    candidate = {"handle": "a", "followers": 90_000, "following": 100, "posts": 50}
    result = engagement.attach([candidate], path, bench=_bench(tmp_path))[0]
    assert result["er_verdict"] == "в норме для своего размера"


def test_attach_flags_candidate_far_below_its_peer(tmp_path):
    path = tmp_path / "manual_er.csv"
    path.write_text(
        "handle,likes,comments,collected_at,note\n"
        "a,50;50;50,,2026-07-21,\n",
        encoding="utf-8",
    )
    candidate = {"handle": "a", "followers": 90_000, "following": 100, "posts": 50}
    result = engagement.attach([candidate], path, bench=_bench(tmp_path))[0]
    assert result["er_ratio"] < 0.5
    assert "СИЛЬНО ниже" in result["er_verdict"]


def test_attach_skips_comparison_without_benchmark(tmp_path):
    path = tmp_path / "manual_er.csv"
    path.write_text(
        "handle,likes,comments,collected_at,note\n"
        "a,300;300;300,,2026-07-21,\n",
        encoding="utf-8",
    )
    candidate = {"handle": "a", "followers": 90_000, "following": 100, "posts": 50}
    assert "er_verdict" not in engagement.attach([candidate], path)[0]


def test_attach_leaves_er_absent_without_manual_data(tmp_path):
    result = engagement.attach([PROFILE], tmp_path / "nope.csv")[0]
    assert "er_measured" not in result
    assert result["followers_per_post"] == 50.0


def test_write_template_creates_rows_and_never_overwrites(tmp_path):
    path = tmp_path / "manual_er.csv"
    engagement.write_template([PROFILE], path)
    first = path.read_text(encoding="utf-8")
    assert "handle" in first and "a" in first
    path.write_text("тронуто человеком", encoding="utf-8")
    engagement.write_template([PROFILE], path)
    assert path.read_text(encoding="utf-8") == "тронуто человеком"
