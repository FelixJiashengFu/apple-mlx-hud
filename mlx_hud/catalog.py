"""Discover local model directories without importing a tensor library or going online."""

import json
import os
from pathlib import Path

import psutil

GiB = 1 << 30


def roots(custom=()):
    home = Path.home()
    hf = Path(os.getenv("HF_HOME", home / ".cache/huggingface"))
    return list(
        dict.fromkeys(
            Path(p).expanduser().resolve()
            for p in [
                *custom,
                *os.environ.get("MLX_HUD_MODELS", "").split(os.pathsep),
                Path.cwd() / ".models",
                home / ".mlx-hud/models",
                os.environ.get("HF_HUB_CACHE", hf / "hub"),
                home / ".lmstudio/models",
                home / ".cache/lm-studio/models",
            ]
            if p
        )
    )


def describe(path):
    """Only include complete, locally present safetensors snapshots."""
    conf = json.loads((path / "config.json").read_text(encoding="utf-8"))
    weights = list(path.glob("*.safetensors"))
    if not weights or not isinstance(conf, dict) or not conf.get("model_type"):
        return None
    if not any(
        (path / name).is_file()
        for name in ("tokenizer.json", "tokenizer.model", "tokenizer_config.json")
    ):
        return None
    index = path / "model.safetensors.index.json"
    if index.exists():
        names = set(json.loads(index.read_text())["weight_map"].values())
        if not names.issubset({p.name for p in weights}):
            return None
    size = sum(p.stat().st_size for p in weights)
    if size == 0:
        return None
    name = path.name
    if path.parent.name == "snapshots":
        name = path.parent.parent.name.split("--")[-1]
    cfg = conf.get("text_config") or conf
    bits = (conf.get("quantization") or conf.get("quantization_config") or {}).get("bits")

    def positive(value):
        return value if type(value) is int and 0 < value < 2**53 else None

    if not isinstance(conf["model_type"], str):
        return None
    return {
        "name": name,
        "path": str(path),
        "size": size,
        "family": conf["model_type"],
        "bits": positive(bits),
        "layers": positive(cfg.get("num_hidden_layers")),
        "vocab": positive(cfg.get("vocab_size")),
        "context": positive(cfg.get("max_position_embeddings")),
        "heads": positive(cfg.get("num_key_value_heads")),
        "head_dim": positive(cfg.get("head_dim")),
    }


def candidates(root):
    if (root / "config.json").is_file():
        yield root
        return
    for part in ("*/config.json", "*/*/config.json", "models--*/snapshots/*/config.json"):
        for config in root.glob(part):
            if not config.name.startswith("._"):
                yield config.parent


def saved_folders(folder):
    if not folder:
        return []
    try:
        paths = json.loads((Path(folder) / "model-folders.json").read_text())
    except (OSError, ValueError):
        return []
    if not isinstance(paths, list):
        return []
    return [v for v in paths if isinstance(v, str) and chr(0) not in v and Path(v).is_absolute()]


def discover(custom=(), folder=None):
    found, seen = {}, set()
    for root in roots([*custom, *saved_folders(folder)]):
        if not root.is_dir():
            continue
        for path in sorted(candidates(root), reverse=True):
            path = path.resolve()
            if path in seen:
                continue
            seen.add(path)
            try:
                entry = describe(path)
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
            if not entry:
                continue
            name = entry["name"]
            mid = name
            k = 1
            while mid in found:
                k += 1
                mid = f"{name}-{k}"
            found[mid] = dict(entry, id=mid)
    return found


def public_catalog(models):
    return [{k: v for k, v in model.items() if k != "path"} for model in models.values()]


def default_model(models):
    preferred = "Qwen3-4B-4bit"
    if preferred in models and psutil.virtual_memory().total >= 12 * GiB:
        return preferred
    return min(models, key=lambda key: models[key]["size"], default=None)
