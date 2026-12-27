import asyncio
import json
import unittest
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

from mlx_hud.runtime import Busy, Runtime
from mlx_hud.server import create_app


class ServiceTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.runtime = Runtime()
        self.runtime.models = {
            "local": {
                "id": "local",
                "path": "/private/local",
                "vocab": 20,
                "size": 1,
                "context": 75,
            }
        }
        self.client = TestClient(TestServer(create_app(self.runtime), host="127.0.0.1"))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    async def test_basic(self):
        page = await self.client.get("/")
        self.assertEqual(page.status, 200)
        self.assertIn("MLX HUD", await page.text())
        self.assertIn("frame-ancestors 'none'", page.headers["Content-Security-Policy"])
        listing = await self.client.get("/v1/models")
        self.assertEqual((await listing.json())["data"][0]["id"], "local")
        state = await self.client.get("/api/state")
        self.assertNotIn("/private/local", await state.text())
        self.assertEqual((await self.client.get("/api/requests/missing")).status, 404)
        self.assertEqual((await self.client.get("/api/export.csv?study=missing")).status, 404)

    async def test_reject_invalid_submissions(self):
        url = "/v1/chat/completions"
        for data in [
            {},
            {"messages": []},
            {"messages": [None]},
            {"messages": [{"role": "user", "content": "ok"}], "n": 2},
            {"model": "bad", "messages": []},
        ]:
            self.assertEqual((await self.client.post(url, json=data)).status, 400)
        self.assertEqual((await self.client.post("/api/stop", json={"key": "old"})).status, 409)
        self.assertEqual((await self.client.post("/api/release", json={})).status, 200)
        self.assertEqual((await self.client.post("/api/run", data="not JSON")).status, 415)
        self.assertIsNone(self.runtime.worker)

    async def test_unsupported_origins(self):
        res = await self.client.post(
            "/api/rescan", json={}, headers={"Origin": "https://example.org"}
        )
        self.assertEqual(res.status, 403)
        self.assertNotIn("Access-Control-Allow-Origin", res.headers)

    async def test_single_worker(self):
        self.runtime.active = {"key": "busy"}
        try:
            with self.assertRaises(Busy):
                self.runtime.submit({}, "run", "ui")
            self.assertEqual((await self.client.post("/api/release", json={})).status, 409)
            self.assertFalse(self.runtime.cancel("stale"))
        finally:
            self.runtime.active = None

    async def test_answer_stream_does_not_enter_log(self):
        test_row = {
            "id": "record1",
            "created": 1,
            "model": "local",
            "status": "done",
            "tokens": 2,
            "input_tokens": 5,
            "finish": "stop",
            "stamps": [10, 20],
            "samples": [],
        }

        async def fake_pump(job, out):
            out.put_nowait({"event": "text", "text": "strictly private"})
            out.put_nowait({"event": "result", "row": test_row})
            out.put_nowait({"event": "complete", "status": "done"})
            self.runtime.active = None

        with patch.object(self.runtime, "_pump", side_effect=fake_pump):
            body = {"model": "local", "messages": [{"role": "user", "content": "private input"}]}
            chat = await self.client.post("/v1/chat/completions", json=body)
            reply = await chat.json()
            self.assertEqual(reply["choices"][0]["message"]["content"], "strictly private")
            self.assertEqual(reply["usage"]["total_tokens"], 7)
            stream = await self.client.post(
                "/v1/chat/completions",
                json={**body, "stream": True, "stream_options": {"include_usage": True}},
            )
            events = [
                line[6:] for line in (await stream.text()).splitlines() if line.startswith("data: ")
            ]
            self.assertEqual(events[-1], "[DONE]")
            self.assertEqual(json.loads(events[-2])["usage"]["completion_tokens"], 2)
            self.assertEqual(json.loads(events[-3])["choices"][0]["finish_reason"], "stop")
            self.assertIn("strictly private", events[1])
            raw = await self.client.post("/v1/completions", json={"prompt": "private input"})
            self.assertEqual((await raw.json())["choices"][0]["text"], "strictly private")
        self.runtime.store.record(test_row)
        for path in ["/api/state", "/api/export.json", "/api/export.csv", "/api/requests/record1"]:
            self.assertNotIn("private input", await (await self.client.get(path)).text())
            self.assertNotIn("strictly private", await (await self.client.get(path)).text())

    async def test_ledger_listener_gets_only_measurements(self):
        async def events():
            yield {"event": "phase", "phase": "preparing"}
            yield {"event": "start", "row": {"id": "local", "created": 1, "model": "local"}}
            yield {"event": "text", "text": "private answer"}
            yield {
                "event": "sample",
                "sample": [2, 100, 12, 45, 120],
                "stamps": [50, 75],
                "prefill_tps": 55,
                "accepted": None,
                "proposed": None,
                "single_burst": False,
            }
            yield {"event": "complete", "status": "done"}

        class Sink:
            def write(self, _):
                pass

            async def drain(self):
                pass

        class Worker:
            returncode = None
            stdin = Sink()
            data = events()

            @property
            def stdout(self):
                return self

            async def readline(self):
                return json.dumps(await anext(self.data))

        self.runtime.worker = Worker()
        listener = asyncio.Queue()
        self.runtime.clients.add(listener)
        _, _, out = self.runtime.submit({"prompt": "private input"}, "run", "ui")
        await self.runtime.task
        self.runtime.worker = None
        self.assertEqual((await out.get())["text"], "private answer")
        packets = [listener.get_nowait() for _ in range(listener.qsize())]
        self.runtime.clients.discard(listener)
        self.assertNotIn(b"private", b"".join(packets))
        samples = [json.loads(b[6:]) for b in packets if b'"sample"' in b]
        self.assertEqual(samples[0]["values"]["decode_tps"], 40)
        self.assertEqual(samples[0]["values"]["kv_bytes"], 45)
