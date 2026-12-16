"""DMDW Analytics Platform - Streamlit entry point.

Run with:
    streamlit run app.py
"""

from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="DMDW Analytics Platform", page_icon="🏥", layout="wide")

from dashboard import data, filters  # noqa: E402  (set_page_config must run first)
from dashboard.theme import apply_theme  # noqa: E402
from dashboard.views import home, hospital, warehouse  # noqa: E402
from dmdw import config  # noqa: E402

apply_theme()
filters.persist_widget_state()

# ---- One-time setup: build the warehouse databases if they do not exist ----
first_build = data.ensure_warehouse()
if first_build is not None:
    st.session_state.setdefault("first_etl_report", first_build)

# ---- Navigation -------------------------------------------------------------
home_page = st.Page(home.home, title="Home", icon="🏠", url_path="home", default=True)
hospital_pages = [
    st.Page(hospital.executive, title="Executive Overview", icon="📊", url_path="executive"),
    st.Page(hospital.operations, title="Operations", icon="🛏️", url_path="operations"),
    st.Page(hospital.finance, title="Finance", icon="💰", url_path="finance"),
    st.Page(hospital.clinical_ai, title="Clinical AI", icon="🤖", url_path="clinical-ai"),
    st.Page(hospital.segments, title="Patient Segments", icon="🧩", url_path="segments"),
    st.Page(hospital.nlp_insights, title="NLP Insights", icon="📝", url_path="nlp"),
    st.Page(hospital.forecasting, title="Forecasting", icon="🔮", url_path="forecasting"),
]
warehouse_pages = [
    st.Page(warehouse.sales_overview, title="Sales Overview", icon="🏬", url_path="sales"),
    st.Page(warehouse.query_explorer, title="Query Explorer", icon="🔍", url_path="queries"),
    st.Page(warehouse.benchmark_and_schema, title="Design & Benchmark", icon="⚡", url_path="benchmark"),
]
page = st.navigation(
    {"Overview": [home_page], "Data Mining · Hospital": hospital_pages, "Data Warehousing · Sales": warehouse_pages}
)

# ---- Hospital data + shared sidebar filters ------------------------------------
records, seed = filters.dataset_settings() if page in hospital_pages else (
    int(st.session_state.get("h_records", config.HOSPITAL_NUM_RECORDS)),
    int(st.session_state.get("h_seed", config.RANDOM_SEED)),
)
full_df = data.hospital_data(records, seed)
st.session_state["_hospital_full"] = full_df
st.session_state["_hospital_filtered"] = filters.hospital_filters(full_df) if page in hospital_pages else full_df

st.sidebar.divider()
st.sidebar.caption("DMDW Analytics Platform · synthetic data for demonstration only")

page.run()
