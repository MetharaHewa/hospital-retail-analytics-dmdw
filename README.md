# 🏥📊 DMDW Analytics Platform

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Streamlit](https://img.shields.io/badge/dashboard-Streamlit-FF4B4B)
![scikit-learn](https://img.shields.io/badge/ML-scikit--learn-F7931E)
![SQLite](https://img.shields.io/badge/warehouse-SQLite-003B57)
![License](https://img.shields.io/badge/license-MIT-green)

An end-to-end **Data Mining & Data Warehousing (DMDW)** project with one interactive Streamlit dashboard.
It has two parts:

| Module | What it shows |
|---|---|
| **Data mining: hospital analytics** | Readmission-risk prediction (Logistic Regression, Random Forest, Gradient Boosting, optional TabNet), K-Means patient segmentation, NLP sentiment on clinical notes, and admission forecasting with a backtest. |
| **Data warehousing: retail sales** | A normalised OLTP database loaded into a **star schema** and a **data mart** by a SQL ETL pipeline, plus a benchmark that runs the same queries on both designs and checks the answers match. |

> All data is **synthetic** and generated reproducibly from a seed, so the project contains no real patient or customer information.

---

## ✨ Features

**Dashboard (11 pages)**
- **Executive overview:** KPIs (patients, length of stay, readmission rate, revenue, bed occupancy), alerts, department mix and trends.
- **Operations:** bed census vs capacity (from daily admissions and discharges), patient flow, and length of stay by department.
- **Finance:** revenue by department and month, insurance mix, and outstanding payments.
- **Clinical AI:** compares models (ROC curves, confusion matrix, permutation importance), scores a single patient's readmission risk with a gauge, and lists high-risk patients.
- **Patient segments:** K-Means clusters with readable names (e.g. *"High risk · Long stay · Older"*).
- **NLP insights:** sentiment of doctor notes and patient feedback (VADER, with an offline fallback lexicon) and top terms.
- **Forecasting:** trend plus day-of-week model, a 30-day forecast with error bands, and backtest error vs a naive baseline.
- **Sales overview:** revenue from the data mart by month, region, category, store and product.
- **Query explorer:** runs the same business question on OLTP and on the star schema, with timings, SQL, `EXPLAIN QUERY PLAN` and a check that both return the same result.
- **Design & benchmark:** ER and star-schema diagrams, the ETL pipeline, a timed rebuild, and benchmark charts.
- Sidebar filters (date, department, patient type, severity, age, insurance), which persist across pages, plus a CSV download of the filtered data.

**Engineering**
- A reusable `dmdw` Python package, kept separate from the UI code (`dashboard/`).
- SQL is stored in plain `.sql` files: staging, star schema, transform/load, data mart, named queries, and MySQL reference versions.
- A CLI to build the warehouse, run the benchmark, generate data, train models and batch-score patients.
- Pytest suite and GitHub Actions CI (ruff + tests + CLI smoke test).

---

## 🚀 Quick start

```bash
git clone https://github.com/<your-username>/dmdw-analytics-platform.git
cd dmdw-analytics-platform

python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

streamlit run app.py
```

Open <http://localhost:8501>. On first start the dashboard builds the SQLite warehouse automatically (about 10–15 seconds).

Optional deep-learning model:

```bash
pip install -r requirements-optional.txt   # adds PyTorch + TabNet; turn on "Include TabNet" in the sidebar
```

---

## 🖥️ Command-line interface

```bash
python -m dmdw build-warehouse --sales 100000   # generate OLTP data, then ETL into star schema + data mart
python -m dmdw benchmark --runs 7               # OLTP vs star timings -> docs/performance_report.md
python -m dmdw generate-hospital --records 5000 # write data/hospital_patients.csv
python -m dmdw train --save models/readmission.joblib [--tabnet]
python -m dmdw predict --input data/hospital_patients.csv --output predictions.csv
```

---

## 📈 Results (default synthetic data)

**Readmission prediction** (5,000 episodes, about 15.6% readmitted, 20% hold-out test set)

| Model | ROC-AUC |
|---|---:|
| Logistic Regression (balanced) | **0.83** |
| Random Forest | 0.81 |
| Gradient Boosting (HistGB) | 0.80 |
| TabNet (optional) | 0.79 |

On this mostly linear synthetic data, the simple interpretable model performs best, which is worth knowing before choosing a deep model.

**OLTP vs star schema** (100,000 sales rows, SQLite, median of repeated runs; full report in [docs/performance_report.md](docs/performance_report.md))

| Query | OLTP | Star schema | Data mart |
|---|---:|---:|---:|
| Q1 · Sales of a product by location over a period | 0.91 ms | **0.54 ms** (1.7x) | – |
| Q2 · Max sales of a product over time at a location | 0.26 ms | **0.22 ms** (1.2x) | – |
| Q3 · Monthly revenue by region & category | 466 ms | 166 ms (2.8x) | **35 ms** (13.4x) |

Sub-millisecond timings (Q1, Q2) vary from run to run. The large roll-up (Q3) shows the real difference between the designs.

Every query returns identical results on both schemas, and this is checked automatically.

---

## 🗂️ Project structure

```
dmdw-analytics-platform/
├── app.py                      # Streamlit entry point (navigation + sidebar)
├── dashboard/                  # UI layer only
│   ├── data.py                 # cached data/model loaders
│   ├── filters.py              # sidebar filters + persistent widget state
│   ├── theme.py                # colours, Plotly template, CSS helpers
│   └── views/                  # home, hospital (7 pages), warehouse (3 pages)
├── dmdw/                       # core Python package (no Streamlit imports)
│   ├── config.py               # all tunable settings in one place
│   ├── __main__.py             # CLI: python -m dmdw ...
│   ├── hospital/               # data_generator, analytics, models, nlp
│   └── warehouse/              # generator, etl, queries, benchmark
├── sql/
│   ├── oltp/schema.sql         # normalised 3NF source schema
│   ├── warehouse/              # 01 staging → 02 star schema → 03 transform/load → 04 data mart
│   ├── queries/                # named benchmark queries (oltp.sql, star.sql)
│   └── mysql/                  # MySQL reference DDL (with partitioning)
├── docs/                       # architecture, warehouse design, data dictionary, benchmark report
├── tests/                      # pytest suite
├── data/                       # generated SQLite databases (git-ignored)
└── .github/workflows/ci.yml
```

---

## 📚 Documentation

- [Architecture](docs/architecture.md): how the pieces fit together
- [Data warehouse design](docs/data_warehouse.md): ER model, star schema, ETL steps, design decisions
- [Data dictionary](docs/data_dictionary.md): every column of the hospital dataset and the warehouse tables
- [Performance report](docs/performance_report.md): generated by `python -m dmdw benchmark`

## 🧪 Development

```bash
pip install -r requirements-dev.txt
pytest          # tests use a temporary warehouse and never touch data/
ruff check .
```

## 📸 Screenshots

_Add dashboard screenshots to `docs/screenshots/` and link them here._

## 📝 License

[MIT](LICENSE)
