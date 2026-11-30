# Export the unit list and select the top-3 priority units.
# Input: unit data from 05_A_units.sql. Output: unit list and top-3 figures.
# Produces the numbers used in the dashboard and resume.

"""
Step 5 (00 v1.1): export state x stage units, rank, pick top 3, result metric.

P75 uses CUME_DIST() over (state, stage duration, order_id) so the threshold is
reproducible. Same state may appear in more than one stage unit.

Run with:
    D:/Python312/python.exe src/05_B_export_and_top3.py
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pandas as pd
import config

BASE = config.BASE
OUT = config.OUT
MYSQL = config.MYSQL
PASSWORD = config.DB_PASSWORD


def query(sql: str) -> pd.DataFrame:
    result = subprocess.run(
        [MYSQL, f"--user={config.DB_USER}", f"--password={config.DB_PASSWORD}", f"--host={config.DB_HOST}",
         f"--port={config.DB_PORT}", "--default-character-set=utf8mb4", "--batch", "-e",
         "USE olist_independent; " + sql],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(f"SQL failed: {result.stderr.strip()}")
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    header = lines[0].split("\t")
    rows = [line.split("\t") for line in lines[1:]]
    return pd.DataFrame(rows, columns=header)


UNITS_SQL = """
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
ORDER BY low_ratings DESC, state, stage
"""

# 1. baseline
baseline = query("""
  SELECT COUNT(*) AS n_orders, SUM(is_late) AS late_orders,
         SUM(is_low) AS total_low,
         SUM(CASE WHEN is_late=1 AND is_low=1 THEN 1 ELSE 0 END) AS late_low
  FROM v_order_analysis
""")
baseline.to_csv(OUT / "05_C_baseline.csv", index=False, encoding="utf-8-sig")

# 2. overlap between stages (late orders only)
overlap = query("""
WITH base AS (
  SELECT order_id, is_late, is_low,
         customer_state, approval_days, seller_handling_days, carrier_transit_days,
         CUME_DIST() OVER (PARTITION BY customer_state
                           ORDER BY seller_handling_days, order_id) AS s_cume,
         CUME_DIST() OVER (PARTITION BY customer_state
                           ORDER BY carrier_transit_days, order_id) AS t_cume
  FROM v_order_analysis
), th AS (
  SELECT customer_state AS state,
         MIN(CASE WHEN s_cume>=0.75 THEN seller_handling_days END) AS s_p75,
         MIN(CASE WHEN t_cume>=0.75 THEN carrier_transit_days END) AS t_p75
  FROM base GROUP BY customer_state
)
SELECT CASE WHEN b.seller_handling_days>=t.s_p75 AND b.carrier_transit_days>=t.t_p75 THEN 'both'
            WHEN b.seller_handling_days>=t.s_p75 THEN 'seller_only'
            WHEN b.carrier_transit_days>=t.t_p75 THEN 'transit_only'
            ELSE 'neither' END AS grp,
       COUNT(*) AS orders, SUM(b.is_low) AS low_ratings,
       ROUND(AVG(b.is_low),4) AS low_rate
FROM base b JOIN th t ON t.state=b.customer_state
WHERE b.is_late=1
GROUP BY grp ORDER BY low_ratings DESC
""")
overlap.to_csv(OUT / "05_D_stage_overlap.csv", index=False, encoding="utf-8-sig")
print("=== stage overlap ===")
print(overlap.to_string(index=False))

# 3. all units
units = query(UNITS_SQL)
units.insert(0, "rank", range(1, len(units) + 1))
units.to_csv(OUT / "05_E_unit_list.csv", index=False, encoding="utf-8-sig")
print(f"\n=== all units ({len(units)}) ===")
print(units.head(10).to_string(index=False))

# 4. top 3 with action / owner / caveat
ACTION = {
    "approval": ("Investigate platform approval delays", "Platform / operations"),
    "seller_handling": ("Review the sellers behind these orders; tighten promised despatch dates",
                        "Merchant operations"),
    "transit": ("Review carrier routes and fulfilment points for these customer states",
                "Supply chain"),
}
top3 = units.head(3).copy()
top3["action_direction"] = top3["stage"].map(lambda s: ACTION[s][0])
top3["owner"] = top3["stage"].map(lambda s: ACTION[s][1])
top3["cannot_claim"] = (
    "Observational data: association only; no guaranteed rating reduction after intervention. "
    "state = customer state, not seller state.")
top3.to_csv(OUT / "05_F_top3.csv", index=False, encoding="utf-8-sig")
print("\n=== top 3 ===")
print(top3[["rank", "state", "stage", "orders", "low_ratings", "low_rate",
            "action_direction", "owner"]].to_string(index=False))

# 5. result metric: de-duplicated coverage is the headline number.
# Units may overlap (an order can exceed both seller and transit P75), so the
# sum-over-units figure double-counts. The result metric counts DISTINCT
# orders touched by any of the top-3 units - that answers "how many different
# orders would the intervention reach". The unit sum is kept as a reference.
DEDUP_SQL = """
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
), x AS (
  SELECT b.order_id, b.is_low,
         CASE WHEN b.state='RJ' AND b.carrier_transit_days>=t.t_p75 THEN 1 ELSE 0 END rj_t,
         CASE WHEN b.state='SP' AND b.carrier_transit_days>=t.t_p75 THEN 1 ELSE 0 END sp_t,
         CASE WHEN b.state='SP' AND b.seller_handling_days>=t.s_p75 THEN 1 ELSE 0 END sp_s
  FROM base b JOIN th t ON t.state=b.state WHERE b.is_late=1
)
SELECT SUM(CASE WHEN rj_t=1 OR sp_t=1 OR sp_s=1 THEN 1 ELSE 0 END) AS distinct_orders,
       SUM(CASE WHEN (rj_t=1 OR sp_t=1 OR sp_s=1) AND is_low=1 THEN 1 ELSE 0 END) AS distinct_low,
       SUM(CASE WHEN sp_t=1 AND sp_s=1 THEN 1 ELSE 0 END) AS overlap_orders
