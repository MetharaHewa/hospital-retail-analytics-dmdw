"""Central configuration for the DMDW Analytics Platform.

Every tunable value lives here so the data generators, models, ETL pipeline
and dashboard all agree on the same settings.
"""

from __future__ import annotations

from pathlib import Path

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
SQL_DIR = ROOT_DIR / "sql"
DOCS_DIR = ROOT_DIR / "docs"
MODELS_DIR = ROOT_DIR / "models"

OLTP_DB_PATH = DATA_DIR / "oltp.db"
WAREHOUSE_DB_PATH = DATA_DIR / "warehouse.db"
BENCHMARK_REPORT_PATH = DOCS_DIR / "performance_report.md"

# --------------------------------------------------------------------------
# General
# --------------------------------------------------------------------------
RANDOM_SEED = 42
CURRENCY = "LKR"

# --------------------------------------------------------------------------
# Hospital data generation (data-mining module)
# --------------------------------------------------------------------------
HOSPITAL_NUM_RECORDS = 5000
HOSPITAL_DAYS_BACK = 180
NUM_DOCTORS = 60

# Department -> share of patients (sums to 1.0)
DEPARTMENT_MIX = {
    "Cardiology": 0.20,
    "General Medicine": 0.18,
    "Orthopedics": 0.14,
    "Pediatrics": 0.12,
    "Neurology": 0.11,
    "Emergency": 0.10,
    "Oncology": 0.08,
    "ICU": 0.07,
}

# Department -> (min, max) base bill for an in-patient episode, in LKR
DEPARTMENT_BILL_RANGE = {
    "ICU": (50_000, 200_000),
    "Oncology": (40_000, 180_000),
    "Cardiology": (30_000, 150_000),
    "Neurology": (25_000, 120_000),
    "Emergency": (20_000, 100_000),
    "Orthopedics": (20_000, 100_000),
    "General Medicine": (10_000, 80_000),
    "Pediatrics": (8_000, 60_000),
}

SEVERITY_LEVELS = ["Low", "Medium", "High", "Critical"]
PATIENT_TYPES = ["Admitted", "OPD", "Emergency"]
INSURANCE_TYPES = ["Private", "Government", "None"]
WARD_TYPES = ["General", "Semi-Private", "Private", "ICU"]

# Simulated in-patient bed capacity used for occupancy KPIs
BED_CAPACITY = 145

# --------------------------------------------------------------------------
# Alert thresholds (dashboard)
# --------------------------------------------------------------------------
OCCUPANCY_ALERT_PCT = 85.0
READMISSION_ALERT_PCT = 15.0
NEGATIVE_SENTIMENT_THRESHOLD = -0.05

# --------------------------------------------------------------------------
# Machine learning
# --------------------------------------------------------------------------
TEST_SIZE = 0.2
RISK_BANDS = {"Low": (0, 30), "Medium": (30, 60), "High": (60, 101)}
N_PATIENT_SEGMENTS = 4
FORECAST_HORIZON_DAYS = 30
FORECAST_BACKTEST_DAYS = 28

# --------------------------------------------------------------------------
# Retail sales data warehouse (data-warehousing module)
# --------------------------------------------------------------------------
WAREHOUSE_NUM_CUSTOMERS = 2_000
WAREHOUSE_NUM_PRODUCTS = 120
WAREHOUSE_NUM_SALES = 100_000
WAREHOUSE_START_DATE = "2023-01-01"
WAREHOUSE_END_DATE = "2024-12-31"
BENCHMARK_RUNS = 7
