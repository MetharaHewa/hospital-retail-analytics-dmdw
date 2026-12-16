"""Synthetic hospital dataset generator.

Produces a realistic, fully reproducible patient-episode table that mixes
structured fields (demographics, billing, length of stay), semi-structured
fields (symptoms) and unstructured text (doctor notes, patient feedback).

Unlike a purely random generator, the outcomes here are *driven by* the
patient's profile (age, severity, comorbidities, length of stay, ...), so the
machine-learning models in :mod:`dmdw.hospital.models` have real signal to
learn from.
"""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

from dmdw import config

# --------------------------------------------------------------------------
# Reference data
# --------------------------------------------------------------------------
DIAGNOSES = {
    "Cardiology": ["Hypertension", "Coronary Artery Disease", "Heart Failure", "Arrhythmia"],
    "Neurology": ["Epilepsy", "Migraine", "Stroke", "Parkinson's Disease"],
    "Orthopedics": ["Fracture", "Osteoarthritis", "Ligament Tear", "Spinal Injury"],
    "General Medicine": ["Dengue Fever", "Gastroenteritis", "Diabetes", "Pneumonia"],
    "ICU": ["Sepsis", "Multi-Organ Failure", "Respiratory Failure", "Severe Trauma"],
    "Pediatrics": ["Asthma", "Bronchiolitis", "Viral Fever", "Chickenpox"],
    "Oncology": ["Lung Cancer", "Breast Cancer", "Leukemia", "Lymphoma"],
    "Emergency": ["Road Traffic Injury", "Acute Poisoning", "Burns", "Acute Abdomen"],
}

SYMPTOMS = {
    "Cardiology": ["chest pain", "shortness of breath", "palpitations", "dizziness"],
    "Neurology": ["headache", "seizures", "tremors", "loss of consciousness"],
    "Orthopedics": ["joint pain", "swelling", "limited mobility", "deformity"],
    "General Medicine": ["fever", "nausea", "abdominal pain", "fatigue"],
    "ICU": ["respiratory distress", "low blood pressure", "altered consciousness"],
    "Pediatrics": ["cough", "fever", "rash", "wheezing"],
    "Oncology": ["weight loss", "fatigue", "persistent pain", "night sweats"],
    "Emergency": ["severe pain", "bleeding", "burns", "vomiting"],
}

# Mean age by department (Pediatrics is handled separately: 0-17 years)
DEPARTMENT_MEAN_AGE = {
    "Cardiology": 62, "Neurology": 55, "Orthopedics": 48, "General Medicine": 45,
    "ICU": 60, "Oncology": 58, "Emergency": 38,
}

# Extra readmission risk (log-odds) per department
DEPARTMENT_RISK = {
    "Cardiology": 0.45, "Oncology": 0.65, "ICU": 0.55, "Neurology": 0.25,
    "General Medicine": 0.0, "Orthopedics": -0.25, "Pediatrics": -0.45, "Emergency": 0.15,
}

SEVERITY_EFFECT = {"Low": 0.0, "Medium": 0.35, "High": 0.85, "Critical": 1.25}
SEVERITY_BILL_MULTIPLIER = {"Low": 0.8, "Medium": 1.0, "High": 1.4, "Critical": 1.9}
SEVERITY_BASE_LOS = {"Low": 2.0, "Medium": 4.0, "High": 7.0, "Critical": 11.0}

FIRST_NAMES = [
    "Nimal", "Kamal", "Sunil", "Anura", "Ruwan", "Chamara", "Dilshan", "Kasun", "Tharindu",
    "Amali", "Nadeesha", "Sanduni", "Ishara", "Dilani", "Hiruni", "Priya", "Arjun", "Rahul",
    "Fathima", "Ayesha", "Mohamed", "Sarah", "David", "Emma", "James", "Olivia",
]
LAST_NAMES = [
    "Perera", "Fernando", "Silva", "Jayasinghe", "Wickramasinghe", "Bandara", "Dissanayake",
    "Rajapaksha", "Gunawardena", "Herath", "Kumara", "Senanayake", "Ranasinghe", "Mendis",
    "Nair", "Iyer", "Rahman", "Smith", "Brown", "Wilson",
]

