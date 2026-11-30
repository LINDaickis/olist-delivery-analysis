-- Build order-level analysis views from the raw tables.
-- Input: raw CSVs loaded into MySQL. Output: views incl. v_order_analysis, v_monthly_summary.
-- Run after 03_A_build_db.py.

-- Step 3B: analysis views, implementing the nine frozen metric definitions
-- from output/02_A_metric_definitions.txt. No raw rows are deleted or changed.

USE olist_independent;

-- 03: one review per order (latest answer, then latest creation, then smallest id)
DROP VIEW IF EXISTS v_review_one;
CREATE VIEW v_review_one AS
SELECT review_id, order_id, review_score, review_creation_date, review_answer_timestamp
FROM (
  SELECT r.*,
         ROW_NUMBER() OVER (
           PARTITION BY order_id
           ORDER BY review_answer_timestamp DESC,
                    review_creation_date DESC,
                    review_id ASC
         ) AS rn
  FROM raw_order_reviews r
) x
WHERE rn = 1;

-- 08: aggregate detail tables to one row per order BEFORE joining
DROP VIEW IF EXISTS v_order_items_agg;
CREATE VIEW v_order_items_agg AS
SELECT
  i.order_id,
  COUNT(*)                                   AS n_items,
  SUM(i.price)                               AS items_value,
  SUM(i.freight_value)                       AS freight_value,
  COUNT(DISTINCT i.seller_id)                AS n_sellers,
  COUNT(DISTINCT COALESCE(t.product_category_name_english,'unknown')) AS n_categories,
  MIN(i.shipping_limit_date)                 AS shipping_limit_date,
  AVG(p.product_weight_g)                    AS avg_product_weight_g,
  AVG(p.product_length_cm * p.product_height_cm * p.product_width_cm) AS avg_product_volume_cm3,
  AVG(p.product_photos_qty)                  AS avg_product_photos
FROM raw_order_items i
LEFT JOIN raw_products p ON p.product_id = i.product_id
LEFT JOIN raw_category_translation t ON t.product_category_name = p.product_category_name
GROUP BY i.order_id;

-- main category / seller = the most expensive item (ties: smallest item id)
DROP VIEW IF EXISTS v_order_main_item;
CREATE VIEW v_order_main_item AS
SELECT order_id,
       category_en   AS main_category,
       seller_id     AS main_seller_id,
       seller_state  AS main_seller_state,
       seller_zip    AS main_seller_zip
FROM (
  SELECT i.order_id,
         COALESCE(t.product_category_name_english,'unknown') AS category_en,
         i.seller_id, s.seller_state, s.seller_zip_code_prefix AS seller_zip,
         ROW_NUMBER() OVER (
           PARTITION BY i.order_id
           ORDER BY i.price DESC, i.order_item_id ASC
         ) AS rn
  FROM raw_order_items i
  LEFT JOIN raw_products p ON p.product_id = i.product_id
  LEFT JOIN raw_category_translation t ON t.product_category_name = p.product_category_name
  LEFT JOIN raw_sellers s ON s.seller_id = i.seller_id
) x
WHERE rn = 1;

DROP VIEW IF EXISTS v_order_payments_agg;
CREATE VIEW v_order_payments_agg AS
SELECT
  order_id,
  SUM(payment_value)        AS payment_value,
  COUNT(*)                  AS n_payments,
  MAX(payment_installments) AS max_installments
FROM raw_order_payments
GROUP BY order_id;

DROP VIEW IF EXISTS v_order_payment_primary;
CREATE VIEW v_order_payment_primary AS
SELECT order_id,
       payment_type AS primary_payment_type,
       payment_installments AS primary_installments
FROM (
  SELECT order_id, payment_type, payment_installments,
         ROW_NUMBER() OVER (
           PARTITION BY order_id
           ORDER BY payment_value DESC, payment_sequential ASC
         ) AS rn
  FROM raw_order_payments
) x
WHERE rn = 1;

-- 07: one lat/lng per zip prefix, out-of-range points excluded
DROP VIEW IF EXISTS v_geo_zip;
CREATE VIEW v_geo_zip AS
SELECT geolocation_zip_code_prefix AS zip,
       AVG(geolocation_lat) AS zip_lat,
       AVG(geolocation_lng) AS zip_lng
