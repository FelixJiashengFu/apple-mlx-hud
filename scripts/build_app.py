"""Build an offline Apple silicon app. Run with uv's CPython 3.12 from this project's venv."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / ".work"
APP_NAME = "MLX HUD.app"
CACHE = STAGE / "swift-cache"
PY = Path(sys.base_prefix)
LIB = Path("lib/python3.12")
PACKAGES = LIB / "site-packages"


def run(*args):
    subprocess.run([str(s) for s in args], check=True, cwd=ROOT)


def compile_shell():
    CACHE.mkdir(parents=True, exist_ok=True)
    run("scripts/build_sensors.sh")
    run(
        "xcrun",
        "swiftc",
        "-swift-version",
        "5",
        "-O",
        "-target",
        "arm64-apple-macos15.0",
        "-module-cache-path",
        CACHE,
        "macos/main.swift",
        "-o",
        STAGE / "MLXHUD",
    )
    iconset = STAGE / "MLXHUD.iconset"
    iconset.mkdir(exist_ok=True)
    run("xcrun", "swift", "-module-cache-path", CACHE, "macos/Icon.swift", iconset)
    run("iconutil", "-c", "icns", "-o", STAGE / "MLXHUD.icns", iconset)


def relocate_python(dest):
    """Use the installed runtime's prefix. Never edit the interpreter in the build venv."""
    lib = dest / "lib/libpython3.12.dylib"
    if lib.exists():
        run("xcrun", "install_name_tool", "-id", "@rpath/" + lib.name, lib)
        run("codesign", "--force", "--sign", "-", "--timestamp=none", lib)
        run("codesign", "--verify", "--strict", lib)
    marker = "__MLX_HUD_RUNTIME_PREFIX__"
    for config in (dest / LIB).glob("_sysconfigdata*.py"):
        raw = config.read_text(encoding="utf-8")
        if str(PY) not in raw:
            continue
        template = raw.replace(str(PY), marker)
        template += (
            "\n# Resolve paths after the application has been moved.\n"
            "import sys as _runtime_sys\n"
            "build_time_vars = {\n"
            f"    key: value.replace({marker!r}, _runtime_sys.base_prefix)\n"
            "    if isinstance(value, str) else value\n"
            "    for key, value in build_time_vars.items()\n"
            "}\n"
        )
        config.write_text(template, encoding="utf-8")


def runtime(dest, metal):
    # A standalone interpreter is relocatable. Never copy the build venv's symlinks.
    exe = Path("bin/python3.12")
    (dest / "bin").mkdir(parents=True)
    shutil.copy2(PY / exe, dest / exe)
    for path in (PY / "lib").glob("*.dylib"):
        (dest / "lib").mkdir(exist_ok=True)
        shutil.copy2(path, dest / "lib")
    ignore = shutil.ignore_patterns("site-packages", "*.pyc", "__pycache__", ".DS_Store", "._*")
    shutil.copytree(PY / LIB, dest / LIB, ignore=ignore)
    skipped = ["*.pyc", "__pycache__", ".DS_Store", "._*", "_virtualenv*", "*.pth", ".lock"]
    if metal:
        skipped.extend(["mlx", "mlx-*.dist-info", "mlx_metal-*.dist-info"])
    shutil.copytree(
        Path(sys.prefix) / PACKAGES, dest / PACKAGES, ignore=shutil.ignore_patterns(*skipped)
    )
    if metal:
        for p in metal.glob("mlx*"):
            if p.name != "mlx" and not p.name.startswith(("mlx-", "mlx_metal-")):
                continue
            shutil.copytree(p, dest / PACKAGES / p.name, ignore=ignore)


def assemble(args):
    if sys.version_info[:2] != (3, 12) or sys.prefix == sys.base_prefix:
        raise SystemExit("Build with a fresh uv CPython 3.12 venv.")
    if not args.skip_compile:
        compile_shell()
    metal = args.metal
    if metal and not (metal / "mlx/lib/mlx.metallib").is_file():
        raise SystemExit("Missing the MLX 15 arm64 wheels. See README.")
    STAGE.mkdir(exist_ok=True)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    target = args.output_dir.resolve() / APP_NAME
    with tempfile.TemporaryDirectory(dir=STAGE) as stage:
        app = Path(stage) / APP_NAME
        contents = app / "Contents"
        resources = contents / "Resources"
        (contents / "MacOS").mkdir(parents=True)
        resources.mkdir()
        shutil.copy2(ROOT / "macos/Info.plist", contents / "Info.plist")
        shutil.copy2(STAGE / "MLXHUD", contents / "MacOS/MLXHUD")
        shutil.copy2(STAGE / "MLXHUD.icns", resources / "MLXHUD.icns")
        shutil.copy2(ROOT / "LICENSE", resources / "LICENSE")
        shutil.copytree(
            ROOT / "mlx_hud",
            resources / "mlx_hud",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store", "._*"),
        )
        runtime(resources / "runtime", metal)
        relocate_python(resources / "runtime")
        metal_lib = resources / "runtime" / PACKAGES / "mlx/lib/libmlx.dylib"
        build = subprocess.check_output(["xcrun", "vtool", "-show-build", metal_lib], text=True)
        minimum = next(line.split()[-1] for line in build.splitlines() if "minos " in line)
        if int(minimum.split(".")[0]) > 15:
            run(
                "plutil",
                "-replace",
                "LSMinimumSystemVersion",
                "-string",
                minimum,
                contents / "Info.plist",
            )
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")
        }
        subprocess.run(
            [resources / "runtime/bin/python3.12", "-s", "-B", "-m", "mlx_hud", "doctor"],
            env=env,
            cwd=resources,
            check=True,
        )
        run("codesign", "--force", "--sign", "-", "--timestamp=none", app)
        run("codesign", "--verify", "--deep", "--strict", "--verbose=2", app)
        if target.exists():
            if not (target / "Contents/Resources/mlx_hud/engine.py").is_file():
                raise SystemExit(f"Unrecognized destination, left in place: {target}")
            target.rename(STAGE / f"previous-{time.time_ns()}.app")
        app.rename(target)
    print(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--metal", type=Path, help="Preinstalled alternate MLX + MLX Metal wheel root"
    )
    parser.add_argument(
        "--output-dir", type=Path, default=ROOT, help="Directory to receive the new app"
    )
    parser.add_argument("--skip-compile", action="store_true")
    assemble(parser.parse_args())
