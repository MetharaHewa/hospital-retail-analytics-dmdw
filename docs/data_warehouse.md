# Data Warehouse Design

## 1. Source system: OLTP (3NF)

```mermaid
erDiagram
    CATEGORY ||--o{ PRODUCT : groups
    PRODUCT  ||--o{ SALES : "sold in"
    CUSTOMER ||--o{ SALES : buys
    LOCATION ||--o{ SALES : "sold at"
    CATEGORY { int category_id PK  text category_name }
    PRODUCT  { int product_id PK  text product_name  int category_id FK  text brand  real unit_price }
    CUSTOMER { int customer_id PK  text customer_name  text gender  text email  text segment  date registration_date }
    LOCATION { int location_id PK  text store_name  text city  text province  text region  text store_type }
    SALES    { int sales_id PK  int product_id FK  int customer_id FK  int location_id FK  date transaction_date  int quantity  real unit_price  real discount_pct  real total_amount  text payment_method  text sales_channel }
```

This design is normalised to avoid update anomalies and suits many small transactional writes. Analytical questions need several joins and date parsing on every row.

## 2. Target: star schema

```mermaid
erDiagram
    DIM_DATE     ||--o{ FACT_SALES : date_key
    DIM_PRODUCT  ||--o{ FACT_SALES : product_key
    DIM_CUSTOMER ||--o{ FACT_SALES : customer_key
    DIM_LOCATION ||--o{ FACT_SALES : location_key
    DIM_DATE     { int date_key PK "yyyymmdd"  date full_date  int day_of_week  int is_weekend  int month  int quarter  int year }
    DIM_PRODUCT  { int product_key PK  int product_id "natural key"  text product_name  text category  text brand }
    DIM_CUSTOMER { int customer_key PK  int customer_id  text customer_name  text gender  text segment }
    DIM_LOCATION { int location_key PK  int location_id  text store_name  text city  text province  text region }
    FACT_SALES   { int sales_key PK  int sales_id "degenerate dim"  int date_key FK  int product_key FK  int customer_key FK  int location_key FK  int quantity  real discount_amount  real sales_amount }
```

- **Grain:** one row per sales line.
- **Surrogate keys** on dimensions; OLTP ids are kept as natural keys.
- **Denormalised `dim_product`:** the category table is folded in, which removes one join.
- **Smart date key** (`yyyymmdd` integer): date ranges filter directly on the fact table through the composite index `(product_key, location_key, date_key)`.
- **`dim_date`** is generated with a recursive CTE and holds pre-computed calendar attributes (weekday, weekend flag, quarter …).

## 3. ETL pipeline ([`dmdw/warehouse/etl.py`](../dmdw/warehouse/etl.py))

| Step | SQL file | What happens |
|---|---|---|
| Extract | `01_staging.sql` | `ATTACH` the OLTP database and copy its tables into `stg_*` staging tables. |
| Transform & load | `02_star_schema.sql`, `03_transform_load.sql` | Build the dimensions (denormalise, assign surrogate keys, generate `dim_date`), then the fact table (look up keys, compute discount and sales amount). |
| Aggregate | `04_data_mart.sql` | Build `mart_monthly_sales` (month × product × store), a physical summary that acts like a materialised view, plus the `vw_sales_detail` view. |
| Clean up | – | Truncate staging, `ANALYZE` for planner statistics, `VACUUM`. |

Every step is timed. The dashboard's **Design & Benchmark → ETL pipeline** tab shows the latest run and lets you rebuild with a different volume.

## 4. Benchmark queries ([`sql/queries`](../sql/queries))

| Id | Business question |
|---|---|
| Q1 | Total sales of a product by location over a period |
| Q2 | Maximum sales of a product over time at a location |
| Q3 | Monthly revenue roll-up by region and category (OLTP, star, **and** data mart) |

Results: [performance_report.md](performance_report.md).

## 5. MySQL version

`sql/mysql/` has equivalent DDL for MySQL 8 using InnoDB, proper `DATE`/`DECIMAL` types and `RANGE` partitioning of the fact table by `date_key`. Use it to run the same design on a server database.
