"""Descriptive analytics, KPIs, bed census, segmentation and forecasting."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

from dmdw import config


# --------------------------------------------------------------------------
# KPIs
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class HospitalKPIs:
    total_patients: int
    admitted: int
    opd: int
    emergency: int
    avg_length_of_stay: float
    avg_bill: float
    total_revenue: float
    readmission_rate: float
    treatment_success_rate: float
    current_occupancy_pct: float
    avg_occupancy_pct: float


def compute_kpis(df: pd.DataFrame, full_df: pd.DataFrame | None = None) -> HospitalKPIs:
    """Compute headline KPIs for a (possibly filtered) dataset.

    Occupancy is always computed on ``full_df`` (the whole hospital), because
    filtering by e.g. department should not change how full the hospital is.
    """
    full_df = df if full_df is None else full_df
    n = len(df)
    inpatients = df[df["patient_type"] != "OPD"]
    census = daily_bed_census(full_df)
    return HospitalKPIs(
        total_patients=n,
        admitted=int((df["patient_type"] == "Admitted").sum()),
        opd=int((df["patient_type"] == "OPD").sum()),
        emergency=int((df["patient_type"] == "Emergency").sum()),
        avg_length_of_stay=float(inpatients["length_of_stay"].mean()) if len(inpatients) else 0.0,
        avg_bill=float(df["bill_amount"].mean()) if n else 0.0,
        total_revenue=float(df["bill_amount"].sum()),
        readmission_rate=float(df["readmitted"].mean() * 100) if n else 0.0,
        treatment_success_rate=float((df["treatment_outcome"] == "Successful").mean() * 100) if n else 0.0,
        current_occupancy_pct=float(census["occupancy_pct"].iloc[-1]) if len(census) else 0.0,
        avg_occupancy_pct=float(census["occupancy_pct"].mean()) if len(census) else 0.0,
    )


def daily_bed_census(df: pd.DataFrame, capacity: int = config.BED_CAPACITY) -> pd.DataFrame:
    """Number of occupied beds on each day (patients with admission <= day < discharge)."""
    inp = df[df["length_of_stay"] > 0]
    if inp.empty:
        return pd.DataFrame(columns=["date", "occupied_beds", "occupancy_pct"])
    start = inp["admission_date"].dt.normalize().min()
    end = df["admission_date"].dt.normalize().max()
    days = pd.date_range(start, end, freq="D")

    # Difference array: +1 on admission day, -1 on discharge day.
    delta = pd.Series(0, index=days.union(inp["discharge_date"].dt.normalize().unique()))
    delta = delta.add(inp["admission_date"].dt.normalize().value_counts(), fill_value=0)
    delta = delta.sub(inp["discharge_date"].dt.normalize().value_counts(), fill_value=0)
    occupied = delta.sort_index().cumsum().reindex(days).astype(int)

    out = pd.DataFrame({"date": days, "occupied_beds": occupied.to_numpy()})
    out["occupancy_pct"] = out["occupied_beds"] / capacity * 100
    # The first days of the window are "warming up" (earlier patients are not in the data).
    warmup = int(inp["length_of_stay"].quantile(0.9))
    return out.iloc[warmup:].reset_index(drop=True)


def rate_by(df: pd.DataFrame, group: str, target: str = "readmitted") -> pd.DataFrame:
    """Mean of a 0/1 target (as %) and count per group, sorted descending."""
    out = df.groupby(group, observed=True)[target].agg(rate="mean", patients="count").reset_index()
    out["rate"] = out["rate"] * 100
    return out.sort_values("rate", ascending=False)


def daily_volume(df: pd.DataFrame) -> pd.Series:
    """Daily patient arrivals with missing days filled with 0."""
    s = df.groupby(df["admission_date"].dt.normalize()).size()
    if s.empty:
        return s
    full = pd.date_range(s.index.min(), s.index.max(), freq="D")
    return s.reindex(full, fill_value=0).rename("patients")


# --------------------------------------------------------------------------
# Forecasting
# --------------------------------------------------------------------------
@dataclass
class ForecastResult:
    history: pd.Series
    fitted: pd.Series
    forecast: pd.DataFrame          # columns: date, forecast, lower, upper
    backtest_mae: float
    naive_mae: float
    slope_per_day: float


def _fit_trend_seasonal(series: pd.Series) -> tuple[np.ndarray, np.ndarray, float]:
    """Fit y = a + b*t, then multiplicative day-of-week factors on the residual ratio."""
    t = np.arange(len(series))
    b, a = np.polyfit(t, series.to_numpy(dtype=float), 1)
    trend = a + b * t
    ratio = pd.Series(series.to_numpy() / np.maximum(trend, 1e-9), index=series.index)
    dow_factors = ratio.groupby(series.index.day_of_week).mean().reindex(range(7), fill_value=1.0).to_numpy()
    return np.array([a, b]), dow_factors, float(np.std(series.to_numpy() - trend * dow_factors[series.index.day_of_week]))


def _predict(coef: np.ndarray, dow: np.ndarray, start_t: int, dates: pd.DatetimeIndex) -> np.ndarray:
    t = np.arange(start_t, start_t + len(dates))
    return np.maximum((coef[0] + coef[1] * t) * dow[dates.day_of_week], 0)


def forecast_volume(
    series: pd.Series,
    horizon: int = config.FORECAST_HORIZON_DAYS,
    backtest_days: int = config.FORECAST_BACKTEST_DAYS,
) -> ForecastResult:
    """Forecast daily patient volume with a linear trend + weekly seasonality model.

    The model is first back-tested on the last ``backtest_days`` days and
    compared against a naive 7-day moving-average forecast, then re-fitted on
    the full history to produce the forward forecast with a ~95% band.
    """
    series = series.astype(float)
    # Back-test
    train, test = series.iloc[:-backtest_days], series.iloc[-backtest_days:]
    coef, dow, _ = _fit_trend_seasonal(train)
    pred_test = _predict(coef, dow, len(train), test.index)
    backtest_mae = float(np.mean(np.abs(pred_test - test.to_numpy())))
    naive_mae = float(np.mean(np.abs(train.iloc[-7:].mean() - test.to_numpy())))

    # Final fit
    coef, dow, resid_std = _fit_trend_seasonal(series)
    fitted = pd.Series(_predict(coef, dow, 0, series.index), index=series.index)
    future_idx = pd.date_range(series.index[-1] + pd.Timedelta(days=1), periods=horizon, freq="D")
    fc = _predict(coef, dow, len(series), future_idx)
    forecast = pd.DataFrame(
        {
            "date": future_idx,
            "forecast": fc,
            "lower": np.maximum(fc - 1.96 * resid_std, 0),
            "upper": fc + 1.96 * resid_std,
        }
    )
    return ForecastResult(series, fitted, forecast, backtest_mae, naive_mae, float(coef[1]))


# --------------------------------------------------------------------------
# Patient segmentation (clustering)
# --------------------------------------------------------------------------
SEGMENT_FEATURES = ["age", "length_of_stay", "comorbidities", "bill_amount"]


def segment_patients(
    df: pd.DataFrame, n_segments: int = config.N_PATIENT_SEGMENTS, seed: int = config.RANDOM_SEED
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Cluster in-patients with K-Means and give each cluster a readable name.

    Returns:
        (patients with a ``segment`` column, per-segment profile table)
    """
    inp = df[df["length_of_stay"] > 0].copy()
    if len(inp) < n_segments * 10:
        raise ValueError("Not enough in-patients to segment; widen the filters.")

    X = StandardScaler().fit_transform(np.log1p(inp[SEGMENT_FEATURES].astype(float)))
    km = KMeans(n_clusters=n_segments, n_init=10, random_state=seed).fit(X)
    inp["cluster"] = km.labels_

    profile = inp.groupby("cluster").agg(
        patients=("patient_id", "count"),
        avg_age=("age", "mean"),
        avg_los=("length_of_stay", "mean"),
        avg_comorbidities=("comorbidities", "mean"),
        avg_bill=("bill_amount", "mean"),
        readmission_rate=("readmitted", "mean"),
    )
    profile["readmission_rate"] *= 100
    profile["segment"] = _name_segments(profile)
    inp["segment"] = inp["cluster"].map(profile["segment"])
    profile = profile.sort_values("readmission_rate", ascending=False).reset_index(drop=True)
    return inp.drop(columns="cluster"), profile[["segment", *profile.columns.drop("segment")]]


def _name_segments(profile: pd.DataFrame) -> pd.Series:
    """Describe each cluster relative to the others, e.g. 'High risk · Long stay · Older'."""

    def level(value: float, series: pd.Series, labels: tuple[str, str, str]) -> str:
        lo, hi = series.quantile([1 / 3, 2 / 3])
        return labels[0] if value <= lo else labels[2] if value >= hi else labels[1]

    names = {}
    for idx, row in profile.iterrows():
        risk = level(row["readmission_rate"], profile["readmission_rate"], ("Low risk", "Moderate risk", "High risk"))
        stay = level(row["avg_los"], profile["avg_los"], ("Short stay", "Medium stay", "Long stay"))
        age = "Children" if row["avg_age"] < 18 else level(row["avg_age"], profile["avg_age"], ("Younger", "Middle-aged", "Older"))
        names[idx] = f"{risk} · {stay} · {age}"
    # Guarantee unique names
    seen: dict[str, int] = {}
    for idx, name in names.items():
        seen[name] = seen.get(name, 0) + 1
        if seen[name] > 1:
            names[idx] = f"{name} ({seen[name]})"
    return pd.Series(names)
