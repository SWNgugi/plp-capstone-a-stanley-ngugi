"""Synthetic retail data for the PLP capstone (Track A): Duka Electronics Retail Group.

All customers are fictional. The script writes four raw CSV files to data/raw/
(customers, products, orders, order_items) with deliberate data-quality problems
so that the cleaning pipeline has something real to fix. Run from the repository root:

    python src/generate_data.py
"""
import os
import numpy as np
import pandas as pd

SEED = 2027
OUT_DIR = os.path.join("data", "raw")
START, END = pd.Timestamp("2025-01-01"), pd.Timestamp("2026-06-30")   # order period; also the extract date
BRANCHES = ["Nairobi", "Mombasa", "Kisumu", "Nakuru", "Eldoret"]
N_CUSTOMERS, N_ORDERS = 3000, 12000


def build_customers(rng):
    first = ["Amina", "Brian", "Cynthia", "Daniel", "Esther", "Felix", "Grace", "Hassan", "Irene", "James",
             "Kevin", "Lucy", "Mercy", "Nathan", "Olivia", "Peter", "Queen", "Robert", "Sarah", "Tom"]
    last = ["Otieno", "Wanjiku", "Mwangi", "Achieng", "Kamau", "Njeri", "Odhiambo", "Kiplagat", "Mutua", "Hussein",
            "Wafula", "Chebet", "Karanja", "Atieno", "Maina", "Barasa", "Kariuki", "Omondi", "Wekesa", "Ndungu"]
    ids = [f"C{i:04d}" for i in range(1, N_CUSTOMERS + 1)]
    fn = rng.choice(first, N_CUSTOMERS)
    ln = rng.choice(last, N_CUSTOMERS)
    digits = rng.integers(10_000_000, 99_999_999, N_CUSTOMERS)
    style = rng.choice(["local", "plus", "intl"], N_CUSTOMERS, p=[0.70, 0.20, 0.10])
    phone = np.where(style == "local", [f"07{d}" for d in digits],
                     np.where(style == "plus", [f"+2547{d}"[:13] for d in digits], [f"2547{d}"[:12] for d in digits]))
    return pd.DataFrame({
        "customer_id": ids,
        "full_name": [f"{a} {b}" for a, b in zip(fn, ln)],
        "phone": phone,
        "email": [f"{a.lower()}.{b.lower()}{i}@example.com" for a, b, i in zip(fn, ln, range(1, N_CUSTOMERS + 1))],
        "county": rng.choice(BRANCHES, N_CUSTOMERS, p=[0.38, 0.20, 0.15, 0.15, 0.12]),
        "signup_date": (pd.Timestamp("2024-01-01")
                        + pd.to_timedelta(rng.integers(0, 882, N_CUSTOMERS), unit="D")).strftime("%Y-%m-%d"),
        "loyalty_member": rng.choice(["Yes", "No"], N_CUSTOMERS, p=[0.35, 0.65]),
    })


def build_products():
    catalog = {
        "Phones": (["Zuri Z1", "Zuri Z3 Pro", "Kilele K5", "Kilele K7 Max", "Savanna S2", "Savanna S9"], 12000, 60000, 0.20),
        "Laptops": (["Kilele Book 14", "Kilele Book 15 Pro", "Zuri Air 13", "Zuri Studio 16", "Savanna Go 14", "Savanna Max 17"], 45000, 150000, 0.12),
        "Tablets": (["Zuri Tab 8", "Zuri Tab 10", "Kilele Pad 9", "Kilele Pad 11", "Savanna Slate 8", "Savanna Slate 12"], 18000, 70000, 0.18),
        "Audio": (["Zuri Buds", "Zuri Buds Pro", "Kilele Headphones", "Kilele Soundbar", "Savanna Speaker Mini", "Savanna Speaker Max"], 1500, 15000, 0.35),
        "Accessories": (["Fast Charger 20W", "Fast Charger 65W", "USB-C Cable", "Phone Case", "Screen Protector", "Power Bank 10000"], 500, 4000, 0.55),
        "Smart Home": (["Smart Plug", "Smart Bulb", "Wi-Fi Camera", "Video Doorbell", "Smart Lock", "Air Monitor"], 3000, 20000, 0.30),
    }
    rows = []
    for cat, (names, lo, hi, margin) in catalog.items():
        for name, price in zip(names, np.linspace(lo, hi, len(names))):
            list_price = int(round(price / 100.0) * 100)
            rows.append((cat, name, int(round(list_price * (1 - margin) / 10.0) * 10), list_price))
    products = pd.DataFrame(rows, columns=["category", "product_name", "unit_cost", "list_price"])
    products.insert(0, "product_id", [f"P{i:03d}" for i in range(1, len(products) + 1)])
    return products


