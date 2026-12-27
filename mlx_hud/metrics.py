"""Pure calculations shared by interactive, API and CLI measurements."""

import itertools
from bisect import insort
from math import ceil
from statistics import median


def rounded(v):
    return round(v, 3) if v is not None else None


def accumulate_gaps(ordered, previous, incoming):
    """Preserve exact nearest-rank statistics without re-sorting the trace each tick."""
    for timestamp in incoming:
        if previous is not None:
            insort(ordered, timestamp - previous)
        previous = timestamp


def timing(stamps, elapsed_ms, single_burst=False, *, ordered=None):
    """MLX step times in ms, including EOS when emitted. One formula, live and final."""
    if ordered is None:
        ordered = sorted(b - a for a, b in itertools.pairwise(stamps))
    count = len(ordered)
    span = stamps[-1] - stamps[0] if count else 0
    rate = count * 1000 / span if span > 0 and not single_burst else None
    return {
        "tokens": len(stamps),
        "ttft_ms": rounded(stamps[0]) if stamps else None,
        "duration_ms": rounded(elapsed_ms),
        "decode_tps": rounded(rate),
        "gap_p95_ms": rounded(ordered[ceil(0.95 * count) - 1]) if count else None,
        "gap_max_ms": rounded(ordered[-1]) if count else None,
        "effective_tps": rounded(len(stamps) * 1000 / elapsed_ms) if elapsed_ms > 0 else None,
    }


class DraftMeter:
    """Observe the sampling shapes of MLX-LM 0.32.2, with no logit processors.

    Each candidate comes from a single-row sampler call. Target verification
    consumes exactly candidate_count + 1 rows. Check both independently. If the
    contract changes, still report from_draft but suppress the denominator.
    """

    def __init__(self, sampler):
        self.sampler = sampler
        self.pending = self.accepted = self.emitted = self.verified = 0
        self.valid = True
        self.rounds = []

    def __call__(self, scores):
        rows = scores.shape[0] if scores.ndim == 2 else 0
        if rows == 1:
            self.pending += 1
        elif rows > 1 and rows == self.pending + 1:
            if self.rounds:
                offset, _, used = self.rounds[-1]
                if self.emitted - offset != used + 1:
                    self.valid = False
            self.verified += self.pending
            self.rounds.append([self.emitted, self.pending, 0])
            self.pending = 0
        else:
            self.valid = False
        return self.sampler(scores)

    def observe(self, from_draft):
        self.emitted += 1
        if from_draft:
            self.accepted += 1
            if not self.rounds:
                self.valid = False
            else:
                self.rounds[-1][2] += 1
                if self.rounds[-1][2] > self.rounds[-1][1]:
                    self.valid = False

    @property
    def proposed(self):
        return self.verified if self.valid and not self.pending and self.rounds else None

    def export(self):
        proposed = self.proposed
        return {
            "proposed": proposed,
            "accepted": self.accepted,
            "acceptance": round(self.accepted / proposed, 5) if proposed else None,
            "verification": self.rounds if proposed else [],
        }


def pair_result(a, b, text_a, text_b):
    same = text_a == text_b
    first_diff = None
    if not same:
        first_diff = next(
            (i for i, (x, y) in enumerate(zip(text_a, text_b, strict=False)) if x != y),
            min(len(text_a), len(text_b)),
        )
    keep = (
        "id",
        "duration_ms",
        "ttft_ms",
        "decode_tps",
        "kv_bytes",
        "peak_bytes",
        "tokens",
        "accepted",
        "proposed",
        "check",
        "finish",
        "gap_p95_ms",
        "gpu_j",
        "input_tokens",
    )
    if "reused_tokens" in b:
        keep += ("reused_tokens", "computed_tokens")
    return {
        "a": {k: a.get(k) for k in keep},
        "b": {k: b.get(k) for k in keep},
        "same": same,
        "first_diff": first_diff,
        "speedup": round(a["duration_ms"] / b["duration_ms"], 5),
        "saved_ms": rounded(a["duration_ms"] - b["duration_ms"]),
    }


def study_result(pairs):
    if not pairs:
        return {}

    def mid(values):
        nums = [v for v in values if v is not None]
        return rounded(median(nums)) if nums else None

    def measures(side):
        return {
            k: mid(p[side][k] for p in pairs)
            for k in (
                "duration_ms",
                "ttft_ms",
                "decode_tps",
                "kv_bytes",
                "peak_bytes",
                "gap_p95_ms",
                "gpu_j",
            )
        }

    checked = [p[s]["check"] for p in pairs for s in ("a", "b") if p[s]["check"] is not None]
    proposed = sum(p["b"]["proposed"] or 0 for p in pairs)
    accepted = sum(p["b"]["accepted"] or 0 for p in pairs)
    complete = all(p["b"]["proposed"] is not None for p in pairs)
    same = sum(p["same"] for p in pairs)
    clipped = sum(p[s]["finish"] == "length" for p in pairs for s in ("a", "b"))
    speedup = mid(p["speedup"] for p in pairs)
    if same < len(pairs) or False in checked:
        verdict = "changed"
    elif clipped or len(checked) != 2 * len(pairs) or len(pairs) < 3:
        verdict = "verify"
    elif all(p["saved_ms"] > 0 for p in pairs):
        verdict = "faster"
    elif all(p["saved_ms"] < 0 for p in pairs):
        verdict = "slower"
    else:
        verdict = "mixed"
    total = sum(p["saved_ms"] for p in pairs)
    # Additive attribution is computed on totals, never on independent medians.
    first = sum(p["a"]["ttft_ms"] - p["b"]["ttft_ms"] for p in pairs)
    return {
        "a": measures("a"),
        "b": measures("b"),
        "speedup": speedup,
        "total_saved_ms": rounded(total),
        "ttft_saved_ms": rounded(first),
        "decode_saved_ms": rounded(total - first),
        "saved_ms": mid(p["saved_ms"] for p in pairs),
        "min_saved_ms": min(p["saved_ms"] for p in pairs),
        "matches": same,
        "correct": sum(checked),
        "checks": len(checked),
        "clipped": clipped,
        "verdict": verdict,
        "accepted": accepted if complete else None,
        "proposed": proposed if complete else None,
        "acceptance": round(accepted / proposed, 5) if complete and proposed else None,
    }
