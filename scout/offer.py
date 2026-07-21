from pathlib import Path

from . import llm

BRAND = Path(__file__).resolve().parent / "brand.md"


def describe(candidate):
    return (
        f"@{candidate['handle']} ({candidate['url']})\n"
        f"имя в профиле: {candidate.get('name') or '(нет)'}\n"
        f"подписчиков: {candidate['followers']}, постов: {candidate['posts']}\n"
        f"bio: {(candidate.get('bio') or '').strip() or '(пустое)'}"
    )


# Phrases the prompt forbids. Checking them in code, not by eye: a prompt rule
# nobody verifies is a wish, not a rule. "Небольшая команда" is here because
# the model wrote it twice while brand.md says the team is 60+ people.
BANNED = [
    "небольш", "молодой бренд", "быстро раст", "нас мало",
    "уникальн", "взаимовыгодн", "в рамках сотрудничества",
]
MIN_WORDS, MAX_WORDS = 80, 160


def check(offer):
    """Return the list of rule violations in a generated offer."""
    message = offer.get("message", "")
    problems = [f"запрещённая формулировка: {word}"
                for word in BANNED if word in message.lower()]
    words = len(message.split())
    if not MIN_WORDS <= words <= MAX_WORDS:
        problems.append(f"длина {words} слов, ожидалось {MIN_WORDS}-{MAX_WORDS}")
    if not message.strip():
        problems.append("пустое сообщение")
    return problems


def write(candidate, engine=None):
    prompt = llm.load_prompt(
        "offer.md",
        brand=BRAND.read_text(encoding="utf-8"),
        candidate=describe(candidate),
        why=candidate.get("why", "(оценка не сохранилась)"),
    )
    offer = llm.call_json(prompt, engine=engine, timeout=300)
    offer["handle"] = candidate["handle"]
    offer["url"] = candidate["url"]
    return offer


def write_all(candidates, engine=None, log=print, retries=1):
    """Generate an offer per candidate, regenerating once if it breaks a rule.
    A violation that survives the retry stays visible in the output rather
    than being quietly shipped."""
    offers = []
    for candidate in candidates:
        log(f"[offer] {candidate['handle']}")
        for attempt in range(retries + 1):
            result = write(candidate, engine=engine)
            problems = check(result)
            if not problems:
                break
            if attempt < retries:
                log(f"  нарушения: {'; '.join(problems)} — перегенерирую")
        if problems:
            log(f"  ВНИМАНИЕ, нарушения остались: {'; '.join(problems)}")
            result["problems"] = problems
        offers.append(result)
    return offers
