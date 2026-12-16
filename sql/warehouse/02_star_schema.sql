-- =====================================================================
-- 2. STAR SCHEMA
-- =====================================================================
-- One fact table (grain = one sales line) surrounded by four
-- denormalised dimensions. Dimensions use surrogate keys; the original
-- OLTP ids are kept as natural/business keys.

DROP TABLE IF EXISTS fact_sales;
DROP TABLE IF EXISTS dim_date;
DROP TABLE IF EXISTS dim_product;
DROP TABLE IF EXISTS dim_customer;
DROP TABLE IF EXISTS dim_location;

CREATE TABLE dim_date (
    date_key      INTEGER PRIMARY KEY,      -- yyyymmdd, e.g. 20240131
    full_date     DATE    NOT NULL UNIQUE,
    day           INTEGER NOT NULL,
    day_name      TEXT    NOT NULL,
    day_of_week   INTEGER NOT NULL,         -- 0 = Sunday ... 6 = Saturday
    is_weekend    INTEGER NOT NULL,
    week_of_year  INTEGER NOT NULL,
    month         INTEGER NOT NULL,
    month_name    TEXT    NOT NULL,
    quarter       INTEGER NOT NULL,
    year          INTEGER NOT NULL
);

CREATE TABLE dim_product (
    product_key   INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id    INTEGER NOT NULL UNIQUE,  -- natural key from OLTP
    product_name  TEXT    NOT NULL,
    category      TEXT    NOT NULL,         -- denormalised from category table
    brand         TEXT,
    unit_price    REAL
);

CREATE TABLE dim_customer (
    customer_key      INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id       INTEGER NOT NULL UNIQUE,
    customer_name     TEXT    NOT NULL,
    gender            TEXT,
    segment           TEXT,
    registration_date DATE
);

CREATE TABLE dim_location (
    location_key  INTEGER PRIMARY KEY AUTOINCREMENT,
    location_id   INTEGER NOT NULL UNIQUE,
    store_name    TEXT    NOT NULL,
    city          TEXT    NOT NULL,
    province      TEXT    NOT NULL,
    region        TEXT    NOT NULL,
    store_type    TEXT
);

CREATE TABLE fact_sales (
    sales_key        INTEGER PRIMARY KEY AUTOINCREMENT,
    sales_id         INTEGER NOT NULL UNIQUE,   -- degenerate dimension (OLTP receipt id)
    date_key         INTEGER NOT NULL REFERENCES dim_date (date_key),
    product_key      INTEGER NOT NULL REFERENCES dim_product (product_key),
    customer_key     INTEGER NOT NULL REFERENCES dim_customer (customer_key),
    location_key     INTEGER NOT NULL REFERENCES dim_location (location_key),
    quantity         INTEGER NOT NULL,
    unit_price       REAL    NOT NULL,
    discount_amount  REAL    NOT NULL,
    sales_amount     REAL    NOT NULL,
    payment_method   TEXT,
    sales_channel    TEXT
);

-- Foreign-key indexes + one composite index for "product at location over time"
CREATE INDEX idx_fact_date     ON fact_sales (date_key);
CREATE INDEX idx_fact_product  ON fact_sales (product_key);
CREATE INDEX idx_fact_customer ON fact_sales (customer_key);
CREATE INDEX idx_fact_location ON fact_sales (location_key);
CREATE INDEX idx_fact_prod_loc_date ON fact_sales (product_key, location_key, date_key);
CREATE INDEX idx_dim_date_year_month ON dim_date (year, month);
