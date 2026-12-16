"""Sales data-warehouse pages (data-warehousing module)."""

from __future__ import annotations

import time
from datetime import date

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard import data
from dashboard.theme import ACCENT, money, page_header, show
from dmdw import config
from dmdw.warehouse import queries
from dmdw.warehouse.benchmark import results_match
from dmdw.warehouse.queries import QUERY_TITLES

SCHEMA_COLORS = {"OLTP (3NF)": "#FF8A5B", "Star schema": ACCENT, "Data mart": "#7BD389"}


def _filters_sql(years: list[int], regions: list[str]) -> tuple[str, tuple]:
    clauses, params = [], []
    if years:
        clauses.append(f"year IN ({','.join('?' * len(years))})")
        params += years
    if regions:
        clauses.append(f"region IN ({','.join('?' * len(regions))})")
        params += regions
    return ("WHERE " + " AND ".join(clauses)) if clauses else "", tuple(params)


def _mart(sql_tail: str, years: list[int], regions: list[str], select: str) -> pd.DataFrame:
    where, params = _filters_sql(years, regions)
    sql = f"SELECT {select} FROM mart_monthly_sales {where} {sql_tail}"
    return queries.run_query(config.WAREHOUSE_DB_PATH, sql, list(params))


# ==========================================================================
# Sales overview (answered from the data mart)
# ==========================================================================
def sales_overview() -> None:
    page_header("🏬 Sales Overview", "Business view of the retail chain, served from the pre-aggregated sales data mart.")
    years_all = data.wh_query("SELECT DISTINCT year FROM mart_monthly_sales ORDER BY year")["year"].tolist()
    regions_all = data.wh_query("SELECT DISTINCT region FROM mart_monthly_sales ORDER BY region")["region"].tolist()
    c = st.columns([1, 2])
    years = c[0].multiselect("Year", years_all, placeholder="All years")
    regions = c[1].multiselect("Region", regions_all, placeholder="All regions")

    kpi = _mart("", years, regions, "SUM(revenue) AS revenue, SUM(transactions) AS txns, SUM(quantity) AS units, SUM(discount) AS discount").iloc[0]
    if not kpi["txns"]:
        st.warning("No sales for this selection.")
        return
    c = st.columns(5)
    c[0].metric("Revenue", money(kpi["revenue"]))
    c[1].metric("Transactions", f"{int(kpi['txns']):,}")
    c[2].metric("Units sold", f"{int(kpi['units']):,}")
    c[3].metric("Avg transaction", money(kpi["revenue"] / kpi["txns"]))
    c[4].metric("Discounts given", money(kpi["discount"]))

    monthly = _mart("GROUP BY year, month ORDER BY year, month", years, regions, "year, month, SUM(revenue) AS revenue")
    monthly["month_name"] = pd.to_datetime(monthly["month"], format="%m").dt.strftime("%b")
    fig = px.line(monthly, x="month_name", y="revenue", color=monthly["year"].astype(str), markers=True,
                  title="Monthly revenue - year over year", labels={"revenue": "Revenue (LKR)", "month_name": "", "color": "Year"})
    show(fig, 360)

    left, right = st.columns(2)
    with left:
        tree = _mart("GROUP BY region, category", years, regions, "region, category, SUM(revenue) AS revenue")
        fig = px.treemap(tree, path=[px.Constant("All regions"), "region", "category"], values="revenue",
                         title="Revenue by region → category", color="revenue", color_continuous_scale="Blues")
        fig.update_layout(coloraxis_showscale=False)
        show(fig, 420)
    with right:
        stores = _mart("GROUP BY store_name, region ORDER BY revenue DESC", years, regions,
                       "store_name, region, SUM(revenue) AS revenue")
        fig = px.bar(stores.head(12).sort_values("revenue"), x="revenue", y="store_name", color="region", orientation="h",
                     title="Top stores by revenue", labels={"revenue": "Revenue (LKR)", "store_name": ""})
        fig.update_yaxes(categoryorder="total ascending")
        show(fig, 420)

    left, right = st.columns(2)
    with left:
        prods = _mart("GROUP BY product_name, category ORDER BY revenue DESC LIMIT 10", years, regions,
                      "product_name, category, SUM(revenue) AS revenue, SUM(quantity) AS units")
        fig = px.bar(prods.sort_values("revenue"), x="revenue", y="product_name", color="category", orientation="h",
                     title="Top 10 products by revenue", labels={"revenue": "Revenue (LKR)", "product_name": ""},
                     hover_data=["units"])
        fig.update_yaxes(categoryorder="total ascending")
        show(fig, 420)
    with right:
        # Detail-level questions go to the star schema itself
        where, params = _filters_sql(years, regions)
        where = where.replace("year", "d.year").replace("region", "l.region")
        dow = data.wh_query(
            f"""SELECT d.day_name, d.day_of_week, f.sales_channel, SUM(f.sales_amount) AS revenue
                FROM fact_sales f JOIN dim_date d ON d.date_key = f.date_key
                JOIN dim_location l ON l.location_key = f.location_key {where}
                GROUP BY d.day_of_week, f.sales_channel ORDER BY d.day_of_week""",
            params,
        )
        dow["order"] = (dow["day_of_week"] + 6) % 7  # Monday first
        dow = dow.sort_values("order")
        fig = px.bar(dow, x="day_name", y="revenue", color="sales_channel", title="Revenue by weekday and channel",
                     labels={"revenue": "Revenue (LKR)", "day_name": "", "sales_channel": "Channel"})
        show(fig, 420)