POSITIVE_NOTES = [
    "Patient shows good recovery. {dx} is well controlled.",
    "Excellent progress observed. Patient responding well to treatment.",
    "Patient stable and comfortable. Vitals normal, continue current management.",
    "Good response to therapy. Patient tolerating medication well.",
    "Significant improvement noted. Plan discharge with routine follow-up.",
]
NEUTRAL_NOTES = [
    "Patient admitted with {dx}. Under observation.",
    "Standard treatment protocol initiated for {dx}.",
    "Investigations ordered. Review results tomorrow.",
    "Routine follow-up scheduled. Current treatment ongoing.",
]
NEGATIVE_NOTES = [
    "Patient condition deteriorating. {dx} worsening, urgent intervention needed.",
    "Complications observed. Immediate senior review required.",
    "Patient unstable with poor response to treatment. Critical care needed.",
    "Serious concerns about recovery. Pain uncontrolled, specialist consultation required.",
]

FEEDBACK_POSITIVE = [
    "Great care and attention from the nursing staff.",
    "Professional doctors, I would recommend this hospital.",
    "Excellent facilities and very clean wards.",
    "Quick service and friendly staff.",
]
FEEDBACK_NEGATIVE = [
    "Very long waiting time before seeing a doctor.",
    "Poor communication about my treatment plan.",
    "Billing process was confusing and slow.",
    "The ward was noisy and uncomfortable.",
]
FEEDBACK_NEUTRAL = ["Average experience.", "Service was okay.", "No major issues."]


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _make_doctors(rng: np.random.Generator) -> pd.DataFrame:
    """Create a doctor roster where every doctor belongs to one department."""
    departments = list(config.DEPARTMENT_MIX)
    rows = []
    for i in range(config.NUM_DOCTORS):
        name = f"Dr. {rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        rows.append({"doctor": f"{name} ({i + 1:02d})", "department": departments[i % len(departments)]})
    return pd.DataFrame(rows)