def build_orders_and_items(rng, customers, products):
    days = pd.date_range(START, END, freq="D")
    frac = np.arange(len(days)) / (len(days) - 1)
    month_factor = {1: 0.85, 2: 0.90, 3: 0.95, 4: 1.0, 5: 1.0, 6: 1.0, 7: 0.95, 8: 0.95, 9: 1.0, 10: 1.05, 11: 1.35, 12: 1.40}
    w = (1 + 0.35 * frac) * np.array([month_factor[d.month] for d in days]) * np.where(days.dayofweek >= 5, 1.25, 1.0)
    order_days = np.sort(rng.choice(len(days), N_ORDERS, p=w / w.sum()))
    order_dates = days[order_days]
    t = order_days / (len(days) - 1)

    online_p = 0.25 + 0.15 * t
    u = rng.random(N_ORDERS)
    channel = np.where(u < 0.10, "Phone order", np.where(u < 0.10 + online_p, "Online", "In-store"))
    b_base = np.array([0.38, 0.20, 0.15, 0.15, 0.12])
    b_growth = np.array([0.10, 0.15, 0.35, 0.10, 0.40])
    bw = b_base[None, :] * (1 + b_growth[None, :] * t[:, None])
    bw = bw / bw.sum(axis=1, keepdims=True)
    branch = np.array([rng.choice(BRANCHES, p=p) for p in bw])

    # customers: heavy-tailed activity, loyalty members buy more often; signup must precede the order
    member = (customers["loyalty_member"] == "Yes").to_numpy()
    cw = rng.gamma(0.7, 1.0, N_CUSTOMERS) * np.where(member, 1.4, 1.0)
    cw = cw / cw.sum()
    signup = pd.to_datetime(customers["signup_date"]).to_numpy()
    cust_idx = rng.choice(N_CUSTOMERS, N_ORDERS, p=cw)
    bad = signup[cust_idx] > order_dates.to_numpy()
    while bad.any():
        cust_idx[bad] = rng.choice(N_CUSTOMERS, bad.sum(), p=cw)
        bad = signup[cust_idx] > order_dates.to_numpy()
    customer_id = customers["customer_id"].to_numpy()[cust_idx].astype(object)
    guest = (channel == "In-store") & (rng.random(N_ORDERS) < 0.08)
    customer_id[guest] = None
    is_member = np.where(guest, False, member[cust_idx])

    orders = pd.DataFrame({
        "order_id": [f"O{i:06d}" for i in range(1, N_ORDERS + 1)],
        "customer_id": customer_id,
        "branch": branch,
        "channel": channel,
        "order_date": order_dates.strftime("%Y-%m-%d"),
        "payment_method": rng.choice(["M-Pesa", "Card", "Cash", "Bank transfer"], N_ORDERS, p=[0.55, 0.20, 0.20, 0.05]),
        "status": rng.choice(["Completed", "Returned", "Cancelled"], N_ORDERS, p=[0.93, 0.04, 0.03]),
    })

    # order lines
    cats = products["category"].to_numpy()
    cat_names = ["Phones", "Laptops", "Tablets", "Audio", "Accessories", "Smart Home"]
    cat_base = np.array([0.18, 0.08, 0.08, 0.20, 0.34, 0.12])
    cat_growth = np.array([0.20, -0.05, 0.10, 0.30, 0.15, 1.20])
    price_pref = np.array([0.25, 0.22, 0.18, 0.15, 0.12, 0.08])
    qty_choices = {"Phones": ([1, 2], [0.9, 0.1]), "Laptops": ([1], [1.0]), "Tablets": ([1], [1.0]),
                   "Audio": ([1, 2], [0.85, 0.15]), "Accessories": ([1, 2, 3], [0.6, 0.3, 0.1]),
                   "Smart Home": ([1, 2], [0.8, 0.2])}
    items = []
    for i in range(N_ORDERS):
        pw = np.concatenate([price_pref * cat_base[k] * (1 + cat_growth[k] * t[i]) for k in range(6)])
        pw = pw / pw.sum()
        p_lines = [0.50, 0.28, 0.14, 0.08] if is_member[i] else [0.65, 0.23, 0.08, 0.04]
        k = rng.choice([1, 2, 3, 4], p=p_lines)
        chosen = rng.choice(len(products), k, replace=False, p=pw)
        promo = pd.Timestamp("2025-11-20") <= order_dates[i] <= pd.Timestamp("2025-12-02")
        for pi in chosen:
            cat = cats[pi]
            qv, qp = qty_choices[cat]
            disc = rng.choice([0, 10, 15, 20], p=[0.25, 0.40, 0.25, 0.10]) if promo else rng.choice([0, 5, 10, 15], p=[0.65, 0.20, 0.10, 0.05])
            items.append((orders.at[i, "order_id"], products.at[pi, "product_id"], int(rng.choice(qv, p=qp)),
                          int(round(products.at[pi, "list_price"] * (1 - disc / 100))), int(disc)))
    order_items = pd.DataFrame(items, columns=["order_id", "product_id", "quantity", "unit_price", "discount_pct"])
    order_items.insert(0, "line_id", [f"L{i:06d}" for i in range(1, len(order_items) + 1)])
    return orders, order_items