# ==========================================================================
# Query explorer: OLTP vs star, side by side
# ==========================================================================
def query_explorer() -> None:
    page_header("🔍 Query Explorer", "Ask the assignment questions against both schemas and compare answers, speed and query plans.")
    products = data.wh_query("SELECT product_id, product_name, category FROM dim_product ORDER BY product_id")
    locations = data.wh_query("SELECT location_id, store_name, city FROM dim_location ORDER BY location_id")
    bounds = data.wh_query("SELECT MIN(full_date) AS lo, MAX(full_date) AS hi FROM dim_date").iloc[0]
    lo, hi = date.fromisoformat(bounds["lo"]), date.fromisoformat(bounds["hi"])

    c = st.columns([2, 2, 2])
    best_seller = data.wh_query("SELECT p.product_id FROM mart_monthly_sales m JOIN dim_product p USING (product_key) "
                                "GROUP BY p.product_id ORDER BY SUM(m.transactions) DESC LIMIT 1")["product_id"].iloc[0]
    best_idx = int(products.index[products["product_id"] == best_seller][0]) if (products["product_id"] == best_seller).any() else 0
    pid = c[0].selectbox("Product", products["product_id"], index=best_idx,
                         format_func=lambda i: products.set_index("product_id").loc[i, "product_name"])
    lid = c[1].selectbox("Location (for Q2)", locations["location_id"],
                         format_func=lambda i: locations.set_index("location_id").loc[i, "store_name"])
    period = c[2].date_input("Period", value=(lo, hi), min_value=lo, max_value=hi)
    if not (isinstance(period, (tuple, list)) and len(period) == 2):
        st.info("Pick an end date to complete the period.")
        return
    params = {"product_id": int(pid), "location_id": int(lid),
              "start_date": period[0].isoformat(), "end_date": period[1].isoformat()}

    oltp_q, star_q = queries.load_queries("oltp"), queries.load_queries("star")
    for name in ["q1_total_sales_by_location", "q2_max_sales_over_time"]:
        st.subheader(QUERY_TITLES[name])
        cols = st.columns(2)
        answers = []
        for col, schema, db, sql in (
            (cols[0], "OLTP (3NF)", config.OLTP_DB_PATH, oltp_q[name]),
            (cols[1], "Star schema", config.WAREHOUSE_DB_PATH, star_q[name]),
        ):
            used = {k: v for k, v in params.items() if f":{k}" in sql}
            t0 = time.perf_counter()
            result = queries.run_query(db, sql, used)
            ms = (time.perf_counter() - t0) * 1000
            answers.append(result)
            with col:
                st.markdown(f"**{schema}** · {len(result)} rows · {ms:.1f} ms")
                st.dataframe(result, hide_index=True, height=260)
                with st.expander("SQL & query plan"):
                    st.code(sql, language="sql")
                    st.code("\n".join(queries.explain(db, sql, used)), language="text")
        same = results_match(answers[0], answers[1])
        (st.success if same else st.error)("Both schemas return the same answer ✅" if same else "Answers differ ❌")

        if name == "q2_max_sales_over_time" and not answers[1].empty:
            res = answers[1].copy()
            res["period"] = res["year"].astype(str) + "-" + res["month"].astype(str).str.zfill(2)
            peak = res.loc[res["total_quantity"].idxmax()]
            st.markdown(f"📌 Peak month: **{peak['period']}** with **{int(peak['total_quantity'])}** units "
                        f"across {int(peak['transactions'])} sales (largest single sale: {int(peak['max_quantity_single_sale'])} units).")
            fig = go.Figure()
            fig.add_bar(x=res["period"], y=res["total_quantity"], name="Units sold", marker_color=ACCENT)
            fig.add_scatter(x=res["period"], y=res["max_quantity_single_sale"], name="Largest single sale",
                            mode="lines+markers", line=dict(color="#FF8A5B"))
            fig.update_layout(title="Monthly units sold at the selected store", yaxis_title="Units")
            fig.update_xaxes(type="category")
            show(fig, 320)
        elif name == "q1_total_sales_by_location" and not answers[1].empty:
            fig = px.bar(answers[1], x="store_name", y="total_sales", color="region",
                         title="Total sales of the product by store", labels={"total_sales": "Sales (LKR)", "store_name": ""})
            show(fig, 320)


