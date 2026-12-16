"""Sidebar controls shared by every hospital page."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from dmdw import config

FILTER_KEYS = ["f_dates", "f_departments", "f_types", "f_severity", "f_age", "f_insurance", "f_readmit"]
SETTINGS_KEYS = ["h_records", "h_seed"]


def persist_widget_state() -> None:
    """Keep filter values when the user visits a page where the widgets are not drawn."""
    for key in FILTER_KEYS + SETTINGS_KEYS:
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]


def dataset_settings() -> tuple[int, int]:
    st.session_state.setdefault("h_records", config.HOSPITAL_NUM_RECORDS)
    st.session_state.setdefault("h_seed", config.RANDOM_SEED)
    with st.sidebar.expander("⚙️ Dataset settings"):
        records = st.select_slider("Patient records", options=[1000, 2500, 5000, 7500, 10000], key="h_records")
        seed = st.number_input("Random seed", min_value=0, max_value=9999, key="h_seed")
        st.caption("Same seed → same data. Change it to simulate a different hospital.")
    return int(records), int(seed)


def _reset_filters() -> None:
    for key in FILTER_KEYS:
        st.session_state.pop(key, None)


def hospital_filters(df: pd.DataFrame) -> pd.DataFrame:
    """Draw the filter widgets and return the filtered frame."""
    sb = st.sidebar
    sb.markdown("### 🔎 Filters")

    min_d, max_d = df["admission_date"].min().date(), df["admission_date"].max().date()
    max_age = int(df["age"].max())
    # Defaults live in session state (not in `value=`) so values survive page switches without warnings.
    dates_state = st.session_state.get("f_dates")
    if not dates_state or any(d < min_d or d > max_d for d in dates_state):
        st.session_state["f_dates"] = (min_d, max_d)
    st.session_state.setdefault("f_age", (0, max_age))
    dates = sb.date_input("Admission date", min_value=min_d, max_value=max_d, key="f_dates")
    departments = sb.multiselect("Department", sorted(df["department"].unique()), key="f_departments",
                                 placeholder="All departments")
    types = sb.multiselect("Patient type", config.PATIENT_TYPES, key="f_types", placeholder="All types")
    severity = sb.multiselect("Severity", config.SEVERITY_LEVELS, key="f_severity", placeholder="All levels")
    age = sb.slider("Age", 0, max_age, key="f_age")
    insurance = sb.multiselect("Insurance", config.INSURANCE_TYPES, key="f_insurance", placeholder="All")
    readmit = sb.radio("Readmission", ["All", "Readmitted", "Not readmitted"], horizontal=True, key="f_readmit")
    sb.button("Reset filters", on_click=_reset_filters, width="stretch")

    mask = pd.Series(True, index=df.index)
    if isinstance(dates, (tuple, list)) and len(dates) == 2:
        start, end = dates
        mask &= df["admission_date"].dt.date.between(start, end)
    elif isinstance(dates, date):
        mask &= df["admission_date"].dt.date >= dates
    if departments:
        mask &= df["department"].isin(departments)
    if types:
        mask &= df["patient_type"].isin(types)
    if severity:
        mask &= df["severity"].isin(severity)
    mask &= df["age"].between(*age)
    if insurance:
        mask &= df["insurance"].isin(insurance)
    if readmit != "All":
        mask &= df["readmitted"] == (1 if readmit == "Readmitted" else 0)

    filtered = df[mask]
    sb.caption(f"Showing **{len(filtered):,}** of {len(df):,} records")
    sb.download_button(
        "⬇️ Download filtered CSV",
        data=filtered.to_csv(index=False).encode("utf-8"),
        file_name=f"hospital_filtered_{date.today():%Y%m%d}.csv",
        mime="text/csv",
        width="stretch",
    )
    return filtered
