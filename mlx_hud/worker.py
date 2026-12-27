"""New interpreter, one persistent MLX context. Commands and events use JSON lines."""

import contextlib
import json
import signal
import sys

from .engine import Engine
from .jobs import Cancelled, Invalid
from .storage import encode


def main():
    channel = sys.stdout
    cancelled = False

    def stop(*_):
        nonlocal cancelled
        cancelled = True

    def check():
        if cancelled:
            raise Cancelled()

    def emit(event, **payload):
        print(encode(dict(event=event, **payload)), file=channel, flush=True)

    signal.signal(signal.SIGUSR1, stop)
    with contextlib.redirect_stdout(sys.stderr):
        # Import MLX before reading a job, so a worker started early is ready when one arrives.
        engine = unavailable = None
        try:
            engine = Engine()
        except Exception as exc:  # noqa: BLE001 -- reported to the first job below
            unavailable = exc
        for line in sys.stdin:
            cancelled = False
            try:
                cmd = json.loads(line)
                emit("phase", phase="preparing")
                if unavailable:
                    raise unavailable
                engine.run(cmd, emit, check)
                emit("complete", status="done", retained=engine.prefix.info())
            except Cancelled:
                emit("complete", status="cancelled")
            except Invalid as exc:
                emit("complete", status="error", message=str(exc))
            except Exception as exc:  # noqa: BLE001 -- isolate third-party model loaders
                # Never forward prompts, paths or third-party exception text to clients.
                emit("complete", status="error", message=f"MLX runtime: {type(exc).__name__}")
                return
            finally:
                # Do not retain request content in an idle worker.
                cmd = line = None


if __name__ == "__main__":
    main()
