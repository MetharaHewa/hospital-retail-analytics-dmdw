-- =====================================================================
-- OLTP schema - MySQL 8 version (reference; the app uses SQLite)
-- =====================================================================
CREATE DATABASE IF NOT EXISTS dmdw_oltp;
USE dmdw_oltp;

CREATE TABLE category (
    category_id   INT PRIMARY KEY AUTO_INCREMENT,
    category_name VARCHAR(50) NOT NULL UNIQUE
) ENGINE = InnoDB;

CREATE TABLE product (
    product_id   INT PRIMARY KEY AUTO_INCREMENT,
    product_name VARCHAR(120) NOT NULL,
    category_id  INT NOT NULL,
    brand        VARCHAR(50),
    unit_price   DECIMAL(12, 2) NOT NULL CHECK (unit_price > 0),
    FOREIGN KEY (category_id) REFERENCES category (category_id)
) ENGINE = InnoDB;

CREATE TABLE customer (
    customer_id       INT PRIMARY KEY AUTO_INCREMENT,
    customer_name     VARCHAR(100) NOT NULL,
    gender            CHAR(1),
    email             VARCHAR(120) UNIQUE,
    phone             VARCHAR(20),
    segment           VARCHAR(30),
    registration_date DATE NOT NULL
) ENGINE = InnoDB;

CREATE TABLE location (
    location_id INT PRIMARY KEY AUTO_INCREMENT,
    store_name  VARCHAR(100) NOT NULL,
    city        VARCHAR(50) NOT NULL,
    province    VARCHAR(50) NOT NULL,
    region      VARCHAR(20) NOT NULL,
    store_type  VARCHAR(20)
) ENGINE = InnoDB;

CREATE TABLE sales (
    sales_id         BIGINT PRIMARY KEY AUTO_INCREMENT,
    product_id       INT NOT NULL,
    customer_id      INT NOT NULL,
    location_id      INT NOT NULL,
    transaction_date DATE NOT NULL,
    quantity         INT NOT NULL CHECK (quantity > 0),
    unit_price       DECIMAL(12, 2) NOT NULL,
    discount_pct     DECIMAL(5, 2) NOT NULL DEFAULT 0,
    total_amount     DECIMAL(14, 2) NOT NULL,
    payment_method   VARCHAR(20),
    sales_channel    VARCHAR(20),
    FOREIGN KEY (product_id)  REFERENCES product (product_id),
    FOREIGN KEY (customer_id) REFERENCES customer (customer_id),
    FOREIGN KEY (location_id) REFERENCES location (location_id),
    INDEX idx_sales_date (transaction_date)
) ENGINE = InnoDB;
