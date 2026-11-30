-- Check whether conclusions hold under alternative metric definitions.
-- Input: analysis views. Output: baseline vs alternative figures.

-- Step 4B: change-impact experiment.
-- Copy the main view, change ONLY the delay definition, rerun the same downstream queries.
-- Purpose: show what would move if someone changed this metric definition.

USE olist_independent;

-- Alternative view: identical to v_order_analysis except is_late uses timestamp
-- comparison instead of DATE comparison. All other fields and filters unchanged.
DROP VIEW IF EXISTS v_order_analysis_alt;
CREATE VIEW v_order_analysis_alt AS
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
  CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date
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

-- Same downstream query on both views
SELECT 'baseline_date_based' AS variant,
       COUNT(*) AS n_orders, SUM(is_late) AS late_orders,
       ROUND(AVG(is_late), 4) AS late_rate,
       ROUND(AVG(CASE WHEN is_late = 1 THEN is_low END), 4) AS late_low_rate
FROM v_order_analysis
UNION ALL
SELECT 'alt_timestamp_based',
       COUNT(*), SUM(is_late),
       ROUND(AVG(is_late), 4),
       ROUND(AVG(CASE WHEN is_late = 1 THEN is_low END), 4)
FROM v_order_analysis_alt;

-- Per-state view: which states would change their late rate
SELECT s.customer_state, s.n_orders,
       s.late_rate AS late_rate_baseline,
       a.late_rate AS late_rate_alt,
       ROUND(a.late_rate - s.late_rate, 4) AS delta,
       CASE WHEN s.meets_min_sample = 1 THEN 'ranked' ELSE 'small_sample' END AS sample_status
FROM v_state_summary s
JOIN (
  SELECT customer_state, COUNT(*) AS n_orders, AVG(is_late) AS late_rate
  FROM v_order_analysis_alt GROUP BY customer_state
) a ON a.customer_state = s.customer_state
ORDER BY ABS(a.late_rate - s.late_rate) DESC;
