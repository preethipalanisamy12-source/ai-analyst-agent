"""Generate synthetic demo datasets (no real company data is used).

Run:  python make_sample_data.py
Creates:
  data/sample_ecommerce_full.csv    - 24 months, all columns (everything works)
  data/sample_ecommerce_sparse.csv  - 7 weeks, no cost/channel/region (shows the
                                      readiness engine asking for more data)
"""
import numpy as np
import pandas as pd

rng = np.random.default_rng(42)

PRODUCTS = {  # product: (category, price, cost ratio)
    "Wireless Earbuds": ("Electronics", 59, 0.62), "Phone Case": ("Accessories", 12, 0.35),
    "Smart Watch": ("Electronics", 129, 0.70), "Power Bank": ("Electronics", 35, 0.55),
    "Yoga Mat": ("Fitness", 28, 0.45), "Dumbbell Set": ("Fitness", 75, 0.78),
    "Water Bottle": ("Fitness", 16, 0.40), "Desk Lamp": ("Home", 32, 0.50),
    "Coffee Maker": ("Home", 85, 0.68), "Throw Pillow": ("Home", 18, 0.42),
    "Backpack": ("Accessories", 45, 0.52), "Sunglasses": ("Accessories", 38, 0.30),
    "Bluetooth Speaker": ("Electronics", 49, 1.05),  # deliberately loss-making
    "Notebook Pack": ("Stationery", 9, 0.38), "Gel Pens": ("Stationery", 6, 0.33),
}
CHANNELS = {"Organic Search": (0.30, 0.00), "Instagram Ads": (0.25, 0.12), "Google Ads": (0.20, 0.10),
            "Email": (0.15, 0.02), "Referral": (0.10, 0.04)}  # share, extra cost ratio
REGIONS = {"South": 0.34, "North": 0.26, "West": 0.24, "East": 0.16}


def build(start, end, n_customers, base_orders):
    days = pd.date_range(start, end, freq="D")
    cust_ids = [f"C{1000 + i}" for i in range(n_customers)]
    cust_w = rng.pareto(2.2, n_customers) + 1
    cust_w /= cust_w.sum()
    cust_join = rng.integers(0, max(len(days) - 1, 1), n_customers)
    names = list(PRODUCTS)
    pw = np.array([5, 9, 3, 6, 5, 2, 7, 4, 3, 6, 4, 5, 6, 8, 9], float)
    pw /= pw.sum()
    rows, oid = [], 50000
    for i, d in enumerate(days):
        season = 1 + 0.35 * np.cos((d.month - 11.5) / 12 * 2 * np.pi)       # Nov/Dec peak
        weekday = [0.95, 0.9, 0.92, 0.98, 1.05, 1.2, 1.15][d.weekday()]
        trend = 1 + 0.6 * i / len(days)
        lam = base_orders * season * weekday * trend
        if d.strftime("%m-%d") == "07-15":
            lam *= 3.2                                                        # planted promo spike
        for _ in range(rng.poisson(lam)):
            ok = np.where(cust_join <= i)[0]
            w = cust_w[ok] / cust_w[ok].sum()
            c = cust_ids[rng.choice(ok, p=w)]
            ch = rng.choice(list(CHANNELS), p=[v[0] for v in CHANNELS.values()])
            rg = rng.choice(list(REGIONS), p=list(REGIONS.values()))
            n_items = rng.choice([1, 2, 3], p=[0.62, 0.28, 0.10])
            oid += 1
            first = rng.choice(names, p=pw)
            items = [first]
            for _ in range(n_items - 1):
                if first == "Wireless Earbuds" and rng.random() < 0.6:
                    items.append("Phone Case")            # planted bundle pattern
                else:
                    items.append(rng.choice(names, p=pw))
            for p in dict.fromkeys(items):
                cat, price, cr = PRODUCTS[p]
                qty = int(rng.choice([1, 1, 1, 2, 3]))
                unit = round(price * rng.uniform(0.92, 1.08), 2)
                rev = round(unit * qty, 2)
                cost = round(rev * (cr + CHANNELS[ch][1]) * rng.uniform(0.97, 1.03), 2)
                rows.append([f"ORD{oid}", d.strftime("%Y-%m-%d"), c, p, cat, ch, rg, qty, unit, rev, cost])
    return pd.DataFrame(rows, columns=["order_id", "order_date", "customer_id", "product", "category",
                                       "channel", "region", "quantity", "unit_price", "revenue", "cost"])


full = build("2024-07-01", "2026-06-30", 1800, 11)
# realistic mess: ~1% duplicate rows, ~2% missing region
full = pd.concat([full, full.sample(frac=0.01, random_state=1)], ignore_index=True)
full.loc[full.sample(frac=0.02, random_state=2).index, "region"] = np.nan
full.to_csv("data/sample_ecommerce_full.csv", index=False)

sparse = build("2026-05-11", "2026-06-30", 300, 8)[
    ["order_id", "order_date", "customer_id", "product", "category", "quantity", "unit_price", "revenue"]]
sparse.to_csv("data/sample_ecommerce_sparse.csv", index=False)
print("full:", full.shape, "| sparse:", sparse.shape)