# ==========================================================================
# Benchmark, schema and ETL
# ==========================================================================
OLTP_DOT = """
digraph { rankdir=LR; bgcolor="transparent";
  node [shape=record, style="rounded,filled", fillcolor="#1e293b", fontcolor="#e2e8f0", color="#FF8A5B", fontname="Helvetica", fontsize=11];
  edge [color="#94a3b8", arrowhead=crow, arrowtail=none, dir=both];
  category [label="{category|PK category_id\\lcategory_name\\l}"];
  product  [label="{product|PK product_id\\lFK category_id\\lproduct_name\\lbrand\\lunit_price\\l}"];
  customer [label="{customer|PK customer_id\\lcustomer_name\\lgender, email, phone\\lsegment\\lregistration_date\\l}"];
  location [label="{location|PK location_id\\lstore_name\\lcity, province\\lregion, store_type\\l}"];
  sales    [label="{sales|PK sales_id\\lFK product_id\\lFK customer_id\\lFK location_id\\ltransaction_date\\lquantity, unit_price\\ldiscount_pct, total_amount\\lpayment_method, sales_channel\\l}"];
  category -> product; product -> sales; customer -> sales; location -> sales;
}"""

STAR_DOT = """
digraph { layout=neato; bgcolor="transparent"; overlap=false;
  node [shape=record, style="rounded,filled", fillcolor="#1e293b", fontcolor="#e2e8f0", color="#00C0FF", fontname="Helvetica", fontsize=11];
  edge [color="#94a3b8", len=2.2];
  fact [pos="0,0!", fillcolor="#0c4a6e", label="{fact_sales|PK sales_key\\lsales_id (degenerate)\\lFK date_key\\lFK product_key\\lFK customer_key\\lFK location_key\\lquantity, unit_price\\ldiscount_amount\\lsales_amount\\l}"];
  d [pos="-3.3,1.4!", label="{dim_date|PK date_key (yyyymmdd)\\lfull_date, day_name\\lweek, month, quarter\\lyear, is_weekend\\l}"];
  p [pos="3.3,1.4!", label="{dim_product|PK product_key\\lproduct_id (NK)\\lproduct_name\\lcategory, brand\\l}"];
  c [pos="-3.3,-1.4!", label="{dim_customer|PK customer_key\\lcustomer_id (NK)\\lname, gender\\lsegment\\l}"];
  l [pos="3.3,-1.4!", label="{dim_location|PK location_key\\llocation_id (NK)\\lstore, city\\lprovince, region\\l}"];
  d -> fact; p -> fact; c -> fact; l -> fact;
}"""

PIPELINE_DOT = """
digraph { rankdir=LR; bgcolor="transparent";
  node [shape=box, style="rounded,filled", fillcolor="#1e293b", fontcolor="#e2e8f0", color="#00C0FF", fontname="Helvetica", fontsize=11];
  edge [color="#94a3b8", fontcolor="#cbd5e1", fontname="Helvetica", fontsize=10];
  gen [label="Synthetic\\nretail data"]; oltp [label="OLTP DB\\n(3NF)", color="#FF8A5B"];
  stg [label="Staging\\nstg_*"]; star [label="Star schema\\nfacts + dims"]; mart [label="Data mart\\nmonthly sales", color="#7BD389"];
  dash [label="Dashboard\\n& SQL"];
  gen -> oltp [label=" load"]; oltp -> stg [label=" extract"]; stg -> star [label=" transform\\n& load"];
  star -> mart [label=" aggregate"]; star -> dash; mart -> dash;
}"""


