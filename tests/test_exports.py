import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

from mlx_hud.runtime import Runtime
from mlx_hud.server import create_app
from mlx_hud.storage import Store, as_csv, encode, slim

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs/benchmarks"


class ExportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "private data · 历史"
        self.db = Store(self.path)
        self.addCleanup(self.db.close)

    def fixture(self, filename="prefix-repeated"):
        raw = json.loads((DATA / (filename + ".json")).read_text())
        for row in raw["runs"]:
            self.db.record(row)
        for study in raw["studies"]:
            self.db.study(study)
        return raw

    def compare(self, key=None):
        expected = self.db.export(key)
        actual = json.loads(b"".join(self.db.chunks("json", key)))
        self.assertEqual(expected.pop("format"), actual.pop("format"))
        self.assertLess(abs(expected.pop("exported") - actual.pop("exported")), 2)
        self.assertEqual(actual, expected)
        csv_actual = b"".join(self.db.chunks("csv", key)).decode("utf-8-sig")
        self.assertEqual(csv_actual, as_csv(self.db.rows(-1, False, key)))
        return csv_actual

    def test_empty_and_scoped(self):
        self.compare()
        items = self.fixture()
        self.fixture("m2")
        self.compare()
        self.compare(items["studies"][0]["id"])
        for study in self.db.studies(-1):
            self.compare(study["id"])

    def test_mixed_version_fields_no_csv_formulas(self):
        self.db.record(
            {"id": "old", "created": 5, "model": "  =1+2", "value": '中文, "a"\nb', "old_field": 14}
        )
        self.db.record(
            {"id": "new", "created": 8, "model": "@model", "new_field": 12, "stamps": [1.0]}
        )
        raw = self.compare()
        rows = list(csv.DictReader(io.StringIO(raw)))
        self.assertEqual(rows[0]["new_field"], "12")
        self.assertEqual(rows[1]["old_field"], "14")
        self.assertEqual(rows[1]["model"], "'  =1+2")
        self.assertEqual(rows[0]["model"], "'@model")
        self.assertEqual(rows[1]["value"], '中文, "a"\nb')
        self.assertNotIn("stamps", rows[0])
        self.assertEqual(self.db.get("new")["model"], "@model")

    def test_large_data_is_chunked_and_snapshot_is_stable(self):
        source = self.fixture()["runs"][0]
        with self.db.db:
            for i in range(500):
                row = dict(source, id=str(i), created=i)
                self.db.db.execute(
                    "INSERT INTO runs VALUES(?,?,?,?,?)",
                    (str(i), i, row["study_id"], encode(slim(row)), encode(row)),
                )
        sizes = [len(part) for part in self.db.chunks("json")]
        self.assertGreater(len(sizes), 5)
        self.assertLess(max(sizes), 80 * 1024)
        handle, length = self.db.snapshot_file("json")
        with handle:
            self.db.record({"id": "later", "created": 9})
            buf = handle.read()
            self.assertEqual(length, len(buf))
            self.assertEqual(len(json.loads(buf)["runs"]), 508)
            self.assertNotIn(b'"id":"later"', buf)
        self.assertTrue(handle.closed)
        self.assertEqual(len(self.db.rows(-1)), 509)

    def test_cli_csv(self):
        self.fixture()
        reply = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "mlx_hud",
                "export",
                "--data",
                self.path,
                "--format",
                "csv",
            ],
            cwd=ROOT,
            capture_output=True,
            check=True,
        )
        self.assertEqual(reply.stdout, b"".join(self.db.chunks("csv")))

    def test_all_replay_stamps_match_their_source(self):
        traces = json.loads((ROOT / "mlx_hud/web/demo-traces.json").read_text())
        self.assertEqual(len(traces), 48)
        expected = {}
        for file in ("prefix-repeated", "m2"):
            bundle = json.loads((DATA / (file + ".json")).read_text())
            expected.update({r["id"]: r["stamps"] for r in bundle["runs"]})
        self.assertEqual(traces, expected)


class DiskDownload(unittest.IsolatedAsyncioTestCase):
    async def test_content_length_bom_and_pair_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = Runtime(tmp)
            data = json.loads((DATA / "m2.json").read_text())
            for row in data["runs"]:
                svc.store.record(row)
            for item in data["studies"]:
                svc.store.study(item)
            item = data["studies"][0]
            key = item["id"]
            client = TestClient(TestServer(create_app(svc), host="127.0.0.1"))
            await client.start_server()
            try:
                for kind in ["csv", "json"]:
                    reply = await client.get("/api/export." + kind + "?study=" + key)
                    buf = await reply.read()
                    self.assertEqual(len(buf), reply.content_length)
                    self.assertIn(key, reply.headers["Content-Disposition"])
                    if kind == "csv":
                        self.assertTrue(buf.startswith(bytes([239, 187, 191])))
                        self.assertEqual(
                            len(list(csv.DictReader(io.StringIO(buf.decode("utf-8-sig"))))),
                            2 * len(item["pairs"]),
                        )
                    else:
                        payload = json.loads(buf)
                        self.assertEqual(payload["studies"], [item])
                        self.assertEqual(len(payload["runs"]), 2 * len(item["pairs"]))
            finally:
                await client.close()
