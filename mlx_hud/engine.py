"""The only inference path. Kept in a disposable process in GUI/server mode."""

import gc
import os
import time
from contextlib import closing
from pathlib import Path
from time import perf_counter

from .host import difference, energy
from .jobs import Cancelled, Invalid, identifier, schedule, settings
from .metrics import DraftMeter, pair_result, rounded, study_result, timing
from .prefix import MIN_SHARED, PrefixSlot


def elapsed(since):
    return (perf_counter() - since) * 1000


def cache_size(cache):
    try:
        return sum(c.nbytes for c in cache)
    except (AttributeError, TypeError, NotImplementedError):
        return None


def make_ids(tok, job):
    messages = job["messages"]
    if job["raw"]:
        ids = tok.encode(messages[-1]["content"])
    elif getattr(tok, "chat_template", None) or getattr(tok, "has_chat_template", False):
        ids = tok.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=True, enable_thinking=False
        )
        if hasattr(ids, "input_ids"):
            ids = ids.input_ids
    elif len(messages) == 1:
        ids = tok.encode(messages[0]["content"])
    else:
        raise Invalid("This model has no chat template")
    if hasattr(ids, "tolist"):
        ids = ids.tolist()
    if not ids or not isinstance(ids[0], int):
        raise Invalid("The tokenizer did not produce a token sequence")
    capacities = [
        v["context"] for v in (job["model"], job["draft"]) if v and isinstance(v["context"], int)
    ]
    if len(ids) + job["limit"] > min([32768, *capacities]):
        raise Invalid("Input plus output limit exceeds the allowed context size")
    return ids


