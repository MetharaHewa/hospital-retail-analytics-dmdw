"""Cached data access for the dashboard.

Expensive work (data generation, model training, building the warehouse)
runs once per session/server and is then served from Streamlit's cache.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dmdw import config
from dmdw.hospital import analytics, models, nlp
from dmdw.hospital.data_generator import generate_hospital_data
from dmdw.warehouse import benchmark, etl, queries


# --------------------------------------------------------------------------
# Hospital
# --------------------------------------------------------------------------
@st.cache_data(show_spinner="Generating synthetic hospital records ...")
def hospital_data(num_records: int = config.HOSPITAL_NUM_RECORDS, seed: int = config.RANDOM_SEED) -> pd.DataFrame:
    df = generate_hospital_data(num_records=num_records, seed=seed)
    return nlp.add_sentiment(df, "doctor_notes", "note")


@st.cache_resource(show_spinner="Training readmission models ...")
def trained_models(num_records: int, seed: int, include_tabnet: bool = False) -> models.TrainingResult:
    # Models always train on the full dataset (not the filtered view) so they stay stable.
    return models.train_models(hospital_data(num_records, seed), include_tabnet=include_tabnet)


@st.cache_data(show_spinner="Clustering patients ...")
def patient_segments(df: pd.DataFrame, k: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    return analytics.segment_patients(df, n_segments=k)


# --------------------------------------------------------------------------
# Warehouse
# --------------------------------------------------------------------------
@st.cache_resource(show_spinner="Building OLTP database and running the ETL pipeline (first run only) ...")
def ensure_warehouse() -> etl.ETLReport | None:
    """Build the databases if they are missing. Returns the ETL report when a build ran."""
    if etl.warehouse_exists():
        return None
    _, report = etl.build_all()
    return report


def rebuild_warehouse(n_sales: int) -> etl.ETLReport:
    _, report = etl.build_all(n_sales=n_sales)
    st.cache_data.clear()
    st.cache_resource.clear()
    st.session_state["last_etl_report"] = report
    return report


@st.cache_data(show_spinner=False)
def wh_query(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Run SQL against the warehouse. ``params`` are positional ``?`` values (a tuple, so it is hashable)."""
    return queries.run_query(config.WAREHOUSE_DB_PATH, sql, list(params))


@st.cache_data(show_spinner="Running benchmark ...")
def run_benchmark(params: tuple, runs: int) -> tuple[pd.DataFrame, dict[str, bool]]:
    return benchmark.run_benchmark(dict(params), runs=runs)
