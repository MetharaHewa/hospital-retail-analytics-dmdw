-- =====================================================================
-- The same analytical questions against the STAR schema (and data mart)
-- Results are identical to oltp.sql - this is verified by the test-suite.
-- =====================================================================

-- name: q1_total_sales_by_location
SELECT l.store_name,
       l.city,
       l.region,
       SUM(f.quantity)                 AS quantity,
       ROUND(SUM(f.sales_amount), 2)   AS total_sales
FROM fact_sales f
JOIN dim_product  p ON p.product_key  = f.product_key
JOIN dim_location l ON l.location_key = f.location_key
WHERE p.product_id = :product_id
  -- smart yyyymmdd date keys let us range-filter the fact table directly
  AND f.date_key BETWEEN CAST(STRFTIME('%Y%m%d', :start_date) AS INTEGER)
                     AND CAST(STRFTIME('%Y%m%d', :end_date)   AS INTEGER)
GROUP BY l.location_key
ORDER BY total_sales DESC, l.store_name;

-- name: q2_max_sales_over_time
SELECT d.year,
       d.month,
       COUNT(*)          AS transactions,
       SUM(f.quantity)   AS total_quantity,
       MAX(f.quantity)   AS max_quantity_single_sale
FROM fact_sales f
JOIN dim_product  p ON p.product_key  = f.product_key
JOIN dim_location l ON l.location_key = f.location_key
JOIN dim_date     d ON d.date_key     = f.date_key
WHERE p.product_id  = :product_id
  AND l.location_id = :location_id
  AND f.date_key BETWEEN CAST(STRFTIME('%Y%m%d', :start_date) AS INTEGER)
                     AND CAST(STRFTIME('%Y%m%d', :end_date)   AS INTEGER)
GROUP BY d.year, d.month
ORDER BY d.year, d.month;

-- name: q3_revenue_by_region_category
SELECT d.year,
       d.month,
       l.region,
       p.category,
       ROUND(SUM(f.sales_amount), 2) AS revenue
FROM fact_sales f
JOIN dim_date     d ON d.date_key     = f.date_key
JOIN dim_location l ON l.location_key = f.location_key
JOIN dim_product  p ON p.product_key  = f.product_key
GROUP BY d.year, d.month, l.region, p.category
ORDER BY d.year, d.month, l.region, p.category;

-- name: q3_revenue_by_region_category_mart
-- Same roll-up answered from the pre-aggregated data mart
SELECT year,
       month,
       region,
       category,
       ROUND(SUM(revenue), 2) AS revenue
FROM mart_monthly_sales
GROUP BY year, month, region, category
ORDER BY year, month, region, category;
