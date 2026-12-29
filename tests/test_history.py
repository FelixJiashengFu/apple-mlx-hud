import csv
import io
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

from mlx_hud.history import HistoryQuery, distribution
from mlx_hud.runtime import Runtime
from mlx_hud.server import create_app
from mlx_hud.storage import Store, encode, slim


def fixture(i, **overrides):
    return {
        "id": f"run-{i:04d}",
        "created": i,
        "model": "Qwen4" if i % 2 else "Qwen0.6",
        "source": "api",
        "status": "done",
        "mode": "native",
        "task": "correction",
        "duration_ms": float(i),
        "gap_max_ms": i / 10,
        "ttft_ms": i / 2,
        "stamps": [1, 2],
        "samples": [],
        "verification": [],
        **overrides,
    }


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.addCleanup(self.store.close)

    def read(self, **opts):
        return self.store.history(HistoryQuery.parse(opts))

    def test_full_history_search_stable_pages_and_sql_literals(self):
        for i in range(600):
            self.store.record(fixture(i, created=90))
        self.assertEqual(self.read(q="RUN-0000")["total"], 1)
        self.assertEqual(self.read(q="%")["total"], 0)
        self.assertEqual(self.read(q="拼写")["total"], 600)
        self.assertEqual(self.read(q="spelling", model="Qwen4")["total"], 300)
        self.assertEqual(self.read(filter="api", since="91")["total"], 0)
        first, second = self.read(), self.read(page="1")
        self.assertEqual(first["models"], ["Qwen0.6", "Qwen4"])
        self.assertEqual((first["total"], len(first["rows"])), (600, 15))
        self.assertEqual(first["rows"][0]["id"], "run-0599")
        self.assertEqual(second["rows"][0]["id"], "run-0584")
        self.assertEqual(self.read(page="10000")["page"], 39)
        self.assertFalse({"samples", "stamps", "verification"} & first["rows"][0].keys())

    def test_exact_distribution_excludes_missing_and_cancelled(self):
        for i in range(1, 21):
            self.store.record(fixture(i))
        self.store.record(fixture(21, status="cancelled"))
        self.store.record(fixture(22, duration_ms=None, finish="length", check=False))
        stats = self.read(sort="low")["distribution"]
        self.assertEqual((stats["n"], stats["median"], stats["p95"]), (20, 10.5, 19))
        self.assertEqual(sum(stats["counts"]), 20)
        self.assertEqual(self.read(filter="fail")["total"], 1)
        self.assertEqual(self.read(filter="clip")["total"], 1)
        self.assertEqual(self.read(filter="cancelled")["distribution"], {"n": 0})
        self.assertEqual(self.read(metric="decode_tps")["distribution"], {"n": 0})
        for order in ("low", "high"):
            self.assertEqual(self.read(page="1", sort=order)["rows"][-1]["id"], "run-0022")
        self.assertEqual(self.read(metric="gap_max_ms", sort="high")["rows"][0]["gap_max_ms"], 2.2)
        self.assertEqual(self.read(sort="low")["rows"][0]["duration_ms"], 1)

    def test_histogram_edges_match_every_drilldown_and_csv(self):
        for i in range(42):
            self.store.record(fixture(i, duration_ms=i // 2))
        stats = self.read()["distribution"]
        ids = []
        for i, count in enumerate(stats["counts"]):
            opts = {
                "lo": str(stats["edges"][i]),
                "hi": str(stats["edges"][i + 1]),
                "inclusive": str(int(i == len(stats["counts"]) - 1)),
            }
            response = self.read(**opts)
            self.assertEqual(response["total"], count)
            self.assertEqual(response["distribution"], stats)
            data = b"".join(self.store.chunks("csv", history=HistoryQuery.parse(opts)))
            rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
            self.assertEqual([r["id"] for r in rows], [r["id"] for r in response["rows"]])
            ids.extend(r["id"] for r in rows)
        self.assertEqual(len(set(ids)), 42)
        self.assertEqual(len(ids), 42)
        self.assertEqual(distribution([0, 0])["counts"], [2])
        self.assertEqual(distribution([0])["edges"], [0, 0])
        self.assertEqual(distribution([]), {"n": 0})

    def test_upgrade_and_cli_append_do_not_rewrite_rows_or_stale_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "profiles.sqlite3"
            row = fixture(1)
            with closing(sqlite3.connect(db)) as old, old:
                old.execute(
                    "CREATE TABLE runs(id TEXT PRIMARY KEY,created REAL,study_id TEXT,summary TEXT,body TEXT)"
                )
                old.execute(
                    "INSERT INTO runs VALUES (?,?,?,?,?)",
                    (row["id"], row["created"], None, encode(slim(row)), encode(row)),
                )
            with closing(Store(folder)) as one, closing(Store(folder)) as two:
                q = HistoryQuery()
                self.assertEqual(one.history(q)["distribution"]["n"], 1)
                two.record(fixture(2))
                self.assertEqual(one.history(q)["distribution"]["n"], 2)
                self.assertEqual(one.get(row["id"]), row)
                with one.reader() as snapshot:
                    self.assertEqual(q.overview(snapshot)["total"], 2)
                    two.record(fixture(3))
                    self.assertEqual(q.overview(snapshot)["total"], 2)
                self.assertEqual(one.history(q)["total"], 3)

    def test_cli_uses_the_same_ranges_and_all_csv_pages(self):
        with tempfile.TemporaryDirectory() as folder:
            with closing(Store(folder)) as store:
                for i in range(40):
                    store.record(fixture(i))
            cmd = [
                sys.executable,
                "-B",
                "-m",
                "mlx_hud",
                "history",
                "--data",
                folder,
                "--search",
                "纠错",
                "--metric",
                "ttft_ms",
                "--sort",
                "high",
                "--lo",
                "1",
                "--hi",
                "11",
                "--inclusive",
            ]
            root = Path(__file__).resolve().parents[1]
            page = json.loads(subprocess.check_output([*cmd, "--page", "1"], cwd=root))
            rows = subprocess.check_output([*cmd, "--csv"], cwd=root).decode("utf-8-sig")
            self.assertEqual((page["total"], len(page["rows"])), (21, 6))
            parsed = list(csv.DictReader(io.StringIO(rows)))
            self.assertEqual(len(parsed), 21)
            self.assertEqual([r["id"] for r in parsed[15:]], [r["id"] for r in page["rows"]])


class HistoryHTTPTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runtime = Runtime(tmp.name)
        self.client = TestClient(TestServer(create_app(runtime), host="127.0.0.1"))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        for i in range(34):
            runtime.store.record(fixture(i, model="=test", check=i % 2 == 0))

    async def test_small_state_and_filtered_csv_all_pages(self):
        state = await (await self.client.get("/api/state?view=ledger")).json()
        self.assertEqual(state["runs"], [])
        self.assertIsNone(state["last"])
        params = {"filter": "fail", "sort": "low", "page": "1", "metric": "ttft_ms"}
        res = await self.client.get("/api/history", params=params)
        self.assertEqual(res.headers["Cache-Control"], "no-store")
        data = await res.json()
        self.assertEqual((data["metric"], data["unit"], data["sort"]), ("ttft_ms", "ms", "low"))
        self.assertEqual((data["total"], len(data["rows"])), (17, 2))
        csv_res = await self.client.get("/api/export.csv", params=params)
        body = await csv_res.read()
        self.assertEqual(len(body), int(csv_res.headers["Content-Length"]))
        rows = list(csv.DictReader(io.StringIO(body.decode("utf-8-sig"))))
        self.assertEqual(len(rows), 17)
        self.assertEqual(rows[0]["model"], "'=test")
        self.assertEqual(rows[-1]["id"], data["rows"][-1]["id"])
        self.assertNotIn("stamps", rows[0])
        self.assertNotIn("stamps", json.dumps(data))

    async def test_invalid_filters_never_silently_export_all(self):
        for params in [
            {"metric": "unknown"},
            {"sort": "other"},
            {"filter": "unknown"},
            {"page": "-1"},
            {"q": "x" * 257},
            {"since": "nan"},
            {"lo": "0"},
            {"hi": "inf", "lo": "0"},
            {"lo": "3", "hi": "1"},
            {"earlier": "4"},
        ]:
            for path in ("/api/history", "/api/export.csv"):
                response = await self.client.get(path, params=params)
                self.assertEqual(response.status, 400, (path, params))
        for path in ("/api/export.json?filter=fail", "/api/export.csv?study=abc&filter=fail"):
            self.assertEqual((await self.client.get(path)).status, 400)


if __name__ == "__main__":
    unittest.main()
