"""A single-flight supervisor. Keep model memory, counters and cancellation unambiguous."""

import asyncio
import json
import os
import signal
import sqlite3
import sys
from contextlib import suppress
from pathlib import Path
from time import monotonic, time

import psutil

from .catalog import default_model, discover, public_catalog
from .host import Monitor, hardware
from .jobs import identifier, validate
from .metrics import accumulate_gaps, timing
from .storage import Store, encode


class Busy(Exception):
    pass


class Runtime:
    def __init__(self, folder=None, roots=(), idle=300):
        self.store = Store(folder)
        self.roots = roots
        self.folder = folder
        self.idle = idle
        self.device = hardware()
        self.models = self.catalog()
        self.host = Monitor()
        self.point = None
        self.clients = set()
        self._gaps = []
        self.active = self.resident = self.worker = self.task = None
        self._spawning = asyncio.Lock()
        self.last_used = monotonic()
        self.signalled = False
        self.ready = False

    def catalog(self):
        return discover(self.roots, self.folder)

    def snapshot(self, limit=500, *, view=None):
        if view in ("monitor", "history", "mini", "lab"):
            rows = self.store.table_rows(limit)
        else:
            rows = self.store.rows(limit)
        last = None
        if rows:
            last = self.store.get(rows[0]["id"]) if view in ("monitor", None) else rows[0]
        return {
            "device": self.device,
            "models": public_catalog(self.models),
            "default": default_model(self.models),
            "active": self.active,
            "resident": self.resident,
            "idle": self.idle,
            "host": self.point,
            "runs": rows,
            "last": last,
            "studies": self.store.study_index() if view in ("lab", None) else [],
        }

    def publish(self, event, **data):
        if not self.clients:
            return
        packet = ("data: " + encode(dict(event=event, **data)) + "\n\n").encode()
        for client in list(self.clients):
            if client.full():
                self.clients.discard(client)
                client.get_nowait()
                client.put_nowait(None)
            else:
                client.put_nowait(packet)

    async def clock(self):
        while True:
            if self.clients or self.active or self.point is None:
                # A failed reading must not end this task. It also releases idle weights.
                with suppress(OSError, RuntimeError, psutil.Error):
                    self.point = self.host.sample()
                    self.publish("host", point=self.point)
            if (
                self.worker
                and not self.active
                and (
                    self.worker.returncode is not None
                    or (self.idle and monotonic() - self.last_used >= self.idle)
                )
            ):
                await self.release()
            await asyncio.sleep(1)

    async def release(self):
        async with self._spawning:
            if self.active:
                raise Busy()
            proc, self.worker = self.worker, None
            self.resident = None
        if proc is not None and proc.returncode is None:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), 3)
            except TimeoutError:
                with suppress(ProcessLookupError):
                    proc.terminate()
                await proc.wait()
        self.publish("refresh")

    async def _ensure_worker(self):
        """Start at most one worker. Return whether this call created it."""
        async with self._spawning:
            if self.worker and self.worker.returncode is None:
                return False
            self.worker = await asyncio.create_subprocess_exec(
                sys.executable,
                "-s",
                "-B",
                "-u",
                "-m",
                "mlx_hud.worker",
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                cwd=Path(__file__).resolve().parent.parent,
                limit=2**21,
                env={**os.environ, "HF_HUB_OFFLINE": "1", "TOKENIZERS_PARALLELISM": "false"},
            )
            return True

    async def warm(self):
        """Import MLX ahead of a likely job. Weights stay on disk until one is submitted."""
        if not self.active and await self._ensure_worker():
            self.last_used = monotonic()

    def cancel(self, key):
        if self.active and self.active["key"] == key:
            self.active["stopping"] = True
            if self.ready and self.worker and not self.signalled:
                with suppress(ProcessLookupError):
                    self.worker.send_signal(signal.SIGUSR1)
                self.signalled = True
            self.publish("phase", active=self.active)
            return True
        return False

    def submit(self, payload, kind, source):
        if self.active:
            raise Busy()
        job = validate(payload, self.models, kind, source)
        self.signalled = self.ready = False
        key = identifier()
        self.active = {
            "key": key,
            "phase": "starting",
            "created": time(),
            "model": job["model"]["id"],
            "pairs": job["pairs"],
            "source": source,
            "stopping": False,
            "row": None,
        }
        self.publish("phase", active=self.active)
        out = asyncio.Queue()
        self.task = asyncio.create_task(self._pump(job, out))
        return key, job, out

    def _sample(self, data):
        """Extend the current trace, publishing only the new points and live counters."""
        active = self.active
        active["phase"] = "generating"
        row = active["row"]
        stamps = row["stamps"]
        if not stamps:
            self._gaps.clear()
        accumulate_gaps(self._gaps, stamps[-1] if stamps else None, data["stamps"])
        row["samples"].append(data["sample"])
        row["stamps"].extend(data["stamps"])
        _, live, pool, kv, peak = data["sample"]
        values = timing(stamps, stamps[-1], data["single_burst"], ordered=self._gaps)
        values.update(
            accepted=data["accepted"],
            proposed=data["proposed"],
            prefill_tps=data["prefill_tps"],
            active_bytes=live,
            pool_bytes=pool,
            kv_bytes=kv,
            peak_bytes=peak,
        )
        row.update(values)
        self.publish(
            "sample",
            key=active["key"],
            sample=data["sample"],
            stamps=data["stamps"],
            values=values,
        )

    async def _pump(self, job, out):
        terminal = {"event": "complete", "status": "error", "message": "MLX process stopped"}
        study = None
        try:
            if await self._ensure_worker():
                self.active["phase"] = "initializing"
                self.publish("phase", active=self.active)
            proc = self.worker
            proc.stdin.write((encode(job) + "\n").encode())
            await proc.stdin.drain()
            while line := await proc.stdout.readline():
                data = json.loads(line)
                event = data["event"]
                active = self.active
                if event == "complete":
                    terminal = data
                    if self.resident and data.get("retained"):
                        self.resident.update(data["retained"])
                    break
                if not self.ready:
                    self.ready = True
                    if active["stopping"]:
                        self.cancel(active["key"])
                if event == "text":
                    out.put_nowait(data)  # Returned only to the initiating client.
                elif event in ("phase", "start", "prefill"):
                    if event == "start":
                        active.update(
                            phase="prefill",
                            row=dict(**data["row"], stamps=[], samples=[]),
                            processed=0,
                        )
                        self.resident = {
                            "model": job["model"]["id"],
                            "draft": (job["draft"] or {}).get("id"),
                        }
                    elif event == "prefill":
                        active["processed"] = data["processed"]
                    else:
                        active["phase"] = data["phase"]
                        if data["phase"] == "loading":
                            self.resident = None
                    self.publish("phase", active=active)
                elif event == "sample":
                    self._sample(data)
                elif event == "study":
                    study = data["study"]
                    self.store.study(study)
                    self.publish("study", study=study)
                elif event == "result":
                    row = data["row"]
                    self.store.record(row)
                    self.publish("result", row=row)
                    out.put_nowait(data)
        except (
            OSError,
            ValueError,
            RuntimeError,
            KeyError,
            TypeError,
            sqlite3.Error,
            asyncio.CancelledError,
        ) as exc:
            terminal["message"] = "Local worker error · " + type(exc).__name__
        finally:
            if terminal["status"] != "done":
                if self.worker and self.worker.returncode is None:
                    with suppress(ProcessLookupError):
                        self.worker.terminate()
                self.resident = None
                proc, self.worker = self.worker, None
                if proc:
                    with suppress(ProcessLookupError, asyncio.TimeoutError):
                        await asyncio.wait_for(proc.wait(), 2)
                if study and study["status"] == "running":
                    study["status"] = terminal["status"]
                    with suppress(sqlite3.Error):
                        self.store.study(study)
            self.active = None
            self._gaps.clear()
            self.last_used = monotonic()
            self.publish("refresh")
            out.put_nowait(terminal)

    async def close(self):
        if self.active:
            self.cancel(self.active["key"])
            with suppress(asyncio.CancelledError, TimeoutError):
                await asyncio.wait_for(self.task, 5)
        await self.release()
        self.store.close()
