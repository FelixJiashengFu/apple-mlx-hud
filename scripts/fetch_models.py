"""Fetch the optional reference weights into ~/.mlx-hud/models, without account credentials."""

import argparse
import hashlib
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("HF_HOME", str(ROOT / ".work/hf"))
os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

from huggingface_hub import HfApi, hf_hub_download

REVISIONS = {
    "Qwen3-0.6B-4bit": "73e3e38d981303bc594367cd910ea6eb48349da8",
    "Qwen3-4B-4bit": "4dcb3d101c2a062e5c1d4bb173588c54ea6c4d25",
}


def fetch(name, root):
    dest = root / name
    dest.mkdir(exist_ok=True, parents=True)
    repo = "mlx-community/" + name
    info = HfApi(token=False).model_info(repo, revision=REVISIONS[name], files_metadata=True)
    files = sorted(
        (
            f
            for f in info.siblings
            if f.rfilename.endswith((".json", ".safetensors", ".txt", ".md"))
        ),
        key=lambda f: f.size,
    )
    for f in files:
        expected_hash = f.lfs.sha256 if f.lfs else None
        path = dest / f.rfilename
        if not path.exists() or path.stat().st_size != f.size:
            if shutil.disk_usage(dest).free < f.size + 3 * (1 << 30):
                raise RuntimeError("Less than 3 GiB would remain on the destination disk.")
            print(f"{repo}  {f.rfilename}  {f.size / 1e6:.2f} MB", flush=True)
            hf_hub_download(repo, f.rfilename, local_dir=dest, revision=info.sha, token=False)
        if path.stat().st_size != f.size:
            raise RuntimeError(f"Size mismatch for {path}")
        if expected_hash:
            with path.open("rb") as handle:
                digest = hashlib.file_digest(handle, "sha256").hexdigest()
            if digest != expected_hash:
                raise RuntimeError(f"Checksum mismatch for {path}")
            print(f"{name}  SHA-256 OK  {digest}", flush=True)
    print(f"Ready  {dest}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--small-only", action="store_true")
    parser.add_argument("--dest", type=Path, default=Path.home() / ".mlx-hud/models")
    args = parser.parse_args()
    for name in REVISIONS:
        fetch(name, args.dest)
        if args.small_only:
            break