FROM raw_geolocation
WHERE geolocation_lat BETWEEN -34 AND 6
  AND geolocation_lng BETWEEN -74 AND -34
GROUP BY geolocation_zip_code_prefix;

-- distance: farthest seller; ANY missing endpoint voids the whole order (strict rule)
DROP VIEW IF EXISTS v_order_distance;
CREATE VIEW v_order_distance AS
SELECT x.order_id,
       CASE WHEN SUM(x.missing_endpoint) > 0 THEN NULL
            ELSE MAX(x.distance_km) END AS distance_km
FROM (
  SELECT o.order_id, s.seller_zip_code_prefix,
         c.customer_zip_code_prefix,
         CASE WHEN cz.zip_lat IS NULL OR sz.zip_lat IS NULL THEN 1 ELSE 0 END AS missing_endpoint,
         6371 * 2 * ASIN(SQRT(
           POWER(SIN(RADIANS(sz.zip_lat - cz.zip_lat) / 2), 2) +
           COS(RADIANS(cz.zip_lat)) * COS(RADIANS(sz.zip_lat)) *
           POWER(SIN(RADIANS(sz.zip_lng - cz.zip_lng) / 2), 2)
         )) AS distance_km
  FROM raw_orders o
  JOIN raw_customers c ON c.customer_id = o.customer_id
  JOIN raw_order_items i ON i.order_id = o.order_id
  LEFT JOIN raw_sellers s ON s.seller_id = i.seller_id
  LEFT JOIN v_geo_zip cz ON cz.zip = c.customer_zip_code_prefix
  LEFT JOIN v_geo_zip sz ON sz.zip = s.seller_zip_code_prefix
  GROUP BY o.order_id, s.seller_zip_code_prefix, c.customer_zip_code_prefix,
           cz.zip_lat, cz.zip_lng, sz.zip_lat, sz.zip_lng
) x
GROUP BY x.order_id;

-- 09: state economy rebuilt from 5,570 municipality rows
DROP VIEW IF EXISTS v_state_economy;
CREATE VIEW v_state_economy AS
SELECT
  state_code,
  SUM(gdp_thousand_brl) AS gdp_thousand_brl,
  SUM(gdp_thousand_brl * 1000 / gdp_per_capita_brl) AS implied_population,
  SUM(gdp_thousand_brl) * 1000 / SUM(gdp_thousand_brl * 1000 / gdp_per_capita_brl) AS gdp_per_capita_brl,
  SUM(va_agro_thousand_brl) / SUM(gdp_thousand_brl)       AS agro_share,
  SUM(va_industry_thousand_brl) / SUM(gdp_thousand_brl)   AS industry_share,
  SUM(va_services_thousand_brl) / SUM(gdp_thousand_brl)   AS services_share,
  SUM(va_public_thousand_brl) / SUM(gdp_thousand_brl)     AS public_share
FROM raw_ibge_city_gdp
WHERE year = 2017
GROUP BY state_code;

