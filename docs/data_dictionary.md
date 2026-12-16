# Data Dictionary

## Hospital dataset (`dmdw.hospital.data_generator.generate_hospital_data`)

One row per patient episode. Defaults: 5,000 rows covering the last 180 days, seed 42.

| Column | Type | Description |
|---|---|---|
| `patient_id` | str | Unique episode id (e.g. `P1000011`) |
| `age` | int | 0–100; mean depends on department (e.g. Pediatrics is young) |
| `gender` | str | `Male` / `Female` |
| `department` | str | Cardiology, General Medicine, Orthopedics, Pediatrics, Neurology, Emergency, Oncology, ICU |
| `patient_type` | str | `Admitted`, `OPD`, `Emergency` |
| `severity` | ordered category | `Low` < `Medium` < `High` < `Critical` |
| `comorbidities` | int | Number of chronic conditions (more likely with age) |
| `admission_date`, `discharge_date` | datetime | Episode dates (discharge ≥ admission) |
| `length_of_stay` | int | Days; driven by severity, department and type |
| `diagnosis`, `symptoms` | str | Department-specific clinical text |
| `doctor` | str | Treating doctor (60 doctors across departments) |
| `ward_type`, `bed_number` | str | Ward and bed assignment |
| `bill_amount` | float | LKR; department base × severity × length of stay |
| `insurance` | str | `Private`, `Government`, `None` |
| `payment_status` | str | `Paid`, `Pending`, `Insurance Claim` |
| `followup_required` | str | `Yes` / `No` |
| `treatment_outcome` | str | `Successful`, `Ongoing`, `Unsuccessful` |
| `readmitted` | int (0/1) | **ML target**: 30-day readmission, about 15% positive |
| `scan_type` | str | `CT`, `MRI`, `X-Ray`, `Ultrasound`, `ECG` or `None` |
| `video_consultation` | str | `Yes` / `No` |
| `doctor_notes` | str | Free-text clinical note, used for NLP |
| `patient_feedback` | str | Free-text feedback, used for NLP |

Derived in the dashboard: `note_sentiment` (−1…1) and `note_label` (Positive/Neutral/Negative), plus `segment` (K-Means).

**ML features:** age, length_of_stay, comorbidities, bill_amount (numeric, scaled), severity (ordinal), department, patient_type, gender, insurance, followup_required (one-hot).

## Retail warehouse

| Table | Rows (default) | Description |
|---|---:|---|
| `dim_date` | 731 | Every day 2023-01-01 to 2024-12-31 |
| `dim_product` | 120 | Products in 6 categories |
| `dim_customer` | 2,000 | Customers with segment and gender |
| `dim_location` | 20 | Sri Lankan stores with city, province and region |
| `fact_sales` | 100,000 | Sales lines: quantity, unit price, discount amount, sales amount, payment method, channel |
| `mart_monthly_sales` | about 33,500 | Month × product × store: transactions, quantity, max quantity, revenue, discount |
| `vw_sales_detail` | view | Fully joined sales lines for ad-hoc analysis |

`sales_amount = quantity × unit_price × (1 − discount_pct/100)`. The total is identical in OLTP, the fact table and the mart (verified by tests).
