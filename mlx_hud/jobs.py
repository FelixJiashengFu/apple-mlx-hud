"""Validate jobs at the boundary. Only local catalog IDs reach the loader."""

from math import isfinite
from secrets import token_hex

from .catalog import default_model

MODES = {"bench": ("draft", "kv", "prefill", "reuse"), "run": ("native", "draft", "kv", "reuse")}
FIX = "The quick brown fox jumps over the lazy dog."
UPDATE = '{"sample":"A17","status":"ready","count":42}'
ROWS = "\n".join(
    f"S{i:03d}  | batch {(i * 71) % 997:03d}  | absorbance {i * 19 % 1000 / 1000:.3f}"
    for i in range(1, 65)
)
TASKS = {
    "correction": (
        (
            "Fix the spelling errors. Return only the corrected sentence.\n"
            "The quik brown fox jumps over the lazi dog."
        ),
        FIX,
    ),
    "json": (
        (
            "Replace 41 by 42. Return ONLY the single line of JSON, preserving formatting. "
            'No markdown.\n{"sample":"A17","status":"ready","count":41}'
        ),
        UPDATE,
    ),
    "lookup": (
        (
            f"Read the following spectrometer log.\n{ROWS}\n"
            "Copy ONLY the entire line for S043, preserving spaces. No code fences."
        ),
        ROWS.splitlines()[42],
    ),
    "explain": (
        "请用中文分三点解释 Apple Silicon 统一内存对本地大模型推理的意义，每点不超过四十字。",
        None,
    ),
}


class Invalid(ValueError):
    pass


class Cancelled(Exception):
    pass


def identifier():
    return token_hex(8)


def validate(payload, models, kind="run", source="ui"):
    if not isinstance(payload, dict):
        raise Invalid("JSON object required")

    def number(key, default, low, high, integer=True):
        value = payload.get(key, default)
        types = (int,) if integer else (int, float)
        if type(value) not in types or not low <= value <= high or not isfinite(value):
            raise Invalid(f"{key} must be between {low} and {high}")
        return value

    def choice(key, default, allowed):
        value = payload.get(key, default)
        if value not in allowed:
            raise Invalid(f"Invalid {key}")
        return value

    def model_for(key, default):
        value = payload.get(key, default)
        if not isinstance(value, str) or value not in models:
            raise Invalid(f"Select a local {key} from the catalog")
        return models[value]

    def content(value, limit=65536):
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise Invalid(f"Expected non-empty text up to {limit} characters")
        return value

    model = model_for("model", default_model(models))
    benchmark = kind == "bench"
    task = choice("task", "custom", [*TASKS, "custom"])
    if task != "custom":
        prompt, expected = TASKS[task]
        messages = [{"role": "user", "content": prompt}]
    else:
        expected = payload.get("expected")
        if expected is not None:
            expected = content(expected, 16384)
        if "messages" in payload:
            raw = payload["messages"]
            if not isinstance(raw, list) or not 1 <= len(raw) <= 128:
                raise Invalid("Expected 1–128 messages")
            messages = []
            for m in raw:
                if not isinstance(m, dict) or m.get("role") not in ("system", "assistant", "user"):
                    raise Invalid("Use system, assistant or user roles with text content")
                messages.append({"role": m["role"], "content": content(m.get("content"))})
            if sum(len(m["content"]) for m in messages) > 65536:
                raise Invalid("Messages are too long")
        else:
            messages = [{"role": "user", "content": content(payload.get("prompt"))}]
    mode = choice(
        "mode",
        "kv" if benchmark else "native",
        MODES[kind],
    )
    scope = None
    if mode == "reuse":
        if benchmark:
            scope = identifier()
        else:
            scope = payload.get("cache_scope")
            if not isinstance(scope, str) or not (1 <= len(scope) <= 96) or not scope.strip():
                raise Invalid("Prefix reuse requires a cache_scope (1 to 96 characters)")
    draft = model_for("draft", None) if mode == "draft" else None
    if draft:
        if model["id"] == draft["id"]:
            raise Invalid("Choose a separate draft model")
        if draft["vocab"] and model["vocab"] and draft["vocab"] != model["vocab"]:
            raise Invalid("Vocabulary sizes differ")
    step = choice("chunk", 128 if mode == "prefill" else 512, [128, 256, 512, 1024, 2048])
    if mode == "prefill" and step == 512:
        raise Invalid("Choose a different chunk size from the 512 baseline")
    if benchmark and mode != "prefill" and step != 512:
        raise Invalid("Only prefill experiments may change chunk size")
    return {
        "kind": kind,
        "cache_scope": scope,
        "source": source,
        "model": model,
        "draft": draft,
        "task": task,
        "mode": mode,
        "messages": messages,
        "raw": bool(payload.get("raw", False)),
        "expected": expected,
        "limit": number("max_tokens", 128, 1, 4096),
        "draft_n": number("draft_n", 3, 1, 8),
        "kv_bits": choice("kv_bits", 4, [4, 8]) if mode == "kv" else None,
        "pairs": number("pairs", 3, 1, 10) if benchmark else 0,
        "chunk": step,
        "seed": number("seed", 42, 0, 2**32 - 1),
        "temperature": 0 if benchmark else number("temperature", 0, 0, 2, False),
        "top_p": 1 if benchmark else number("top_p", 1, 0.001, 1, False),
    }


def schedule(count):
    """Each configuration gets a complete warmup. Alternate measured order."""
    if not count:
        yield 0, ""
        return
    for index in range(count + 1):
        for side in "AB" if index == 0 or index % 2 else "BA":
            yield index, side


def settings(job, side):
    mode = "native" if side == "A" else job["mode"]
    draft = job["draft"] if mode == "draft" else None
    return {
        "model": job["model"]["id"],
        "task": job["task"],
        "mode": mode,
        "source": job["source"],
        "limit": job["limit"],
        "temperature": job["temperature"],
        "seed": job["seed"],
        "top_p": job["top_p"],
        "draft": draft["id"] if draft else None,
        "draft_n": job["draft_n"] if draft else None,
        "kv_bits": job["kv_bits"] if mode == "kv" else None,
        "chunk": 512 if side == "A" else job["chunk"],
    }
