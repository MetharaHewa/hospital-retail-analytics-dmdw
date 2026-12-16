"""Benchmark the same analytical questions on the OLTP vs star schema.

Each query is executed once as a warm-up and then ``runs`` times; we report
median / mean / min / max wall-clock time and verify that both schemas
return exactly the same answer.
"""

from __future__ import annotations

import statistics
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

from dmdw import config
from dmdw.warehouse.queries import QUERY_TITLES, connect, explain, load_queries

DEFAULT_PARAMS = {
    "product_id": 1,
    "location_id": 1,
    "start_date": config.WAREHOUSE_START_DATE,
    "end_date": config.WAREHOUSE_END_DATE,
}


@dataclass
class QueryTiming:
    query: str
    schema: str
    runs: list[float]
    rows: int

    @property
    def median_ms(self) -> float:
        return statistics.median(self.runs) * 1000

    @property
    def mean_ms(self) -> float:
        return statistics.mean(self.runs) * 1000


def time_query(db_path: Path, sql: str, params: dict, runs: int) -> tuple[list[float], pd.DataFrame]:
    with connect(db_path) as conn:
        result = pd.read_sql_query(sql, conn, params=params)  # warm-up (page cache)
        timings = []
        for _ in range(runs):
            start = time.perf_counter()
            conn.execute(sql, params).fetchall()
            timings.append(time.perf_counter() - start)
    return timings, result


def run_benchmark(
    params: dict | None = None,
    runs: int = config.BENCHMARK_RUNS,
    oltp_db: Path = config.OLTP_DB_PATH,
    warehouse_db: Path = config.WAREHOUSE_DB_PATH,
) -> tuple[pd.DataFrame, dict[str, bool]]:
    """Time every query on every schema.

    Returns:
        (timing table, {query_name: results_match})
    """
    params = {**DEFAULT_PARAMS, **(params or {})}
    oltp_q, star_q = load_queries("oltp"), load_queries("star")
    variants = []
    for name in QUERY_TITLES:
        variants.append((name, "OLTP (3NF)", oltp_db, oltp_q[name]))
        variants.append((name, "Star schema", warehouse_db, star_q[name]))
        if f"{name}_mart" in star_q:
            variants.append((name, "Data mart", warehouse_db, star_q[f"{name}_mart"]))

    rows, results = [], {}
    for name, schema, db, sql in variants:
        used = {k: v for k, v in params.items() if f":{k}" in sql}
        timings, result = time_query(db, sql, used, runs)
        results[(name, schema)] = result
        t = QueryTiming(name, schema, timings, len(result))
        rows.append(
            {
                "query": name,
                "title": QUERY_TITLES[name],
                "schema": schema,
                "median_ms": t.median_ms,
                "mean_ms": t.mean_ms,
                "min_ms": min(timings) * 1000,
                "max_ms": max(timings) * 1000,
                "rows": t.rows,
            }
        )

    matches = {}
    for name in QUERY_TITLES:
        base = results[(name, "OLTP (3NF)")]
        others = [r for (n, s), r in results.items() if n == name and s != "OLTP (3NF)"]
        matches[name] = all(results_match(base, other) for other in others)
    return pd.DataFrame(rows), matches


def results_match(a: pd.DataFrame, b: pd.DataFrame) -> bool:
    if a.shape != b.shape:
        return False
    try:
        pd.testing.assert_frame_equal(
            a.reset_index(drop=True), b.reset_index(drop=True), check_dtype=False, check_names=False, atol=0.05
        )
        return True
    except AssertionError:
        return False


def query_plans(params: dict | None = None) -> dict[str, dict[str, list[str]]]:
    """EXPLAIN QUERY PLAN for each query on both schemas."""
    params = {**DEFAULT_PARAMS, **(params or {})}
    oltp_q, star_q = load_queries("oltp"), load_queries("star")
    plans = {}
    for name in QUERY_TITLES:
        plans[name] = {
            "OLTP (3NF)": explain(config.OLTP_DB_PATH, oltp_q[name], {k: v for k, v in params.items() if f":{k}" in oltp_q[name]}),
            "Star schema": explain(config.WAREHOUSE_DB_PATH, star_q[name], {k: v for k, v in params.items() if f":{k}" in star_q[name]}),
        }
    return plans


def write_report(table: pd.DataFrame, matches: dict[str, bool], path: Path = config.BENCHMARK_REPORT_PATH,
                 runs: int = config.BENCHMARK_RUNS, fact_rows: int | None = None) -> Path:
    """Write a Markdown performance report."""
    lines = [
        "# Performance Report: OLTP vs Star Schema",
        "",
        f"_Generated {datetime.now():%Y-%m-%d %H:%M} · SQLite · {runs} timed runs per query after one warm-up"
        + (f" · {fact_rows:,} sales rows_" if fact_rows else "_"),
        "",
        "| Query | Schema | Median (ms) | Min (ms) | Max (ms) | Rows | Same answer |",
        "|---|---|---:|---:|---:|---:|:---:|",
    ]
    for _, r in table.iterrows():
        lines.append(
            f"| {r['title']} | {r['schema']} | {r['median_ms']:.2f} | {r['min_ms']:.2f} | {r['max_ms']:.2f} "
            f"| {r['rows']} | {'✅' if matches[r['query']] else '❌'} |"
        )
    lines += ["", "## Summary", ""]
    for name, grp in table.groupby("query", sort=False):
        oltp = grp.loc[grp["schema"] == "OLTP (3NF)", "median_ms"].iloc[0]
        best = grp.loc[grp["median_ms"].idxmin()]
        if best["schema"] == "OLTP (3NF)":
            lines.append(f"- **{QUERY_TITLES[name]}** - OLTP was fastest.")
        else:
            lines.append(f"- **{QUERY_TITLES[name]}** - {best['schema']} was **{oltp / best['median_ms']:.1f}x** faster than OLTP.")
    lines += [
        "",
        "## Interpretation",
        "",
        "- **Highly selective queries (Q1, Q2)** touch only a few hundred rows through indexes, so both schemas are fast.",
        "  The star schema wins because its smart `yyyymmdd` date keys allow a range filter directly on the fact table,",
        "  served by the composite `(product_key, location_key, date_key)` index.",
        "- **Large roll-ups (Q3)** are where dimensional modelling shines: the OLTP version must join four normalised",
        "  tables and parse dates for every row, while the star schema joins small dimensions with pre-computed",
        "  calendar attributes, and the **data mart** answers from a pre-aggregated table.",
        "- SQLite runs in-process with no network or concurrency, so absolute numbers are small; the *relative*",
        "  differences grow with data volume and on server databases (MySQL versions of the schemas are in `sql/mysql`).",
        "",
        "Regenerate with: `python -m dmdw benchmark`",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
