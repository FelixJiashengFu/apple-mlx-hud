"""Loopback-only dashboard, one-way status stream and OpenAI-style text endpoints."""

import asyncio
import json
import os
import webbrowser
from contextlib import suppress
from pathlib import Path
from time import time

from aiohttp import web

from . import __version__
from .history import HistoryQuery
from .jobs import TASKS, Invalid
from .runtime import Busy, Runtime
from .storage import encode, slim

ROOT = Path(__file__).with_name("web")
BODY = getattr(web, "RequestKey", web.AppKey)("body", dict)
SERVICE = web.AppKey("service", Runtime)


def failure(message, status=400):
    return web.json_response({"error": {"message": message}}, status=status)


@web.middleware
async def local(request, handler):
    port = request.transport.get_extra_info("sockname")[1]
    valid = {f"127.0.0.1:{port}", f"localhost:{port}"}
    if (
        request.host not in valid
        or request.headers.get("Origin", f"http://{request.host}") != f"http://{request.host}"
    ):
        return failure("Local clients only", 403)
    if request.headers.get("Sec-Fetch-Site") == "cross-site":
        return failure("Local clients only", 403)
    try:
        if request.method == "POST":
            if request.content_type != "application/json":
                return failure("Use application/json", 415)
            request[BODY] = await request.json()
            if not isinstance(request[BODY], dict):
                return failure("JSON object required")
        return await handler(request)
    except Busy:
        return failure("Another request is running", 409)
    except Invalid as exc:
        return failure(str(exc))
    except (json.JSONDecodeError, UnicodeError, RecursionError):
        return failure("Invalid JSON")


async def headers(request, res):
    # Interface files revalidate by ETag. Measurements are never written to the browser cache.
    fixed = isinstance(res, web.FileResponse)
    res.headers.update(
        {
            "Cache-Control": "no-cache" if fixed else "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            "Referrer-Policy": "no-referrer",
        }
    )


async def asset(request):
    name = request.match_info.get("asset", "index.html")
    if name not in {
        "index.html",
        "style.css",
        "app.js",
        "charts.js",
        "copy.js",
        "icons.js",
        "lab.js",
        "parts.js",
        "mark.svg",
        "demo.json",
        "demo-prefix.json",
        "demo-traces.json",
        "replay.js",
        "timeline.js",
        "replay.css",
        "glass.js",
        "glass.css",
        "history.js",
        "history.css",
    }:
        raise web.HTTPNotFound()
    return web.FileResponse(ROOT / name)


def view_state(service, view):
    limit = {"monitor": 32, "mini": 1, "lab": 1, "ledger": 0}.get(view, 500)
    return dict(
        **service.snapshot(limit, view=view),
        version=__version__,
        tasks={k: v[0] for k, v in TASKS.items()} if view != "mini" else {},
    )


async def state(request):
    return web.json_response(
        view_state(request.app[SERVICE], request.query.get("view")), dumps=encode
    )


async def history(request):
    store = request.app[SERVICE].store
    query = HistoryQuery.parse(request.query)
    data = (
        store.history(query)
        if store.path is None
        else await asyncio.to_thread(store.history, query)
    )
    return web.json_response(data, dumps=encode)


async def details(request):
    store = request.app[SERVICE].store
    row = store.get(request.match_info["key"])
    if row and request.query.get("baseline") == "1":
        row["prior_durations"] = store.baseline(row)
    return web.json_response(row, dumps=encode) if row else failure("Unknown request", 404)


async def experiment(request):
    items = request.app[SERVICE].store.studies(study_id=request.match_info["key"])
    return (
        web.json_response(items[0], dumps=encode) if items else failure("Unknown experiment", 404)
    )


