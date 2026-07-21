import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = DATA / "cache"
OUT = DATA / "out"
PROMPTS = Path(__file__).resolve().parent / "prompts"


def load_env(path=None):
    """Minimal .env loader - keeps the tool dependency-free."""
    path = Path(path or ROOT / ".env")
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


load_env()

SHEET_URL = os.environ.get("SHEET_URL", "")
LLM_ENGINE = os.environ.get("LLM_ENGINE", "codex")
HEADLESS = os.environ.get("HEADLESS", "1") != "0"

for _d in (CACHE, OUT):
    _d.mkdir(parents=True, exist_ok=True)
