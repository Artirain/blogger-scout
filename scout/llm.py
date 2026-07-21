import json
import os
import re
import shutil
import subprocess

from . import config


class LLMError(Exception):
    pass


_CLAUDE_RE = re.compile(r"^CLAUDE", re.IGNORECASE)


def _clean_env():
    """Nested CLAUDE* vars make the CLIs think they run inside a session."""
    env = dict(os.environ)
    for key in list(env):
        if _CLAUDE_RE.match(key):
            del env[key]
    return env


def _resolve(exe, args):
    path = shutil.which(exe) or exe
    if os.name == "nt" and path.lower().endswith((".cmd", ".bat")):
        return [os.environ.get("ComSpec", "cmd.exe"), "/c", path, *args]
    return [path, *args]


def _command(engine):
    if engine == "claude":
        return _resolve("claude", ["-p"])
    return _resolve("codex", ["exec", "--skip-git-repo-check", "-"])


def call(prompt, engine=None, timeout=300):
    """Run the prompt through a local LLM CLI. The prompt goes over stdin:
    long multiline Cyrillic text does not survive cmd.exe argument quoting."""
    engine = engine or config.LLM_ENGINE
    proc = subprocess.run(
        _command(engine),
        input=prompt,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=_clean_env(),
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise LLMError(f"{engine} failed: {proc.stderr.strip()[:500]}")
    return proc.stdout.strip()


def extract_json(text):
    """CLI wrappers add banners and ``` fences around the payload."""
    fenced = re.search(r"```(?:json)?\s*(.+?)```", text, re.S)
    if fenced:
        text = fenced.group(1)
    start = min(
        (i for i in (text.find("{"), text.find("[")) if i != -1),
        default=-1,
    )
    if start == -1:
        raise LLMError(f"no JSON in LLM output: {text[:300]}")
    decoder = json.JSONDecoder()
    try:
        return decoder.raw_decode(text[start:])[0]
    except json.JSONDecodeError as exc:
        raise LLMError(f"bad JSON from LLM: {exc}: {text[start:start + 300]}")


def call_json(prompt, engine=None, timeout=300, retries=1):
    last = None
    for _ in range(retries + 1):
        raw = call(prompt, engine=engine, timeout=timeout)
        try:
            return extract_json(raw)
        except LLMError as exc:
            last = exc
    raise last


def load_prompt(name, **values):
    template = (config.PROMPTS / name).read_text(encoding="utf-8")
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", str(value))
    return template
