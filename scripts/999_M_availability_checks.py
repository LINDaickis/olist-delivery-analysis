# Early check: data availability and usable columns.
# Not part of the main pipeline; kept for traceability.

"""
Step 1 data-availability checks.
Reads the nine raw Olist CSVs and writes one flat table of measured facts.

Run with:
    D:/Python312/python.exe src/999_M_availability_checks.py
"""

from pathlib import Path

import pandas as pd
import config

RAW = config.RAW
OUT = config.OUT
OUT.mkdir(parents=True, exist_ok=True)


def read(name):
    return pd.read_csv(RAW / name, encoding="utf-8-sig", low_memory=False)


orders = read("olist_orders_dataset.csv")
items = read("olist_order_items_dataset.csv")
payments = read("olist_order_payments_dataset.csv")
reviews = read("olist_order_reviews_dataset.csv")
customers = read("olist_customers_dataset.csv")
products = read("olist_products_dataset.csv")
sellers = read("olist_sellers_dataset.csv")
translation = read("product_category_name_translation.csv")
geo = read("olist_geolocation_dataset.csv")

rows = []


def add(item, value, note=""):
    rows.append({"item": item, "value": value, "note": note})


# ---- table size and keys ----
for name, df, key in [
    ("orders", orders, ["order_id"]),
    ("order_items", items, ["order_id", "order_item_id"]),
    ("order_payments", payments, ["order_id", "payment_sequential"]),
    ("order_reviews", reviews, ["review_id", "order_id"]),
    ("customers", customers, ["customer_id"]),
    ("products", products, ["product_id"]),
    ("sellers", sellers, ["seller_id"]),
    ("category_translation", translation, ["product_category_name"]),
    ("geolocation", geo, None),
]:
    add(f"{name} rows", len(df))
    if key:
        add(f"{name} distinct composite key", int(df[key].drop_duplicates().shape[0]), "+".join(key))

add("customers distinct customer_unique_id", int(customers["customer_unique_id"].nunique()),
    "real customers, not per-order customer_id")
add("review_id shared by more than one order",
    int((reviews.groupby("review_id")["order_id"].nunique() > 1).sum()))

# ---- order status and time coverage ----
for status, n in orders["order_status"].value_counts().items():
    add(f"order_status {status}", int(n))

purchase = pd.to_datetime(orders["order_purchase_timestamp"], errors="coerce")
months = purchase.dt.to_period("M").astype(str).value_counts().sort_index()
for month, n in months.items():
    add(f"purchase_month {month}", int(n))

for col in ["order_approved_at", "order_delivered_carrier_date",
            "order_delivered_customer_date", "order_estimated_delivery_date"]:
    add(f"orders missing {col}", int(pd.to_datetime(orders[col], errors="coerce").isna().sum()))

add("estimated delivery timestamps with a time component",
    int((pd.to_datetime(orders["order_estimated_delivery_date"], errors="coerce")
         .dt.time.astype(str) != "00:00:00").sum()),
    "all zero means date comparison is required")

carrier = pd.to_datetime(orders["order_delivered_carrier_date"], errors="coerce")
add("orders handed to carrier before purchase (all orders)", int((carrier < purchase).sum()))

# ---- reviews ----
by_order = reviews.groupby("order_id")
add("orders with more than one review", int((by_order.size() > 1).sum()))
add("orders with more than one distinct score", int((by_order["review_score"].nunique() > 1).sum()))
add("reviews outside score 1-5", int((~reviews["review_score"].between(1, 5)).sum()))

# ---- one-to-many facts ----
add("orders with more than one item", int((items.groupby("order_id").size() > 1).sum()))
add("orders with more than one payment row", int((payments.groupby("order_id").size() > 1).sum()))
add("items with more than one seller",
    int((items.groupby("order_id")["seller_id"].nunique() > 1).sum()))

# ---- geography ----
valid = geo["geolocation_lat"].between(-34, 6) & geo["geolocation_lng"].between(-74, -34)
add("geolocation points outside Brazil bounds", int((~valid).sum()))
add("distinct zip prefixes in geolocation", int(geo["geolocation_zip_code_prefix"].nunique()))
add("distinct zip prefixes with valid coordinates",
    int(geo.loc[valid, "geolocation_zip_code_prefix"].nunique()))
zip_city = geo.groupby("geolocation_zip_code_prefix")["geolocation_city"].nunique()
add("zip prefixes mapped to more than one city name", int((zip_city > 1).sum()))

geo_zips = set(geo["geolocation_zip_code_prefix"])
add("customer zip prefixes absent from geolocation",
    len(set(customers["customer_zip_code_prefix"]) - geo_zips))
add("seller zip prefixes absent from geolocation",
    len(set(sellers["seller_zip_code_prefix"]) - geo_zips))

# ---- products and payments ----
add("products with null category", int(products["product_category_name"].isna().sum()))
add("products with null weight", int(products["product_weight_g"].isna().sum()))
missing_translation = set(products["product_category_name"].dropna()) - set(
    translation["product_category_name"]
)
add("product categories missing from translation table", len(missing_translation),
    ";".join(sorted(str(x) for x in missing_translation)))
for ptype, n in payments["payment_type"].value_counts().items():
    add(f"payment_type {ptype}", int(n))

result = pd.DataFrame(rows)
result.to_csv(OUT / "01_B_raw_table_checks.csv", index=False, encoding="utf-8-sig")
print(result.to_string(index=False))
print("\nrows written:", len(result))
