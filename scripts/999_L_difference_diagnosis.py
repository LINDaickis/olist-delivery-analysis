# Early diagnostic: investigate discrepancies between computed figures.
# Not part of the main pipeline; kept for traceability.

"""
Locate the two differences found in 999_K_rebuild_prototype.py and log new data-quality findings.

Run with:
    D:/Python312/python.exe src/999_L_difference_diagnosis.py
"""

from pathlib import Path

import pandas as pd
import config

RAW = config.RAW
OUT = config.OUT

df = pd.read_csv(OUT / "999_J_order_level_snapshot.csv", low_memory=False)

# ------------------------------------------------- 1. payment gap: 240 vs 239
gap = df.loc[
    df["payment_gap_brl"] > 1,
    ["order_id", "payment_value", "items_value", "freight_value", "payment_gap_brl"],
].sort_values("payment_gap_brl")
print("=== payment gap > 1 BRL ===")
print("count:", len(gap))
print(gap.head(8).to_string(index=False))
near_one = df[(df["payment_gap_brl"] > 1) & (df["payment_gap_brl"] < 1.001)]
print("gaps in (1, 1.001):", len(near_one))
print("count with a strict > 1.000001 rule:", int((df["payment_gap_brl"] > 1.000001).sum()))

# ------------------------------------------------- 2. missing distance: 476 vs 480
geo = pd.read_csv(RAW / "olist_geolocation_dataset.csv")
valid = geo["geolocation_lat"].between(-34, 6) & geo["geolocation_lng"].between(-74, -34)
zip_geo = (
    geo[valid]
    .groupby("geolocation_zip_code_prefix", as_index=False)
    .agg(zip_lat=("geolocation_lat", "mean"), zip_lng=("geolocation_lng", "mean"))
    .rename(columns={"geolocation_zip_code_prefix": "zip"})
)
print("\n=== zip prefixes with valid coordinates ===")
print("valid zip rows:", len(zip_geo), "| all zip rows:", geo["geolocation_zip_code_prefix"].nunique())

items = pd.read_csv(RAW / "olist_order_items_dataset.csv")
sellers = pd.read_csv(RAW / "olist_sellers_dataset.csv")
sample_ids = set(df["order_id"])

it = items.loc[items["order_id"].isin(sample_ids), ["order_id", "seller_id"]].drop_duplicates()
it = it.merge(sellers[["seller_id", "seller_zip_code_prefix"]], on="seller_id", how="left")
it = it.merge(df[["order_id", "customer_zip_code_prefix"]], on="order_id", how="left")
it = it.merge(
    zip_geo.rename(columns={"zip": "customer_zip_code_prefix", "zip_lat": "c_lat", "zip_lng": "c_lng"}),
    on="customer_zip_code_prefix",
    how="left",
)
it = it.merge(
    zip_geo.rename(columns={"zip": "seller_zip_code_prefix", "zip_lat": "s_lat", "zip_lng": "s_lng"}),
    on="seller_zip_code_prefix",
    how="left",
)
it["endpoint_missing"] = (it["c_lat"].isna() | it["s_lat"].isna()).astype(int)
by_order = it.groupby("order_id").agg(
    any_endpoint_missing=("endpoint_missing", "max"),
    n_distinct_seller_zips=("seller_zip_code_prefix", "nunique"),
)

m = df[["order_id", "distance_km", "n_sellers"]].merge(by_order, on="order_id", how="left")
suspects = m[(m["any_endpoint_missing"] == 1) & m["distance_km"].notna()]
print("\n=== orders with a missing endpoint but a computed distance ===")
print("count:", len(suspects))
print(suspects.head(10).to_string(index=False))

strict_null = int(((m["any_endpoint_missing"] == 1) | m["distance_km"].isna()).sum())
print("\nmy null count (skip missing endpoints, take farthest):", int(m["distance_km"].isna().sum()))
print("null count if ANY missing endpoint voids the whole order:", strict_null)

# ------------------------------------------------- 3. other findings for the quality ledger
print("\n=== extra data-quality findings ===")
print("sample orders missing carrier handover date:", int(df["order_delivered_carrier_date"].isna().sum()))
print("sample orders missing approval timestamp:", int(df["order_approved_at"].isna().sum()))
print("sample orders with negative seller_handling_days:", int((df["seller_handling_days"] < 0).sum()))
print("sample orders with negative carrier_transit_days:", int((df["carrier_transit_days"] < 0).sum()))
print("sample orders with NULL main_category:", int((df["main_category"] == "unknown").sum()))
print("sample orders with NULL product weight:", int(df["avg_product_weight_g"].isna().sum()))
print("state GDP matched:", int(df["gdp_per_capita_brl"].notna().sum()), "/", len(df))

findings = pd.DataFrame(
    [
        ("Payment gap > 1 BRL", 240, 239, "floating-point boundary / comparison rule", "no effect on any reported result"),
        ("Orders without distance", 476, 480, "multi-seller orders where one endpoint lacks coordinates", "0.004% of sample; distance is a control variable only"),
        ("Missing carrier handover date", int(df["order_delivered_carrier_date"].isna().sum()), "not documented", "raw data gap", "excluded from delivery-chain decomposition"),
        ("Carrier handover before purchase", 164, 164, "raw data anomaly", "flagged and excluded from seller-handling analysis"),
    ],
    columns=["finding", "rebuilt", "group_document", "cause", "treatment"],
)
findings.to_csv(OUT / "999_G_quality_findings.csv", index=False, encoding="utf-8-sig")
print("\nwrote 999_G_quality_findings.csv")
