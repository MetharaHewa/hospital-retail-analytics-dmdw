# Architecture

```mermaid
flowchart LR
    subgraph DM["Data mining · hospital"]
        G1[data_generator.py<br/>synthetic patients] --> A[analytics.py<br/>KPIs · census · forecast · K-Means]
        G1 --> M[models.py<br/>LR · RF · HGB · TabNet]
        G1 --> N[nlp.py<br/>VADER sentiment · terms]
    end
    subgraph DW["Data warehousing · retail"]
        G2[generator.py<br/>synthetic sales] --> O[(oltp.db<br/>3NF)]
        O -->|etl.py + sql/warehouse| W[(warehouse.db<br/>star schema + mart)]
        O & W --> B[benchmark.py / queries.py]
    end
    A & M & N --> D[Streamlit dashboard<br/>app.py + dashboard/]
    W & B --> D
    A & M & B --> C[CLI<br/>python -m dmdw]
```

## Layers

| Layer | Folder | Rule |
|---|---|---|
| Configuration | `dmdw/config.py` | All tunable values (sizes, seeds, thresholds, paths) live here. |
| Domain logic | `dmdw/` | Pure Python, pandas and scikit-learn. It never imports Streamlit, so the CLI and tests can use it. |
| SQL | `sql/` | Stored as `.sql` files and executed by `etl.py`; named queries are parsed from `-- name:` markers. |
| Presentation | `app.py`, `dashboard/` | Streamlit pages and caching only; calls into `dmdw`. |

## Dashboard flow

1. `app.py` sets up the page, applies the theme and makes sure the warehouse exists (building it on the first run).
2. `st.navigation` registers 11 pages in three sections.
3. For hospital pages, the sidebar draws the **dataset settings** (record count, seed, TabNet) and the **filters**. The full and filtered DataFrames are put in `st.session_state` before the page runs.
4. Heavy work is cached: data generation and warehouse queries use `st.cache_data`, trained models use `st.cache_resource`.

## Key design decisions

- **Synthetic but realistic data.** Readmission is drawn from a logistic model of age, severity, comorbidities, length of stay and follow-up, so the ML models have a real signal to learn and the results can be explained.
- **SQLite** keeps the project zero-setup. MySQL DDL with partitioning is included in `sql/mysql/` for a server deployment.
- **Honest model comparison.** Every model uses the same preprocessing pipeline and hold-out split, and is ranked by ROC-AUC. Class imbalance is handled with class weights.
- **Correctness before speed.** The benchmark checks that OLTP and star-schema queries return identical results before it compares timings.