async def export(request):
    store = request.app[SERVICE].store
    fmt = request.match_info["fmt"]
    study = request.query.get("study")
    filters = None
    if set(request.query) - {"study"}:
        if fmt != "csv" or "study" in request.query:
            raise Invalid("Use CSV for filtered requests")
        filters = HistoryQuery.parse(request.query)
    if study and not store.studies(study_id=study):
        return failure("Unknown study", 404)
    name = "mlx-hud-" + (study or str(int(time()))) + "." + fmt
    # Only fixture stores use the in-memory connection, which is thread-affine.
    if store.path is None:
        stream, size = store.snapshot_file(fmt, study, filters)
    else:
        stream, size = await asyncio.to_thread(store.snapshot_file, fmt, study, filters)
    with stream:
        content_type = "application/json" if fmt == "json" else "text/csv"
        res = web.StreamResponse(
            headers={
                "Content-Disposition": f'attachment; filename="{name}"',
                "Content-Type": content_type + "; charset=utf-8",
                "Content-Length": str(size),
            }
        )
        await res.prepare(request)
        while data := stream.read(65536):
            await res.write(data)
            await asyncio.sleep(0)
        await res.write_eof()
        return res


async def events(request):
    service = request.app[SERVICE]
    res = web.StreamResponse(
        headers={"Content-Type": "text/event-stream", "X-Accel-Buffering": "no"}
    )
    await res.prepare(request)
    client = asyncio.Queue(maxsize=64)
    ready = {"event": "ready"}
    if view := request.query.get("view"):
        # Taken in the same step as the subscription, so no event can fall between the two.
        ready.update(view=view, state=view_state(service, view))
    service.clients.add(client)
    try:
        await res.write(("data: " + encode(ready) + "\n\n").encode())
        while (packet := await client.get()) is not None:
            await res.write(packet)
    except (ConnectionError, asyncio.CancelledError):
        pass
    finally:
        service.clients.discard(client)
    return res


async def action(request):
    service = request.app[SERVICE]
    op = request.match_info["op"]
    if op == "stop":
        if not service.cancel(request[BODY].get("key")):
            return failure("Request is no longer active", 409)
    elif op == "release":
        await service.release()
    elif op == "warm":
        await service.warm()
    elif op == "rescan":
        if service.active:
            raise Busy()
        service.models = await asyncio.to_thread(service.catalog)
        service.publish("refresh")
    return web.json_response({"ok": True})


async def interactive(request):
    service = request.app[SERVICE]
    key, _, out = service.submit(request[BODY], request.match_info["kind"], "ui")
    res = web.StreamResponse(headers={"Content-Type": "application/x-ndjson"})
    try:
        await res.prepare(request)
        await res.write((encode({"event": "submitted", "key": key}) + "\n").encode())
        while True:
            item = await out.get()
            if item["event"] == "result":
                item = {"event": "result", "row": slim(item["row"])}
            await res.write((encode(item) + "\n").encode())
            if item["event"] == "complete":
                break
    except (asyncio.CancelledError, ConnectionError):
        service.cancel(key)
        raise
    return res


async def models(request):
    return web.json_response(
        {
            "object": "list",
            "data": [
                {"id": mid, "object": "model", "owned_by": "local", "created": 0}
                for mid in request.app[SERVICE].models
            ],
        }
    )


