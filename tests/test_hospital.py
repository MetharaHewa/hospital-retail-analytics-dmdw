import pandas as pd

from dmdw import config
from dmdw.hospital.analytics import compute_kpis, daily_volume, forecast_volume, segment_patients
from dmdw.hospital.data_generator import generate_hospital_data
from dmdw.hospital.models import predict_risk, train_models
from dmdw.hospital.nlp import _fallback_score, add_sentiment, sentiment_label, top_terms

EXPECTED_COLUMNS = {
    "patient_id", "age", "gender", "department", "patient_type", "severity", "comorbidities",
    "admission_date", "discharge_date", "length_of_stay", "bill_amount", "insurance",
    "readmitted", "doctor_notes", "patient_feedback",
}


def test_generator_is_deterministic():
    a = generate_hospital_data(num_records=300, seed=3, end_date=pd.Timestamp("2025-01-01"))
    b = generate_hospital_data(num_records=300, seed=3, end_date=pd.Timestamp("2025-01-01"))
    pd.testing.assert_frame_equal(a, b)


def test_generator_schema_and_sanity(hospital_df):
    df = hospital_df
    assert EXPECTED_COLUMNS <= set(df.columns)
    assert len(df) == 2000
    assert df["patient_id"].is_unique
    assert (df["discharge_date"] >= df["admission_date"]).all()
    assert df["age"].between(0, 100).all()
    assert set(df["department"]) <= set(config.DEPARTMENT_MIX)
    assert 0.08 < df["readmitted"].mean() < 0.25


def test_kpis(hospital_df):
    kpis = compute_kpis(hospital_df)
    assert kpis.total_patients == len(hospital_df)
    assert 0 <= kpis.readmission_rate <= 100


def test_forecast_length_and_backtest(hospital_df):
    result = forecast_volume(daily_volume(hospital_df), horizon=14)
    assert len(result.forecast) == 14
    assert (result.forecast["upper"] >= result.forecast["lower"]).all()
    assert result.backtest_mae >= 0


def test_segmentation(hospital_df):
    patients, profile = segment_patients(hospital_df, n_segments=4)
    assert patients["segment"].nunique() == 4
    assert len(profile) == 4
    assert profile.index.is_unique


def test_models_beat_chance(hospital_df):
    result = train_models(hospital_df, compute_importance=False)
    assert result.best.roc_auc > 0.7
    scored = predict_risk(result.best.pipeline, hospital_df.head(20))
    assert scored["readmission_risk_pct"].between(0, 100).all()
    assert set(scored["risk_band"]) <= set(config.RISK_BANDS)


def test_sentiment_fallback_and_terms(hospital_df):
    assert _fallback_score("excellent recovery, patient stable") > 0
    assert _fallback_score("condition deteriorating with complications") < 0
    assert sentiment_label(0.6) == "Positive"
    out = add_sentiment(hospital_df.head(50))
    assert {"note_sentiment", "note_label"} <= set(out.columns)
    assert not top_terms(hospital_df["doctor_notes"], n=5).empty
