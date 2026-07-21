import pytest

from scout import discover

BLOCK_PAGE = "<html><body>If this error persists, please let us know: anomaly</body></html>"
RESULT_PAGE = (
    '<a href="https://duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.instagram.com%2Fnew_one">x</a>'
    '<a href="https://www.instagram.com/p/Cxyz/">post</a>'
    '<a href="https://www.instagram.com/second.one/">y</a>'
)


def test_parse_keeps_handles_and_drops_reserved_paths():
    assert discover._parse(RESULT_PAGE) == ["new_one", "second.one"]


def test_is_blocked_detects_the_anti_bot_page():
    assert discover.is_blocked(BLOCK_PAGE) is True


def test_is_blocked_ignores_real_results():
    assert discover.is_blocked(RESULT_PAGE) is False


def test_is_blocked_ignores_long_page_mentioning_anomaly():
    assert discover.is_blocked("anomaly" + "x" * 30_000) is False


def test_search_retries_then_raises(monkeypatch):
    calls = []

    def always_blocked(query, site):
        calls.append(query)
        raise discover.Blocked(query)

    monkeypatch.setattr(discover, "_fetch", always_blocked)
    monkeypatch.setattr(discover.time, "sleep", lambda *_: None)
    with pytest.raises(discover.Blocked):
        discover.search("q", retries=2, log=lambda *_: None)
    assert len(calls) == 3


def test_search_recovers_after_one_block(monkeypatch):
    state = {"n": 0}

    def flaky(query, site):
        state["n"] += 1
        if state["n"] == 1:
            raise discover.Blocked(query)
        return RESULT_PAGE

    monkeypatch.setattr(discover, "_fetch", flaky)
    monkeypatch.setattr(discover.time, "sleep", lambda *_: None)
    assert discover.search("q", log=lambda *_: None) == ["new_one", "second.one"]


def test_collect_handles_raises_when_everything_blocked(monkeypatch):
    def blocked(query, **kwargs):
        raise discover.Blocked(query)

    monkeypatch.setattr(discover, "search", blocked)
    with pytest.raises(discover.Blocked):
        discover.collect_handles(["a", "b"], known=[], log=lambda *_: None)


def test_collect_handles_survives_partial_block(monkeypatch):
    def half_blocked(query, **kwargs):
        if query == "bad":
            raise discover.Blocked(query)
        return ["alive"]

    monkeypatch.setattr(discover, "search", half_blocked)
    assert discover.collect_handles(
        ["bad", "good"], known=[], log=lambda *_: None
    ) == ["alive"]
