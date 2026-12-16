-- =====================================================================
-- OLTP schema (SQLite) - normalised (3NF) transactional sales database
-- =====================================================================
-- Optimised for many small inserts/updates with strong integrity.
-- Category is split into its own table (normalisation); the star schema
-- later folds it back into dim_product (denormalisation).

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS sales;
DROP TABLE IF EXISTS product;
DROP TABLE IF EXISTS category;
DROP TABLE IF EXISTS customer;
DROP TABLE IF EXISTS location;

CREATE TABLE category (
    category_id     INTEGER PRIMARY KEY,
    category_name   TEXT    NOT NULL UNIQUE
);

CREATE TABLE product (
    product_id      INTEGER PRIMARY KEY,
    product_name    TEXT    NOT NULL,
    category_id     INTEGER NOT NULL REFERENCES category (category_id),
    brand           TEXT,
    unit_price      REAL    NOT NULL CHECK (unit_price > 0)
);

CREATE TABLE customer (
    customer_id       INTEGER PRIMARY KEY,
    customer_name     TEXT NOT NULL,
    gender            TEXT CHECK (gender IN ('M', 'F')),
    email             TEXT UNIQUE,
    phone             TEXT,
    segment           TEXT,
    registration_date DATE NOT NULL
);

CREATE TABLE location (
    location_id     INTEGER PRIMARY KEY,
    store_name      TEXT NOT NULL,
    city            TEXT NOT NULL,
    province        TEXT NOT NULL,
    region          TEXT NOT NULL,
    store_type      TEXT
);

CREATE TABLE sales (
    sales_id          INTEGER PRIMARY KEY,
    product_id        INTEGER NOT NULL REFERENCES product (product_id),
    customer_id       INTEGER NOT NULL REFERENCES customer (customer_id),
    location_id       INTEGER NOT NULL REFERENCES location (location_id),
    transaction_date  DATE    NOT NULL,
    quantity          INTEGER NOT NULL CHECK (quantity > 0),
    unit_price        REAL    NOT NULL,
    discount_pct      REAL    NOT NULL DEFAULT 0 CHECK (discount_pct BETWEEN 0 AND 100),
    total_amount      REAL    NOT NULL,
    payment_method    TEXT,
    sales_channel     TEXT
);

-- Indexes supporting the typical OLTP look-ups and the benchmark queries
CREATE INDEX idx_sales_product  ON sales (product_id);
CREATE INDEX idx_sales_customer ON sales (customer_id);
CREATE INDEX idx_sales_location ON sales (location_id);
CREATE INDEX idx_sales_date     ON sales (transaction_date);
CREATE INDEX idx_product_category ON product (category_id);
