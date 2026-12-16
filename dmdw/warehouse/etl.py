"""Build the OLTP database and run the ETL pipeline into the star schema.

Pipeline::

    generate_oltp_data()  ->  oltp.db  (normalised, 3NF)
                                  |
                    EXTRACT  (ATTACH + INSERT ... SELECT)
                                  v
                       warehouse.db : stg_*  (staging)
                                  |
                    TRANSFORM & LOAD  (03_transform_load.sql)
                                  v
                       dim_* + fact_sales  (star schema)
                                  |
                                  v
                       mart_monthly_sales  (data mart) + vw_sales_detail
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from dmdw import config
from dmdw.warehouse.generator import generate_oltp_data

OLTP_TABLES = ["category", "product", "customer", "location", "sales"]  # FK-safe load order
WAREHOUSE_SQL = config.SQL_DIR / "warehouse"


@dataclass
class ETLStep:
    name: str
    seconds: float
    detail: str = ""


@dataclass
class ETLReport:
    steps: list[ETLStep] = field(default_factory=list)
    row_counts: dict[str, int] = field(default_factory=dict)

    @property
    def total_seconds(self) -> float:
        return sum(s.seconds for s in self.steps)

    def as_frame(self) -> pd.DataFrame:
        return pd.DataFrame([{"step": s.name, "seconds": round(s.seconds, 3), "detail": s.detail} for s in self.steps])


def _run_sql_file(conn: sqlite3.Connection, path: Path) -> None:
    conn.executescript(path.read_text(encoding="utf-8"))
    conn.commit()


def _fresh_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    return sqlite3.connect(path)


def build_oltp_database(
    db_path: Path = config.OLTP_DB_PATH, frames: dict[str, pd.DataFrame] | None = None
) -> dict[str, int]:
    """Create the normalised OLTP database and load the generated data into it."""
    frames = frames or generate_oltp_data()
    conn = _fresh_db(Path(db_path))
    try:
        _run_sql_file(conn, config.SQL_DIR / "oltp" / "schema.sql")
        for table in OLTP_TABLES:
            frames[table].to_sql(table, conn, if_exists="append", index=False, chunksize=10_000)
        conn.commit()
        conn.execute("ANALYZE")  # give the query planner fresh statistics
        return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in OLTP_TABLES}
    finally:
        conn.close()


def run_etl(
    oltp_db: Path = config.OLTP_DB_PATH, warehouse_db: Path = config.WAREHOUSE_DB_PATH
) -> ETLReport:
    """Extract from the OLTP database, transform and load the star schema + data mart."""
    report = ETLReport()
    conn = _fresh_db(Path(warehouse_db))
    try:
        # 1. Create staging + star structures
        t = time.perf_counter()
        _run_sql_file(conn, WAREHOUSE_SQL / "01_staging.sql")
        _run_sql_file(conn, WAREHOUSE_SQL / "02_star_schema.sql")
        report.steps.append(ETLStep("Create schemas", time.perf_counter() - t, "staging + star schema DDL"))

        # 2. Extract: copy OLTP tables into staging
        t = time.perf_counter()
        conn.execute("ATTACH DATABASE ? AS oltp", (str(oltp_db),))
        for table in OLTP_TABLES:
            conn.execute(f"INSERT INTO stg_{table} SELECT * FROM oltp.{table}")
        conn.commit()
        conn.execute("DETACH DATABASE oltp")
        staged = conn.execute("SELECT COUNT(*) FROM stg_sales").fetchone()[0]
        report.steps.append(ETLStep("Extract (OLTP -> staging)", time.perf_counter() - t, f"{staged:,} sales lines staged"))

        # 3. Transform + load dimensions and facts
        t = time.perf_counter()
        _run_sql_file(conn, WAREHOUSE_SQL / "03_transform_load.sql")
        facts = conn.execute("SELECT COUNT(*) FROM fact_sales").fetchone()[0]
        report.steps.append(ETLStep("Transform & load (star)", time.perf_counter() - t, f"{facts:,} fact rows"))

        # 4. Data mart
        t = time.perf_counter()
        _run_sql_file(conn, WAREHOUSE_SQL / "04_data_mart.sql")
        mart = conn.execute("SELECT COUNT(*) FROM mart_monthly_sales").fetchone()[0]
        report.steps.append(ETLStep("Build data mart", time.perf_counter() - t, f"{mart:,} monthly summary rows"))

        # 5. Clean up staging + refresh optimiser statistics
        t = time.perf_counter()
        for table in OLTP_TABLES:
            conn.execute(f"DELETE FROM stg_{table}")
        conn.commit()
        conn.execute("ANALYZE")
        conn.execute("VACUUM")
        report.steps.append(ETLStep("Truncate staging + ANALYZE", time.perf_counter() - t))

        for table in ["dim_date", "dim_product", "dim_customer", "dim_location", "fact_sales", "mart_monthly_sales"]:
            report.row_counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        return report
    finally:
        conn.close()


def build_all(
    oltp_db: Path = config.OLTP_DB_PATH,
    warehouse_db: Path = config.WAREHOUSE_DB_PATH,
    n_sales: int = config.WAREHOUSE_NUM_SALES,
    seed: int = config.RANDOM_SEED,
) -> tuple[dict[str, int], ETLReport]:
    """Generate data, build the OLTP database and run the full ETL pipeline."""
    t = time.perf_counter()
    frames = generate_oltp_data(n_sales=n_sales, seed=seed)
    gen_seconds = time.perf_counter() - t

    t = time.perf_counter()
    oltp_counts = build_oltp_database(oltp_db, frames)
    load_seconds = time.perf_counter() - t

    report = run_etl(oltp_db, warehouse_db)
    report.steps.insert(0, ETLStep("Load OLTP database", load_seconds, f"{oltp_counts['sales']:,} sales rows"))
    report.steps.insert(0, ETLStep("Generate source data", gen_seconds, "synthetic retail transactions"))
    return oltp_counts, report


def warehouse_exists(oltp_db: Path = config.OLTP_DB_PATH, warehouse_db: Path = config.WAREHOUSE_DB_PATH) -> bool:
    """True when both databases exist and contain the expected tables."""
    if not (Path(oltp_db).exists() and Path(warehouse_db).exists()):
        return False
    try:
        with sqlite3.connect(warehouse_db) as conn:
            return conn.execute("SELECT COUNT(*) FROM mart_monthly_sales").fetchone()[0] > 0
    except sqlite3.Error:
        return False
