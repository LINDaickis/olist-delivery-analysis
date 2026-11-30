# Early profiling of the 9 raw tables (rows, columns, nulls).
# Not part of the main pipeline; kept for traceability.

"""
Profile every raw source table: rows, columns, column types, missing values,
uniqueness, sample values and key value distributions.

Run with:
    D:/Python312/python.exe src/999_N_raw_table_profiler.py
"""

from pathlib import Path

import numpy as np
import pandas as pd
import config

BASE = config.BASE
RAW = config.RAW
REF = config.RAW
OUT = config.OUT
OUT.mkdir(parents=True, exist_ok=True)

TABLES = [
    ("olist_orders_dataset.csv", RAW),
    ("olist_order_items_dataset.csv", RAW),
    ("olist_order_payments_dataset.csv", RAW),
    ("olist_order_reviews_dataset.csv", RAW),
    ("olist_customers_dataset.csv", RAW),
    ("olist_products_dataset.csv", RAW),
    ("olist_sellers_dataset.csv", RAW),
    ("olist_geolocation_dataset.csv", RAW),
    ("product_category_name_translation.csv", RAW),
    ("ibge_municipality_gdp_2017_B.csv", REF),
    ("state_B.csv", REF),
]

profiles = []
summaries = []
frames = {}

for name, folder in TABLES:
    df = pd.read_csv(folder / name, encoding="utf-8-sig", low_memory=False)
    frames[name] = df
    summaries.append({"table": name, "rows": len(df), "cols": df.shape[1],
                      "columns": " | ".join(df.columns)})

    for col in df.columns:
        s = df[col]
        non_null = int(s.notna().sum())
        nulls = len(df) - non_null
        try:
            n_unique = int(s.nunique(dropna=True))
        except TypeError:
            n_unique = -1
        samples = [str(x)[:40] for x in s.dropna().unique()[:3]]
        dtype = str(s.dtype)
        extra = ""
        if pd.api.types.is_numeric_dtype(s) and n_unique > 1:
            extra = f"min={s.min():.4g} max={s.max():.4g} mean={s.mean():.4g}"
        elif "date" in col or "timestamp" in col:
            parsed = pd.to_datetime(s, errors="coerce")
            if parsed.notna().any():
                extra = f"from={parsed.min()} to={parsed.max()}"
        profiles.append({
            "table": name,
            "column": col,
            "dtype": dtype,
            "rows": len(df),
            "non_null": non_null,
            "nulls": nulls,
            "null_pct": round(100.0 * nulls / len(df), 3),
            "n_unique": n_unique,
            "sample_values": " ; ".join(samples),
            "numeric_or_date_range": extra,
        })

pd.DataFrame(profiles).to_csv(OUT / "999_B_raw_table_fields.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(summaries).to_csv(OUT / "999_C_raw_table_summary.csv", index=False, encoding="utf-8-sig")

# ---- key distributions ----
DISTS = [
    ("olist_orders_dataset.csv", "order_status", 20),
    ("olist_orders_dataset.csv", "order_purchase_yearmonth", 30),
    ("olist_order_reviews_dataset.csv", "review_score", 10),
    ("olist_order_payments_dataset.csv", "payment_type", 10),
    ("olist_order_payments_dataset.csv", "payment_installments", 25),
    ("olist_customers_dataset.csv", "customer_state", 30),
    ("olist_sellers_dataset.csv", "seller_state", 30),
    ("olist_products_dataset.csv", "product_category_name", 25),
    ("olist_geolocation_dataset.csv", "geolocation_state", 30),
    ("state_B.csv", "region", 10),
]

orders = frames["olist_orders_dataset.csv"].copy()
purchase = pd.to_datetime(orders["order_purchase_timestamp"], errors="coerce")
orders["order_purchase_yearmonth"] = purchase.dt.to_period("M").astype(str)
frames["order_purchase_yearmonth"] = orders

dist_rows = []
for table, col, topn in DISTS:
    df = orders if col == "order_purchase_yearmonth" else frames[table]
    counts = df[col].value_counts(dropna=False).head(topn)
    for value, n in counts.items():
        dist_rows.append({
            "table": table,
            "column": col,
            "value": "<missing>" if pd.isna(value) else str(value),
            "count": int(n),
            "share_pct": round(100.0 * int(n) / len(df), 3),
        })

pd.DataFrame(dist_rows).to_csv(OUT / "999_D_key_value_distributions.csv", index=False, encoding="utf-8-sig")

# ---- console preview ----
print("=== 表速览 ===")
for s in summaries:
    print(f"{s['table']:<48} rows={s['rows']:>9,} cols={s['cols']:>2}")
    print(f"    {s['columns']}")
print("\n=== 字段画像行数 ===", len(profiles))
print("=== 取值分布行数 ===", len(dist_rows))
print("\n=== 各表缺失字段 ===")
miss = [p for p in profiles if p["nulls"] > 0]
for p in miss:
    print(f"{p['table']:<48} {p['column']:<38} nulls={p['nulls']:>7,} ({p['null_pct']}%)")
print("\n=== 关键日期跨度 ===")
for p in profiles:
    if p["numeric_or_date_range"].startswith("from="):
        print(f"{p['table']:<48} {p['column']:<38} {p['numeric_or_date_range']}")
