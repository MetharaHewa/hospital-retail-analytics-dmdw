"""Load named SQL queries from ``sql/queries`` and run them."""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from functools import cache
from pathlib import Path

import pandas as pd

from dmdw import config

QUERY_DIR = config.SQL_DIR / "queries"

QUERY_TITLES = {
    "q1_total_sales_by_location": "Q1 · Total sales of a product by location over a period",
    "q2_max_sales_over_time": "Q2 · Max sales of a product over time at a location",
    "q3_revenue_by_region_category": "Q3 · Monthly revenue roll-up by region & category",
}


@cache
def load_queries(schema: str) -> dict[str, str]:
    """Parse ``sql/queries/<schema>.sql`` into ``{name: sql}`` using ``-- name:`` markers."""
    text = (QUERY_DIR / f"{schema}.sql").read_text(encoding="utf-8")
    parts = re.split(r"^--\s*name:\s*(\w+)\s*$", text, flags=re.MULTILINE)
    # parts = [preamble, name1, body1, name2, body2, ...]
    return {name: body.strip().rstrip(";") for name, body in zip(parts[1::2], parts[2::2])}


def connect(db_path: Path) -> closing[sqlite3.Connection]:
    """Context manager that always closes the connection (sqlite3's own one does not)."""
    return closing(sqlite3.connect(db_path))


def run_query(db_path: Path, sql: str, params: dict | list | None = None) -> pd.DataFrame:
    """Run SQL with named (dict) or positional (list) parameters and return a DataFrame."""
    with connect(db_path) as conn:
        return pd.read_sql_query(sql, conn, params=params or {})


def db_for(schema: str) -> Path:
    return config.OLTP_DB_PATH if schema == "oltp" else config.WAREHOUSE_DB_PATH


def run_named(schema: str, name: str, params: dict | None = None, db_path: Path | None = None) -> pd.DataFrame:
    """Run query ``name`` from ``sql/queries/<schema>.sql`` ("oltp" or "star")."""
    return run_query(db_path or db_for(schema), load_queries(schema)[name], params)


def explain(db_path: Path, sql: str, params: dict | None = None) -> list[str]:
    """Return SQLite's EXPLAIN QUERY PLAN as readable lines."""
    with connect(db_path) as conn:
        rows = conn.execute(f"EXPLAIN QUERY PLAN {sql}", params or {}).fetchall()
    return [row[-1] for row in rows]
