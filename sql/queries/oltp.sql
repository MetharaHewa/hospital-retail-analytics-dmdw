-- =====================================================================
-- Analytical queries against the OLTP (normalised) schema
-- Each query starts with "-- name: <id>" so Python can load it by name.
-- Named parameters (:product_id, ...) are bound by the caller.
-- =====================================================================

-- name: q1_total_sales_by_location
-- Total sales for a given product by location over a time period
SELECT l.store_name,
       l.city,
       l.region,
       SUM(s.quantity)            AS quantity,
       ROUND(SUM(s.total_amount), 2) AS total_sales
FROM sales s
JOIN location l ON l.location_id = s.location_id
WHERE s.product_id = :product_id
  AND s.transaction_date BETWEEN :start_date AND :end_date
GROUP BY l.location_id
ORDER BY total_sales DESC, l.store_name;

-- name: q2_max_sales_over_time
-- Maximum number of sales (units) for a given product over time at a given location
SELECT CAST(STRFTIME('%Y', s.transaction_date) AS INTEGER) AS year,
       CAST(STRFTIME('%m', s.transaction_date) AS INTEGER) AS month,
       COUNT(*)          AS transactions,
       SUM(s.quantity)   AS total_quantity,
       MAX(s.quantity)   AS max_quantity_single_sale
FROM sales s
WHERE s.product_id  = :product_id
  AND s.location_id = :location_id
  AND s.transaction_date BETWEEN :start_date AND :end_date
GROUP BY year, month
ORDER BY year, month;

-- name: q3_revenue_by_region_category
-- Monthly revenue by region and product category (a typical OLAP roll-up)
SELECT CAST(STRFTIME('%Y', s.transaction_date) AS INTEGER) AS year,
       CAST(STRFTIME('%m', s.transaction_date) AS INTEGER) AS month,
       l.region,
       c.category_name               AS category,
       ROUND(SUM(s.total_amount), 2) AS revenue
FROM sales s
JOIN location l ON l.location_id = s.location_id
JOIN product  p ON p.product_id  = s.product_id
JOIN category c ON c.category_id = p.category_id
GROUP BY year, month, l.region, c.category_name
ORDER BY year, month, l.region, category;