-- main order-level view: one row per order in the analysis sample
DROP VIEW IF EXISTS v_order_analysis;
CREATE VIEW v_order_analysis AS
SELECT
  o.order_id, o.customer_id, c.customer_unique_id,
  c.customer_state, c.customer_city, c.customer_zip_code_prefix,
  o.order_status,
  o.order_purchase_timestamp, o.order_approved_at,
  o.order_delivered_carrier_date, o.order_delivered_customer_date,
  o.order_estimated_delivery_date,
  ia.shipping_limit_date,

  DATEDIFF(DATE(o.order_delivered_customer_date),
           DATE(o.order_estimated_delivery_date)) AS delay_days,
  CASE WHEN DATEDIFF(DATE(o.order_delivered_customer_date),
                     DATE(o.order_estimated_delivery_date)) > 0
       THEN 1 ELSE 0 END AS is_late,
  r.review_id, r.review_score,
  CASE WHEN r.review_score <= 2 THEN 1 ELSE 0 END AS is_low,

  ia.n_items, ia.items_value, ia.freight_value,
  ia.n_sellers, ia.n_categories, ia.avg_product_weight_g,
  ia.avg_product_volume_cm3, ia.avg_product_photos,
  mi.main_category, mi.main_seller_state,
  pa.payment_value, pa.n_payments, pa.max_installments,
  pp.primary_payment_type, pp.primary_installments,
  ABS(pa.payment_value - ia.items_value - ia.freight_value) AS payment_gap_brl,
  d.distance_km,
  e.gdp_per_capita_brl, e.industry_share, e.services_share, e.agro_share,

  TIMESTAMPDIFF(HOUR, o.order_purchase_timestamp, o.order_approved_at) / 24.0 AS approval_days,
  TIMESTAMPDIFF(HOUR, o.order_approved_at, o.order_delivered_carrier_date) / 24.0 AS seller_handling_days,
  TIMESTAMPDIFF(HOUR, o.order_delivered_carrier_date, o.order_delivered_customer_date) / 24.0 AS carrier_transit_days,
  TIMESTAMPDIFF(HOUR, ia.shipping_limit_date, o.order_delivered_carrier_date) / 24.0 AS handover_vs_limit_days,
  CASE WHEN o.order_delivered_carrier_date < o.order_purchase_timestamp THEN 1 ELSE 0 END AS carrier_before_purchase

FROM raw_orders o
JOIN v_review_one r ON r.order_id = o.order_id
LEFT JOIN raw_customers c ON c.customer_id = o.customer_id
LEFT JOIN v_order_items_agg ia ON ia.order_id = o.order_id
LEFT JOIN v_order_main_item mi ON mi.order_id = o.order_id
LEFT JOIN v_order_payments_agg pa ON pa.order_id = o.order_id
LEFT JOIN v_order_payment_primary pp ON pp.order_id = o.order_id
LEFT JOIN v_order_distance d ON d.order_id = o.order_id
LEFT JOIN v_state_economy e ON e.state_code = c.customer_state
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_delivered_customer_date > '1000-01-01'
  AND o.order_purchase_timestamp >= '2017-01-01'
  AND o.order_purchase_timestamp <  '2018-09-01';

-- 06: 100-order minimum for ranking
DROP VIEW IF EXISTS v_state_summary;
CREATE VIEW v_state_summary AS
SELECT customer_state,
       COUNT(*) AS n_orders,
       AVG(is_late) AS late_rate,
       AVG(is_low)  AS low_rate,
       AVG(distance_km) AS avg_distance_km,
       MAX(gdp_per_capita_brl) AS gdp_per_capita_brl,
       CASE WHEN COUNT(*) >= 100 THEN 1 ELSE 0 END AS meets_min_sample
FROM v_order_analysis GROUP BY customer_state;

DROP VIEW IF EXISTS v_category_summary;
CREATE VIEW v_category_summary AS
SELECT main_category,
       COUNT(*) AS n_orders,
       AVG(is_late) AS late_rate,
       AVG(is_low)  AS low_rate,
       AVG(items_value) AS avg_items_value,
       CASE WHEN COUNT(*) >= 100 THEN 1 ELSE 0 END AS meets_min_sample
FROM v_order_analysis GROUP BY main_category;

DROP VIEW IF EXISTS v_delay_bucket_summary;
CREATE VIEW v_delay_bucket_summary AS
SELECT CASE WHEN delay_days <= 0 THEN '00_on_time'
            WHEN delay_days BETWEEN 1 AND 3 THEN '01_1_3d'
            WHEN delay_days BETWEEN 4 AND 7 THEN '02_4_7d'
            WHEN delay_days BETWEEN 8 AND 14 THEN '03_8_14d'
            ELSE '04_15d_plus' END AS delay_bucket,
       COUNT(*) AS n_orders,
       AVG(is_low) AS low_rate,
       AVG(review_score) AS avg_score
FROM v_order_analysis GROUP BY delay_bucket;

DROP VIEW IF EXISTS v_monthly_summary;
CREATE VIEW v_monthly_summary AS
SELECT DATE_FORMAT(order_purchase_timestamp, '%Y-%m') AS purchase_month,
       COUNT(*) AS n_orders,
       AVG(is_late) AS late_rate,
       AVG(is_low)  AS low_rate
FROM v_order_analysis GROUP BY purchase_month;
