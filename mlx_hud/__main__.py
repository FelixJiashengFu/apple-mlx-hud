import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from . import __version__
from .catalog import discover, public_catalog
from .history import FILTERS, METRICS, HistoryQuery
from .host import hardware
from .jobs import MODES, TASKS, Invalid, validate
from .storage import Store, slim


def parser():
    p = argparse.ArgumentParser(prog="mlx-hud", description="MLX HUD · local inference profiler")
    p.add_argument("--version", action="version", version=__version__)
    subs = p.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--data", type=Path, default=Path(os.getenv("MLX_HUD_DATA", "~/.mlx-hud")).expanduser()
    )
    common.add_argument("--models", action="append", default=[], metavar="DIR")
    subs.add_parser("doctor", parents=[common])
    serve = subs.add_parser("serve", parents=[common])
    serve.add_argument("--port", type=int, default=8471)
    serve.add_argument(
        "--idle", type=int, default=300, help="unload after N idle seconds; 0 keeps the worker"
    )
    serve.add_argument("--open", action="store_true")
    serve.add_argument("--fallback", action="store_true", help="choose a free port on conflict")
    serve.add_argument("--parent", type=int, help=argparse.SUPPRESS)
    export = subs.add_parser("export", parents=[common])
    export.add_argument("--study")
    export.add_argument("--format", choices=("json", "csv"), default="json")
    history = subs.add_parser(
        "history", parents=[common], help="Search all saved request summaries"
    )
    history.add_argument("--search", dest="q", default="", help="Request ID, model, task or mode")
    history.add_argument("--model", default="")
    history.add_argument("--filter", choices=tuple(FILTERS))
    history.add_argument("--metric", choices=METRICS, default="duration_ms")
    history.add_argument("--sort", choices=("recent", "low", "high"), default="recent")
    history.add_argument("--since", help="Earliest creation time in Unix seconds")
    history.add_argument("--lo", help="Inclusive lower bound on completed readings")
    history.add_argument("--hi", help="Upper bound, exclusive unless --inclusive is set")
    history.add_argument("--inclusive", action="store_const", const="1")
    output = history.add_mutually_exclusive_group()
    output.add_argument("--page", help="JSON page starting at 0, with distribution for all matches")
    output.add_argument("--csv", action="store_true", help="Export all matching pages as CSV")
    for cmd in ("run", "bench"):
        sub = subs.add_parser(cmd, parents=[common])
        sub.add_argument("--model")
        sub.add_argument("--draft")
        sub.add_argument("--draft-n", type=int, default=3)
        sub.add_argument("--kv-bits", type=int, choices=[4, 8], default=4)
        sub.add_argument("--chunk", type=int)
        sub.add_argument(
            "--mode", choices=[m for m in MODES[cmd] if m != "reuse" or cmd == "bench"]
        )
        sub.add_argument("--max-tokens", type=int, default=128)
        sub.add_argument("--seed", type=int, default=42)
        if cmd == "bench":
            sub.add_argument("--pairs", type=int, default=3)
        else:
            sub.add_argument("--temperature", type=float, default=0.0)
        group = sub.add_mutually_exclusive_group()
        group.add_argument("--task", choices=list(TASKS))
        group.add_argument("--prompt", help="use '-' to read from stdin")
        sub.add_argument("--expected", help="exact expected output for a custom prompt")
    return p


def run_cli(args):
    from .engine import Engine

    params = {k: v for k, v in vars(args).items() if v is not None}
    if args.prompt == "-":
        params["prompt"] = sys.stdin.read()
    if args.prompt is None and not args.task:
        params["task"] = "correction" if args.cmd == "bench" else "explain"
    job = validate(params, discover(args.models, args.data), args.cmd, "cli")
    store = Store(args.data)

    def emit(event, **payload):
        if event == "text":
            print(payload["text"], end="", flush=True)
        elif event == "result":
            row = payload["row"]
            store.record(row)
            print(json.dumps(slim(row), ensure_ascii=False), file=sys.stderr)
        elif event == "study":
            study = payload["study"]
            store.study(study)
            if study["status"] == "done":
                print(json.dumps(study, ensure_ascii=False, indent=2))

    try:
        Engine().run(job, emit)
        if args.cmd == "run":
            print()
    finally:
        store.close()


def main():
    args = parser().parse_args()
    try:
        if args.cmd == "serve":
            from .server import serve

            if not 0 <= args.port <= 65535 or args.idle < 0:
                raise Invalid("Check --port and --idle")
            asyncio.run(serve(args))
        elif args.cmd == "doctor":
            print(
                json.dumps(
                    dict(
                        version=__version__,
                        **hardware(),
                        models=public_catalog(discover(args.models, args.data)),
                    ),
                    indent=2,
                )
            )
        elif args.cmd == "history":
            keys = (
                "q",
                "model",
                "filter",
                "metric",
                "sort",
                "since",
                "lo",
                "hi",
                "inclusive",
                "page",
            )
            query = HistoryQuery.parse(
                {k: vars(args)[k] for k in keys if vars(args)[k] is not None}
            )
            store = Store(args.data)
            try:
                if args.csv:
                    sys.stdout.buffer.writelines(store.chunks("csv", history=query))
                else:
                    print(json.dumps(store.history(query), ensure_ascii=False, indent=2))
            finally:
                store.close()
        elif args.cmd == "export":
            store = Store(args.data)
            try:
                if args.study and not store.studies(study_id=args.study):
                    raise Invalid("Unknown experiment")
                sys.stdout.buffer.writelines(store.chunks(args.format, args.study))
                if args.format == "json":
                    sys.stdout.buffer.write(b"\n")
            finally:
                store.close()
        else:
            run_cli(args)
    except (Invalid, OSError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
