# Performance Report: OLTP vs Star Schema

_Generated 2026-12-16 14:53 · SQLite · 7 timed runs per query after one warm-up · 100,000 sales rows_

| Query | Schema | Median (ms) | Min (ms) | Max (ms) | Rows | Same answer |
|---|---|---:|---:|---:|---:|:---:|
| Q1 · Total sales of a product by location over a period | OLTP (3NF) | 0.91 | 0.70 | 1.74 | 20 | ✅ |
| Q1 · Total sales of a product by location over a period | Star schema | 0.54 | 0.46 | 1.12 | 20 | ✅ |
| Q2 · Max sales of a product over time at a location | OLTP (3NF) | 0.26 | 0.15 | 0.45 | 7 | ✅ |
| Q2 · Max sales of a product over time at a location | Star schema | 0.22 | 0.21 | 0.52 | 7 | ✅ |
| Q3 · Monthly revenue roll-up by region & category | OLTP (3NF) | 466.33 | 438.13 | 498.01 | 720 | ✅ |
| Q3 · Monthly revenue roll-up by region & category | Star schema | 166.50 | 154.93 | 172.24 | 720 | ✅ |
| Q3 · Monthly revenue roll-up by region & category | Data mart | 34.92 | 34.01 | 39.87 | 720 | ✅ |

## Summary

- **Q1 · Total sales of a product by location over a period** - Star schema was **1.7x** faster than OLTP.
- **Q2 · Max sales of a product over time at a location** - Star schema was **1.2x** faster than OLTP.
- **Q3 · Monthly revenue roll-up by region & category** - Data mart was **13.4x** faster than OLTP.

## Interpretation

- **Highly selective queries (Q1, Q2)** touch only a few hundred rows through indexes, so both schemas are fast.
  The star schema wins because its smart `yyyymmdd` date keys allow a range filter directly on the fact table,
  served by the composite `(product_key, location_key, date_key)` index.
- **Large roll-ups (Q3)** are where dimensional modelling shines: the OLTP version must join four normalised
  tables and parse dates for every row, while the star schema joins small dimensions with pre-computed
  calendar attributes, and the **data mart** answers from a pre-aggregated table.
- SQLite runs in-process with no network or concurrency, so absolute numbers are small; the *relative*
  differences grow with data volume and on server databases (MySQL versions of the schemas are in `sql/mysql`).

Regenerate with: `python -m dmdw benchmark`