async def completion(request):
    service = request.app[SERVICE]
    chat = "/chat/" in request.path
    data = request[BODY]
    keys = {
        "model",
        "temperature",
        "top_p",
        "max_tokens",
        "max_completion_tokens",
        "stream",
        "seed",
        "messages" if chat else "prompt",
        "stream_options",
        "n",
        "user",
        "mlx_hud",
    }
    if data.keys() - keys or data.get("n", 1) != 1:
        return failure("Unsupported completion options. Only one text choice is supported.")
    stream = data.get("stream", False)
    opts = data.get("stream_options") or {}
    extra = data.get("mlx_hud", {})
    if type(stream) != bool or not isinstance(opts, dict) or not isinstance(extra, dict):
        return failure("Invalid stream or mlx_hud options")
    if extra.keys() - {"mode", "kv_bits", "draft", "draft_n", "chunk", "cache_scope"}:
        return failure("Unknown MLX options")
    if data.get("max_completion_tokens") is not None:
        data["max_tokens"] = data["max_completion_tokens"]
    payload = {**data, **extra, "raw": not chat}
    key, job, out = service.submit(payload, "run", "api")
    base = {
        "id": ("chatcmpl-" if chat else "cmpl-") + key,
        "created": int(time()),
        "model": job["model"]["id"],
    }
    kind = "chat.completion" if chat else "text_completion"
    parts = []
    res = web.StreamResponse(headers={"Content-Type": "text/event-stream"})

    def frame(piece=None, finish=None, usage=None):
        if chat:
            delta = (
                {"role": "assistant"} if piece is None else ({} if finish else {"content": piece})
            )
            choice = {"index": 0, "delta": delta, "finish_reason": finish}
        else:
            choice = {"index": 0, "text": piece or "", "finish_reason": finish}
        frame = dict(
            **base, object=kind + ".chunk" if chat else kind, choices=[] if usage else [choice]
        )
        if opts.get("include_usage"):
            frame["usage"] = usage
        return ("data: " + encode(frame) + "\n\n").encode()

    try:
        if stream:
            await res.prepare(request)
            if chat:
                await res.write(frame())
        while True:
            item = await out.get()
            if item["event"] == "text":
                if stream:
                    await res.write(frame(item["text"]))
                else:
                    parts.append(item["text"])
            elif item["event"] == "result":
                row = item["row"]
            elif item["event"] == "complete":
                if item["status"] != "done":
                    message = item.get("message", "Cancelled")
                    if not stream:
                        return failure(message, 422)
                    await res.write(
                        (
                            "data: "
                            + encode({"error": {"message": message}})
                            + "\n\ndata: [DONE]\n\n"
                        ).encode()
                    )
                    return res
                break
        usage = {
            "prompt_tokens": row["input_tokens"],
            "completion_tokens": row["tokens"],
            "total_tokens": row["tokens"] + row["input_tokens"],
        }
        if "reused_tokens" in row:
            usage["prompt_tokens_details"] = {"cached_tokens": row["reused_tokens"]}
        if stream:
            await res.write(frame("", row["finish"]))
            if opts.get("include_usage"):
                await res.write(frame(usage=usage))
            await res.write(b"data: [DONE]\n\n")
            return res
        choice = {"index": 0, "finish_reason": row["finish"]}
        if chat:
            choice["message"] = {"role": "assistant", "content": "".join(parts)}
        else:
            choice["text"] = "".join(parts)
        return web.json_response(dict(**base, object=kind, choices=[choice], usage=usage))
    except (asyncio.CancelledError, ConnectionError):
        service.cancel(key)
        raise


async def lifecycle(app):
    service = app[SERVICE]
    clock = asyncio.create_task(service.clock())
    yield
    clock.cancel()
    with suppress(asyncio.CancelledError):
        await clock
    await service.close()


def create_app(service):
    app = web.Application(middlewares=[local], client_max_size=512 * 1024)
    app[SERVICE] = service
    app.on_response_prepare.append(headers)
    app.cleanup_ctx.append(lifecycle)
    app.add_routes(
        [
            web.get("/", asset),
            web.get("/api/state", state),
            web.get("/api/history", history),
            web.get("/api/events", events),
            web.get("/api/requests/{key}", details),
            web.get("/api/studies/{key}", experiment),
            web.get("/api/export.{fmt:csv|json}", export),
            web.post("/api/{op:stop|release|rescan|warm}", action),
            web.post("/api/{kind:run|bench}", interactive),
            web.get("/v1/models", models),
            web.post("/v1/chat/completions", completion),
            web.post("/v1/completions", completion),
            web.get("/{asset}", asset),
        ]
    )
    return app


async def serve(args):
    import signal

    service = Runtime(args.data, args.models, args.idle)
    app = create_app(service)
    runner = web.AppRunner(app, access_log=None, shutdown_timeout=1.5, handler_cancellation=True)
    await runner.setup()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    try:
        try:
            await web.TCPSite(runner, "127.0.0.1", args.port).start()
        except OSError:
            if not args.fallback:
                raise
            await web.TCPSite(runner, "127.0.0.1", 0).start()
        url = f"http://127.0.0.1:{runner.addresses[0][1]}/"
        print(url, flush=True)
        if args.open:
            webbrowser.open(url)
        if args.parent:
            while not stop.is_set() and os.getppid() == args.parent:
                with suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(stop.wait(), 2)
        else:
            await stop.wait()
    finally:
        for client in list(service.clients):
            if not client.full():
                client.put_nowait(None)
        await runner.cleanup()
