import json
import random
import unittest
from pathlib import Path

from mlx_hud.jobs import Invalid, settings, validate
from mlx_hud.metrics import accumulate_gaps, study_result, timing
from mlx_hud.prefix import PrefixSlot, common_prefix
from mlx_hud.storage import Store


class KV:
    def __init__(self, n=65):
        self.offset = n

    def trim(self, n):
        self.offset -= n
        return n


class Unsupported(KV):
    pass


class PrefixTest(unittest.TestCase):
    def setUp(self):
        self.slot = PrefixSlot(KV, budget=1000)
        self.ids = list(range(50))
        self.layers = [KV(), KV()]
        self.scope = ("ui", "abc")

    def save(self):
        return self.slot.store(self.scope, self.ids, self.layers, 998)

    def test_prefix_matching(self):
        self.assertEqual(common_prefix(self.ids, self.ids), 49)
        self.assertEqual(common_prefix(self.ids, self.ids + [1]), 50)
        self.assertEqual(common_prefix(self.ids, self.ids[:21]), 20)
        self.assertEqual(common_prefix(self.ids, []), 0)
        self.assertEqual(common_prefix(self.ids, [20] + self.ids[1:]), 0)
        self.assertEqual(common_prefix(self.ids, self.ids[:25] + [1, 28]), 25)

    def test_single_use_trim(self):
        self.assertEqual(self.save(), "ready")
        self.assertEqual(self.slot.info(), {"prefix_tokens": 50, "prefix_bytes": 998})
        self.assertTrue(all(c.offset == 50 for c in self.layers))
        layers, n = self.slot.take(self.scope, self.ids[:30] + [3, 4])
        self.assertEqual(n, 30)
        self.assertIs(layers, self.layers)
        self.assertTrue(all(c.offset == 30 for c in layers))
        self.assertEqual(self.slot.take(self.scope, self.ids), (None, 0))
        self.assertFalse(self.slot.info())

    def test_different_scopes_cannot_hit(self):
        for scope in [("ui", "abc2"), ("api", "abc")]:
            self.save()
            self.assertEqual(self.slot.take(scope, self.ids), (None, 0))
            self.assertFalse(self.slot.info())

    def test_never_reuse_a_short_match(self):
        self.save()
        self.assertEqual(self.slot.take(self.scope, self.ids[:6] + [3, 4]), (None, 0))
        self.assertEqual(self.slot.store(self.scope, [1], self.layers, 1), "short")
        self.assertEqual(self.slot.info(), {})

    def test_reject_unknown_or_inconsistent_layers(self):
        self.assertEqual(
            self.slot.store(self.scope, self.ids, [Unsupported()] * 2, 100), "unsupported"
        )
        self.assertEqual(self.slot.store(self.scope, self.ids, [KV(51), KV(49)], 100), "offset")
        self.assertEqual(self.slot.store(self.scope, self.ids, [KV(49)], 100), "offset")
        self.assertFalse(self.slot.info())

    def test_budget_and_invalidation(self):
        self.save()
        self.assertEqual(self.slot.store(self.scope, self.ids, self.layers, 1001), "budget")
        self.assertFalse(self.slot.info())
        self.save()
        self.slot.clear()
        self.assertEqual(self.slot.take(self.scope, self.ids), (None, 0))

    def test_mode_and_scope(self):
        models = {"target": {"id": "target", "size": 1}}
        data = {"model": "target", "prompt": "Example text", "mode": "reuse"}
        with self.assertRaises(Invalid):
            validate(data, models, "run", "api")
        ui = validate(dict(data, cache_scope="only-in-memory"), models, "run", "ui")
        self.assertNotIn("only-in-memory", json.dumps(settings(ui, "")))
        self.assertNotIn("Example text", json.dumps(settings(ui, "")))
        bench = validate(data, models, "bench", "cli")
        self.assertEqual(settings(bench, "A")["mode"], "native")
        self.assertEqual(settings(bench, "B")["mode"], "reuse")
        native = validate(dict(data, mode="native", cache_scope="unused"), models)
        self.assertIsNone(native["cache_scope"])


class TelemetryTest(unittest.TestCase):
    def test_live_and_final_are_identical(self):
        rng = random.Random(20261227)
        s = []
        ordered = []
        for i in range(1024):
            t = s[-1] if s else 0
            packet = []
            for _ in range(4):
                t += rng.choice((0, 0.02, 13.4, 61, 33.3, 151.97))
                packet.append(t)
            accumulate_gaps(ordered, s[-1] if s else None, packet)
            s.extend(packet)
            self.assertEqual(timing(s, t, ordered=ordered), timing(s, t))

    def test_consistent_previous_reference(self):
        db = Store()
        self.addCleanup(db.close)
        ref = {
            "id": "m",
            "created": 99,
            "status": "done",
            "task": "lookup",
            "tokens": 22,
            "mode": "reuse",
            "reused_tokens": 98,
            "duration_ms": 99,
            "model": "q",
        }
        for i in range(15):
            db.record({**ref, "created": i, "id": str(i), "duration_ms": i, "stamps": [0.1, 0.3]})
        db.record({**ref, "created": 95, "id": "cold", "reused_tokens": 0})
        db.record({**ref, "created": 96, "id": "cancel", "status": "cancelled"})
        self.assertEqual(db.baseline(ref), list(range(14, 4, -1)))
        self.assertEqual(db.baseline({**ref, "task": "custom"}), [])
        self.assertEqual(db.baseline({**ref, "tokens": 20}), [])
        self.assertNotIn("stamps", db.table_rows(3)[0])
        self.assertEqual(db.table_rows(1)[0]["reused_tokens"], 98)

    def test_recorded_cache_savings(self):
        root = Path(__file__).resolve().parents[1] / "docs" / "benchmarks"
        full = json.loads((root / "prefix-repeated.json").read_text())
        study = full["studies"][0]
        sample = json.loads((root.parents[1] / "mlx_hud/web/demo-prefix.json").read_text())
        self.assertEqual(sample["studies"], full["studies"])
        self.assertEqual(study_result(study["pairs"]), study["stats"])
        self.assertEqual(len(full["runs"]), 8)
        self.assertTrue(all(r["check"] for r in full["runs"]))
        for row in full["runs"]:
            self.assertEqual(row["reused_tokens"], 1444 if row["side"] == "B" else 0)
            self.assertEqual(row["computed_tokens"] + row["reused_tokens"], row["input_tokens"])
        data = json.loads((root / "prefix-changed.json").read_text())
        self.assertEqual(len(data["pairs"]), 4)
        for pair in data["pairs"]:
            self.assertTrue(pair["same"])
            self.assertTrue(pair["fresh"]["check"] and pair["reuse"]["check"])
            self.assertEqual(pair["fresh"]["reused_tokens"], 0)
            self.assertTrue(0 < pair["reuse"]["reused_tokens"] < pair["reuse"]["input_tokens"] - 1)
            self.assertAlmostEqual(
                pair["speedup"],
                pair["fresh"]["duration_ms"] / pair["reuse"]["duration_ms"],
                places=3,
            )
        for package in [data, full]:
            for key in ['"prompt":', '"text":', '"cache_scope":', '"messages":', '"expected":']:
                self.assertNotIn(key, json.dumps(package))