def benchmark_and_schema() -> None:
    page_header("⚡ Warehouse Design & Benchmark", "Schema design, the ETL pipeline and measured OLTP-vs-star performance.")
    tab_bench, tab_schema, tab_etl = st.tabs(["⏱️ Benchmark", "🗺️ Schemas", "🔄 ETL pipeline"])

    with tab_bench:
        c = st.columns([1, 1, 1, 2])
        pid = c[0].number_input("Product id", 1, config.WAREHOUSE_NUM_PRODUCTS, 1)
        lid = c[1].number_input("Location id", 1, 20, 1)
        runs = c[2].slider("Timed runs", 3, 20, config.BENCHMARK_RUNS)
        c[3].write("")
        go_btn = c[3].button("▶ Run benchmark", type="primary")
        if go_btn or "bench" not in st.session_state:
            st.session_state["bench"] = data.run_benchmark(
                (("product_id", int(pid)), ("location_id", int(lid))), int(runs))
        table, matches = st.session_state["bench"]

        short = {"q1_total_sales_by_location": "Q1 · sales by location", "q2_max_sales_over_time": "Q2 · max sales over time",
                 "q3_revenue_by_region_category": "Q3 · revenue roll-up"}
        fig = px.bar(table.assign(label=table["query"].map(short)), x="median_ms", y="label", color="schema", orientation="h", barmode="group", log_x=True,
                     color_discrete_map=SCHEMA_COLORS, text=table["median_ms"].map(lambda v: f"{v:.2f} ms"),
                     title="Median query time (log scale - shorter is faster)",
                     labels={"median_ms": "Milliseconds", "label": "", "schema": "Schema"})
        fig.update_layout(yaxis=dict(autorange="reversed"))
        show(fig, 380)

        cols = st.columns(len(QUERY_TITLES))
        for col, (name, grp) in zip(cols, table.groupby("query", sort=False)):
            oltp = grp.loc[grp["schema"] == "OLTP (3NF)", "median_ms"].iloc[0]
            best = grp.loc[grp["median_ms"].idxmin()]
            speedup = oltp / best["median_ms"]
            col.metric(QUERY_TITLES[name].split(" · ")[0] + f" · fastest: {best['schema']}",
                       f"{speedup:.1f}× faster" if best["schema"] != "OLTP (3NF)" else "OLTP fastest",
                       "same answer ✅" if matches[name] else "answers differ ❌", delta_color="off")
        st.dataframe(table.drop(columns="query"), hide_index=True, column_config={
            c: st.column_config.NumberColumn(c, format="%.3f") for c in ["median_ms", "mean_ms", "min_ms", "max_ms"]})
        st.markdown(
            "- **Q1/Q2 (selective):** both schemas use indexes; the star schema filters the fact table directly on its "
            "smart `yyyymmdd` date key through the composite `(product, location, date)` index.\n"
            "- **Q3 (roll-up):** the OLTP query joins four normalised tables and parses dates on every row; the star "
            "schema joins small dimensions with pre-computed calendar attributes, and the **data mart** answers from a "
            "pre-aggregated table - the classic reason to build a warehouse."
        )

    with tab_schema:
        st.markdown("#### OLTP · normalised (3NF)")
        st.graphviz_chart(OLTP_DOT)
        st.caption("Optimised for writes and integrity: no redundancy, category lives in its own table.")
        st.markdown("#### Star schema · dimensional")
        st.graphviz_chart(STAR_DOT)
        st.caption("Optimised for reads: one fact table, denormalised dimensions, surrogate keys, smart date keys.")
        counts = data.wh_query(
            "SELECT 'dim_date' AS tbl, COUNT(*) AS rows FROM dim_date UNION ALL "
            "SELECT 'dim_product', COUNT(*) FROM dim_product UNION ALL "
            "SELECT 'dim_customer', COUNT(*) FROM dim_customer UNION ALL "
            "SELECT 'dim_location', COUNT(*) FROM dim_location UNION ALL "
            "SELECT 'fact_sales', COUNT(*) FROM fact_sales UNION ALL "
            "SELECT 'mart_monthly_sales', COUNT(*) FROM mart_monthly_sales")
        st.dataframe(counts, hide_index=True, column_config={"rows": st.column_config.NumberColumn("Rows", format="localized")})

    with tab_etl:
        st.graphviz_chart(PIPELINE_DOT)
        report = st.session_state.get("last_etl_report") or st.session_state.get("first_etl_report")
        if report is not None:
            st.markdown(f"**Last ETL run** - {report.total_seconds:.1f}s total")
            fig = px.bar(report.as_frame(), x="seconds", y="step", orientation="h", text="detail",
                         color_discrete_sequence=[ACCENT], labels={"step": "", "seconds": "Seconds"})
            fig.update_layout(yaxis=dict(autorange="reversed"))
            show(fig, 320)
        else:
            st.info("The warehouse was already built. Rebuild it below to see a timed ETL run.")
        with st.form("rebuild"):
            n_sales = st.select_slider("Sales rows to generate", [20_000, 50_000, 100_000, 250_000, 500_000],
                                       value=config.WAREHOUSE_NUM_SALES)
            if st.form_submit_button("🔄 Rebuild OLTP + warehouse", type="primary"):
                with st.spinner("Running the ETL pipeline ..."):
                    data.rebuild_warehouse(int(n_sales))
                st.session_state.pop("bench", None)
                st.rerun()
        st.caption("SQL lives in `sql/warehouse/`: staging → star schema → transform & load → data mart.")
