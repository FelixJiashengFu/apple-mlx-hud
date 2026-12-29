"""Filtered pages and exact latency distributions over the text-free request ledger."""

from array import array
from bisect import bisect_left
from dataclasses import dataclass
from itertools import pairwise
from math import ceil, isfinite

from .jobs import Invalid

PAGE_SIZE = 15
BINS = 20
METRICS = ("duration_ms", "ttft_ms", "gap_max_ms", "decode_tps", "peak_bytes")
FIELDS = ("model", "task", "mode", "source", "side", "status", "finish", "check", *METRICS)
EXPR = {name: f"json_extract(summary,'$.{name}')" for name in FIELDS}
# SQLite maintains this projection even when a previous CLI appends a measurement.
INDEX = f"""CREATE INDEX IF NOT EXISTS run_metrics_v1 ON runs(
    created DESC, id DESC, study_id, {", ".join(EXPR.values())}
)"""
LEDGER = "runs INDEXED BY run_metrics_v1"
FILTERS = {
    "fail": f"{EXPR['check']} = 0",
    "clip": f"{EXPR['finish']} = 'length'",
    "cancelled": f"{EXPR['status']} = 'cancelled'",
    "api": f"{EXPR['source']} = 'api'",
    "lab": "study_id IS NOT NULL",
    **{key: f"{EXPR['mode']} = '{key}'" for key in ("native", "reuse", "kv", "draft", "prefill")},
}
LABELS = {
    "task": {
        "custom": "自定义 custom",
        "lookup": "长文检索 lookup long context",
        "correction": "拼写纠错 correction spelling",
        "explain": "中文解释 explain explanation",
        "json": "json 编辑 json edit",
    },
    "mode": {
        "draft": "投机解码 draft speculative",
        "native": "标准推理 native standard",
        "reuse": "前缀复用 prefix reuse",
        "prefill": "分块 prefill chunk",
        "kv": "kv 量化",
    },
    "source": {"api": "api", "cli": "cli", "ui": "面板 hud ui"},
    "side": {"A": "实验 a lab a", "B": "实验 b lab b"},
}


