"""An append-only request ledger, plus updatable, text-free studies."""

import csv
import io
import json
import sqlite3
import time
from functools import lru_cache
from pathlib import Path

from . import __version__
from .metrics import study_result


def slim(row):
    return {k: v for k, v in row.items() if k not in ("samples", "stamps", "verification")}


def encode(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def as_csv(rows):
    buf = io.StringIO()
    writer = csv.writer(buf)
    keys = list(dict.fromkeys(k for row in rows for k in slim(row)))
    writer.writerow(keys)
    for row in rows:
        fields = []
        for key in keys:
            value = row.get(key)
            if isinstance(value, str) and value.lstrip().startswith(("=", "@", "+", "-")):
                value = "'" + value
            fields.append(value)
        writer.writerow(fields)
    return buf.getvalue()


# Table fields only. The immutable stored summary (not an ID) is the cache key,
# so another CLI process can update the ledger without requiring invalidation.
TABLE_FIELDS = (
    "id",
    "created",
    "model",
    "source",
    "mode",
    "task",
    "study_id",
    "side",
    "kv_bits",
    "chunk",
    "tokens",
    "input_tokens",
    "decode_tps",
    "ttft_ms",
    "duration_ms",
    "peak_bytes",
    "status",
    "finish",
    "check",
    "reused_tokens",
)
BASELINE_KEYS = (
    "model",
    "chip",
    "mlx",
    "mlx_lm",
    "task",
    "mode",
    "limit",
    "seed",
    "temperature",
    "top_p",
    "input_tokens",
    "tokens",
    "chunk",
    "draft",
    "draft_n",
    "kv_bits",
    "finish",
    "check",
)


@lru_cache(maxsize=512)
def table_entry(summary):
    row = json.loads(summary)
    return {k: row[k] for k in TABLE_FIELDS if k in row}


class Store:
    def __init__(self, folder=None):
        db = ":memory:"
        if folder:
            root = Path(folder).expanduser()
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            db = root / "profiles.sqlite3"
        self.db = sqlite3.connect(db)
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created REAL, study_id TEXT, summary TEXT, body TEXT);
          CREATE TABLE IF NOT EXISTS studies(id TEXT PRIMARY KEY, created REAL, body TEXT);
          CREATE INDEX IF NOT EXISTS run_time ON runs(created DESC);
          CREATE INDEX IF NOT EXISTS study_time ON studies(created DESC);
          CREATE INDEX IF NOT EXISTS study_runs ON runs(study_id);
        """)

    def record(self, row):
        with self.db:
            self.db.execute(
                "INSERT INTO runs VALUES(?,?,?,?,?)",
                (row["id"], row["created"], row.get("study_id"), encode(slim(row)), encode(row)),
            )

    def study(self, study):
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO studies VALUES(?,?,?)",
                (study["id"], study["created"], encode(study)),
            )

    def get(self, key):
        record = self.db.execute("SELECT body FROM runs WHERE id=?", (key,)).fetchone()
        return json.loads(record[0]) if record else None

    def rows(self, limit=100, full=False, study_id=None):
        col = "body" if full else "summary"
        query = f"SELECT {col} FROM runs "
        params = []
        if study_id:
            query += "WHERE study_id=? "
            params.append(study_id)
        cursor = self.db.execute(query + "ORDER BY created DESC LIMIT ?", (*params, limit))
        return [json.loads(r[0]) for r in cursor]

    def table_rows(self, limit):
        query = "SELECT summary FROM runs ORDER BY created DESC LIMIT ?"
        return [table_entry(s) for (s,) in self.db.execute(query, (limit,))]

    def baseline(self, row):
        """Compare the same preset against at most ten of the previous 500 measurements."""
        if row.get("task") in ("custom", None) or row.get("status") != "done":
            return []
        matches = []
        for (summary,) in self.db.execute(
            "SELECT summary FROM runs WHERE created<? ORDER BY created DESC LIMIT 500",
            (row["created"],),
        ):
            other = json.loads(summary)
            if other["status"] != "done" or other.get("reused_tokens", 0) != row.get(
                "reused_tokens", 0
            ):
                continue
            if all(other.get(k) == row.get(k) for k in BASELINE_KEYS):
                matches.append(other["duration_ms"])
                if len(matches) == 10:
                    break
        return matches

    def study_index(self, limit=500):
        sql = "SELECT id,created,json_extract(body,'$.config') FROM studies ORDER BY created DESC LIMIT ?"
        return [
            {"id": i, "created": t, "config": json.loads(config)}
            for i, t, config in self.db.execute(sql, (limit,))
        ]

    def studies(self, limit=40, study_id=None):
        if study_id:
            cursor = self.db.execute("SELECT body FROM studies WHERE id=?", (study_id,))
        else:
            cursor = self.db.execute(
                "SELECT body FROM studies ORDER BY created DESC LIMIT ?", (limit,)
            )
        reports = [json.loads(r[0]) for r in cursor]
        for report in reports:
            if report.get("pairs") and "total_saved_ms" not in report.get("stats", {}):
                report["stats"] = study_result(report["pairs"])
        return reports

    def export(self, study_id=None):
        return {
            "format": "mlx-hud/1",
            "version": __version__,
            "exported": time.time(),
            "runs": self.rows(-1, True, study_id),
            "studies": self.studies(-1, study_id),
        }

    def close(self):
        self.db.close()