def _sample_admission_dates(
    rng: np.random.Generator, n: int, days_back: int, end: datetime
) -> pd.Series:
    """Sample admission timestamps with a weekly pattern and a mild upward trend."""
    days = pd.date_range(end=end.date(), periods=days_back, freq="D")
    dow_weight = np.array([1.15, 1.10, 1.05, 1.05, 1.0, 0.85, 0.75])  # Mon..Sun
    trend = np.linspace(0.9, 1.1, len(days))
    weights = dow_weight[days.day_of_week] * trend
    weights /= weights.sum()
    picked = rng.choice(len(days), size=n, p=weights)
    hours = rng.integers(0, 24, size=n)
    minutes = rng.integers(0, 60, size=n)
    stamps = days[picked] + pd.to_timedelta(hours, unit="h") + pd.to_timedelta(minutes, unit="m")
    return pd.Series(stamps)


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------
def generate_hospital_data(
    num_records: int = config.HOSPITAL_NUM_RECORDS,
    days_back: int = config.HOSPITAL_DAYS_BACK,
    seed: int = config.RANDOM_SEED,
    end_date: datetime | None = None,
) -> pd.DataFrame:
    """Generate a synthetic hospital patient-episode dataset.

    Args:
        num_records: Number of patient episodes to create.
        days_back: Length of the history window in days.
        seed: Random seed; the same seed always gives the same data.
        end_date: Last day of the history window (defaults to today).

    Returns:
        A DataFrame with one row per patient episode.
    """
    rng = np.random.default_rng(seed)
    end_date = end_date or datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    n = num_records

    departments = np.array(list(config.DEPARTMENT_MIX))
    department = rng.choice(departments, size=n, p=list(config.DEPARTMENT_MIX.values()))

    # ---- Patient type -----------------------------------------------------
    patient_type = rng.choice(config.PATIENT_TYPES, size=n, p=[0.42, 0.45, 0.13])
    patient_type = np.where(department == "Emergency", "Emergency", patient_type)
    patient_type = np.where(department == "ICU", "Admitted", patient_type)

    # ---- Demographics -----------------------------------------------------
    mean_age = np.array([DEPARTMENT_MEAN_AGE.get(d, 45) for d in department])
    age = np.clip(rng.normal(mean_age, 15), 18, 95)
    is_peds = department == "Pediatrics"
    age = np.where(is_peds, rng.integers(0, 18, size=n), age).round().astype(int)
    gender = rng.choice(["Male", "Female"], size=n, p=[0.49, 0.51])

    # ---- Clinical profile -------------------------------------------------
    comorbidities = np.clip(rng.poisson(0.3 + age / 30), 0, 8)

    sev_probs = {
        "OPD": [0.55, 0.35, 0.09, 0.01],
        "Admitted": [0.15, 0.40, 0.32, 0.13],
        "Emergency": [0.10, 0.30, 0.35, 0.25],
    }
    severity = np.empty(n, dtype=object)
    for ptype, probs in sev_probs.items():
        mask = patient_type == ptype
        severity[mask] = rng.choice(config.SEVERITY_LEVELS, size=mask.sum(), p=probs)
    severity = np.where((department == "ICU") & np.isin(severity, ["Low", "Medium"]), "High", severity)

    # ---- Length of stay ---------------------------------------------------
    base_los = np.array([SEVERITY_BASE_LOS[s] for s in severity])
    los = rng.gamma(shape=2.0, scale=base_los / 2.0) * (1 + 0.04 * comorbidities)
    los = np.clip(np.round(los), 1, 30).astype(int)
    los = np.where(patient_type == "OPD", 0, los)

    # ---- Dates ------------------------------------------------------------
    admission_date = _sample_admission_dates(rng, n, days_back, end_date)
    discharge_date = admission_date + pd.to_timedelta(los, unit="D")

    # ---- Doctors ----------------------------------------------------------
    roster = _make_doctors(rng)
    doctor = np.empty(n, dtype=object)
    for dept in departments:
        mask = department == dept
        pool = roster.loc[roster["department"] == dept, "doctor"].to_numpy()
        doctor[mask] = rng.choice(pool, size=mask.sum())

    diagnosis = np.array([rng.choice(DIAGNOSES[d]) for d in department])
    symptoms = np.array(
        [", ".join(rng.choice(SYMPTOMS[d], size=rng.integers(1, 4), replace=False)) for d in department]
    )

    # ---- Ward / bed (in-patients only) -------------------------------------
    inpatient = patient_type != "OPD"
    ward_type = np.where(
        department == "ICU", "ICU", rng.choice(config.WARD_TYPES[:3], size=n, p=[0.55, 0.30, 0.15])
    )
    ward_type = np.where(inpatient, ward_type, None)
    bed_number = np.where(inpatient, [f"B{b:04d}" for b in rng.integers(1, 1200, size=n)], None)

    # ---- Billing ----------------------------------------------------------
    bill_lo = np.array([config.DEPARTMENT_BILL_RANGE[d][0] for d in department])
    bill_hi = np.array([config.DEPARTMENT_BILL_RANGE[d][1] for d in department])
    sev_mult = np.array([SEVERITY_BILL_MULTIPLIER[s] for s in severity])
    inpatient_bill = rng.uniform(bill_lo, bill_hi) * sev_mult * (1 + 0.06 * los)
    ward_mult = pd.Series(ward_type).map({"Private": 1.35, "Semi-Private": 1.15}).fillna(1.0).to_numpy()
    opd_bill = rng.uniform(1_500, 15_000, size=n)
    bill_amount = np.where(inpatient, inpatient_bill * ward_mult, opd_bill).round(-1)

    insurance = rng.choice(config.INSURANCE_TYPES, size=n, p=[0.40, 0.35, 0.25])
    payment_status = np.where(
        insurance == "None",
        rng.choice(["Paid", "Pending"], size=n, p=[0.75, 0.25]),
        rng.choice(["Paid", "Pending", "Insurance Claim"], size=n, p=[0.45, 0.15, 0.40]),
    )

    followup_required = rng.random(n) < np.where(inpatient, 0.7, 0.4)

    # ---- Outcomes driven by the profile ------------------------------------
    sev_effect = np.array([SEVERITY_EFFECT[s] for s in severity])
    dept_effect = np.array([DEPARTMENT_RISK[d] for d in department])
    logit = (
        -3.3
        + 0.022 * (age - 50)
        + 0.30 * comorbidities
        + 0.07 * los
        + sev_effect
        + dept_effect
        + 0.35 * (patient_type == "Emergency")
        - 0.45 * followup_required
        - 0.70 * (patient_type == "OPD")
        + 0.25 * (insurance == "None")
    )
    readmitted = (rng.random(n) < _sigmoid(logit)).astype(int)

    fail_logit = -2.6 + 0.9 * sev_effect + 0.15 * comorbidities + 0.01 * (age - 50)
    p_fail = _sigmoid(fail_logit)
    u = rng.random(n)
    treatment_outcome = np.where(u < p_fail, "Unsuccessful", np.where(u < p_fail + 0.12, "Ongoing", "Successful"))

    # ---- Unstructured text -------------------------------------------------
    p_negative = np.clip(0.08 + 0.35 * (treatment_outcome == "Unsuccessful") + 0.06 * sev_effect, 0, 0.9)
    p_positive = np.clip(0.55 - 0.35 * (treatment_outcome != "Successful") - 0.08 * sev_effect, 0.05, 0.9)
    u = rng.random(n)
    note_kind = np.where(u < p_negative, "neg", np.where(u < p_negative + p_positive, "pos", "neu"))
    templates = {"pos": POSITIVE_NOTES, "neu": NEUTRAL_NOTES, "neg": NEGATIVE_NOTES}
    doctor_notes = np.array(
        [rng.choice(templates[k]).format(dx=dx) for k, dx in zip(note_kind, diagnosis)]
    )

    fb_u = rng.random(n)
    fb_negative_p = 0.15 + 0.15 * (payment_status == "Pending") + 0.10 * (los > 7)
    patient_feedback = np.where(
        fb_u < 0.25,
        "",
        np.where(
            fb_u < 0.25 + fb_negative_p,
            [rng.choice(FEEDBACK_NEGATIVE) for _ in range(n)],
            [rng.choice(FEEDBACK_POSITIVE + FEEDBACK_NEUTRAL) for _ in range(n)],
        ),
    )

    df = pd.DataFrame(
        {
            "patient_id": [f"P{1_000_000 + i}" for i in range(n)],
            "age": age,
            "gender": gender,
            "department": department,
            "patient_type": patient_type,
            "severity": severity,
            "comorbidities": comorbidities,
            "admission_date": admission_date,
            "discharge_date": discharge_date,
            "length_of_stay": los,
            "diagnosis": diagnosis,
            "symptoms": symptoms,
            "doctor": doctor,
            "ward_type": ward_type,
            "bed_number": bed_number,
            "bill_amount": bill_amount,
            "insurance": insurance,
            "payment_status": payment_status,
            "followup_required": np.where(followup_required, "Yes", "No"),
            "treatment_outcome": treatment_outcome,
            "readmitted": readmitted,
            "scan_type": rng.choice(["X-Ray", "MRI", "CT", "Ultrasound", "ECG", "None"], size=n),
            "video_consultation": np.where(rng.random(n) < 0.25, "Yes", "No"),
            "doctor_notes": doctor_notes,
            "patient_feedback": patient_feedback,
        }
    )
    df["severity"] = pd.Categorical(df["severity"], categories=config.SEVERITY_LEVELS, ordered=True)
    return df.sort_values("admission_date", ignore_index=True)


def load_hospital_csv(path: str) -> pd.DataFrame:
    """Load a hospital CSV previously exported from the dashboard or CLI."""
    df = pd.read_csv(path, parse_dates=["admission_date", "discharge_date"])
    df["severity"] = pd.Categorical(df["severity"], categories=config.SEVERITY_LEVELS, ordered=True)
    df["patient_feedback"] = df["patient_feedback"].fillna("")
    return df


if __name__ == "__main__":  # pragma: no cover
    sample = generate_hospital_data(num_records=10)
    print(sample.head(10).to_string())
