"""Landing page."""

from __future__ import annotations

import streamlit as st

from dashboard import data
from dashboard.theme import money
from dmdw import config
from dmdw.hospital import analytics

ARCHITECTURE_DOT = """
digraph { rankdir=LR; bgcolor="transparent"; compound=true; nodesep=0.35;
  node [shape=box, style="rounded,filled", fillcolor="#1e293b", fontcolor="#e2e8f0", color="#00C0FF", fontname="Helvetica", fontsize=11];
  edge [color="#94a3b8", fontcolor="#cbd5e1", fontname="Helvetica", fontsize=10];
  subgraph cluster_dm { label="Data Mining · hospital"; fontcolor="#94a3b8"; color="#334155";
    hgen [label="Synthetic patient\\nepisodes"]; feat [label="Features &\\nNLP sentiment"];
    ml [label="Readmission models\\nLR · RF · GBM · TabNet"]; km [label="K-Means\\nsegmentation"]; fc [label="Demand\\nforecasting"];
    hgen -> feat -> ml; feat -> km; hgen -> fc; }
  subgraph cluster_dw { label="Data Warehousing · retail sales"; fontcolor="#94a3b8"; color="#334155";
    oltp [label="OLTP (3NF)", color="#FF8A5B"]; stg [label="Staging"]; star [label="Star schema"]; mart [label="Data mart", color="#7BD389"];
    oltp -> stg -> star -> mart; }
  dash [label="Streamlit\\ndashboard", fillcolor="#0c4a6e"];
  ml -> dash; km -> dash; fc -> dash; star -> dash; mart -> dash;
}"""


def home() -> None:
    st.title("🏥 DMDW Analytics Platform")
    st.markdown(
        '<p class="page-subtitle">A Data Mining & Data Warehousing project: hospital intelligence powered by machine '
        "learning, and a retail sales warehouse built from an OLTP database through an ETL pipeline into a star schema.</p>",
        unsafe_allow_html=True,
    )

    full = st.session_state["_hospital_full"]
    k = analytics.compute_kpis(full)
    sales = data.wh_query("SELECT SUM(revenue) AS revenue, SUM(transactions) AS txns FROM mart_monthly_sales").iloc[0]

    left, right = st.columns(2)
    with left, st.container(border=True):
        st.subheader("🩺 Data Mining - Hospital")
        c = st.columns(3)
        c[0].metric("Patient episodes", f"{k.total_patients:,}")
        c[1].metric("Readmission rate", f"{k.readmission_rate:.1f}%")
        c[2].metric("Revenue (LKR)", money(k.total_revenue, currency="").strip())
        st.markdown(
            "- **Executive / Operations / Finance** - KPIs, bed census, billing\n"
            "- **Clinical AI** - readmission risk models with ROC-AUC ≈ 0.8 and a live risk calculator\n"
            "- **Segmentation** - K-Means patient clusters\n"
            "- **NLP** - sentiment of doctor notes & feedback\n"
            "- **Forecasting** - back-tested demand forecast + bed planning"
        )
    with right, st.container(border=True):
        st.subheader("🏬 Data Warehousing - Retail sales")
        c = st.columns(3)
        c[0].metric("Sales lines", f"{int(sales['txns']):,}")
        c[1].metric("Revenue (LKR)", money(sales["revenue"], currency="").strip())
        c[2].metric("Stores", "20")
        st.markdown(
            "- **OLTP → staging → star schema → data mart** ETL written in SQL\n"
            "- **Sales overview** - dashboards served from the data mart\n"
            "- **Query explorer** - same question on OLTP and star, answers verified equal\n"
            "- **Benchmark** - measured speed-ups, query plans and schema diagrams\n"
            "- MySQL versions of both schemas included"
        )

    st.subheader("Architecture")
    st.graphviz_chart(ARCHITECTURE_DOT)
    st.caption(f"All data is synthetic and reproducible (seed {config.RANDOM_SEED}). Use the sidebar to navigate; "
               "hospital pages share the filters shown in the sidebar.")
