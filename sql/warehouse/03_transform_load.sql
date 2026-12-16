-- =====================================================================
-- 3. TRANSFORM & LOAD  (staging  ->  star schema)
-- =====================================================================

-- ---- dim_date: generated for every day in the sales period (recursive CTE)
INSERT INTO dim_date
WITH RECURSIVE dates(d) AS (
    SELECT MIN(DATE(transaction_date)) FROM stg_sales
    UNION ALL
    SELECT DATE(d, '+1 day') FROM dates
    WHERE d < (SELECT MAX(DATE(transaction_date)) FROM stg_sales)
)
SELECT
    CAST(STRFTIME('%Y%m%d', d) AS INTEGER)                         AS date_key,
    d                                                              AS full_date,
    CAST(STRFTIME('%d', d) AS INTEGER)                             AS day,
    CASE CAST(STRFTIME('%w', d) AS INTEGER)
        WHEN 0 THEN 'Sunday'   WHEN 1 THEN 'Monday'  WHEN 2 THEN 'Tuesday'
        WHEN 3 THEN 'Wednesday' WHEN 4 THEN 'Thursday' WHEN 5 THEN 'Friday'
        ELSE 'Saturday' END                                        AS day_name,
    CAST(STRFTIME('%w', d) AS INTEGER)                             AS day_of_week,
    CASE WHEN STRFTIME('%w', d) IN ('0', '6') THEN 1 ELSE 0 END    AS is_weekend,
    CAST(STRFTIME('%W', d) AS INTEGER)                             AS week_of_year,
    CAST(STRFTIME('%m', d) AS INTEGER)                             AS month,
    CASE CAST(STRFTIME('%m', d) AS INTEGER)
        WHEN 1 THEN 'January' WHEN 2 THEN 'February' WHEN 3 THEN 'March'
        WHEN 4 THEN 'April'   WHEN 5 THEN 'May'      WHEN 6 THEN 'June'
        WHEN 7 THEN 'July'    WHEN 8 THEN 'August'   WHEN 9 THEN 'September'
        WHEN 10 THEN 'October' WHEN 11 THEN 'November' ELSE 'December' END AS month_name,
    (CAST(STRFTIME('%m', d) AS INTEGER) + 2) / 3                   AS quarter,
    CAST(STRFTIME('%Y', d) AS INTEGER)                             AS year
FROM dates;

-- ---- dim_product: join category to denormalise it, trim/clean text
INSERT INTO dim_product (product_id, product_name, category, brand, unit_price)
SELECT p.product_id, TRIM(p.product_name), COALESCE(c.category_name, 'Unknown'),
       NULLIF(TRIM(p.brand), ''), ROUND(p.unit_price, 2)
FROM stg_product p
LEFT JOIN stg_category c ON c.category_id = p.category_id;

-- ---- dim_customer
INSERT INTO dim_customer (customer_id, customer_name, gender, segment, registration_date)
SELECT customer_id, TRIM(customer_name),
       CASE UPPER(gender) WHEN 'M' THEN 'Male' WHEN 'F' THEN 'Female' ELSE 'Unknown' END,
       COALESCE(segment, 'Unknown'), DATE(registration_date)
FROM stg_customer;

-- ---- dim_location
INSERT INTO dim_location (location_id, store_name, city, province, region, store_type)
SELECT location_id, TRIM(store_name), city, province, region, store_type
FROM stg_location;

-- ---- fact_sales: swap natural keys for surrogate keys, derive measures
INSERT INTO fact_sales (sales_id, date_key, product_key, customer_key, location_key,
                        quantity, unit_price, discount_amount, sales_amount,
                        payment_method, sales_channel)
SELECT s.sales_id,
       CAST(STRFTIME('%Y%m%d', s.transaction_date) AS INTEGER),
       dp.product_key,
       dc.customer_key,
       dl.location_key,
       s.quantity,
       s.unit_price,
       ROUND(s.quantity * s.unit_price - s.total_amount, 2) AS discount_amount,
       s.total_amount                                       AS sales_amount,
       s.payment_method,
       s.sales_channel
FROM stg_sales s
JOIN dim_product  dp ON dp.product_id  = s.product_id
JOIN dim_customer dc ON dc.customer_id = s.customer_id
JOIN dim_location dl ON dl.location_id = s.location_id;
