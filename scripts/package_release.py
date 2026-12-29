"""Create macOS and source archives from explicit allowlists, without local state."""

import argparse
import hashlib
import json
import plistlib
import subprocess
import tomllib
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / "dist"
APP = BASE / "MLX HUD.app"
VERSION = tomllib.loads((BASE / "pyproject.toml").read_text())["project"]["version"]


def files(folder):
    for item in sorted(folder.rglob("*")):
        if item.name.startswith("._") or item.name == ".DS_Store" or "__pycache__" in item.parts:
            continue
        if item.is_symlink():
            raise ValueError(f"Unpackaged symlink at {item}")
        if item.is_file():
            yield item


def common():
    for name in ("LICENSE", "mlx-hud", "requirements-macos.txt"):
        yield BASE / name, name


def binary(app, viewer):
    yield from common()
    yield viewer, viewer.name
    yield BASE / "docs/Mac.md", "README.md"
    yield BASE / "scripts/fetch_models.py", "scripts/fetch_models.py"
    for p in files(BASE / "docs/benchmarks"):
        if p.suffix in (".json", ".csv"):
            yield p, "measurements/" + p.name
    for p in files(app):
        yield p, str(Path("MLX HUD.app") / p.relative_to(app))


def measurements():
    yield BASE / "LICENSE", "LICENSE"
    yield BASE / "docs/benchmarks/DATA.md", "README.md"
    for p in files(BASE / "docs/benchmarks"):
        if p.suffix in (".json", ".csv"):
            yield p, "data/" + p.name
    for p in sorted((BASE / "docs/readme").glob("latency-*.svg")):
        yield p, "charts/" + p.name


def source():
    yield from common()
    for name in (
        "README.md",
        "README.en.md",
        "CHANGELOG.md",
        ".gitignore",
        ".gitattributes",
        "pyproject.toml",
    ):
        yield BASE / name, name
    for tree in ("docs", "mlx_hud", "scripts", "macos", "tests"):
        for p in files(BASE / tree):
            if p.suffix not in (".dylib", ".pyc"):
                yield p, str(p.relative_to(BASE))


def archive(name, paths):
    out = OUT / (name + ".zip")
    # Check file content as well as archive names, including the copied interpreter.
    forbidden = (bytes(Path.home()), bytes(BASE))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path, sub in paths:
            if path.suffix in (".sqlite3", ".safetensors", ".gguf") or path.name == ".env":
                raise ValueError(path)
            if set(path.relative_to(BASE).parts if path.is_relative_to(BASE) else ()) & {
                ".env",
                ".git",
                ".ssh",
                ".models",
            }:
                raise ValueError("Unexpected local file in the distribution")
            with path.open("rb") as fh:
                tail = b""
                while chunk := fh.read(1024 * 1024):
                    part = tail + chunk
                    if any(x in part for x in forbidden):
                        raise ValueError(f"Build path detected in {sub}")
                    tail = part[-max(map(len, forbidden)) :]
            z.write(path, name + "/" + sub)
    with zipfile.ZipFile(out) as z:
        assert z.testzip() is None
        assert len(z.namelist()) == len(set(z.namelist()))
    with out.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    print(name, out.stat().st_size, "bytes", digest, flush=True)
    return digest + "  " + out.name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", type=Path, default=APP, help="Signed app bundle to distribute")
    app = parser.parse_args().app.resolve()
    OUT.mkdir(exist_ok=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
    for f in files(BASE / "mlx_hud"):
        bundled = app / "Contents/Resources" / f.relative_to(BASE)
        assert bundled.read_bytes() == f.read_bytes(), f
    demo = json.loads((BASE / "mlx_hud/web/demo.json").read_text())
    bench = json.loads((BASE / "docs/benchmarks/m2.json").read_text())
    assert demo["studies"] == bench["studies"]
    prefix = json.loads((BASE / "mlx_hud/web/demo-prefix.json").read_text())
    measured = json.loads((BASE / "docs/benchmarks/prefix-repeated.json").read_text())
    assert prefix["studies"] == measured["studies"]
    if __package__:
        from .build_replay import build
    else:
        from build_replay import build
    with (app / "Contents/Info.plist").open("rb") as f:
        if plistlib.load(f)["CFBundleShortVersionString"] != VERSION:
            raise ValueError("Version mismatch in native bundle")
    viewer = build(OUT)
    with viewer.open("rb") as f:
        viewer_hash = hashlib.file_digest(f, "sha256").hexdigest()
    checks = [
        viewer_hash + "  " + viewer.name,
        archive(f"apple-mlx-hud-{VERSION}-source", source()),
        archive(f"MLX-HUD-{VERSION}-macOS-arm64", binary(app, viewer)),
        archive(f"MLX-HUD-{VERSION}-M2-benchmarks", measurements()),
    ]
    (OUT / "SHA256SUMS.txt").write_text("\n".join(checks) + "\n")


if __name__ == "__main__":
    main()
