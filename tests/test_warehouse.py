import sqlite3
from contextlib import closing

from dmdw.warehouse.benchmark import results_match, run_benchmark
from dmdw.warehouse.queries import load_queries


def scalar(db, sql):
    with closing(sqlite3.connect(db)) as conn:
        return conn.execute(sql).fetchone()[0]


def test_etl_row_counts(warehouse):
    assert warehouse["counts"]["sales"] == 5000
    assert scalar(warehouse["warehouse"], "SELECT COUNT(*) FROM fact_sales") == 5000
    assert scalar(warehouse["warehouse"], "SELECT COUNT(*) FROM dim_date") == 731
    # staging is truncated after the load
    assert scalar(warehouse["warehouse"], "SELECT COUNT(*) FROM stg_sales") == 0


def test_revenue_preserved_through_etl(warehouse):
    oltp = scalar(warehouse["oltp"], "SELECT ROUND(SUM(total_amount), 2) FROM sales")
    fact = scalar(warehouse["warehouse"], "SELECT ROUND(SUM(sales_amount), 2) FROM fact_sales")
    mart = scalar(warehouse["warehouse"], "SELECT ROUND(SUM(revenue), 2) FROM mart_monthly_sales")
    assert abs(oltp - fact) < 0.05
    assert abs(fact - mart) < 0.05


def test_no_orphan_foreign_keys(warehouse):
    orphans = scalar(
        warehouse["warehouse"],
        """SELECT COUNT(*) FROM fact_sales f
           LEFT JOIN dim_product p ON p.product_key = f.product_key
           LEFT JOIN dim_date d ON d.date_key = f.date_key
           WHERE p.product_key IS NULL OR d.date_key IS NULL""",
    )
    assert orphans == 0


def test_named_queries_exist():
    assert {"q1_total_sales_by_location", "q2_max_sales_over_time"} <= set(load_queries("oltp"))
    assert "q3_revenue_by_region_category_mart" in load_queries("star")


def test_oltp_and_star_give_identical_answers(warehouse):
    table, matches = run_benchmark(
        {"product_id": 1, "location_id": 1}, runs=1,
        oltp_db=warehouse["oltp"], warehouse_db=warehouse["warehouse"],
    )
    assert matches and all(matches.values())
    assert {"OLTP (3NF)", "Star schema"} <= set(table["schema"])


def test_results_match_detects_difference():
    import pandas as pd

    a = pd.DataFrame({"x": [1, 2]})
    assert results_match(a, a.copy())
    assert not results_match(a, pd.DataFrame({"x": [1, 3]}))
