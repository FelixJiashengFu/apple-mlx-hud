"""An append-only request ledger, plus updatable, text-free studies."""

import csv
import io
import json
import sqlite3
import tempfile
import time
from contextlib import closing, contextmanager, suppress
from functools import lru_cache
from pathlib import Path

from . import __version__
from .history import INDEX
from .metrics import study_result


def slim(row):
    return {k: v for k, v in row.items() if k not in ("samples", "stamps", "verification")}


def encode(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def csv_lines(rows, keys):
    """Stream sanitized CSV from flat telemetry. Handle mixed-version columns."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(keys)
    yield buffer.getvalue()
    for row in rows:
        for key, value in row.items():
            if type(value) is str and value.lstrip().startswith(("=", "@", "+", "-")):
                row[key] = "'" + value
        buffer.seek(0)
        buffer.truncate()
        writer.writerow(map(row.get, keys))
        yield buffer.getvalue()


def as_csv(rows):
    keys = list(dict.fromkeys(k for row in rows for k in slim(row)))
    return "".join(csv_lines((dict(row) for row in rows), keys))


def decode_study(body):
    item = json.loads(body)
    if item.get("pairs") and "total_saved_ms" not in item.get("stats", {}):
        item["stats"] = study_result(item["pairs"])
    return item


def export_lines(db, fmt, study_id, history=None):
    """Yield a coherent snapshot, reusing the canonical JSON of each immutable row."""
    args = (study_id,) if study_id else ()
    where = " WHERE study_id=?" if study_id else ""
    if history and (study_id or fmt != "csv"):
        raise ValueError("History filters apply only to request CSV files")
    if fmt == "csv":
        # The export schema has grown over time. Include fields present in ANY record.
        if history:
            query, args = history.select("summary")
        else:
            query = f"SELECT summary FROM runs{where} ORDER BY created DESC"
        cols = f"SELECT DISTINCT f.key FROM ({query} LIMIT -1) as r, json_each(r.summary) as f"
        keys = [name for (name,) in db.execute(cols, args)]
        yield "\ufeff"
        yield from csv_lines((json.loads(s) for (s,) in db.execute(query, args)), keys)
        return
    if fmt != "json":
        raise ValueError("Select JSON or CSV")
    header = {"format": "mlx-hud/1", "version": __version__, "exported": time.time()}
    yield encode(header)[:-1] + ',"runs":['
    cursor = db.execute(f"SELECT body FROM runs{where} ORDER BY created DESC", args)
    for i, (body,) in enumerate(cursor):
        yield ("," if i else "") + body
    yield '],"studies":['
    select = " WHERE id=?" if study_id else ""
    cursor = db.execute(f"SELECT body FROM studies{select} ORDER BY created DESC", args)
    for i, (body,) in enumerate(cursor):
        yield ("," if i else "") + encode(decode_study(body))
    yield "]}"


def buffered(db, fmt, study_id, history=None):
    block = bytearray()
    for part in export_lines(db, fmt, study_id, history):
        block.extend(part.encode("utf-8"))
        if len(block) >= 65536:
            yield bytes(block)
            block.clear()
    if block:
        yield bytes(block)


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
def table_entry(summary, *, history=False):
    row = json.loads(summary)
    fields = TABLE_FIELDS + ("gap_max_ms",) if history else TABLE_FIELDS
    return {k: row[k] for k in fields if k in row}


class Store:
    def __init__(self, folder=None):
        db = ":memory:"
        if folder:
            root = Path(folder).expanduser()
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            db = root / "profiles.sqlite3"
        self.path = db if folder else None
        self._overview = None
        self.db = sqlite3.connect(db)
        if folder:
            # Readers (exports, the CLI) no longer hold up a result being saved. Keep the
            # previous journal if another process or the file system prevents the switch.
            with suppress(sqlite3.OperationalError):
                self.db.execute("PRAGMA journal_mode=WAL")
                self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created REAL, study_id TEXT, summary TEXT, body TEXT);
          CREATE TABLE IF NOT EXISTS studies(id TEXT PRIMARY KEY, created REAL, body TEXT);
          CREATE INDEX IF NOT EXISTS run_time ON runs(created DESC);
          CREATE INDEX IF NOT EXISTS study_time ON studies(created DESC);
          CREATE INDEX IF NOT EXISTS study_runs ON runs(study_id);
        """)
        self.db.execute(INDEX)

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
        return [decode_study(row[0]) for row in cursor]

    @contextmanager
    def reader(self):
        """Read a coherent snapshot across multiple queries, including concurrent CLI writes."""
        if self.path is None:
            yield self.db
            return
        uri = self.path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as reader:
            reader.execute("BEGIN")
            yield reader

    def history(self, query):
        with self.reader() as db:
            # Runs are append-only. Pin the high-water mark in this read transaction so
            # a CLI insert invalidates the cached distribution on the very next query.
            latest = db.execute("SELECT max(rowid) FROM runs").fetchone()[0]
            key = (latest, query.search, query.model, query.condition, query.metric, query.since)
            cached = self._overview
            if not cached or cached[0] != key:
                cached = self._overview = (key, query.overview(db))
            return query.read(db, table_entry, cached[1])

    def chunks(self, fmt, study_id=None, history=None):
        with self.reader() as db:
            yield from buffered(db, fmt, study_id, history)

    def snapshot_file(self, fmt, study_id=None, history=None):
        # Slow downloads should never hold open a SQLite read transaction.
        out = tempfile.SpooledTemporaryFile(max_size=256 * 1024, mode="w+b")  # noqa: SIM115 -- ownership passes to the HTTP response
        try:
            out.writelines(self.chunks(fmt, study_id, history))
            size = out.tell()
            out.seek(0)
            return out, size
        except BaseException:
            out.close()
            raise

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
