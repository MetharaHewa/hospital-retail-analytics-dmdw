-- =====================================================================
-- 1. STAGING AREA
-- =====================================================================
-- Raw copies of the OLTP tables, extracted as-is. No keys, no
-- constraints: staging is a landing zone that is truncated every run.

DROP TABLE IF EXISTS stg_category;
DROP TABLE IF EXISTS stg_product;
DROP TABLE IF EXISTS stg_customer;
DROP TABLE IF EXISTS stg_location;
DROP TABLE IF EXISTS stg_sales;

CREATE TABLE stg_category (category_id INTEGER, category_name TEXT);
CREATE TABLE stg_product  (product_id INTEGER, product_name TEXT, category_id INTEGER, brand TEXT, unit_price REAL);
CREATE TABLE stg_customer (customer_id INTEGER, customer_name TEXT, gender TEXT, email TEXT, phone TEXT,
                           segment TEXT, registration_date TEXT);
CREATE TABLE stg_location (location_id INTEGER, store_name TEXT, city TEXT, province TEXT, region TEXT, store_type TEXT);
CREATE TABLE stg_sales    (sales_id INTEGER, product_id INTEGER, customer_id INTEGER, location_id INTEGER,
                           transaction_date TEXT, quantity INTEGER, unit_price REAL, discount_pct REAL,
                           total_amount REAL, payment_method TEXT, sales_channel TEXT);
