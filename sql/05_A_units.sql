-- Split late orders into customer-state x stage units.
-- Input: v_order_analysis. Output: unit list with low-rating rate and low-rating count.
-- Basis for the top-3 priority list.

-- Step 5 (00 v1.1): intervention units = customer_state x fulfilment stage.
-- Three units to fund. Same state may appear in several stages.
--
-- P75 threshold: CUME_DIST() over (state, stage duration, order_id).
-- order_id is the tie-breaker so identical durations get distinct ranks and
-- the threshold is reproducible (NTILE(4) was not: ties were assigned
-- non-deterministically and the same data produced two different thresholds).
--
-- A stage is "slow" for an order when its duration >= that state+stage P75.
-- No inherited conclusions, no 8-day rule, no dimension scan.

USE olist_independent;

-- Reference threshold query (used by 05_B for each stage):
--   SELECT customer_state, MIN(stage_val) AS p75
--   FROM (SELECT customer_state, <stage_col> AS stage_val,
--                CUME_DIST() OVER (PARTITION BY customer_state
--                                  ORDER BY <stage_col>, order_id) AS cume
--         FROM v_order_analysis) x
--   WHERE cume >= 0.75 GROUP BY customer_state;

-- All state x stage units, ranked by actual low-rating count.
WITH base AS (
  SELECT order_id, customer_state AS state, is_late, is_low,
         approval_days, seller_handling_days, carrier_transit_days,
         CUME_DIST() OVER (PARTITION BY customer_state
                           ORDER BY approval_days, order_id) AS a_cume,
         CUME_DIST() OVER (PARTITION BY customer_state
                           ORDER BY seller_handling_days, order_id) AS s_cume,
         CUME_DIST() OVER (PARTITION BY customer_state
                           ORDER BY carrier_transit_days, order_id) AS t_cume
  FROM v_order_analysis
), th AS (
  SELECT state,
         MIN(CASE WHEN a_cume>=0.75 THEN approval_days END) AS a_p75,
         MIN(CASE WHEN s_cume>=0.75 THEN seller_handling_days END) AS s_p75,
         MIN(CASE WHEN t_cume>=0.75 THEN carrier_transit_days END) AS t_p75
  FROM base GROUP BY state
), units AS (
  SELECT b.state, 'approval' AS stage, b.order_id, b.is_low
  FROM base b JOIN th ON th.state=b.state
  WHERE b.is_late=1 AND b.approval_days>=th.a_p75
  UNION ALL
  SELECT b.state, 'seller_handling', b.order_id, b.is_low
  FROM base b JOIN th ON th.state=b.state
  WHERE b.is_late=1 AND b.seller_handling_days>=th.s_p75
  UNION ALL
  SELECT b.state, 'transit', b.order_id, b.is_low
  FROM base b JOIN th ON th.state=b.state
  WHERE b.is_late=1 AND b.carrier_transit_days>=th.t_p75
)
SELECT state, stage, COUNT(*) AS orders,
       SUM(is_low) AS low_ratings,
       ROUND(AVG(is_low),4) AS low_rate
FROM units
GROUP BY state, stage
HAVING orders>=30
ORDER BY low_ratings DESC;
