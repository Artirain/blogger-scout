import pytest

from scout import instagram

OG_DESC = (
    "49K Followers, 271 Following, 2,390 Posts - See Instagram photos and "
    "videos from Имя | Дом • UGC (@demo.blogger)"
)
DESC = (
    '49K Followers, 271 Following, 2,390 Posts - Имя | Дом • UGC '
    '(@demo.blogger) on Instagram: "UGC Creator\nминимализм в жизни"'
)
OG_TITLE = "Имя | Дом • UGC (@demo.blogger) • Instagram photos and videos"


@pytest.mark.parametrize(
    "raw,expected",
    [("49K", 49_000), ("7,184", 7184), ("1.2M", 1_200_000), ("331", 331)],
)
def test_parse_count(raw, expected):
    assert instagram.parse_count(raw) == expected


def test_parse_meta_reads_metrics_name_and_bio():
    profile = instagram.parse_meta("demo.blogger", OG_DESC, DESC, OG_TITLE)
    assert profile["followers"] == 49_000
    assert profile["following"] == 271
    assert profile["posts"] == 2390
    assert profile["name"] == "Имя | Дом • UGC"
    assert profile["bio"] == "UGC Creator\nминимализм в жизни"
    assert profile["available"] is True


def test_parse_meta_survives_empty_bio():
    og = "500 Followers, 10 Following, 3 Posts - See Instagram photos"
    profile = instagram.parse_meta("x", og, None, "Имя (@x) • Instagram")
    assert profile["bio"] == ""
    assert profile["name"] == "Имя"


def test_parse_meta_returns_none_for_removed_profile():
    assert instagram.parse_meta("gone", None, None, "Profile isn't available") is None


def test_following_ratio_is_computed():
    profile = instagram.parse_meta("demo.blogger", OG_DESC, DESC, OG_TITLE)
    assert profile["following_ratio"] == round(271 / 49_000, 4)
