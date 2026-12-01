"""Column mapping: figure out which column plays which business role.

An uploaded file can call its columns anything ("Sale Amount", "cust_id").
We guess the role of each column from its name, let the user correct it,
and then build a standardized table with fixed names (date, revenue, ...).
Every analysis only ever sees the standardized table.
"""
import re
import pandas as pd

ROLES = {
    "date": "Order / transaction date",
    "revenue": "Revenue (sales amount on that row)",
    "order_id": "Order ID (one ID per order)",
    "customer": "Customer ID or name",
    "product": "Product name",
    "category": "Product category",
    "channel": "Sales / marketing channel",
    "region": "Region / city / state",
    "cost": "Cost (total cost of the items on that row)",
    "quantity": "Quantity sold",
}
REQUIRED = ["date", "revenue"]

SYNONYMS = {
    "date": ["order_date", "date", "transaction_date", "purchase_date", "invoice_date", "sale_date", "created_at", "timestamp", "order_datetime"],
    "revenue": ["revenue", "sales", "sales_amount", "amount", "total_amount", "net_sales", "order_value", "line_total", "total_sales", "gmv", "total"],
    "order_id": ["order_id", "order_no", "order_number", "invoice_no", "invoice_id", "transaction_id", "bill_no"],
    "customer": ["customer_id", "customer", "cust_id", "client_id", "client", "user_id", "customer_name", "buyer_id"],
    "product": ["product", "product_name", "item", "item_name", "sku", "product_id"],
    "category": ["category", "product_category", "department", "segment", "product_type", "item_category"],
    "channel": ["channel", "sales_channel", "marketing_channel", "source", "traffic_source", "acquisition_channel", "medium"],
    "region": ["region", "state", "city", "location", "zone", "area", "country", "market"],
    "cost": ["cost", "total_cost", "cogs", "cost_of_goods_sold", "cost_price_total", "expense"],
    "quantity": ["quantity", "qty", "units", "units_sold", "quantity_sold"],
}


def _norm(name):
    return re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")


def guess_mapping(df):
    cols = {c: _norm(c) for c in df.columns}
    mapping, used = {r: None for r in ROLES}, set()
    for role, syns in SYNONYMS.items():            # pass 1: exact name match
        for c, n in cols.items():
            if c not in used and n in syns:
                mapping[role], _ = c, used.add(c)
                break
    for role, syns in SYNONYMS.items():            # pass 2: name contains a keyword
        if mapping[role]:
            continue
        for c, n in cols.items():
            if c not in used and any(len(s) >= 4 and s in n for s in syns):
                mapping[role], _ = c, used.add(c)
                break
    if not mapping["date"]:                        # fallback: first datetime-like column
        for c in df.columns:
            if c not in used and pd.api.types.is_datetime64_any_dtype(df[c]):
                mapping["date"] = c
                break
    return mapping


def _to_number(s):
    if pd.api.types.is_numeric_dtype(s):
        return s
    return pd.to_numeric(s.astype("string").str.replace(r"[^\d.\-]", "", regex=True), errors="coerce")


def standardize(df, mapping):
    """Return a table with canonical column names for the mapped roles only."""
    out = pd.DataFrame(index=df.index)
    for role, col in mapping.items():
        if not col or col not in df.columns:
            continue
        s = df[col]
        if role == "date":
            out[role] = pd.to_datetime(s, errors="coerce", format="mixed")
        elif role in ("revenue", "cost", "quantity"):
            out[role] = _to_number(s)
        else:
            out[role] = s.astype("string").str.strip()
    return out