FROM x
"""
dedup = query(DEDUP_SQL)
distinct_orders = int(dedup.iloc[0]["distinct_orders"])
distinct_low = int(dedup.iloc[0]["distinct_low"])
overlap_orders = int(dedup.iloc[0]["overlap_orders"])

total = int(baseline.iloc[0]["total_low"])
top3_sum = int(top3["low_ratings"].astype(int).sum())
result = pd.DataFrame([
    {"metric": "total_analysis_orders", "value": int(baseline.iloc[0]["n_orders"])},
    {"metric": "late_orders", "value": int(baseline.iloc[0]["late_orders"])},
    {"metric": "late_low", "value": int(baseline.iloc[0]["late_low"])},
    {"metric": "total_low_rating_orders", "value": total},
    {"metric": "top3_units", "value": " / ".join(
        f"{r.state}-{r.stage}" for r in top3.itertuples())},
    {"metric": "RESULT_distinct_orders_touched", "value": distinct_orders},
    {"metric": "RESULT_distinct_low_ratings_covered", "value": distinct_low},
    {"metric": "RESULT_share_of_all_low_ratings", "value": round(distinct_low / total, 4)},
    {"metric": "reference_sum_over_units_low_ratings", "value": top3_sum},
    {"metric": "reference_sum_over_units_share", "value": round(top3_sum / total, 4)},
    {"metric": "overlapping_orders_SP_transit_and_seller", "value": overlap_orders},
    {"metric": "metric_definition", "value": (
        "RESULT = distinct orders touched by any top-3 unit (de-duplicated). "
        "reference = sum over units, double-counts overlapping orders.")},
])
result.to_csv(OUT / "05_G_result_metric.csv", index=False, encoding="utf-8-sig")
print("\n=== result metric ===")
print(result.to_string(index=False))

# 6. Distance cross-check (option A): inside Top-3 states, hold distance band
#    fixed and re-check whether stage-over still separates low ratings.
#    Answers: "is the transit effect just a distance artefact?"
DIST_CHECK_SQL = """
WITH base AS (
  SELECT order_id, customer_state AS state, is_late, is_low, distance_km,
         carrier_transit_days,
         CUME_DIST() OVER (PARTITION BY customer_state
                           ORDER BY carrier_transit_days, order_id) AS t_cume
  FROM v_order_analysis
), th AS (
  SELECT state,
         MIN(CASE WHEN t_cume>=0.75 THEN carrier_transit_days END) AS t_p75
  FROM base GROUP BY state
)
SELECT b.state,
       CASE WHEN b.distance_km<200 THEN 'near'
            WHEN b.distance_km<500 THEN 'mid' ELSE 'far' END AS distance_band,
       CASE WHEN b.carrier_transit_days>=t.t_p75 THEN 'transit_over'
            ELSE 'transit_not_over' END AS grp,
       COUNT(*) AS orders,
       SUM(b.is_low) AS low_ratings,
       ROUND(AVG(b.is_low),4) AS low_rate
FROM base b JOIN th t ON t.state=b.state
WHERE b.is_late=1
  AND b.state IN ('RJ','SP')
  AND b.distance_km IS NOT NULL
GROUP BY b.state, distance_band, grp
HAVING orders>=20
ORDER BY b.state, distance_band, grp
"""
dist_check = query(DIST_CHECK_SQL)
dist_check.to_csv(OUT / "05_H_distance_check.csv", index=False, encoding="utf-8-sig")
print("\n=== distance cross-check (Top-3 states) ===")
print(dist_check.to_string(index=False))