class Engine:
    def __init__(self):
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
        os.environ["TOKENIZERS_PARALLELISM"] = "false"
        import mlx.core as mx
        import mlx_lm as lm
        from mlx_lm.models.cache import KVCache, make_prompt_cache
        from mlx_lm.sample_utils import make_sampler

        if not mx.metal.is_available():
            raise Invalid("Metal is unavailable")
        self.mx, self.lm = mx, lm
        self.make_cache, self.make_sampler = make_prompt_cache, make_sampler
        self.device = mx.device_info()
        self.main = self.assistant = self.tokenizer = None
        self.paths = (None, None)
        self.prefix = PrefixSlot(KVCache)
        # Limit reuse of freed Metal buffers. Weights and live tensors are unaffected.
        mx.set_cache_limit(256 << 20)

    def prepare(self, job, emit, check):
        model, draft = job["model"], job["draft"]
        paths = (model["path"], draft["path"] if draft else None)
        if (
            sum(x["size"] for x in (model, draft) if x)
            > self.device["max_recommended_working_set_size"]
        ):
            raise Invalid("Weights exceed the device's recommended Metal working set")
        if not all(Path(p).is_dir() for p in paths if p):
            raise Invalid("Local weights unavailable. Refresh the model list.")
        if paths[0] != self.paths[0]:
            self.main = self.tokenizer = None
        if paths != self.paths:
            self.prefix.clear()
            self.assistant = None
            gc.collect()
            self.mx.clear_cache()
        self.paths = paths

        def load(path):
            check()
            return self.lm.load(
                path, tokenizer_config={"trust_remote_code": False}, trust_remote_code=False
            )

        load_ms = draft_ms = 0.0
        if self.main is None:
            emit("phase", phase="loading")
            started = perf_counter()
            self.main, self.tokenizer = load(paths[0])
            load_ms = elapsed(started)
        if draft and self.assistant is None:
            emit("phase", phase="draft")
            started = perf_counter()
            assistant, tok = load(paths[1])
            if (
                self.tokenizer.get_vocab() != tok.get_vocab()
                or self.tokenizer.eos_token_ids != tok.eos_token_ids
            ):
                raise Invalid("Draft and target tokenizers do not match")
            self.assistant = assistant
            draft_ms = elapsed(started)
        check()
        return rounded(load_ms), rounded(draft_ms)

    def run(self, job, emit, check=lambda: None):
        check()
        scope = (job["source"], job["cache_scope"]) if job.get("cache_scope") else None
        if not scope or job["pairs"]:
            self.prefix.clear()
        load_ms, draft_ms = self.prepare(job, emit, check)
        started = perf_counter()
        ids = make_ids(self.tokenizer, job)
        if scope and job["pairs"] and len(ids) <= MIN_SHARED:
            raise Invalid("Use a longer prompt for a prefix comparison")
        metadata = {
            "input_tokens": len(ids),
            "load_ms": load_ms,
            "draft_load_ms": draft_ms,
            "tokenizer_ms": rounded(elapsed(started)),
            "chip": self.device["device_name"],
            "mlx": self.mx.__version__,
            "mlx_lm": self.lm.__version__,
        }
        study_id = identifier() if job["pairs"] else None
        study = dict(
            id=study_id,
            created=time.time(),
            config=settings(job, "B"),
            **metadata,
            requested=job["pairs"],
            pairs=[],
            warmup_ms={},
            status="running",
        )
        if study_id:
            emit("study", study=study)
        pair = {}
        try:
            for index, side in schedule(job["pairs"]):
                check()
                warmup = bool(side) and index == 0
                cfg = settings(job, side)
                base = dict(
                    id=identifier(),
                    created=time.time(),
                    study_id=study_id,
                    pair=index,
                    side=side,
                    warmup=warmup,
                    **metadata,
                    **cfg,
                )
                if side:
                    base.update(load_ms=0, draft_load_ms=0, tokenizer_ms=0)
                result, text = self.measure(
                    ids, base, job["expected"], emit, check, not side, scope
                )
                if scope and side and result.get("prefix_status") not in ("ready", None):
                    raise Invalid("Prefix comparison needs a standard KV cache of at most 256 MiB")
                if result["status"] == "cancelled":
                    if not warmup:
                        emit("result", row=result)
                    raise Cancelled()
                if warmup:
                    study["warmup_ms"][side] = result["duration_ms"]
                else:
                    emit("result", row=result)
                    if side:
                        pair[side] = (result, text)
                        if len(pair) == 2:
                            a, x = pair["A"]
                            b, y = pair["B"]
                            study["pairs"].append(pair_result(a, b, x, y))
                            pair.clear()
                            study["stats"] = study_result(study["pairs"])
                if side:
                    emit("study", study=study)
        except BaseException as exc:
            if study_id:
                study["status"] = "cancelled" if isinstance(exc, Cancelled) else "error"
                emit("study", study=study)
            self.prefix.clear()
            raise
        if study_id:
            self.prefix.clear()
            study["status"] = "done"
            emit("study", study=study)

    def measure(self, ids, base, expected, emit, check, stream, scope=None):
        mx = self.mx
        draft = self.assistant if base["mode"] == "draft" else None
        cached = 0
        cache = None
        if scope:
            lookup_start = perf_counter()
            if base["mode"] == "reuse":
                cache, cached = self.prefix.take(scope, ids)
                if base["side"] and cached == 0:
                    raise Invalid("No reusable prompt prefix available for measurement")
            else:
                self.prefix.clear()
            base.update(
                reused_tokens=cached,
                computed_tokens=len(ids) - cached,
                prefix_lookup_ms=rounded(elapsed(lookup_start)),
            )
        if cache is None:
            cache = self.make_cache(self.main)
        emit("start", row=base)
        if draft is not None:
            cache.extend(self.make_cache(draft))
        sampler = self.make_sampler(temp=base["temperature"], top_p=base["top_p"])
        meter = DraftMeter(sampler) if draft is not None else None

        def progress(n, total):
            check()
            if n and n < total:
                emit("prefill", processed=n + cached, total=total + cached)

        mx.random.seed(base["seed"])
        mx.reset_peak_memory()
        responses = self.lm.stream_generate(
            self.main,
            self.tokenizer,
            ids[cached:] if cached else ids,
            max_tokens=base["limit"],
            prompt_cache=cache,
            draft_model=draft,
            num_draft_tokens=base["draft_n"],
            sampler=meter or sampler,
            kv_bits=base["kv_bits"],
            quantized_kv_start=0,
            prefill_step_size=base["chunk"],
            prompt_progress_callback=progress,
        )
        stamps, samples, parts = [], [], []
        first_text = prompt_tps = None
        finish = "cancelled"
        energy0 = energy()
        started = perf_counter()
        try:
            with closing(responses):
                for r in responses:
                    now = elapsed(started)
                    stamps.append(round(now, 4))
                    if meter:
                        meter.observe(r.from_draft)
                    prompt_tps = rounded(r.prompt_tps)
                    if r.text:
                        if first_text is None:
                            first_text = rounded(now)
                        parts.append(r.text)
                        if stream:
                            emit("text", text=r.text)
                    if not samples or now - stamps[samples[-1][0] - 1] >= 120 or r.finish_reason:
                        samples.append(
                            [
                                len(stamps),
                                mx.get_active_memory(),
                                mx.get_cache_memory(),
                                cache_size(cache),
                                mx.get_peak_memory(),
                            ]
                        )
                        emit(
                            "sample",
                            sample=samples[-1],
                            stamps=stamps[samples[-2][0] if len(samples) > 1 else 0 :],
                            accepted=meter.accepted if meter else None,
                            proposed=meter.proposed if meter else None,
                            prefill_tps=prompt_tps,
                            single_burst=bool(meter and len(meter.rounds) == 1),
                        )
                    check()
                    finish = r.finish_reason or "cancelled"
        except Cancelled:
            finish = "cancelled"
        elapsed_ms = elapsed(started)
        joules = difference(energy0, energy(), elapsed_ms / 1000)
        cancelled = finish == "cancelled"
        if (
            base["kv_bits"]
            and not cancelled
            and not any(getattr(c, "bits", None) == base["kv_bits"] for c in cache)
        ):
            raise Invalid("This model does not expose a quantizable KV cache")
        text = "".join(parts)
        burst = bool(meter and meter.proposed and len(meter.rounds) == 1)
        row = {
            **base,
            **timing(stamps, elapsed_ms, burst),
            **(meter.export() if meter else {}),
            "status": "cancelled" if cancelled else "done",
            "finish": finish,
            "first_text_ms": first_text,
            "prefill_tps": prompt_tps,
            "check": None if expected is None or cancelled else text == expected,
            "gpu_j": joules,
            "peak_bytes": mx.get_peak_memory(),
            "active_bytes": mx.get_active_memory(),
            "pool_bytes": mx.get_cache_memory(),
            "kv_bytes": cache_size(cache),
            "stamps": stamps,
            "samples": samples,
        }
        if scope and not cancelled:
            staged = perf_counter()
            row["prefix_status"] = self.prefix.store(scope, ids, cache, row["kv_bytes"])
            row["prefix_store_ms"] = rounded(elapsed(staged))
        return row, text
