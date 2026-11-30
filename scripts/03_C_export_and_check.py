# Export analysis tables from MySQL to local files.
# Input: database views. Output: files in output_local/.
# Reads credentials from config.py.

"""
Step 3C: export v_order_analysis and compare it against the pandas prototype.

Run with:
    D:/Python312/python.exe src/03_C_export_and_check.py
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
QUERIES = {
    "sql_order_level.csv": "SELECT * FROM olist_independent.v_order_analysis ORDER BY order_id;",
}


def mysql_csv(sql: str) -> str:
    result = subprocess.run(
        [MYSQL, f"--user={config.DB_USER}", f"--password={config.DB_PASSWORD}", f"--host={config.DB_HOST}",
         f"--port={config.DB_PORT}", "--default-character-set=utf8mb4", "--batch",
         "-e", sql],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    return result.stdout


# 1. export view to CSV
for filename, sql in QUERIES.items():
    raw = mysql_csv(sql)
    lines = [line for line in raw.splitlines() if line.strip()]
    (OUT / filename).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"exported {filename}: {len(lines):,} rows")

# 2. read both sides
sql_df = pd.read_csv(OUT / "sql_order_level.csv", sep="\t", low_memory=False)
pd_df = pd.read_csv(OUT / "999_J_order_level_snapshot.csv", low_memory=False)
print("sql rows:", len(sql_df), "cols:", len(sql_df.columns))
print("pandas rows:", len(pd_df), "cols:", len(pd_df.columns))

# 3. compare
late_low_sql = sql_df.loc[sql_df.is_late == 1, "is_low"].mean()
ontime_low_sql = sql_df.loc[sql_df.is_late == 0, "is_low"].mean()
late_low_pd = pd_df.loc[pd_df.is_late == 1, "is_low"].mean()
ontime_low_pd = pd_df.loc[pd_df.is_late == 0, "is_low"].mean()

checks = [
    ("rows", len(sql_df), len(pd_df), "one row per order in the analysis sample"),
    ("distinct orders", sql_df.order_id.nunique(), pd_df.order_id.nunique(), "primary key"),
    ("late orders", int(sql_df.is_late.sum()), int(pd_df.is_late.sum()), "DATEDIFF by date"),
    ("late low-rating rate", round(late_low_sql, 4), round(late_low_pd, 4), "is_late = 1"),
    ("on-time low-rating rate", round(ontime_low_sql, 4), round(ontime_low_pd, 4), "is_late = 0"),
    ("multi-item orders", int((sql_df.n_items > 1).sum()), int((pd_df.n_items > 1).sum()), "detail aggregation"),
    ("multi-seller orders", int((sql_df.n_sellers > 1).sum()), int((pd_df.n_sellers > 1).sum()), "detail aggregation"),
    ("orders without distance", int(sql_df.distance_km.isna().sum()), int(pd_df.distance_km.isna().sum()),
     "strict NULL rule vs prototype skip-missing rule"),
    ("payment gap > 1 BRL", int((sql_df.payment_gap_brl > 1).sum()), int((pd_df.payment_gap_brl > 1).sum()),
     "prototype used > 1; SQL uses > 1.000001 in the metric contract"),
    ("state GDP matched", int(sql_df.gdp_per_capita_brl.notna().sum()), int(pd_df.gdp_per_capita_brl.notna().sum()), "join by customer state"),
]

rows = []
for name, a, b, note in checks:
    try:
        diff = float(a) - float(b)
    except (TypeError, ValueError):
        diff = None
    rows.append({
        "check": name,
        "sql_value": a,
        "pandas_value": b,
        "diff": round(diff, 4) if diff is not None else "",
        "match": "OK" if diff == 0 else "DIFF",
        "note": note,
    })

check_df = pd.DataFrame(rows)
check_df.to_csv(OUT / "03_D_view_vs_pandas_checks.csv", index=False, encoding="utf-8-sig")

# 4. summary views sanity check
print("\n=== summary views ===")
for v in ["v_state_summary", "v_category_summary", "v_delay_bucket_summary", "v_monthly_summary"]:
    out = mysql_csv(f"SELECT COUNT(*) FROM olist_independent.{v};").strip().splitlines()[-1]
    print(f"{v:<28} rows={out}")

print("\n=== checks ===")
print(check_df.to_string(index=False))
