from scout import offer

GOOD = " ".join(["слово"] * 100)


def test_check_passes_a_clean_offer():
    assert offer.check({"message": GOOD}) == []


def test_check_catches_banned_brand_claim():
    problems = offer.check({"message": GOOD + " мы небольшая команда"})
    assert any("небольш" in p for p in problems)


def test_check_catches_mailshot_vocabulary():
    problems = offer.check({"message": GOOD + " взаимовыгодное предложение"})
    assert any("взаимовыгодн" in p for p in problems)


def test_check_catches_too_short():
    assert any("длина" in p for p in offer.check({"message": "коротко"}))


def test_check_catches_empty():
    assert any("пустое" in p for p in offer.check({"message": "   "}))


def test_write_all_retries_then_flags(monkeypatch):
    monkeypatch.setattr(
        offer, "write", lambda c, engine=None: {"message": "плохо и небольшая"}
    )
    offers = offer.write_all([{"handle": "x"}], log=lambda *_: None)
    assert offers[0]["problems"]


def test_write_all_keeps_clean_offer_without_problems(monkeypatch):
    monkeypatch.setattr(offer, "write", lambda c, engine=None: {"message": GOOD})
    offers = offer.write_all([{"handle": "x"}], log=lambda *_: None)
    assert "problems" not in offers[0]


def test_write_all_accepts_offer_produced_on_retry(monkeypatch):
    state = {"n": 0}

    def flaky(candidate, engine=None):
        state["n"] += 1
        return {"message": GOOD if state["n"] > 1 else "небольшая"}

    monkeypatch.setattr(offer, "write", flaky)
    offers = offer.write_all([{"handle": "x"}], log=lambda *_: None)
    assert "problems" not in offers[0]
    assert state["n"] == 2
