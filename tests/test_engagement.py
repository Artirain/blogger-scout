import pytest

from scout import engagement

PROFILE = {"handle": "a", "followers": 10_000, "following": 500, "posts": 200}
CSV = (
    "handle,avg_likes,avg_comments,posts_sampled,collected_at\n"
    "@A,300,20,9,2026-07-21\n"
    "b,100,,6,\n"
    "broken,нечисло,1,3,\n"
    ",5,5,5,\n"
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


def test_load_manual_parses_and_skips_bad_rows(tmp_path):
    path = tmp_path / "manual_er.csv"
    path.write_text(CSV, encoding="utf-8")
    measured = engagement.load_manual(path)
    assert set(measured) == {"a", "b"}
    assert measured["a"]["avg_likes"] == 300
    assert measured["a"]["collected_at"] == "2026-07-21"
    assert measured["b"]["avg_comments"] == 0


def test_load_manual_returns_empty_when_missing(tmp_path):
    assert engagement.load_manual(tmp_path / "nope.csv") == {}


def test_er_percent():
    measured = {"avg_likes": 300, "avg_comments": 20}
    assert engagement.er_percent(measured, 10_000) == 3.2


def test_er_percent_without_followers():
    assert engagement.er_percent({"avg_likes": 1, "avg_comments": 0}, 0) is None


def test_attach_adds_proxies_and_measured_er(tmp_path):
    path = tmp_path / "manual_er.csv"
    path.write_text(CSV, encoding="utf-8")
    result = engagement.attach([PROFILE], path)[0]
    assert result["following_ratio"] == 0.05
    assert result["er_measured"] == pytest.approx(3.2)
    assert "9 постам" in result["er_source"]


def test_attach_carries_note_as_warning(tmp_path):
    path = tmp_path / "manual_er.csv"
    path.write_text(
        "handle,avg_likes,avg_comments,posts_sampled,collected_at,note\n"
        "a,300,20,6,2026-07-21,один вирусный ролик тянет среднее\n",
        encoding="utf-8",
    )
    result = engagement.attach([PROFILE], path)[0]
    assert "один вирусный ролик тянет среднее" in result["er_warnings"]


def test_attach_flags_implausibly_high_er_on_its_own(tmp_path):
    """Выброс должен ловиться автоматически, даже если человек не оставил пометку."""
    path = tmp_path / "manual_er.csv"
    path.write_text(
        "handle,avg_likes,avg_comments,posts_sampled,collected_at,note\n"
        "a,5000,100,6,2026-07-21,\n",
        encoding="utf-8",
    )
    result = engagement.attach([PROFILE], path)[0]
    assert result["er_measured"] == 51.0
    assert any("перекошено выбросом" in w for w in result["er_warnings"])


def test_attach_leaves_plausible_er_unflagged(tmp_path):
    path = tmp_path / "manual_er.csv"
    path.write_text(
        "handle,avg_likes,avg_comments,posts_sampled,collected_at,note\n"
        "a,300,20,6,2026-07-21,\n",
        encoding="utf-8",
    )
    assert "er_warnings" not in engagement.attach([PROFILE], path)[0]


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
