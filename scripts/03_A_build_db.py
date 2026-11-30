# Load the 9 raw Olist CSVs into MySQL and build the database.
# Input: CSVs in data/. Output: populated database.
# Reads credentials from config.py (environment variables).

"""
Step 3A: build the MySQL database and load the nine raw Olist CSVs.

Creates:
  - olist_independent (database)
  - raw_* tables with primary / unique keys (idempotency foundation)
  - a normalised CSV copy under output/staging (source files are NOT modified)

Run with:
  D:/Python312/python.exe src/03_A_build_db.py
"""

from __future__ import annotations

import csv
import subprocess
from pathlib import Path
import config

BASE = config.BASE
RAW = config.RAW
STAGE = BASE / "output" / "staging"
SQL_DIR = BASE / "src"
STAGE.mkdir(parents=True, exist_ok=True)

MYSQL = config.MYSQL
USER = "root"
PASSWORD = config.DB_PASSWORD
HOST = "127.0.0.1"
PORT = 3306

# table name -> (source csv, create table DDL, columns to load)
TABLES = {
    "raw_orders": (
        "olist_orders_dataset.csv",
        """CREATE TABLE raw_orders (
  order_id VARCHAR(32) NOT NULL PRIMARY KEY,
  customer_id VARCHAR(32) NOT NULL,
  order_status VARCHAR(20),
  order_purchase_timestamp DATETIME,
  order_approved_at DATETIME,
  order_delivered_carrier_date DATETIME,
  order_delivered_customer_date DATETIME,
  order_estimated_delivery_date DATETIME,
  UNIQUE KEY uq_customer (customer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        "order_id,customer_id,order_status,order_purchase_timestamp,order_approved_at,order_delivered_carrier_date,order_delivered_customer_date,order_estimated_delivery_date",
    ),
    "raw_order_items": (
        "olist_order_items_dataset.csv",
        """CREATE TABLE raw_order_items (
  order_id VARCHAR(32) NOT NULL,
  order_item_id INT NOT NULL,
  product_id VARCHAR(32) NOT NULL,
  seller_id VARCHAR(32) NOT NULL,
  shipping_limit_date DATETIME,
  price DECIMAL(12,4),
  freight_value DECIMAL(12,4),
  PRIMARY KEY (order_id, order_item_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        "order_id,order_item_id,product_id,seller_id,shipping_limit_date,price,freight_value",
    ),
    "raw_order_payments": (
        "olist_order_payments_dataset.csv",
        """CREATE TABLE raw_order_payments (
  order_id VARCHAR(32) NOT NULL,
  payment_sequential INT NOT NULL,
  payment_type VARCHAR(24),
  payment_installments INT,
  payment_value DECIMAL(12,4),
  PRIMARY KEY (order_id, payment_sequential)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        "order_id,payment_sequential,payment_type,payment_installments,payment_value",
    ),
    "raw_order_reviews": (
        "olist_order_reviews_dataset.csv",
        """CREATE TABLE raw_order_reviews (
  review_id VARCHAR(64) NOT NULL,
  order_id VARCHAR(32) NOT NULL,
  review_score INT,
  review_comment_title TEXT,
  review_comment_message TEXT,
  review_creation_date DATE,
  review_answer_timestamp DATETIME,
  PRIMARY KEY (review_id, order_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        "review_id,order_id,review_score,review_comment_title,review_comment_message,review_creation_date,review_answer_timestamp",
    ),
    "raw_customers": (
        "olist_customers_dataset.csv",
        """CREATE TABLE raw_customers (
  customer_id VARCHAR(32) NOT NULL PRIMARY KEY,
  customer_unique_id VARCHAR(32),
  customer_zip_code_prefix INT,
  customer_city VARCHAR(120),
  customer_state VARCHAR(2)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        "customer_id,customer_unique_id,customer_zip_code_prefix,customer_city,customer_state",
    ),
    "raw_products": (
        "olist_products_dataset.csv",
        """CREATE TABLE raw_products (
  product_id VARCHAR(32) NOT NULL PRIMARY KEY,
  product_category_name VARCHAR(120),
  product_name_lenght INT,
  product_description_lenght INT,
  product_photos_qty INT,
  product_weight_g DECIMAL(12,4),
  product_length_cm DECIMAL(12,4),
  product_height_cm DECIMAL(12,4),
  product_width_cm DECIMAL(12,4)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        "product_id,product_category_name,product_name_lenght,product_description_lenght,product_photos_qty,product_weight_g,product_length_cm,product_height_cm,product_width_cm",
    ),
    "raw_sellers": (
        "olist_sellers_dataset.csv",
        """CREATE TABLE raw_sellers (
  seller_id VARCHAR(32) NOT NULL PRIMARY KEY,
  seller_zip_code_prefix INT,
  seller_city VARCHAR(120),
  seller_state VARCHAR(2)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        "seller_id,seller_zip_code_prefix,seller_city,seller_state",
    ),
    "raw_geolocation": (
        "olist_geolocation_dataset.csv",
        """CREATE TABLE raw_geolocation (
  geolocation_zip_code_prefix INT NOT NULL,
  geolocation_lat DECIMAL(12,8),
  geolocation_lng DECIMAL(12,8),
  geolocation_city VARCHAR(120),
  geolocation_state VARCHAR(2),
  KEY idx_zip (geolocation_zip_code_prefix)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        "geolocation_zip_code_prefix,geolocation_lat,geolocation_lng,geolocation_city,geolocation_state",
    ),
    "raw_category_translation": (
        "product_category_name_translation.csv",
        """CREATE TABLE raw_category_translation (
  product_category_name VARCHAR(120) NOT NULL PRIMARY KEY,
  product_category_name_english VARCHAR(120)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        "product_category_name,product_category_name_english",
    ),
}

# Reference tables were derived from GDP.xls; load the prepared CSV versions.
REF = config.RAW
REFERENCE_TABLES = {
    "raw_ibge_city_gdp": (
        REF / "ibge_municipality_gdp_2017_B.csv",
        """CREATE TABLE raw_ibge_city_gdp (
  municipality_code VARCHAR(16) NOT NULL,
  municipality_name VARCHAR(160),
  state_code VARCHAR(2) NOT NULL,
  year INT,
  va_agro_thousand_brl DECIMAL(18,4),
  va_industry_thousand_brl DECIMAL(18,4),
  va_services_thousand_brl DECIMAL(18,4),
  va_public_thousand_brl DECIMAL(18,4),
  va_total_thousand_brl DECIMAL(18,4),
  taxes_thousand_brl DECIMAL(18,4),
  gdp_thousand_brl DECIMAL(18,4),
  gdp_per_capita_brl DECIMAL(18,4),
  PRIMARY KEY (municipality_code, year)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        "municipality_code,municipality_name,state_code,year,va_agro_thousand_brl,va_industry_thousand_brl,va_services_thousand_brl,va_public_thousand_brl,va_total_thousand_brl,taxes_thousand_brl,gdp_thousand_brl,gdp_per_capita_brl",
    ),
    "raw_state": (
        REF / "state_B.csv",
        """CREATE TABLE raw_state (
  state_code VARCHAR(2) NOT NULL PRIMARY KEY,
  state_name VARCHAR(80),
  ibge_state_code INT,
  region VARCHAR(40)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        "state_code,state_name,ibge_state_code,region",
    ),
}


def run_sql(sql: str, errors_ok: bool = False) -> str:
    result = subprocess.run(
        [MYSQL, f"--user={USER}", f"--password={config.DB_PASSWORD}", f"--host={HOST}",
         f"--port={PORT}", "--local-infile=1", "--default-character-set=utf8mb4",
         "-e", sql],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if result.returncode != 0 and not errors_ok:
        raise RuntimeError(f"MySQL error: {result.stderr.strip()}")
    return result.stderr + result.stdout


def normalise(src: Path, dst: Path, columns: str) -> None:
    """Write a MySQL-safe copy: CRLF -> LF, escape backslashes, drop empty lines."""
    wanted = columns.split(",")
    with src.open("r", encoding="utf-8-sig", newline="") as fin, \
         dst.open("w", encoding="utf-8", newline="") as fout:
        reader = csv.reader(fin)
        header = next(reader)
        idx = [header.index(c) for c in wanted]
        writer = csv.writer(fout, quoting=csv.QUOTE_MINIMAL, lineterminator="\n",
                            escapechar=None, doublequote=True)
        for row in reader:
            if not row or all(x == "" for x in row):
                continue
            vals = []
            for i in idx:
                v = row[i] if i < len(row) else ""
                v = v.replace("\\", "\\\\").replace("\r", " ").replace("\n", " ")
                vals.append(v)
            writer.writerow(vals)


print("=== 1. create database ===")
run_sql("DROP DATABASE IF EXISTS olist_independent; CREATE DATABASE olist_independent CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;")
print("created olist_independent")

print("\n=== 2. create tables and load ===")
for table, (src_name, ddl, columns) in TABLES.items():
    run_sql(f"USE olist_independent; {ddl};")
    dst = STAGE / src_name
    normalise(RAW / src_name, dst, columns)
    safe = str(dst).replace("\\", "/")
    load = f"""USE olist_independent;
SET GLOBAL local_infile = 1;
LOAD DATA LOCAL INFILE '{safe}'
INTO TABLE {table}
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' ESCAPED BY '\\\\'
LINES TERMINATED BY '\\n'
({columns});"""
    run_sql(load)
    n = run_sql(f"USE olist_independent; SELECT COUNT(*) AS n FROM {table};")
    print(f"{table:<28} loaded")

for table, (src, ddl, columns) in REFERENCE_TABLES.items():
    run_sql(f"USE olist_independent; {ddl};")
    dst = STAGE / src.name
    normalise(src, dst, columns)
    safe = str(dst).replace("\\", "/")
    load = f"""USE olist_independent;
SET GLOBAL local_infile = 1;
LOAD DATA LOCAL INFILE '{safe}'
INTO TABLE {table}
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' ESCAPED BY '\\\\'
LINES TERMINATED BY '\\n'
({columns});"""
    run_sql(load)
    print(f"{table:<28} loaded")

print("\n=== 3. row counts ===")
counts = run_sql("""USE olist_independent;
SELECT 'raw_orders' t, COUNT(*) n FROM raw_orders
UNION ALL SELECT 'raw_order_items', COUNT(*) FROM raw_order_items
UNION ALL SELECT 'raw_order_payments', COUNT(*) FROM raw_order_payments
UNION ALL SELECT 'raw_order_reviews', COUNT(*) FROM raw_order_reviews
UNION ALL SELECT 'raw_customers', COUNT(*) FROM raw_customers
UNION ALL SELECT 'raw_products', COUNT(*) FROM raw_products
UNION ALL SELECT 'raw_sellers', COUNT(*) FROM raw_sellers
UNION ALL SELECT 'raw_geolocation', COUNT(*) FROM raw_geolocation
UNION ALL SELECT 'raw_category_translation', COUNT(*) FROM raw_category_translation
UNION ALL SELECT 'raw_ibge_city_gdp', COUNT(*) FROM raw_ibge_city_gdp
UNION ALL SELECT 'raw_state', COUNT(*) FROM raw_state;""")
print(counts)
