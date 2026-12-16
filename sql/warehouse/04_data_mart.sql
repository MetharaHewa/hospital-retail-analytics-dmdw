-- =====================================================================
-- 4. SALES DATA MART  (pre-aggregated for dashboards / BI tools)
-- =====================================================================
-- SQLite has no materialised views, so the mart is a physical summary
-- table that is rebuilt by every ETL run (same idea as a materialised
-- view refresh in PostgreSQL / Oracle).

DROP TABLE IF EXISTS mart_monthly_sales;
DROP VIEW  IF EXISTS vw_sales_detail;

CREATE TABLE mart_monthly_sales AS
SELECT d.year,
       d.month,
       PRINTF('%04d-%02d', d.year, d.month)  AS year_month,
       p.product_key,
       p.product_name,
       p.category,
       l.location_key,
       l.store_name,
       l.city,
       l.region,
       COUNT(*)              AS transactions,
       SUM(f.quantity)       AS quantity,
       MAX(f.quantity)       AS max_quantity,
       SUM(f.sales_amount)   AS revenue,
       SUM(f.discount_amount) AS discount
FROM fact_sales f
JOIN dim_date     d ON d.date_key     = f.date_key
JOIN dim_product  p ON p.product_key  = f.product_key
JOIN dim_location l ON l.location_key = f.location_key
GROUP BY d.year, d.month, p.product_key, l.location_key;

CREATE INDEX idx_mart_ym       ON mart_monthly_sales (year_month);
CREATE INDEX idx_mart_prod_loc ON mart_monthly_sales (product_key, location_key);

-- Convenience view: fully denormalised sales lines (great for ad-hoc analysis)
CREATE VIEW vw_sales_detail AS
SELECT f.sales_id, d.full_date, d.year, d.quarter, d.month, d.day_name, d.is_weekend,
       p.product_name, p.category, p.brand,
       c.customer_name, c.gender, c.segment,
       l.store_name, l.city, l.province, l.region, l.store_type,
       f.quantity, f.unit_price, f.discount_amount, f.sales_amount,
       f.payment_method, f.sales_channel
FROM fact_sales f
JOIN dim_date     d ON d.date_key     = f.date_key
JOIN dim_product  p ON p.product_key  = f.product_key
JOIN dim_customer c ON c.customer_key = f.customer_key
JOIN dim_location l ON l.location_key = f.location_key;
