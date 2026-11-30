# Early prototype: rebuild the project from raw CSVs.
# Not part of the main pipeline; kept for traceability.

"""
Independent rebuild: nine raw Olist CSV files -> one order-level analysis table.

No MySQL, no group schema, no group views. Every definition is implemented here
so the whole pipeline can be rerun from the raw CSVs alone.

Run with:
    D:/Python312/python.exe src/999_K_rebuild_prototype.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import config

RAW = config.RAW
REF = config.RAW
OUT = config.OUT
OUT.mkdir(parents=True, exist_ok=True)


def read_raw(name: str) -> pd.DataFrame:
    return pd.read_csv(RAW / name, encoding="utf-8-sig", low_memory=False)


# ---------------------------------------------------------------- 1. raw input
orders = read_raw("olist_orders_dataset.csv")
items = read_raw("olist_order_items_dataset.csv")
payments = read_raw("olist_order_payments_dataset.csv")
reviews = read_raw("olist_order_reviews_dataset.csv")
customers = read_raw("olist_customers_dataset.csv")
products = read_raw("olist_products_dataset.csv")
sellers = read_raw("olist_sellers_dataset.csv")
translation = read_raw("product_category_name_translation.csv")
geolocation = read_raw("olist_geolocation_dataset.csv")

order_date_cols = [
    "order_purchase_timestamp",
    "order_approved_at",
    "order_delivered_carrier_date",
    "order_delivered_customer_date",
    "order_estimated_delivery_date",
]
for col in order_date_cols:
    orders[col] = pd.to_datetime(orders[col], errors="coerce")
for col in ["review_creation_date", "review_answer_timestamp"]:
    reviews[col] = pd.to_datetime(reviews[col], errors="coerce")
items["shipping_limit_date"] = pd.to_datetime(items["shipping_limit_date"], errors="coerce")

raw_shape_log = [
    ("orders", len(orders)),
    ("order_items", len(items)),
    ("order_payments", len(payments)),
    ("order_reviews", len(reviews)),
    ("customers", len(customers)),
    ("products", len(products)),
    ("sellers", len(sellers)),
    ("category_translation", len(translation)),
    ("geolocation", len(geolocation)),
]

# ------------------------------------------------- 2. one review per order
# Latest answer timestamp wins; ties go to the latest creation date,
# then to the smallest review_id.
reviews_one = (
    reviews.sort_values(
        ["review_answer_timestamp", "review_creation_date", "review_id"],
        ascending=[False, False, True],
        na_position="last",
    )
    .drop_duplicates("order_id", keep="first")
    [["order_id", "review_id", "review_score", "review_creation_date", "review_answer_timestamp"]]
)
multi_review_orders = reviews.groupby("order_id").size()
n_multi_review = int((multi_review_orders > 1).sum())

# ------------------------------------------------- 3. analysis sample
sample = orders.copy()
filter_log = []


def apply_filter(df: pd.DataFrame, mask: pd.Series, label: str) -> pd.DataFrame:
    kept = df[mask].copy()
    filter_log.append((label, len(df), len(kept), int((~mask).sum())))
    return kept


sample = apply_filter(sample, sample["order_status"].eq("delivered"), "order_status = delivered")
sample = apply_filter(
    sample,
    sample["order_delivered_customer_date"].notna(),
    "delivered_customer_date is not null",
)
purchase_day = sample["order_purchase_timestamp"].dt.normalize()
sample = apply_filter(
    sample,
    purchase_day.between(pd.Timestamp("2017-01-01"), pd.Timestamp("2018-08-31")),
    "purchase date 2017-01-01 to 2018-08-31",
)
before_review = len(sample)
sample = sample.merge(
    reviews_one[["order_id", "review_id", "review_score"]], on="order_id", how="inner"
)
filter_log.append(("has a review", before_review, len(sample), before_review - len(sample)))

# ------------------------------------------------- 4. core metrics
sample["delay_days"] = (
    sample["order_delivered_customer_date"].dt.normalize()
    - sample["order_estimated_delivery_date"].dt.normalize()
).dt.days
sample["is_late"] = (sample["delay_days"] > 0).astype("int8")
sample["is_low"] = (sample["review_score"] <= 2).astype("int8")

# ------------------------------------------------- 5. product / item side
prod = products.merge(translation, on="product_category_name", how="left")
prod["category_en"] = prod["product_category_name_english"].fillna("unknown")
prod["product_volume_cm3"] = (
    prod["product_length_cm"] * prod["product_height_cm"] * prod["product_width_cm"]
)

it = items.merge(
    prod[
        [
            "product_id",
            "category_en",
            "product_weight_g",
            "product_volume_cm3",
            "product_photos_qty",
        ]
    ],
    on="product_id",
    how="left",
)
it = it.merge(
    sellers[["seller_id", "seller_state", "seller_zip_code_prefix"]],
    on="seller_id",
    how="left",
)
it["category_en"] = it["category_en"].fillna("unknown")

# Main category = the most expensive item; ties go to the smallest order_item_id.
main_row = (
    it.sort_values(["order_id", "price", "order_item_id"], ascending=[True, False, True])
    .drop_duplicates("order_id")
    [["order_id", "category_en", "seller_id", "seller_state", "seller_zip_code_prefix"]]
    .rename(
        columns={
            "category_en": "main_category",
            "seller_id": "main_seller_id",
            "seller_state": "main_seller_state",
            "seller_zip_code_prefix": "main_seller_zip",
        }
    )
)

item_agg = it.groupby("order_id").agg(
    n_items=("order_item_id", "count"),
    items_value=("price", "sum"),
    freight_value=("freight_value", "sum"),
    n_sellers=("seller_id", "nunique"),
    n_categories=("category_en", "nunique"),
    shipping_limit_date=("shipping_limit_date", "min"),
    avg_product_weight_g=("product_weight_g", "mean"),
    avg_product_volume_cm3=("product_volume_cm3", "mean"),
    avg_product_photos=("product_photos_qty", "mean"),
)

# ------------------------------------------------- 6. payment side
pay_sorted = payments.sort_values(["order_id", "payment_sequential"])
pay_agg = pay_sorted.groupby("order_id").agg(
    payment_value=("payment_value", "sum"),
    n_payments=("payment_sequential", "count"),
    max_installments=("payment_installments", "max"),
)
primary_pay = (
    pay_sorted.sort_values(["order_id", "payment_value"], ascending=[True, False])
    .drop_duplicates("order_id")
    [["order_id", "payment_type", "payment_installments"]]
    .rename(
        columns={
            "payment_type": "primary_payment_type",
            "payment_installments": "primary_installments",
        }
    )
)

# ------------------------------------------------- 7. geography
geo = geolocation.copy()
valid = geo["geolocation_lat"].between(-34, 6) & geo["geolocation_lng"].between(-74, -34)
n_out_of_range = int((~valid).sum())
zip_geo = (
    geo[valid]
    .groupby("geolocation_zip_code_prefix", as_index=False)
    .agg(zip_lat=("geolocation_lat", "mean"), zip_lng=("geolocation_lng", "mean"))
    .rename(columns={"geolocation_zip_code_prefix": "zip"})
)


def haversine(lat1, lon1, lat2, lon2):
    r = np.radians(np.asarray(lat1, dtype=float))
    r2 = np.radians(np.asarray(lat2, dtype=float))
    dlat = r2 - r
    dlon = np.radians(np.asarray(lon2, dtype=float) - np.asarray(lon1, dtype=float))
    a = np.sin(dlat / 2) ** 2 + np.cos(r) * np.cos(r2) * np.sin(dlon / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


order_zip = sample[["order_id", "customer_id"]].merge(
    customers[["customer_id", "customer_zip_code_prefix"]], on="customer_id", how="left"
)[["order_id", "customer_zip_code_prefix"]]

item_zip = (
    it[["order_id", "seller_zip_code_prefix"]]
    .drop_duplicates()
    .merge(order_zip, on="order_id", how="left")
    .merge(
        zip_geo.rename(columns={"zip": "customer_zip_code_prefix", "zip_lat": "c_lat", "zip_lng": "c_lng"}),
        on="customer_zip_code_prefix",
        how="left",
    )
    .merge(
        zip_geo.rename(columns={"zip": "seller_zip_code_prefix", "zip_lat": "s_lat", "zip_lng": "s_lng"}),
        on="seller_zip_code_prefix",
        how="left",
    )
)
item_zip["one_distance"] = haversine(
    item_zip["c_lat"], item_zip["c_lng"], item_zip["s_lat"], item_zip["s_lng"]
)
# Multiple sellers: the order waits for the farthest one.
distance = item_zip.groupby("order_id")["one_distance"].max().rename("distance_km")

# ------------------------------------------------- 8. state economy, rebuilt from municipality data
ibge = pd.read_csv(REF / "ibge_municipality_gdp_2017_B.csv", encoding="utf-8-sig")
ibge["implied_population"] = (
    ibge["gdp_thousand_brl"] * 1000.0 / ibge["gdp_per_capita_brl"]
)
state_econ = ibge.groupby("state_code").agg(
    gdp_thousand_brl=("gdp_thousand_brl", "sum"),
    implied_population=("implied_population", "sum"),
    va_agro=("va_agro_thousand_brl", "sum"),
    va_industry=("va_industry_thousand_brl", "sum"),
    va_services=("va_services_thousand_brl", "sum"),
    va_public=("va_public_thousand_brl", "sum"),
)
state_econ["gdp_per_capita_brl"] = (
    state_econ["gdp_thousand_brl"] * 1000.0 / state_econ["implied_population"]
)
state_econ["industry_share"] = state_econ["va_industry"] / state_econ["gdp_thousand_brl"]
state_econ["services_share"] = state_econ["va_services"] / state_econ["gdp_thousand_brl"]
state_econ["agro_share"] = state_econ["va_agro"] / state_econ["gdp_thousand_brl"]
brazil_population = float(state_econ["implied_population"].sum())

# ------------------------------------------------- 9. assemble order-level table
df = sample.merge(customers, on="customer_id", how="left")
df = df.merge(main_row, on="order_id", how="left")
df = df.merge(item_agg, on="order_id", how="left")
df = df.merge(pay_agg, on="order_id", how="left")
df = df.merge(primary_pay, on="order_id", how="left")
df = df.merge(distance, on="order_id", how="left")
df = df.merge(
    state_econ[["gdp_per_capita_brl", "industry_share", "services_share", "agro_share"]],
    left_on="customer_state",
    right_index=True,
    how="left",
)

# ------------------------------------------------- 10. delivery-chain decomposition (new in this rebuild)
df["approval_hours"] = (
    df["order_approved_at"] - df["order_purchase_timestamp"]
).dt.total_seconds() / 3600.0
df["seller_handling_days"] = (
    df["order_delivered_carrier_date"] - df["order_approved_at"]
).dt.total_seconds() / 86400.0
df["carrier_transit_days"] = (
    df["order_delivered_customer_date"] - df["order_delivered_carrier_date"]
).dt.total_seconds() / 86400.0
df["handover_vs_limit_days"] = (
    df["order_delivered_carrier_date"] - df["shipping_limit_date"]
).dt.total_seconds() / 86400.0
df["carrier_before_purchase"] = (
    df["order_delivered_carrier_date"] < df["order_purchase_timestamp"]
).astype("int8")
df["payment_gap_brl"] = (
    df["payment_value"] - df["items_value"] - df["freight_value"]
).abs()

keep = [
    "order_id",
    "customer_id",
    "customer_unique_id",
    "customer_state",
    "customer_city",
    "customer_zip_code_prefix",
    "order_status",
    "order_purchase_timestamp",
    "order_approved_at",
    "order_delivered_carrier_date",
    "order_delivered_customer_date",
    "order_estimated_delivery_date",
    "shipping_limit_date",
    "delay_days",
    "is_late",
    "review_id",
    "review_score",
    "is_low",
    "n_items",
    "items_value",
    "freight_value",
    "payment_value",
    "payment_gap_brl",
    "n_payments",
    "primary_payment_type",
    "primary_installments",
    "max_installments",
    "n_sellers",
    "n_categories",
    "main_category",
    "main_seller_state",
    "avg_product_weight_g",
    "avg_product_volume_cm3",
    "avg_product_photos",
    "distance_km",
    "gdp_per_capita_brl",
    "industry_share",
    "services_share",
    "agro_share",
    "approval_hours",
    "seller_handling_days",
    "carrier_transit_days",
    "handover_vs_limit_days",
    "carrier_before_purchase",
]
df = df[keep]
df.to_csv(OUT / "999_J_order_level_snapshot.csv", index=False, encoding="utf-8-sig")

# ------------------------------------------------- 11. verification against the shared definitions
late = df[df["is_late"] == 1]
on_time = df[df["is_late"] == 0]
checks = [
    ("Raw order rows", len(orders), 99441),
    ("Raw order_items rows", len(items), 112650),
    ("Raw order_reviews rows", len(reviews), 99224),
    ("Raw geolocation rows", len(geolocation), 1000163),
    ("Orders with more than one review", n_multi_review, 547),
    ("Out-of-range geolocation points", n_out_of_range, 42),
    ("Analysis sample orders", len(df), 95560),
    ("Late orders", int(df["is_late"].sum()), 6378),
    ("Late-order low-rating rate", round(float(late["is_low"].mean()), 4), 0.6242),
    ("On-time low-rating rate", round(float(on_time["is_low"].mean()), 4), 0.0925),
    ("Multi-item orders", int((df["n_items"] > 1).sum()), 9499),
    ("Multi-seller orders", int((df["n_sellers"] > 1).sum()), 1258),
    ("Multi-category orders", int((df["n_categories"] > 1).sum()), 772),
    ("Payment gap over 1 BRL", int((df["payment_gap_brl"] > 1).sum()), 239),
    ("Orders without distance", int(df["distance_km"].isna().sum()), 480),
    ("Carrier before purchase (in sample)", int(df["carrier_before_purchase"].sum()), 164),
    ("Brazil 2017 implied population", round(brazil_population), 207660930),
]
check_df = pd.DataFrame(checks, columns=["check", "rebuilt", "group_document"])
check_df["match"] = np.where(
    np.isclose(check_df["rebuilt"].astype(float), check_df["group_document"].astype(float), rtol=0, atol=0.0001),
    "OK",
    "DIFF",
)
check_df.to_csv(OUT / "999_H_rebuild_checks.csv", index=False, encoding="utf-8-sig")

pd.DataFrame(filter_log, columns=["step", "rows_before", "rows_after", "dropped"]).to_csv(
    OUT / "999_I_sample_filter_steps.csv", index=False, encoding="utf-8-sig"
)
pd.DataFrame(raw_shape_log, columns=["table", "rows"]).to_csv(
    OUT / "999_F_raw_table_shapes.csv", index=False, encoding="utf-8-sig"
)

print("=== 999_J_order_level_snapshot.csv ===")
print("rows:", len(df), "cols:", len(df.columns))
print("\n=== verification ===")
print(check_df.to_string(index=False))
print("\n=== sample filter steps ===")
print(pd.DataFrame(filter_log, columns=["step", "before", "after", "dropped"]).to_string(index=False))
print("\n=== missing / anomaly counts ===")
print("distance_km null:", int(df["distance_km"].isna().sum()))
print("carrier_before_purchase:", int(df["carrier_before_purchase"].sum()))
print("orders missing carrier date:", int(df["order_delivered_carrier_date"].isna().sum()))
print("state GDP matched:", int(df["gdp_per_capita_brl"].notna().sum()), "/", len(df))
