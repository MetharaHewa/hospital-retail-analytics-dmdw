"""Hospital analytics pages (data-mining module)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard import data
from dashboard.theme import (
    ACCENT,
    BAD,
    GOOD,
    MUTED,
    PALETTE,
    RISK_COLORS,
    SENTIMENT_COLORS,
    SEVERITY_COLORS,
    WARN,
    money,
    page_header,
    show,
)
from dmdw import config
from dmdw.hospital import analytics, models, nlp

DOW = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _ctx() -> tuple[pd.DataFrame, pd.DataFrame]:
    """(full dataset, filtered dataset) prepared by app.py."""
    return st.session_state["_hospital_full"], st.session_state["_hospital_filtered"]


def _guard(df: pd.DataFrame, minimum: int = 1) -> bool:
    if len(df) < minimum:
        st.warning("No records match the current filters. Widen the filters in the sidebar.")
        return False
    return True


# ==========================================================================
# Executive overview
# ==========================================================================
def executive() -> None:
    full, df = _ctx()
    page_header("📊 Executive Overview", "Headline KPIs, patient mix and trends for the selected period.")
    if not _guard(df):
        return
    k = analytics.compute_kpis(df, full)

    if k.avg_occupancy_pct > config.OCCUPANCY_ALERT_PCT:
        st.error(f"🛏️ Average bed occupancy is **{k.avg_occupancy_pct:.0f}%** (alert threshold {config.OCCUPANCY_ALERT_PCT:.0f}%).")
    if k.readmission_rate > config.READMISSION_ALERT_PCT:
        st.warning(f"🔁 Readmission rate is **{k.readmission_rate:.1f}%** (alert threshold {config.READMISSION_ALERT_PCT:.0f}%).")

    filtered = len(df) < len(full)
    readmit_delta = f"{k.readmission_rate - full['readmitted'].mean() * 100:+.1f} pts vs hospital" if filtered else None
    c = st.columns(5)
    c[0].metric("Patients", f"{k.total_patients:,}", f"{k.total_patients / len(full):.0%} of all records" if filtered else None,
                delta_color="off")
    c[1].metric("Admitted", f"{k.admitted:,}")
    c[2].metric("OPD", f"{k.opd:,}")
    c[3].metric("Emergency", f"{k.emergency:,}")
    c[4].metric("Treatment success", f"{k.treatment_success_rate:.1f}%")
    c = st.columns(5)
    c[0].metric("Readmission rate", f"{k.readmission_rate:.1f}%", readmit_delta, delta_color="inverse")
    c[1].metric("Avg length of stay", f"{k.avg_length_of_stay:.1f} days", help="In-patients only")
    c[2].metric("Avg bill", money(k.avg_bill))
    c[3].metric("Total revenue", money(k.total_revenue))
    c[4].metric("Avg bed occupancy", f"{k.avg_occupancy_pct:.0f}%", help=f"Whole hospital, capacity {config.BED_CAPACITY} beds")

    left, right = st.columns([3, 2])
    with left:
        by_dept = df.groupby(["department", "patient_type"]).size().reset_index(name="patients")
        order = df["department"].value_counts().index.tolist()
        fig = px.bar(by_dept, x="patients", y="department", color="patient_type", orientation="h",
                     category_orders={"department": order}, title="Patients by department and type",
                     labels={"patients": "Patients", "department": "", "patient_type": "Type"})
        show(fig, 380)
    with right:
        sev = df["severity"].value_counts().reindex(config.SEVERITY_LEVELS).reset_index()
        fig = px.pie(sev, names="severity", values="count", hole=0.55, title="Case severity mix",
                     color="severity", color_discrete_map=SEVERITY_COLORS)
        fig.update_traces(textinfo="percent+label", sort=False)
        show(fig, 380)

    vol = analytics.daily_volume(df)
    fig = go.Figure()
    fig.add_bar(x=vol.index, y=vol.values, name="Daily arrivals", marker_color="rgba(0,192,255,0.35)")
    fig.add_scatter(x=vol.index, y=vol.rolling(7, min_periods=1).mean(), name="7-day average",
                    line=dict(color=ACCENT, width=3))
    fig.update_layout(title="Daily patient arrivals", yaxis_title="Patients")
    show(fig, 340)

    left, right = st.columns(2)
    with left:
        rates = analytics.rate_by(df, "department")
        fig = px.bar(rates, x="department", y="rate", title="Readmission rate by department",
                     labels={"rate": "Readmission rate (%)", "department": ""}, color_discrete_sequence=[BAD],
                     hover_data={"patients": True})
        fig.add_hline(y=k.readmission_rate, line_dash="dot", line_color=MUTED,
                      annotation_text=f"selection avg {k.readmission_rate:.1f}%")
        show(fig, 360)
    with right:
        fig = px.histogram(df, x="age", color="gender", nbins=24, barmode="stack",
                           title="Age distribution", labels={"age": "Age", "gender": "Gender"})
        fig.update_layout(yaxis_title="Patients")
        show(fig, 360)


# ==========================================================================
# Operations
# ==========================================================================
def operations() -> None:
    full, df = _ctx()
    page_header("🛏️ Operations", "Bed occupancy, arrival patterns, length of stay and workload.")
    if not _guard(df):
        return

    census = analytics.daily_bed_census(full)
    fig = go.Figure()
    fig.add_scatter(x=census["date"], y=census["occupied_beds"], fill="tozeroy", name="Occupied beds",
                    line=dict(color=ACCENT), fillcolor="rgba(0,192,255,0.15)")
    fig.add_hline(y=config.BED_CAPACITY, line_color=BAD, annotation_text=f"Capacity ({config.BED_CAPACITY})")
    fig.add_hline(y=config.BED_CAPACITY * config.OCCUPANCY_ALERT_PCT / 100, line_dash="dot", line_color=WARN,
                  annotation_text=f"{config.OCCUPANCY_ALERT_PCT:.0f}% alert")
    fig.update_layout(title="Daily bed census (whole hospital)", yaxis_title="Beds")
    show(fig, 340)
    st.caption("Census = patients with admission ≤ day < discharge. The first days of the window are excluded "
               "because patients admitted before the data window are not in the dataset.")

    left, right = st.columns(2)
    with left:
        heat = df.assign(dow=df["admission_date"].dt.day_name(), hour=df["admission_date"].dt.hour)
        pivot = heat.pivot_table(index="dow", columns="hour", values="patient_id", aggfunc="count", fill_value=0)
        pivot = pivot.reindex(DOW)
        fig = px.imshow(pivot, aspect="auto", color_continuous_scale="Blues", title="Arrivals by weekday and hour",
                        labels=dict(x="Hour of day", y="", color="Patients"))
        show(fig, 360)
    with right:
        inp = df[df["length_of_stay"] > 0]
        los = inp.groupby(["department", "severity"], observed=True)["length_of_stay"].mean().reset_index()
        fig = px.bar(los, x="department", y="length_of_stay", color="severity", barmode="group",
                     color_discrete_map=SEVERITY_COLORS, title="Average length of stay by department & severity",
                     labels={"length_of_stay": "Days", "department": ""})
        show(fig, 360)

    left, right = st.columns(2)
    with left:
        docs = df.groupby(["doctor", "department"]).size().reset_index(name="patients")
        docs = docs.nlargest(15, "patients").sort_values("patients")
        fig = px.bar(docs, x="patients", y="doctor", color="department", orientation="h",
                     title="Top 15 doctors by caseload", labels={"doctor": "", "patients": "Patients"})
        show(fig, 460)
    with right:
        mix = (df.groupby(["patient_type", "severity"], observed=True).size()
                 .groupby(level=0).transform(lambda s: s / s.sum() * 100).reset_index(name="share"))
        fig = px.bar(mix, x="patient_type", y="share", color="severity", color_discrete_map=SEVERITY_COLORS,
                     title="Severity mix by patient type", labels={"share": "% of patients", "patient_type": ""})
        show(fig, 460)


# ==========================================================================
# Finance
# ==========================================================================
def finance() -> None:
    _, df = _ctx()
    page_header("💰 Financial Analytics", "Revenue, billing and collections (amounts in LKR).")
    if not _guard(df):
        return

    paid = df.loc[df["payment_status"] == "Paid", "bill_amount"].sum()
    pending = df.loc[df["payment_status"] == "Pending", "bill_amount"].sum()
    claims = df.loc[df["payment_status"] == "Insurance Claim", "bill_amount"].sum()
    total = df["bill_amount"].sum()
    c = st.columns(5)
    c[0].metric("Total billed", money(total))
    c[1].metric("Collected", money(paid))
    c[2].metric("Pending", money(pending))
    c[3].metric("Insurance claims", money(claims))
    c[4].metric("Collection rate", f"{paid / total:.0%}" if total else "–")

    left, right = st.columns([3, 2])
    with left:
        months = df["admission_date"].dt.to_period("M")
        lo, hi = df["admission_date"].min(), df["admission_date"].max()
        complete = months[(months.dt.start_time >= lo.normalize()) & (months.dt.end_time <= hi + pd.Timedelta(days=1))]
        monthly = (df[months.isin(complete.unique())].assign(month=months.dt.to_timestamp())
                     .groupby(["month", "patient_type"])["bill_amount"].sum().reset_index())
        fig = px.area(monthly, x="month", y="bill_amount", color="patient_type", title="Monthly revenue by patient type (complete months)",
                      labels={"bill_amount": "Revenue (LKR)", "month": ""})
        show(fig, 360)
    with right:
        ins = df.groupby("insurance")["bill_amount"].sum().reset_index()
        fig = px.pie(ins, names="insurance", values="bill_amount", hole=0.55, title="Revenue by payer")
        show(fig, 360)

    left, right = st.columns(2)
    with left:
        rev = df.groupby("department")["bill_amount"].agg(["sum", "mean"]).reset_index().sort_values("sum")
        fig = px.bar(rev, x="sum", y="department", orientation="h", title="Revenue by department",
                     labels={"sum": "Revenue (LKR)", "department": ""}, color_discrete_sequence=[ACCENT],
                     hover_data={"mean": ":,.0f"})
        show(fig, 380)
    with right:
        status = df.groupby(["insurance", "payment_status"])["bill_amount"].sum().reset_index()
        fig = px.bar(status, x="insurance", y="bill_amount", color="payment_status", title="Payment status by payer",
                     labels={"bill_amount": "Amount (LKR)", "insurance": ""},
                     color_discrete_map={"Paid": GOOD, "Pending": WARN, "Insurance Claim": ACCENT})
        show(fig, 380)

    fig = px.box(df[df["length_of_stay"] > 0], x="department", y="bill_amount", color="department", points=False,
                 title="In-patient bill distribution by department", labels={"bill_amount": "Bill (LKR)", "department": ""})
    fig.update_layout(showlegend=False)
    show(fig, 380)

    st.subheader("Top diagnoses by revenue")
    top = (df.groupby(["diagnosis", "department"])
             .agg(patients=("patient_id", "count"), revenue=("bill_amount", "sum"), avg_bill=("bill_amount", "mean"),
                  avg_los=("length_of_stay", "mean"))
             .sort_values("revenue", ascending=False).head(12).reset_index())
    st.dataframe(top, hide_index=True, column_config={
        "revenue": st.column_config.NumberColumn("Revenue (LKR)", format="localized"),
        "avg_bill": st.column_config.NumberColumn("Avg bill (LKR)", format="localized"),
        "avg_los": st.column_config.NumberColumn("Avg LOS (days)", format="%.1f"),
    })


# ==========================================================================
# Clinical AI
# ==========================================================================
def _gauge(value: float) -> go.Figure:
    band = models.risk_band(value)
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=value, number={"suffix": "%"},
        title={"text": f"Readmission risk · {band}"},
        gauge={
            "axis": {"range": [0, 100]},
            "bar": {"color": RISK_COLORS[band]},
            "steps": [
                {"range": [0, 30], "color": "rgba(74,222,128,0.15)"},
                {"range": [30, 60], "color": "rgba(251,191,36,0.15)"},
                {"range": [60, 100], "color": "rgba(248,113,113,0.15)"},
            ],
        },
    ))
    return fig


def clinical_ai() -> None:
    full, df = _ctx()
    page_header("🤖 Clinical AI · Readmission Risk",
                "Supervised models predict which patients will be readmitted, trained on the full dataset.")
    records, seed = st.session_state.get("h_records", config.HOSPITAL_NUM_RECORDS), st.session_state.get("h_seed", config.RANDOM_SEED)

    include_tabnet = False
    if models.tabnet_available():
        include_tabnet = st.toggle("Include TabNet deep-learning model (≈1 min extra training)", value=False)
    result = data.trained_models(int(records), int(seed), include_tabnet)

    st.markdown(
        f'<span class="pill">Train/test split 80/20 (stratified)</span>'
        f'<span class="pill">Base readmission rate {result.base_rate:.1%}</span>'
        f'<span class="pill">Best model: {result.best_name}</span>',
        unsafe_allow_html=True,
    )
    tab_perf, tab_predict, tab_watch = st.tabs(["📈 Model performance", "🩺 Risk assessment", "🚩 High-risk watch-list"])

    with tab_perf:
        st.dataframe(result.metrics_table(), hide_index=True, column_config={
            c: st.column_config.ProgressColumn(c, min_value=0, max_value=1, format="%.3f")
            for c in ["ROC-AUC", "Accuracy", "Precision", "Recall", "F1"]
        })
        st.caption("ROC-AUC is the headline metric: readmissions are the minority class, so accuracy alone is misleading. "
                   "Models use class weighting, trading some precision for higher recall (catching more at-risk patients).")
        left, right = st.columns(2)
        with left:
            fig = go.Figure()
            for i, rep in enumerate(result.reports.values()):
                fig.add_scatter(x=rep.roc_points["fpr"], y=rep.roc_points["tpr"], mode="lines",
                                name=f"{rep.name} (AUC {rep.roc_auc:.3f})", line=dict(color=PALETTE[i], width=2.5))
            fig.add_scatter(x=[0, 1], y=[0, 1], mode="lines", name="Random", line=dict(color=MUTED, dash="dot"))
            fig.update_layout(title="ROC curves", xaxis_title="False positive rate", yaxis_title="True positive rate",
                              legend=dict(orientation="v", x=0.45, y=0.05, yanchor="bottom"))
            show(fig, 420)
        with right:
            fi = result.feature_importance.sort_values("importance")
            fig = px.bar(fi, x="importance", y="feature", orientation="h", error_x="std",
                         title=f"What drives risk? (permutation importance, {result.best_name})",
                         labels={"importance": "Drop in ROC-AUC when shuffled", "feature": ""},
                         color_discrete_sequence=[ACCENT])
            show(fig, 420)
        cm = result.best.confusion
        fig = px.imshow(cm, text_auto=True, color_continuous_scale="Blues",
                        x=["Predicted: no", "Predicted: yes"], y=["Actual: no", "Actual: yes"],
                        title=f"Confusion matrix · {result.best_name} (test set)")
        fig.update_layout(coloraxis_showscale=False)
        show(fig, 340)

    with tab_predict:
        model_name = st.selectbox("Model", list(result.reports), index=list(result.reports).index(result.best_name))
        with st.form("risk_form"):
            c = st.columns(3)
            age = c[0].slider("Age", 0, 95, 67)
            los = c[0].slider("Length of stay (days)", 0, 30, 6)
            comorb = c[0].slider("Comorbidities", 0, 8, 3)
            dept = c[1].selectbox("Department", list(config.DEPARTMENT_MIX))
            ptype = c[1].selectbox("Patient type", config.PATIENT_TYPES)
            sev = c[1].select_slider("Severity", config.SEVERITY_LEVELS, value="High")
            gender = c[2].radio("Gender", ["Male", "Female"], horizontal=True)
            insurance = c[2].selectbox("Insurance", config.INSURANCE_TYPES)
            followup = c[2].radio("Follow-up booked", ["Yes", "No"], horizontal=True)
            bill = c[2].number_input("Bill amount (LKR)", 1_000, 1_000_000, 120_000, step=5_000)
            submitted = st.form_submit_button("Assess risk", type="primary", width="stretch")

        if submitted:
            patient = pd.DataFrame([{
                "age": age, "length_of_stay": 0 if ptype == "OPD" else los, "comorbidities": comorb,
                "bill_amount": bill, "severity": sev, "department": dept, "patient_type": ptype,
                "gender": gender, "insurance": insurance, "followup_required": followup,
            }])
            pipe = result.reports[model_name].pipeline
            risk = models.predict_risk(pipe, patient).iloc[0]
            left, right = st.columns([3, 2])
            with left:
                show(_gauge(float(risk["readmission_risk_pct"])), 300)
            with right:
                st.markdown("**How does each factor move the risk?**")
                st.caption("Risk recalculated with one factor set to a typical value - bigger bars = bigger contributor.")
                typical = {"age": int(full["age"].median()), "length_of_stay": int(full["length_of_stay"].median()),
                           "comorbidities": int(full["comorbidities"].median()), "severity": "Medium",
                           "followup_required": "Yes", "patient_type": "OPD"}
                deltas = []
                for feat, val in typical.items():
                    alt = patient.copy()
                    alt[feat] = val
                    alt_risk = models.predict_risk(pipe, alt).iloc[0]["readmission_risk_pct"]
                    deltas.append({"factor": feat.replace("_", " "), "impact": risk["readmission_risk_pct"] - alt_risk})
                d = pd.DataFrame(deltas).sort_values("impact")
                fig = px.bar(d, x="impact", y="factor", orientation="h", labels={"impact": "Risk points", "factor": ""},
                             color=d["impact"] > 0, color_discrete_map={True: BAD, False: GOOD})
                fig.update_layout(showlegend=False, margin=dict(t=10))
                show(fig, 250)
            band = risk["risk_band"]
            advice = {
                "High": "Schedule a 48-hour post-discharge call, involve care coordination and review medications.",
                "Medium": "Book a follow-up visit within 7 days and provide written discharge instructions.",
                "Low": "Routine discharge with standard follow-up.",
            }[band]
            (st.error if band == "High" else st.warning if band == "Medium" else st.success)(f"**{band} risk** - {advice}")
            st.caption("Decision-support demo on synthetic data - not for clinical use.")

    with tab_watch:
        inpatients = df[(df["patient_type"] != "OPD")].copy()
        if not _guard(inpatients):
            return
        scored = inpatients.join(models.predict_risk(result.best.pipeline, inpatients))
        top = scored.sort_values("readmission_risk_pct", ascending=False).head(25)
        st.write(f"Highest predicted readmission risk among **{len(inpatients):,}** in-patients in the current filter "
                 f"(model: {result.best_name}).")
        st.dataframe(
            top[["patient_id", "age", "department", "severity", "comorbidities", "length_of_stay", "followup_required",
                 "readmission_risk_pct", "risk_band", "readmitted"]],
            hide_index=True,
            column_config={"readmission_risk_pct": st.column_config.ProgressColumn("Risk %", min_value=0, max_value=100, format="%.0f%%")},
        )
        bands = scored["risk_band"].value_counts().reindex(["Low", "Medium", "High"]).fillna(0)
        actual = scored.groupby("risk_band")["readmitted"].mean().reindex(["Low", "Medium", "High"]) * 100
        fig = go.Figure()
        fig.add_bar(x=bands.index, y=bands.values, name="Patients", marker_color=[RISK_COLORS[b] for b in bands.index])
        fig.add_scatter(x=actual.index, y=actual.values, name="Actual readmission %", yaxis="y2", mode="lines+markers",
                        line=dict(color="white"))
        fig.update_layout(title="Risk bands vs. actual readmission rate (calibration check)",
                          yaxis=dict(title="Patients"), yaxis2=dict(title="Readmitted %", overlaying="y", side="right"))
        show(fig, 340)


# ==========================================================================
# Patient segmentation
# ==========================================================================
def segments() -> None:
    _, df = _ctx()
    page_header("🧩 Patient Segmentation", "Unsupervised K-Means clustering of in-patients on age, stay, comorbidities and cost.")
    k = st.slider("Number of segments (k)", 3, 6, config.N_PATIENT_SEGMENTS)
    try:
        seg, profile = data.patient_segments(df, k)
    except ValueError as exc:
        st.warning(str(exc))
        return

    st.dataframe(profile, hide_index=True, column_config={
        "avg_age": st.column_config.NumberColumn("Avg age", format="%.0f"),
        "avg_los": st.column_config.NumberColumn("Avg LOS", format="%.1f"),
        "avg_comorbidities": st.column_config.NumberColumn("Avg comorbidities", format="%.1f"),
        "avg_bill": st.column_config.NumberColumn("Avg bill (LKR)", format="localized"),
        "readmission_rate": st.column_config.ProgressColumn("Readmission %", min_value=0, max_value=100, format="%.1f"),
    })
    sample = seg.sample(min(len(seg), 2500), random_state=1)
    fig = px.scatter(sample, x="age", y="length_of_stay", color="segment", size="bill_amount", size_max=14,
                     opacity=0.65, title="Segments: age vs length of stay (bubble = bill)",
                     labels={"length_of_stay": "Length of stay (days)", "age": "Age", "segment": "Segment"},
                     hover_data=["department", "severity", "comorbidities"])
    show(fig, 460)
    mix = pd.crosstab(seg["segment"], seg["department"], normalize="columns") * 100
    fig = px.imshow(mix.round(0), text_auto=True, color_continuous_scale="Blues", aspect="auto",
                    title="Where each department's in-patients fall (% of department)", labels=dict(x="", y="", color="%"))
    show(fig, 120 + 60 * len(mix))
    st.info("**How to use this:** segments with high readmission and long stays are candidates for "
            "care-coordination programmes; high-cost, short-stay segments are candidates for pathway optimisation.")


# ==========================================================================
# NLP insights
# ==========================================================================
def nlp_insights() -> None:
    _, df = _ctx()
    page_header("📝 NLP Insights", f"Sentiment analysis of doctor notes and patient feedback · engine: {nlp.sentiment_engine()}")
    if not _guard(df):
        return

    c = st.columns(4)
    shares = df["note_label"].value_counts(normalize=True)
    c[0].metric("Positive notes", f"{shares.get('Positive', 0):.0%}")
    c[1].metric("Neutral notes", f"{shares.get('Neutral', 0):.0%}")
    c[2].metric("Negative notes", f"{shares.get('Negative', 0):.0%}")
    c[3].metric("Avg sentiment score", f"{df['note_sentiment'].mean():+.2f}")

    left, right = st.columns(2)
    with left:
        rr = analytics.rate_by(df, "note_label").set_index("note_label").reindex(["Positive", "Neutral", "Negative"]).reset_index()
        fig = px.bar(rr, x="note_label", y="rate", color="note_label", color_discrete_map=SENTIMENT_COLORS,
                     title="Readmission rate by doctor-note sentiment", text_auto=".1f",
                     labels={"rate": "Readmission rate (%)", "note_label": "Note sentiment"})
        fig.update_layout(showlegend=False)
        show(fig, 360)
        rate = rr.set_index("note_label")["rate"]
        if rate.notna().all() and rate["Positive"] > 0:
            st.caption(f"Patients with negative notes were readmitted {rate['Negative'] / rate['Positive']:.1f}x as often "
                       "as those with positive notes - unstructured text carries extra signal.")
    with right:
        dept = df.groupby(["department", "note_label"]).size().reset_index(name="notes")
        fig = px.bar(dept, x="department", y="notes", color="note_label", color_discrete_map=SENTIMENT_COLORS,
                     barmode="relative", title="Note sentiment by department", labels={"notes": "Notes", "department": ""})
        show(fig, 360)

    left, right = st.columns(2)
    for col, label in ((left, "Negative"), (right, "Positive")):
        with col:
            terms = nlp.top_terms(df.loc[df["note_label"] == label, "doctor_notes"], n=12)
            fig = px.bar(terms.sort_values("count"), x="count", y="term", orientation="h",
                         title=f"Most frequent words in {label.lower()} notes",
                         color_discrete_sequence=[SENTIMENT_COLORS[label]], labels={"term": "", "count": "Mentions"})
            show(fig, 380)

    weekly = df.set_index("admission_date")["note_sentiment"].resample("W").mean().reset_index()
    fig = px.line(weekly, x="admission_date", y="note_sentiment", markers=True, title="Weekly average note sentiment",
                  labels={"note_sentiment": "Sentiment (−1 … +1)", "admission_date": ""})
    show(fig, 300)

    st.subheader("Patient feedback")
    fb = df[df["patient_feedback"].str.len() > 0].copy()
    fb["fb_sentiment"] = fb["patient_feedback"].map(nlp.sentiment_score)
    fb["fb_label"] = fb["fb_sentiment"].map(nlp.sentiment_label)
    left, right = st.columns([2, 3])
    with left:
        counts = fb["fb_label"].value_counts().reset_index()
        fig = px.pie(counts, names="fb_label", values="count", hole=0.55, color="fb_label",
                     color_discrete_map=SENTIMENT_COLORS, title=f"Feedback sentiment ({len(fb):,} responses)")
        show(fig, 320)
    with right:
        complaints = nlp.top_terms(fb.loc[fb["fb_label"] == "Negative", "patient_feedback"], n=8, ngram=2)
        fig = px.bar(complaints.sort_values("count"), x="count", y="term", orientation="h", color_discrete_sequence=[BAD],
                     title="Top complaint phrases", labels={"term": "", "count": "Mentions"})
        show(fig, 320)

    st.subheader("🚨 Negative-note alerts")
    neg = df[df["note_sentiment"] < config.NEGATIVE_SENTIMENT_THRESHOLD].sort_values("note_sentiment")
    query = st.text_input("Search notes", placeholder="e.g. unstable, pain, Oncology")
    if query:
        q = query.lower()
        neg = neg[neg["doctor_notes"].str.lower().str.contains(q, regex=False) | neg["department"].str.lower().str.contains(q, regex=False)]
    st.write(f"**{len(neg):,}** patients with negative clinical notes - prioritise senior review.")
    st.dataframe(neg[["patient_id", "admission_date", "department", "doctor", "severity", "note_sentiment", "doctor_notes"]].head(200),
                 hide_index=True, column_config={"note_sentiment": st.column_config.NumberColumn("Score", format="%.2f"),
                                                 "admission_date": st.column_config.DatetimeColumn("Admitted", format="YYYY-MM-DD")})


# ==========================================================================
# Forecasting
# ==========================================================================
def forecasting() -> None:
    _, df = _ctx()
    page_header("🔮 Demand Forecasting", "Trend + weekly-seasonality model for patient arrivals, back-tested before use.")
    vol = analytics.daily_volume(df)
    if len(vol) < config.FORECAST_BACKTEST_DAYS + 30:
        st.warning("Need at least ~60 days of history - widen the date filter.")
        return
    horizon = st.slider("Forecast horizon (days)", 7, 90, config.FORECAST_HORIZON_DAYS, step=7)
    fc = analytics.forecast_volume(vol, horizon=horizon)

    next7 = fc.forecast["forecast"].head(7).sum()
    c = st.columns(4)
    c[0].metric("Expected arrivals, next 7 days", f"{next7:,.0f}")
    c[1].metric(f"Expected arrivals, next {horizon} days", f"{fc.forecast['forecast'].sum():,.0f}")
    c[2].metric("Back-test MAE (patients/day)", f"{fc.backtest_mae:.1f}",
                f"{(fc.naive_mae - fc.backtest_mae) / fc.naive_mae:+.0%} vs naive 7-day avg", delta_color="normal")
    c[3].metric("Weekly trend", f"{fc.slope_per_day * 7:+.2f}", help="Change in average daily arrivals per week")

    fig = go.Figure()
    fig.add_scatter(x=fc.history.index, y=fc.history.values, name="Actual", mode="lines", line=dict(color=MUTED, width=1))
    fig.add_scatter(x=fc.fitted.index, y=fc.fitted.values, name="Model fit", line=dict(color=ACCENT, width=2))
    f = fc.forecast
    fig.add_scatter(x=pd.concat([f["date"], f["date"][::-1]]), y=pd.concat([f["upper"], f["lower"][::-1]]),
                    fill="toself", fillcolor="rgba(255,138,91,0.18)", line=dict(width=0), name="95% interval")
    fig.add_scatter(x=f["date"], y=f["forecast"], name="Forecast", line=dict(color="#FF8A5B", width=3))
    fig.update_layout(title="Daily arrivals: history, fit and forecast", yaxis_title="Patients / day")
    show(fig, 420)

    st.subheader("Resource planning")
    st.caption("Expected bed demand uses **Little's Law**: average beds in use = admission rate × average length of stay.")
    inp = df[df["length_of_stay"] > 0]
    share = df["department"].value_counts(normalize=True)
    inpatient_share = inp["department"].value_counts() / df["department"].value_counts()
    avg_los = inp.groupby("department")["length_of_stay"].mean()
    daily_rate = fc.forecast["forecast"].mean()
    plan = pd.DataFrame({
        "expected_arrivals": share * fc.forecast["forecast"].sum(),
        "admissions_per_day": share * daily_rate * inpatient_share.reindex(share.index).fillna(0),
        "avg_los_days": avg_los.reindex(share.index).fillna(0),
    })
    plan["beds_needed"] = np.ceil(plan["admissions_per_day"] * plan["avg_los_days"])
    plan = plan.sort_values("beds_needed", ascending=False).rename_axis("department").reset_index()
    left, right = st.columns([3, 2])
    with left:
        st.dataframe(plan, hide_index=True, column_config={
            "expected_arrivals": st.column_config.NumberColumn(f"Arrivals ({horizon}d)", format="%.0f"),
            "admissions_per_day": st.column_config.NumberColumn("Admissions / day", format="%.1f"),
            "avg_los_days": st.column_config.NumberColumn("Avg LOS", format="%.1f"),
            "beds_needed": st.column_config.NumberColumn("Beds needed", format="%d"),
        })
    with right:
        fig = px.bar(plan, x="department", y="beds_needed", title="Projected beds needed by department",
                     labels={"beds_needed": "Beds", "department": ""}, color_discrete_sequence=[ACCENT])
        fig.add_hline(y=0)
        show(fig, 360)
    total_beds = plan["beds_needed"].sum()
    msg = f"Projected average bed demand: **{total_beds:.0f}** of {config.BED_CAPACITY} beds ({total_beds / config.BED_CAPACITY:.0%})."
    (st.error if total_beds / config.BED_CAPACITY * 100 > config.OCCUPANCY_ALERT_PCT else st.success)(msg)