def inject_problems(rng, customers, products, orders, order_items):
    # customers
    customers = customers.copy()
    idx = rng.choice(len(customers), 60, replace=False)
    customers.loc[idx[:40], "phone"] = np.nan
    customers.loc[idx[40:], "email"] = customers.loc[idx[40:], "email"].str.replace("@", "", regex=False)
    idx = rng.choice(len(customers), 90, replace=False)
    customers.loc[idx[:45], "county"] = customers.loc[idx[:45], "county"].str.lower()
    customers.loc[idx[45:], "county"] = customers.loc[idx[45:], "county"].str.upper() + " "
    customers = pd.concat([customers, customers.sample(30, random_state=1)], ignore_index=True)

    # products
    products = products.copy()
    products.loc[[0, 18], "category"] = products.loc[[0, 18], "category"].str.lower()
    products = pd.concat([products, products.iloc[[5]]], ignore_index=True)

    # orders
    orders = orders.copy()
    idx = rng.choice(len(orders), 240, replace=False)
    dd = pd.to_datetime(orders.loc[idx[:240], "order_date"]).dt.strftime("%d/%m/%Y")
    orders.loc[idx, "order_date"] = dd.to_numpy()
    idx = rng.choice(len(orders), 360, replace=False)
    orders.loc[idx[:180], "branch"] = orders.loc[idx[:180], "branch"].str.lower()
    orders.loc[idx[180:], "branch"] = orders.loc[idx[180:], "branch"] + " "
    idx = rng.choice(len(orders), 480, replace=False)
    orders.loc[idx[:160], "channel"] = "online"
    orders.loc[idx[160:320], "channel"] = "In Store"
    orders.loc[idx[320:], "channel"] = "phone order"
    orders.loc[rng.choice(len(orders), 240, replace=False), "payment_method"] = np.nan
    idx = rng.choice(len(orders), 45, replace=False)
    orders.loc[idx[:25], "order_date"] = (pd.Timestamp("2026-07-15")
                                           + pd.to_timedelta(rng.integers(0, 170, 25), unit="D")).strftime("%Y-%m-%d")
    orders.loc[idx[25:], "customer_id"] = [f"C{9000 + i}" for i in range(20)]
    orders = pd.concat([orders, orders.sample(60, random_state=2)], ignore_index=True)

    # order items
    order_items = order_items.copy()
    idx = rng.choice(len(order_items), 38, replace=False)
    order_items.loc[idx[:12], "quantity"] = rng.choice([0, -1], 12)
    order_items.loc[idx[12:32], "unit_price"] = order_items.loc[idx[12:32], "unit_price"] * 10
    order_items.loc[idx[32:], "discount_pct"] = 150
    extra = pd.DataFrame({"line_id": [f"L9{i:05d}" for i in range(15)], "order_id": [f"O99{i:04d}" for i in range(15)],
                          "product_id": "P010", "quantity": 1, "unit_price": 20000, "discount_pct": 0})
    order_items = pd.concat([order_items, extra], ignore_index=True)
    order_items = pd.concat([order_items, order_items.sample(80, random_state=3)], ignore_index=True)
    return customers, products, orders, order_items


def main():
    rng = np.random.default_rng(SEED)
    os.makedirs(OUT_DIR, exist_ok=True)
    customers = build_customers(rng)
    products = build_products()
    orders, order_items = build_orders_and_items(rng, customers, products)
    customers, products, orders, order_items = inject_problems(rng, customers, products, orders, order_items)
    for name, df in [("customers", customers), ("products", products), ("orders", orders), ("order_items", order_items)]:
        df.to_csv(os.path.join(OUT_DIR, f"{name}.csv"), index=False)
        print(f"{name}.csv: {len(df):,} rows")


if __name__ == "__main__":
    main()
