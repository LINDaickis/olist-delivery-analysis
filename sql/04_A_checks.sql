-- Data quality checks: row counts, key uniqueness and core metrics.
-- Input: analysis views. Output: PASS/FAIL rows for each check.

-- Step 4A: assertion SQL. Run after every rebuild; all rows must say OK.
-- Expected values are frozen in output/02_A_metric_definitions.txt.
-- This checks the SQL views only. The SQL-vs-pandas comparison belongs to Step 3.

USE olist_independent;

SELECT 'rows' AS check_name,
       COUNT(*) AS actual, 95560 AS expected,
       CASE WHEN COUNT(*) = 95560 THEN 'OK' ELSE 'FAIL' END AS result
FROM v_order_analysis

UNION ALL SELECT 'distinct_orders',
       COUNT(DISTINCT order_id), 95560,
       CASE WHEN COUNT(DISTINCT order_id) = 95560 THEN 'OK' ELSE 'FAIL' END
FROM v_order_analysis

UNION ALL SELECT 'late_orders',
       SUM(is_late), 6378,
       CASE WHEN SUM(is_late) = 6378 THEN 'OK' ELSE 'FAIL' END
FROM v_order_analysis

UNION ALL SELECT 'late_low_rate',
       ROUND(AVG(CASE WHEN is_late = 1 THEN is_low END), 4), 0.6242,
       CASE WHEN ROUND(AVG(CASE WHEN is_late = 1 THEN is_low END), 4) = 0.6242 THEN 'OK' ELSE 'FAIL' END
FROM v_order_analysis

UNION ALL SELECT 'ontime_low_rate',
       ROUND(AVG(CASE WHEN is_late = 0 THEN is_low END), 4), 0.0925,
       CASE WHEN ROUND(AVG(CASE WHEN is_late = 0 THEN is_low END), 4) = 0.0925 THEN 'OK' ELSE 'FAIL' END
FROM v_order_analysis

UNION ALL SELECT 'multi_item_orders',
       SUM(CASE WHEN n_items > 1 THEN 1 ELSE 0 END), 9499,
       CASE WHEN SUM(CASE WHEN n_items > 1 THEN 1 ELSE 0 END) = 9499 THEN 'OK' ELSE 'FAIL' END
FROM v_order_analysis

UNION ALL SELECT 'multi_seller_orders',
       SUM(CASE WHEN n_sellers > 1 THEN 1 ELSE 0 END), 1258,
       CASE WHEN SUM(CASE WHEN n_sellers > 1 THEN 1 ELSE 0 END) = 1258 THEN 'OK' ELSE 'FAIL' END
FROM v_order_analysis

UNION ALL SELECT 'orders_without_distance',
       SUM(CASE WHEN distance_km IS NULL THEN 1 ELSE 0 END), 480,
       CASE WHEN SUM(CASE WHEN distance_km IS NULL THEN 1 ELSE 0 END) = 480 THEN 'OK' ELSE 'FAIL' END
FROM v_order_analysis

UNION ALL SELECT 'payment_gap_over_1',
       SUM(CASE WHEN payment_gap_brl > 1.000001 THEN 1 ELSE 0 END), 239,
       CASE WHEN SUM(CASE WHEN payment_gap_brl > 1.000001 THEN 1 ELSE 0 END) = 239 THEN 'OK' ELSE 'FAIL' END
FROM v_order_analysis

UNION ALL SELECT 'state_gdp_matched',
       SUM(CASE WHEN gdp_per_capita_brl IS NOT NULL THEN 1 ELSE 0 END), 95560,
       CASE WHEN SUM(CASE WHEN gdp_per_capita_brl IS NOT NULL THEN 1 ELSE 0 END) = 95560 THEN 'OK' ELSE 'FAIL' END
FROM v_order_analysis

UNION ALL SELECT 'zero_delivery_date_excluded',
       SUM(CASE WHEN order_delivered_customer_date <= '1000-01-01' THEN 1 ELSE 0 END), 0,
       CASE WHEN SUM(CASE WHEN order_delivered_customer_date <= '1000-01-01' THEN 1 ELSE 0 END) = 0 THEN 'OK' ELSE 'FAIL' END
FROM v_order_analysis;
