-- Monthly summary used for monitoring thresholds.
-- Input: v_monthly_summary. Output: monthly late rate, low-rating rate and order counts.

-- Step 6B: weekly report. All analysis reads v_order_analysis only.
-- Same P75 / stage logic as Step 5 so the weekly figures match the list.
-- Run: mysql -u root -p < src/06_weekly_report.sql

USE olist_independent;

-- W1. Overall health (the number to watch week over week)
SELECT 'overall' AS section,
       COUNT(*) AS orders,
       SUM(is_late) AS late_orders,
       ROUND(AVG(is_late),4) AS late_rate,
       ROUND(AVG(is_low),4) AS low_rate,
       SUM(is_low) AS low_rating_orders
FROM v_order_analysis;

-- W2. The three intervention units, recomputed with the same P75 rule
WITH base AS (
  SELECT order_id, customer_state AS state, is_late, is_low,
         carrier_transit_days, seller_handling_days,
         CUME_DIST() OVER (PARTITION BY customer_state
                           ORDER BY carrier_transit_days, order_id) AS t_cume,
         CUME_DIST() OVER (PARTITION BY customer_state
                           ORDER BY seller_handling_days, order_id) AS s_cume
  FROM v_order_analysis
), th AS (
  SELECT state,
         MIN(CASE WHEN t_cume>=0.75 THEN carrier_transit_days END) AS t_p75,
         MIN(CASE WHEN s_cume>=0.75 THEN seller_handling_days END) AS s_p75
  FROM base GROUP BY state
), units AS (
  SELECT b.state, 'transit' AS stage, b.order_id, b.is_low
  FROM base b JOIN th ON th.state=b.state
  WHERE b.is_late=1 AND b.carrier_transit_days>=th.t_p75
  UNION ALL
  SELECT b.state, 'seller_handling', b.order_id, b.is_low
  FROM base b JOIN th ON th.state=b.state
  WHERE b.is_late=1 AND b.seller_handling_days>=th.s_p75
)
SELECT u.state, u.stage,
       COUNT(*) AS orders,
       SUM(is_low) AS low_ratings,
       ROUND(AVG(is_low),4) AS low_rate
FROM units u
WHERE (u.state='RJ' AND u.stage='transit')
   OR (u.state='SP' AND u.stage='transit')
   OR (u.state='SP' AND u.stage='seller_handling')
GROUP BY u.state, u.stage
ORDER BY low_ratings DESC;

-- W3. Monthly trend (context: 2018-09 onwards is truncated, do not read as improvement)
SELECT purchase_month, n_orders,
       ROUND(late_rate,4) AS late_rate, ROUND(low_rate,4) AS low_rate
FROM v_monthly_summary ORDER BY purchase_month;
