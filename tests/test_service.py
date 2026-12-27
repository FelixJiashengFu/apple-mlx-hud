"""Early worker start, interface caching, the opening event and writes beside a reader."""

import asyncio
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

from mlx_hud.runtime import Runtime
from mlx_hud.server import create_app
from mlx_hud.storage import Store


class Pipe:
    closed = False

    def close(self):
        self.closed = True


class Process:
    def __init__(self):
        self.stdin = Pipe()
        self.returncode = None

    async def wait(self):
        self.returncode = 0


class ServiceTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.runtime = Runtime()
        self.runtime.models = {}
        self.client = TestClient(TestServer(create_app(self.runtime), host="127.0.0.1"))
        await self.client.start_server()
        self.started = []

    async def asyncTearDown(self):
        await self.client.close()

    async def spawn(self, *args, **kwargs):
        await asyncio.sleep(0.01)
        self.started.append(Process())
        return self.started[-1]

    async def test_interface_files_revalidate(self):
        for name in ("glass.js", "glass.css"):
            first = await self.client.get("/" + name)
            self.assertEqual((first.status, first.headers["Cache-Control"]), (200, "no-cache"))
            again = await self.client.get(
                "/" + name, headers={"If-None-Match": first.headers["ETag"]}
            )
            self.assertEqual(again.status, 304)
        self.assertEqual((await self.client.get("/api/state")).headers["Cache-Control"], "no-store")

    async def opening(self, query):
        async with self.client.get("/api/events" + query) as res:
            return json.loads((await res.content.readuntil(b"\n\n"))[6:])

    async def test_opening_event_can_carry_the_state(self):
        self.assertEqual(await self.opening(""), {"event": "ready"})
        ready = await self.opening("?view=mini")
        self.assertEqual((ready["event"], ready["view"]), ("ready", "mini"))
        state = await (await self.client.get("/api/state?view=mini")).json()
        self.assertEqual(ready["state"].keys(), state.keys())

    async def test_warm_starts_one_worker_without_a_job(self):
        with patch("asyncio.create_subprocess_exec", self.spawn):
            replies = await asyncio.gather(
                *(self.client.post("/api/warm", json={}) for _ in range(5))
            )
        self.assertEqual({r.status for r in replies}, {200})
        self.assertEqual(len(self.started), 1)
        self.assertIsNone(self.runtime.active)
        self.assertIsNone(self.runtime.resident)
        await self.client.post("/api/release", json={})
        self.assertTrue(self.started[0].stdin.closed)
        self.assertIsNone(self.runtime.worker)

    async def test_warm_leaves_a_running_request_alone(self):
        self.runtime.active = {"key": "busy"}
        try:
            with patch("asyncio.create_subprocess_exec", self.spawn):
                self.assertEqual((await self.client.post("/api/warm", json={})).status, 200)
            self.assertFalse(self.started)
        finally:
            self.runtime.active = None

    async def test_failed_reading_keeps_the_clock_running(self):
        service = Runtime()
        readings = [OSError("sensor"), {"cpu": 1}]

        def sample():
            value = readings.pop(0)
            if isinstance(value, Exception):
                raise value
            return value

        ticks = []

        async def nap(_):
            ticks.append(service.point)
            if len(ticks) == 2:
                raise asyncio.CancelledError

        with (
            patch.object(service.host, "sample", sample),
            patch("asyncio.sleep", nap),
            self.assertRaises(asyncio.CancelledError),
        ):
            await service.clock()
        self.assertEqual(ticks, [None, {"cpu": 1}])


class LedgerTest(unittest.TestCase):
    def test_save_beside_an_open_reader(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            row = {"id": "a", "created": 1}
            store.record(row)
            with closing(sqlite3.connect(store.path)) as reader:
                reader.execute("BEGIN")
                self.assertEqual(reader.execute("SELECT count(*) FROM runs").fetchone(), (1,))
                store.db.execute("PRAGMA busy_timeout=0")
                store.record({**row, "id": "b"})
                self.assertEqual(reader.execute("SELECT count(*) FROM runs").fetchone(), (1,))
            self.assertEqual(len(store.rows()), 2)
            store.close()
            self.assertEqual([p.name for p in store.path.parent.iterdir()], ["profiles.sqlite3"])

    def test_opens_when_another_process_blocks_the_switch(self):
        with tempfile.TemporaryDirectory() as folder:
            Store(folder).close()
            with closing(sqlite3.connect(folder + "/profiles.sqlite3")) as other:
                other.execute("PRAGMA journal_mode=DELETE")
                other.execute("BEGIN")
                other.execute("SELECT count(*) FROM runs").fetchone()
                connect = sqlite3.connect
                with patch("sqlite3.connect", lambda path: connect(path, timeout=0)):
                    store = Store(folder)
                self.assertEqual(store.rows(), [])
                store.close()


if __name__ == "__main__":
    unittest.main()