def distribution(values):
    """Sorted nonnegative samples. Bin edges are also the exact drill-down bounds."""
    n = len(values)
    if not n:
        return {"n": 0}
    low, high = values[0], values[-1]
    edges = [low]
    if low < high:
        for i in range(1, BINS):
            edge = low + (high - low) * (i / BINS)
            if edges[-1] < edge < high:
                edges.append(edge)
    edges.append(high)
    cuts = [0, *(bisect_left(values, edge) for edge in edges[1:-1]), n]
    return {
        "n": n,
        "median": (values[(n - 1) // 2] + values[n // 2]) / 2,
        "p95": values[ceil(n * 0.95) - 1],
        "edges": edges,
        "counts": [b - a for a, b in pairwise(cuts)],
    }


@dataclass(frozen=True)
class HistoryQuery:
    search: str = ""
    model: str = ""
    condition: str = ""
    metric: str = "duration_ms"
    sort: str = "recent"
    since: float = 0
    lower: float | None = None
    upper: float | None = None
    inclusive: bool = False
    page: int = 0

    @classmethod
    def parse(cls, query):
        if set(query) - {
            "q",
            "model",
            "filter",
            "metric",
            "sort",
            "since",
            "lo",
            "hi",
            "inclusive",
            "page",
        }:
            raise Invalid("Unknown history option")

        def bound(key, default=None):
            if key not in query:
                return default
            try:
                value = float(query[key])
            except ValueError:
                raise Invalid(f"Invalid {key}") from None
            if not isfinite(value) or value < 0:
                raise Invalid(f"Invalid {key}")
            return value

        raw_page = query.get("page", "0")
        if not raw_page.isdecimal() or len(raw_page) > 10:
            raise Invalid("Invalid page")
        result = cls(
            search=query.get("q", "").strip().lower(),
            model=query.get("model", ""),
            condition=query.get("filter", ""),
            metric=query.get("metric", "duration_ms"),
            sort=query.get("sort", "recent"),
            since=bound("since", 0),
            lower=bound("lo"),
            upper=bound("hi"),
            inclusive=query.get("inclusive") == "1",
            page=int(raw_page),
        )
        if (
            len(result.search) > 256
            or len(result.model) > 1024
            or result.metric not in METRICS
            or result.sort not in ("recent", "high", "low")
            or (result.condition and result.condition not in FILTERS)
            or query.get("inclusive", "0") not in ("0", "1")
            or (result.lower is None) != (result.upper is None)
            or (result.inclusive and result.lower is None)
            or (result.lower is not None and result.lower > result.upper)
        ):
            raise Invalid("Invalid history filter or range")
        return result

    def where(self, *, with_range=True):
        clauses, args = [], []
        if self.since:
            clauses.append("created >= ?")
            args.append(self.since)
        if self.model:
            clauses.append(f"{EXPR['model']} = ?")
            args.append(self.model)
        if self.condition:
            clauses.append(FILTERS[self.condition])
        if self.search:
            terms = ["instr(lower(id), ?)", f"instr(lower({EXPR['model']}), ?)"]
            args.extend([self.search, self.search])
            for field, labels in LABELS.items():
                for key, text in labels.items():
                    if self.search in text:
                        terms.append(EXPR[field] + " = ?")
                        args.append(key)
            clauses.append("(" + " OR ".join(terms) + ")")
        if with_range and self.lower is not None:
            value = EXPR[self.metric]
            op = "<=" if self.inclusive else "<"
            clauses.extend([f"{EXPR['status']} = 'done'", f"{value} >= ?", f"{value} {op} ?"])
            args.extend([self.lower, self.upper])
        return " WHERE " + (" AND ".join(clauses) or "1"), args

    def select(self, columns):
        where, args = self.where()
        order = "created DESC, id DESC"
        if self.sort != "recent":
            direction = "ASC" if self.sort == "low" else "DESC"
            order = f"{EXPR[self.metric]} {direction} NULLS LAST, " + order
        return f"SELECT {columns} FROM {LEDGER}{where} ORDER BY {order}", args

    def overview(self, db):
        where, params = self.where(with_range=False)
        field = EXPR[self.metric]
        stats = (
            f"SELECT {field} FROM {LEDGER}{where} AND {EXPR['status']} = 'done' "
            f"AND {field} >= 0 ORDER BY {field}"
        )
        samples = array("d", (v for (v,) in db.execute(stats, params) if type(v) in (int, float)))
        count = db.execute(f"SELECT count(*) FROM {LEDGER}{where}", params).fetchone()[0]
        # ORDER BY on this DISTINCT expression would sort whole summaries on some SQLite builds.
        models = f"SELECT DISTINCT {EXPR['model']} FROM {LEDGER}"
        return {
            "total": count,
            "models": sorted(m for (m,) in db.execute(models) if m),
            "distribution": distribution(samples),
        }

    def read(self, db, entry, overview):
        total = overview["total"]
        if self.lower is not None:
            where, params = self.where()
            total = db.execute(f"SELECT count(*) FROM {LEDGER}{where}", params).fetchone()[0]
        page = min(self.page, max(0, total - 1) // PAGE_SIZE)
        sql, params = self.select("summary")
        rows = db.execute(sql + " LIMIT ? OFFSET ?", [*params, PAGE_SIZE, page * PAGE_SIZE])
        return {
            **overview,
            "metric": self.metric,
            "unit": {"peak_bytes": "bytes", "decode_tps": "tok/s"}.get(self.metric, "ms"),
            "sort": self.sort,
            "rows": [entry(summary, history=True) for (summary,) in rows],
            "total": total,
            "page": page,
            "page_size": PAGE_SIZE,
        }
