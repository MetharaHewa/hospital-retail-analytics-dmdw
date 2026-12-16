-- =====================================================================
-- Star schema - MySQL 8 version (reference; the app uses SQLite)
-- Includes yearly RANGE partitioning of the fact table.
-- =====================================================================
CREATE DATABASE IF NOT EXISTS dmdw_warehouse;
USE dmdw_warehouse;

CREATE TABLE dim_date (
    date_key     INT PRIMARY KEY,          -- yyyymmdd
    full_date    DATE NOT NULL UNIQUE,
    day          TINYINT NOT NULL,
    day_name     VARCHAR(10) NOT NULL,
    day_of_week  TINYINT NOT NULL,
    is_weekend   TINYINT(1) NOT NULL,
    week_of_year TINYINT NOT NULL,
    month        TINYINT NOT NULL,
    month_name   VARCHAR(10) NOT NULL,
    quarter      TINYINT NOT NULL,
    year         SMALLINT NOT NULL,
    INDEX idx_year_month (year, month)
) ENGINE = InnoDB;

CREATE TABLE dim_product (
    product_key  INT PRIMARY KEY AUTO_INCREMENT,
    product_id   INT NOT NULL UNIQUE,
    product_name VARCHAR(120) NOT NULL,
    category     VARCHAR(50) NOT NULL,
    brand        VARCHAR(50),
    unit_price   DECIMAL(12, 2)
) ENGINE = InnoDB;

CREATE TABLE dim_customer (
    customer_key      INT PRIMARY KEY AUTO_INCREMENT,
    customer_id       INT NOT NULL UNIQUE,
    customer_name     VARCHAR(100) NOT NULL,
    gender            VARCHAR(10),
    segment           VARCHAR(30),
    registration_date DATE
) ENGINE = InnoDB;

CREATE TABLE dim_location (
    location_key INT PRIMARY KEY AUTO_INCREMENT,
    location_id  INT NOT NULL UNIQUE,
    store_name   VARCHAR(100) NOT NULL,
    city         VARCHAR(50) NOT NULL,
    province     VARCHAR(50) NOT NULL,
    region       VARCHAR(20) NOT NULL,
    store_type   VARCHAR(20)
) ENGINE = InnoDB;

-- Partitioned tables in MySQL cannot have foreign keys, and the partition
-- column must be part of every unique key - hence the composite PK.
CREATE TABLE fact_sales (
    sales_key       BIGINT NOT NULL AUTO_INCREMENT,
    sales_id        BIGINT NOT NULL,
    date_key        INT NOT NULL,
    product_key     INT NOT NULL,
    customer_key    INT NOT NULL,
    location_key    INT NOT NULL,
    quantity        INT NOT NULL,
    unit_price      DECIMAL(12, 2) NOT NULL,
    discount_amount DECIMAL(14, 2) NOT NULL,
    sales_amount    DECIMAL(14, 2) NOT NULL,
    payment_method  VARCHAR(20),
    sales_channel   VARCHAR(20),
    PRIMARY KEY (sales_key, date_key),
    INDEX idx_fact_prod_loc_date (product_key, location_key, date_key),
    INDEX idx_fact_date (date_key)
) ENGINE = InnoDB
PARTITION BY RANGE (date_key) (
    PARTITION p2023 VALUES LESS THAN (20240101),
    PARTITION p2024 VALUES LESS THAN (20250101),
    PARTITION pmax  VALUES LESS THAN MAXVALUE
);
