import csv
import json
import math
import tempfile
import unittest
from pathlib import Path
from statistics import median
from types import SimpleNamespace
from unittest.mock import patch

from mlx_hud.catalog import describe, discover, public_catalog
from mlx_hud.engine import make_ids
from mlx_hud.host import Monitor, difference
from mlx_hud.jobs import Invalid, schedule, settings, validate
from mlx_hud.metrics import DraftMeter, pair_result, study_result, timing
from mlx_hud.storage import Store, as_csv

ROOT = Path(__file__).resolve().parents[1]
MODELS = {
    "big": {"id": "big", "vocab": 100, "size": 300, "context": 2048, "path": "/private/big"},
    "little": {
        "id": "little",
        "vocab": 100,
        "size": 100,
        "context": 2048,
        "path": "/private/little",
    },
}


class Boundaries(unittest.TestCase):
    def test_protocol(self):
        base = {
            "task": "json",
            "model": "big",
            "mode": "draft",
            "draft": "little",
            "temperature": 0.9,
            "pairs": 3,
        }
        job = validate(base, MODELS, "bench")
        self.assertEqual(job["temperature"], 0)
        self.assertEqual(settings(job, "A")["mode"], "native")
        self.assertIsNone(settings(job, "A")["draft"])
        self.assertEqual(settings(job, "B")["draft"], "little")
        self.assertEqual(
            list(schedule(3)),
            [(0, "A"), (0, "B"), (1, "A"), (1, "B"), (2, "B"), (2, "A"), (3, "A"), (3, "B")],
        )
        self.assertEqual(list(schedule(0)), [(0, "")])

    def test_only_one_changed_factor(self):
        with self.assertRaises(Invalid):
            validate(
                {"model": "big", "task": "lookup", "mode": "kv", "chunk": 1024}, MODELS, "bench"
            )

    def test_invalid_input(self):
        for opts in [
            {"prompt": ""},
            {"model": "/tmp/unknown"},
            {"messages": []},
            {"messages": [{"role": "user", "content": []}]},
            {"prompt": "x" * 65537},
            {"mode": "draft", "draft": "big"},
            {"mode": "draft", "draft": "bad"},
            {"max_tokens": 0},
            {"max_tokens": 4097},
            {"max_tokens": True},
            {"max_tokens": 2.5},
            {"temperature": float("nan")},
            {"top_p": 0},
            {"chunk": 6},
            {"mode": "kv", "kv_bits": 2},
            {"mode": "prefill"},
        ]:
            with self.subTest(case=list(opts)), self.assertRaises(Invalid):
                validate({"model": "big", "prompt": "test", **opts}, MODELS)

    def test_context_limit_and_no_template(self):
        tok = SimpleNamespace(encode=lambda t: list(range(len(t))))
        job = validate({"model": "big", "prompt": "xy", "max_tokens": 2046}, MODELS)
        self.assertEqual(make_ids(tok, job), [0, 1])
        job["limit"] = 2047
        with self.assertRaises(Invalid):
            make_ids(tok, job)
        job["limit"] = 512
        job["messages"] *= 2
        with self.assertRaises(Invalid):
            make_ids(tok, job)

    def test_catalog_no_paths_and_missing_shards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tokenizer.json").write_text("{}")
            (root / "config.json").write_text(
                '{"model_type":"qwen3","quantization":{"bits":"not-a-number"}}'
            )
            (root / "model.safetensors").write_bytes(b"1")
            self.assertIsNone(describe(root)["bits"])
            (root / "model.safetensors.index.json").write_text(
                '{"weight_map":{"layer":"missing.safetensors"}}'
            )
            self.assertIsNone(describe(root))
        for m in public_catalog(MODELS):
            self.assertNotIn("path", m)

    def test_saved_model_locations(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            weights = folder / "imported-model"
            weights.mkdir()
            (weights / "model.safetensors").write_bytes(b"x")
            (weights / "config.json").write_text('{"model_type":"qwen3"}')
            (weights / "tokenizer.json").write_text("{}")
            (folder / "model-folders.json").write_text(
                json.dumps([str(weights), "relative", None, str(weights)])
            )
            with patch("mlx_hud.catalog.Path.home", return_value=folder):
                models = discover(folder=folder)
                self.assertIn("imported-model", models)
                self.assertNotIn("imported-model-2", models)
                self.assertEqual(models["imported-model"]["path"], str(weights.resolve()))

    def test_host_counter_fallback(self):
        self.assertEqual(difference(1, 2, 0.5), 1.0)
        for args in [(None, 5, 1), (1, None, 1), (1, 1, 1), (5, 3, 1), (1, 1000, 0.5), (1, 2, 0)]:
            self.assertIsNone(difference(*args))
        with patch("mlx_hud.host.psutil.swap_memory", side_effect=OSError):
            self.assertIsNone(Monitor().sample()["swap"])


class Metrics(unittest.TestCase):
    def test_token_timing(self):
        self.assertIsNone(timing([], 65)["ttft_ms"])
        self.assertIsNone(timing([25], 27)["decode_tps"])
        self.assertIsNone(timing([25, 25.02, 25.03], 27, True)["decode_tps"])
        t = timing([100, 110, 120, 160], 170)
        self.assertEqual(t["decode_tps"], 50)
        self.assertEqual(t["gap_p95_ms"], 40)
        self.assertEqual(t["effective_tps"], 23.529)
        self.assertEqual(t["ttft_ms"], 100)

    def test_verified_drafts(self):
        m = DraftMeter(lambda s: s)
        verify = lambda n: m(SimpleNamespace(ndim=2, shape=(n, 100)))
        for n in [1, 1, 1, 4]:
            verify(n)
        m.observe(True)
        m.observe(False)
        for n in [1, 1, 3]:
            verify(n)
        m.observe(True)
        self.assertEqual(m.proposed, 5)
        self.assertEqual(m.export()["acceptance"], 0.4)
        self.assertEqual(m.rounds, [[0, 3, 1], [2, 2, 1]])

    def test_missing_or_unexpected_candidate_counts_are_unknown(self):
        for rows in ([], [1], [1, 1, 2], [4]):
            m = DraftMeter(lambda x: x)
            for n in rows:
                m(SimpleNamespace(ndim=2, shape=(n, 100)))
            m.observe(True)
            self.assertIsNone(m.export()["acceptance"])
            self.assertIsNone(m.proposed)
        m = DraftMeter(lambda x: x)
        for n in [1, 2]:
            m(SimpleNamespace(ndim=2, shape=(n, 100)))
        m.observe(False)
        self.assertEqual(m.export()["acceptance"], 0)

    def test_quality_gates(self):
        a = {"duration_ms": 20, "ttft_ms": 2, "check": True, "finish": "stop"}
        b = dict(a, duration_ms=15, ttft_ms=4)
        pair = pair_result(a, b, "ok", "ok")
        stats = study_result([pair] * 3)
        self.assertEqual(stats["verdict"], "faster")
        self.assertEqual(stats["total_saved_ms"], 15)
        self.assertEqual(stats["ttft_saved_ms"], -6)
        self.assertEqual(stats["decode_saved_ms"], 21)
        self.assertEqual(study_result([pair])["verdict"], "verify")
        self.assertEqual(study_result([]), {})
        self.assertEqual(pair_result(a, b, "ok", "ok ")["first_diff"], 2)
        for option, answer, expected in [
            ({"check": False}, "ok", "changed"),
            ({"check": None}, "ok", "verify"),
            ({"finish": "length"}, "ok", "verify"),
            ({}, "OK", "changed"),
        ]:
            pair = pair_result(a, {**b, **option}, "ok", answer)
            self.assertEqual(study_result([pair] * 3)["verdict"], expected)

    def test_csv_and_storage(self):
        r = {
            "id": "abc",
            "created": 1.0,
            "model": "=1+1",
            "stamps": [20, 40],
            "verification": [[0, 2, 1]],
            "samples": [],
        }
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            store.record(r)
            store.close()
            store = Store(folder)
            self.assertEqual(store.get(r["id"]), r)
            self.assertEqual(len(store.rows()), 1)
            self.assertNotIn("stamps", store.rows()[0])
            self.assertNotIn("verification", store.rows()[0])
            self.assertIn("'=1+1", as_csv(store.rows()))
            self.assertEqual(store.export()["runs"][0], r)
            store.close()


class RecordedEvidence(unittest.TestCase):
    def test_recompute_m2_trials(self):
        path = ROOT / "docs/benchmarks"
        data = json.loads((path / "m2.json").read_text())
        rows = {r["id"]: r for r in data["runs"]}
        self.assertEqual(len(rows), 40)
        self.assertEqual(
            data["studies"], json.loads((ROOT / "mlx_hud/web/demo.json").read_text())["studies"]
        )
        with (path / "m2.csv").open() as h:
            csv_rows = list(csv.DictReader(h))
        self.assertEqual({r["id"] for r in csv_rows}, set(rows))
        for r in rows.values():
            self.assertFalse({"prompt", "messages", "text", "expected", "answer"} & set(r))
            self.assertEqual(len(r["stamps"]), r["tokens"])
            self.assertEqual(sorted(r["stamps"]), r["stamps"])
            self.assertEqual(r["samples"][-1][0], r["tokens"])
            self.assertGreaterEqual(r["duration_ms"] + 0.001, r["stamps"][-1])
            self.assertAlmostEqual(r["ttft_ms"], r["stamps"][0], delta=0.001)
            self.assertAlmostEqual(
                r["decode_tps"],
                (r["tokens"] - 1) * 1000 / (r["stamps"][-1] - r["stamps"][0]),
                delta=0.001,
            )
            if r["mode"] == "draft":
                self.assertEqual(sum(p[1] for p in r["verification"]), r["proposed"])
                self.assertEqual(sum(p[2] for p in r["verification"]), r["accepted"])
                self.assertTrue(all(0 <= k <= n <= r["draft_n"] for _, n, k in r["verification"]))
            else:
                self.assertIsNone(r.get("proposed"))
        paired = set()
        for study in data["studies"]:
            pairs = study["pairs"]
            self.assertEqual(study_result(pairs), study["stats"])
            ratios = []
            for idx, p in enumerate(pairs, 1):
                a, b = [rows[p[k]["id"]] for k in ("a", "b")]
                self.assertEqual((a["side"], b["side"]), ("A", "B"))
                self.assertEqual(a["pair"], idx)
                self.assertEqual(b["pair"], idx)
                self.assertEqual(a["created"] < b["created"], idx % 2 == 1)
                self.assertEqual(a["study_id"], study["id"])
                self.assertEqual(b["study_id"], study["id"])
                self.assertEqual(a["input_tokens"], b["input_tokens"])
                self.assertFalse(a["warmup"] or b["warmup"])
                paired.update((a["id"], b["id"]))
                ratios.append(a["duration_ms"] / b["duration_ms"])
                self.assertTrue(math.isclose(ratios[-1], p["speedup"], abs_tol=1e-5))
            self.assertAlmostEqual(median(ratios), study["stats"]["speedup"], delta=0.001)
        self.assertEqual(paired, set(rows))
