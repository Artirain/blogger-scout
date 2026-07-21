import pytest

from scout import discover, llm, portrait

PROFILES = [
    {"handle": "a", "followers": 5_000, "following": 500, "posts": 100, "bio": "x"},
    {"handle": "b", "followers": 20_000, "following": 300, "posts": 200, "bio": "y"},
    {"handle": "c", "followers": 49_000, "following": 271, "posts": 300, "bio": "z"},
    {"handle": "d", "followers": 150_000, "following": 100, "posts": 400, "bio": "w"},
]


def test_extract_json_from_fenced_block():
    raw = 'Готово!\n```json\n{"a": 1}\n```\nвсё'
    assert llm.extract_json(raw) == {"a": 1}


def test_extract_json_from_bare_object_with_banner():
    raw = 'codex v1.2\nthinking...\n{"score": 90}\ndone'
    assert llm.extract_json(raw) == {"score": 90}


def test_extract_json_handles_arrays():
    assert llm.extract_json("[{'x': 1}]".replace("'", '"')) == [{"x": 1}]


def test_extract_json_raises_without_json():
    with pytest.raises(llm.LLMError):
        llm.extract_json("модель отказалась отвечать")


def test_load_prompt_substitutes_placeholders():
    text = llm.load_prompt("offer.md", brand="БРЕНД", candidate="КАНД", why="ПОЧЕМУ")
    assert "БРЕНД" in text and "КАНД" in text and "ПОЧЕМУ" in text
    assert "{{" not in text


def test_compute_stats_is_deterministic():
    stats = portrait.compute_stats(PROFILES)
    assert stats["count"] == 4
    assert stats["followers_min"] == 5_000
    assert stats["followers_max"] == 150_000
    assert stats["followers_median"] == 34_500
    assert stats["nano_share"] == 0.25
    assert stats["macro_share"] == 0.25


def test_verify_drops_dead_and_out_of_range(monkeypatch):
    alive = [
        {"handle": "good", "followers": 30_000, "posts": 10, "available": True},
        {"handle": "huge", "followers": 9_000_000, "posts": 10, "available": True},
    ]
    dead = [{"handle": "gone", "available": False, "reason": "removed"}]
    monkeypatch.setattr(
        discover.instagram, "fetch_profiles", lambda *a, **k: (alive, dead)
    )
    stats = portrait.compute_stats(PROFILES)
    kept, rejected = discover.verify(["good", "huge", "gone"], stats, log=lambda *_: None)
    assert [p["handle"] for p in kept] == ["good"]
    assert {p["handle"] for p in rejected} == {"huge", "gone"}


def test_collect_handles_drops_known_and_ranks_by_hits(monkeypatch):
    results = {"q1": ["new_one", "already"], "q2": ["new_one", "new_two"]}
    monkeypatch.setattr(discover, "search", lambda q, **k: results[q])
    handles = discover.collect_handles(
        ["q1", "q2"], known=["ALREADY"], log=lambda *_: None
    )
    assert handles[0] == "new_one"
    assert "already" not in [h.lower() for h in handles]
    assert set(handles) == {"new_one", "new_two"}
