"""Reusable cleaning pipeline for the Duka Electronics capstone (Track A).

Main entry points
-----------------
load_raw(raw_dir)            read the four raw CSV files
audit_raw(raw)               six-dimension data-quality audit (read-only, returns a DataFrame)
clean_data(raw)              returns (clean_tables, cleaning_log)
load_to_sqlite(clean, path)  write the clean tables to SQLite and add indexes

Privacy: names, phone numbers and emails are removed from the clean customers table and
customer IDs are replaced by a salted SHA-256 pseudonym (see data/README.md).
"""
import hashlib
import os
import sqlite3

import numpy as np
import pandas as pd

AS_OF = pd.Timestamp("2026-06-30")          # extract date: nothing can happen after this
SALT = os.environ.get("DUKA_SALT", "plp-capstone-demo-salt")
CHANNEL_MAP = {"online": "Online", "in-store": "In-store", "in store": "In-store", "phone order": "Phone order"}
VALID_STATUS = {"Completed", "Returned", "Cancelled"}
PHONE_RE = r"^(?:\+254|254|0)7\d{8}$"       # Kenyan mobile: 07xxxxxxxx, 2547xxxxxxxx, +2547xxxxxxxx
ISO_RE = r"^\d{4}-\d{2}-\d{2}$"


# ----------------------------------------------------------------------------- helpers
def load_raw(raw_dir=os.path.join("data", "raw")):
    """Read the raw CSVs. Phones and dates are read as text so nothing is silently converted."""
    read = lambda name, **kw: pd.read_csv(os.path.join(raw_dir, f"{name}.csv"), **kw)
    return {
        "customers": read("customers", dtype={"phone": str, "signup_date": str}),
        "products": read("products"),
        "orders": read("orders", dtype={"order_date": str}),
        "order_items": read("order_items"),
    }


def parse_mixed_dates(s):
    """Parse a column holding ISO (YYYY-MM-DD) and day-first (DD/MM/YYYY) dates; unparseable -> NaT."""
    s = s.astype("string").str.strip()
    iso = pd.to_datetime(s, format="%Y-%m-%d", errors="coerce")
    uk = pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")
    return iso.fillna(uk)


def _std_text(s):
    return s.astype("string").str.strip().str.title()


def pseudonymise(series, salt=SALT):
    """Replace each ID with a salted SHA-256 pseudonym ('K' + 10 hex chars). Missing stays missing."""
    def h(v):
        if pd.isna(v):
            return None
        return "K" + hashlib.sha256(f"{salt}|{v}".encode()).hexdigest()[:10]
    return series.map(h)


# ----------------------------------------------------------------------------- audit
def audit_raw(raw, as_of=AS_OF):
    """Count quality problems in the raw tables against the six dimensions.
    Dimensions: Uniqueness, Completeness, Validity, Consistency, Timeliness, Accuracy."""
    c, p, o, i = (raw[k] for k in ["customers", "products", "orders", "order_items"])
    rows = []

    def add(dim, table, check, n, total):
        rows.append({"dimension": dim, "table": table, "check": check, "issues": int(n),
                     "rows_checked": int(total), "pct": round(100 * n / max(total, 1), 2)})

    # Uniqueness: repeated primary keys
    for name, df, key in [("customers", c, "customer_id"), ("products", p, "product_id"),
                          ("orders", o, "order_id"), ("order_items", i, "line_id")]:
        add("Uniqueness", name, f"duplicate {key}", df.duplicated(key).sum(), len(df))

    # Completeness: missing values
    add("Completeness", "customers", "phone missing", c["phone"].isna().sum(), len(c))
    add("Completeness", "orders", "payment_method missing", o["payment_method"].isna().sum(), len(o))
    add("Completeness", "orders", "customer_id missing (guest checkout?)", o["customer_id"].isna().sum(), len(o))

    # Validity: values outside allowed formats or ranges
    add("Validity", "customers", "email without '@'", (~c["email"].astype("string").str.contains("@")).sum(), len(c))
    ph = c["phone"].dropna()
    add("Validity", "customers", "phone not a Kenyan mobile format", (~ph.str.match(PHONE_RE)).sum(), len(ph))
    add("Validity", "orders", "status not in allowed list", (~o["status"].isin(VALID_STATUS)).sum(), len(o))
    add("Validity", "order_items", "quantity <= 0", (i["quantity"] <= 0).sum(), len(i))
    add("Validity", "order_items", "discount_pct outside 0-100", (~i["discount_pct"].between(0, 100)).sum(), len(i))

    # Consistency: same thing written differently, and broken links between tables
    add("Consistency", "customers", "county spelling/case/spaces", (c["county"] != _std_text(c["county"])).sum(), len(c))
    add("Consistency", "products", "category spelling/case", (p["category"] != _std_text(p["category"])).sum(), len(p))
    add("Consistency", "orders", "branch spelling/case/spaces", (o["branch"] != _std_text(o["branch"])).sum(), len(o))
    ch = o["channel"].astype("string").str.strip()
    add("Consistency", "orders", "channel labels differ from standard",
        (~ch.isin(list(CHANNEL_MAP.values()))).sum(), len(o))
    add("Consistency", "orders", "order_date not ISO format (DD/MM/YYYY used)",
        (~o["order_date"].astype("string").str.match(ISO_RE)).sum(), len(o))
    cid = o["customer_id"].dropna()
    add("Consistency", "orders", "customer_id not in customers (orphan)", (~cid.isin(c["customer_id"])).sum(), len(cid))
    add("Consistency", "order_items", "order_id not in orders (orphan)", (~i["order_id"].isin(o["order_id"])).sum(), len(i))
    add("Consistency", "order_items", "product_id not in products (orphan)", (~i["product_id"].isin(p["product_id"])).sum(), len(i))

    # Timeliness: dates that cannot exist at the extract date
    od = parse_mixed_dates(o["order_date"])
    add("Timeliness", "orders", f"order_date after extract date {as_of.date()}", (od > as_of).sum(), len(o))
    add("Timeliness", "customers", "signup_date after extract date",
        (pd.to_datetime(c["signup_date"]) > as_of).sum(), len(c))

    # Accuracy: values that are well-formed but wrong
    pp = p.drop_duplicates("product_id").set_index("product_id")
    ratio = i["unit_price"] / i["product_id"].map(pp["list_price"])
    add("Accuracy", "order_items", "unit_price > 105% of list price (price slip)", (ratio > 1.05).sum(), ratio.notna().sum())
    add("Accuracy", "order_items", "unit_price below unit cost (review: genuine discounting or error?)",
        (i["unit_price"] < i["product_id"].map(pp["unit_cost"])).sum(), ratio.notna().sum())
    signup = o["customer_id"].map(c.drop_duplicates("customer_id").set_index("customer_id")["signup_date"])
    early = (od < pd.to_datetime(signup)) & signup.notna()
    add("Accuracy", "orders", "order placed before customer signup", early.sum(), signup.notna().sum())

    order = {"Uniqueness": 0, "Completeness": 1, "Validity": 2, "Consistency": 3, "Timeliness": 4, "Accuracy": 5}
    out = pd.DataFrame(rows)
    return out.sort_values("dimension", key=lambda s: s.map(order), kind="stable").reset_index(drop=True)


# ----------------------------------------------------------------------------- cleaning
def clean_data(raw, as_of=AS_OF, pseudonymise_ids=True):
    """Clean the four raw tables. Returns (clean_tables, cleaning_log).

    Rules of thumb used throughout: fix what can be fixed with certainty (spelling, formats),
    flag what is uncertain, and remove only what is impossible or duplicated. Every action is logged.
    """
    log = []

    def note(step, table, dimension, issue, n, action, why):
        log.append({"step": len(log) + 1, "table": table, "dimension": dimension, "issue": issue,
                    "rows_affected": int(n), "action": action, "rationale": why})

    c = raw["customers"].copy()
    p = raw["products"].copy()
    o = raw["orders"].copy()
    i = raw["order_items"].copy()

    # ---------------- customers
    n = c.duplicated("customer_id").sum()
    c = c.drop_duplicates("customer_id", keep="first")
    note(1, "customers", "Uniqueness", "duplicate customer_id", n, "dropped repeats, kept first",
         "exact repeated records; keeping one is lossless")

    std = _std_text(c["county"])
    n = (c["county"] != std).sum()
    c["county"] = std
    note(2, "customers", "Consistency", "county case and stray spaces", n, "strip + title case",
         "same five locations written differently would split every group-by")

    c["loyalty_member"] = _std_text(c["loyalty_member"])
    c["signup_date"] = pd.to_datetime(c["signup_date"], format="%Y-%m-%d")
    n = (c["signup_date"] > as_of).sum()
    note(3, "customers", "Timeliness", "signup_date after extract date", n, "none needed", "check passed" if n == 0 else "review")

    c["phone_valid"] = c["phone"].notna() & c["phone"].fillna("").str.match(PHONE_RE)
    c["email_valid"] = c["email"].astype("string").str.contains("@").fillna(False).astype(bool)
    note(4, "customers", "Completeness", "missing phone", (~c["phone"].notna()).sum(),
         "kept as phone_valid = False", "contact data is not used in the analysis; the flag keeps the audit trail")
    note(5, "customers", "Validity", "email without '@'", (~c["email_valid"]).sum(),
         "kept as email_valid = False", "cannot be repaired reliably, and the email is removed in the next step anyway")

    c = c.drop(columns=["full_name", "phone", "email"])
    note(6, "customers", "Privacy", "direct identifiers: full_name, phone, email", len(c),
         "columns removed from the clean table", "data minimisation: no analysis question needs them")

    # ---------------- products
    n = p.duplicated("product_id").sum()
    p = p.drop_duplicates("product_id", keep="first")
    note(7, "products", "Uniqueness", "duplicate product_id", n, "dropped repeats, kept first", "exact repeated record")
    std = _std_text(p["category"])
    n = (p["category"] != std).sum()
    p["category"] = std
    note(8, "products", "Consistency", "category lower/upper case", n, "title case",
         "'phones' and 'Phones' would otherwise be two categories")
    n = (p["list_price"] <= p["unit_cost"]).sum()
    note(9, "products", "Accuracy", "list price not above unit cost", n, "none needed", "check passed" if n == 0 else "review")

    # ---------------- orders
    n = o.duplicated("order_id").sum()
    o = o.drop_duplicates("order_id", keep="first")
    note(10, "orders", "Uniqueness", "duplicate order_id", n, "dropped repeats, kept first",
         "exact repeated records would double-count revenue")

    std = _std_text(o["branch"])
    n = (o["branch"] != std).sum()
    o["branch"] = std
    note(11, "orders", "Consistency", "branch case and stray spaces", n, "strip + title case",
         "same five branches written differently")

    key = o["channel"].astype("string").str.strip().str.lower()
    mapped = key.map(CHANNEL_MAP)
    if mapped.isna().any():
        raise ValueError(f"Unmapped channel labels: {sorted(o.loc[mapped.isna(), 'channel'].unique())}")
    n = (o["channel"] != mapped).sum()
    o["channel"] = mapped
    note(12, "orders", "Consistency", "channel labels (online / In Store / phone order)", n,
         "mapped to Online, In-store, Phone order", "three standard channels are needed for the channel analysis")

    raw_dates = o["order_date"].astype("string")
    n = (~raw_dates.str.match(ISO_RE)).sum()
    o["order_date"] = parse_mixed_dates(o["order_date"])
    n_bad = o["order_date"].isna().sum()
    note(13, "orders", "Consistency", "dates written as DD/MM/YYYY instead of YYYY-MM-DD", n,
         "parsed day-first into one datetime", "assumes DD/MM/YYYY (Kenyan convention); month-first would give impossible months for many rows")
    if n_bad:
        o = o.dropna(subset=["order_date"])
    note(14, "orders", "Validity", "unparseable order_date", n_bad, "dropped", "an order with no date cannot be placed in time")

    future = o["order_date"] > as_of
    n = future.sum()
    future_ids = set(o.loc[future, "order_id"])
    o = o.loc[~future]
    note(15, "orders", "Timeliness", f"order_date after extract date {as_of.date()}", n,
         "dropped the orders (and their lines, step 24)", "impossible dates; true date unknown, so they cannot be placed in a period")

    n = o["payment_method"].isna().sum()
    o["payment_method"] = o["payment_method"].fillna("Unknown")
    note(16, "orders", "Completeness", "missing payment_method", n, "filled with 'Unknown'",
         "payment method is not used for the main questions; dropping would lose valid revenue")

    n = (~o["status"].isin(VALID_STATUS)).sum()
    note(17, "orders", "Validity", "status outside Completed/Returned/Cancelled", n, "none needed", "check passed" if n == 0 else "review")

    known = set(c["customer_id"])
    guest = o["customer_id"].isna()
    unmatched = o["customer_id"].notna() & ~o["customer_id"].isin(known)
    o["customer_type"] = np.where(guest, "Guest", np.where(unmatched, "Unmatched", "Registered"))
    o.loc[unmatched, "customer_id"] = None
    note(18, "orders", "Completeness", "customer_id missing (guest / no account)", guest.sum(),
         "kept, customer_type = 'Guest'", "legitimate sales, mostly in-store walk-ins (a few carry an Online/Phone label, left as recorded); excluded from customer-level metrics (RFM, loyalty)")
    note(19, "orders", "Consistency", "customer_id not found in customers", unmatched.sum(),
         "kept, customer_id set to null, customer_type = 'Unmatched'",
         "the sale happened, so revenue stays; the customer cannot be identified, so customer metrics skip it")

    first_order = o.groupby("customer_id")["order_date"].min()
    early = (first_order < c.set_index("customer_id")["signup_date"].reindex(first_order.index)).sum()
    note(20, "orders", "Accuracy", "customers whose first order is before signup", early, "none needed",
         "check passed" if early == 0 else "review")

    # ---------------- order_items
    n = i.duplicated("line_id").sum()
    i = i.drop_duplicates("line_id", keep="first")
    note(21, "order_items", "Uniqueness", "duplicate line_id", n, "dropped repeats, kept first", "exact repeats would double-count revenue")

    n = (~i["order_id"].isin(set(raw["orders"]["order_id"]))).sum()
    i = i.loc[i["order_id"].isin(set(raw["orders"]["order_id"]))]
    note(22, "order_items", "Consistency", "order_id not in orders (orphan lines)", n, "dropped",
         "no order header means no date, branch or channel, so the line cannot be analysed")
    n = (~i["product_id"].isin(set(p["product_id"]))).sum()
    i = i.loc[i["product_id"].isin(set(p["product_id"]))]
    note(23, "order_items", "Consistency", "product_id not in products", n, "dropped", "no category, cost or list price")
    n = i["order_id"].isin(future_ids).sum()
    i = i.loc[~i["order_id"].isin(future_ids)]
    note(24, "order_items", "Timeliness", "lines belonging to future-dated orders", n, "dropped", "follows step 15")

    n = (i["quantity"] <= 0).sum()
    i = i.loc[i["quantity"] > 0]
    note(25, "order_items", "Validity", "quantity zero or negative", n, "dropped",
         "returns are tracked in orders.status, so a negative quantity is an entry error; true quantity unknown")

    list_price = i["product_id"].map(p.set_index("product_id")["list_price"])
    bad_disc = ~i["discount_pct"].between(0, 100)
    implied = ((1 - i["unit_price"] / list_price) * 100).round().clip(0, 100)
    i["discount_pct"] = i["discount_pct"].where(~bad_disc, implied).astype(int)
    note(26, "order_items", "Validity", "discount_pct above 100", bad_disc.sum(), "recomputed from unit_price vs list price",
         "the recorded price is consistent with list price, so the discount can be recovered")

    slip = (i["unit_price"] / list_price) > 1.05
    i["unit_price"] = i["unit_price"].where(~slip, (list_price * (1 - i["discount_pct"] / 100)).round())
    i["unit_price"] = i["unit_price"].astype(int)
    note(27, "order_items", "Accuracy", "unit_price about 10x list price (extra zero)", slip.sum(),
         "reset to list price minus the recorded discount", "the pattern is a clear keying slip; the correct price is recoverable")

    cost = i["product_id"].map(p.set_index("product_id")["unit_cost"])
    i["line_revenue"] = i["quantity"] * i["unit_price"]
    i["line_cost"] = i["quantity"] * cost
    n = (i["unit_price"] < cost).sum()
    note(28, "order_items", "Accuracy", "unit_price below unit cost", n, "kept (not an error)",
         "laptops carry about 12% margin, so a 15-20% discount sells below cost: a business finding to analyse, not a data fault")
    note(29, "order_items", "Derived", "line_revenue and line_cost added", len(i), "created columns",
         "revenue = quantity x unit_price; cost = quantity x unit_cost; gross margin = revenue - cost")

    # orders that lost every line (should not happen, but check)
    empty = ~o["order_id"].isin(set(i["order_id"]))
    n = empty.sum()
    o = o.loc[~empty]
    note(30, "orders", "Consistency", "orders left with no valid lines (only bad-quantity lines)", n, "dropped",
         "an order with no valid lines has no value, items or margin")

    # ---------------- pseudonymise IDs last (orphans are decided on raw IDs above)
    if pseudonymise_ids:
        c["customer_id"] = pseudonymise(c["customer_id"])
        o["customer_id"] = pseudonymise(o["customer_id"])
        assert c["customer_id"].is_unique, "pseudonym collision"
        note(31, "customers, orders", "Privacy", "customer_id is the key that links back to names", len(c),
             "replaced by salted SHA-256 pseudonym (K + 10 hex)", "reduces re-identification risk; joins still work")

    clean = {"customers": c.reset_index(drop=True), "products": p.reset_index(drop=True),
             "orders": o.reset_index(drop=True), "order_items": i.reset_index(drop=True)}
    log_df = pd.DataFrame(log)
    log_df["step"] = range(1, len(log_df) + 1)
    return clean, log_df


# ----------------------------------------------------------------------------- SQLite
def load_to_sqlite(clean, db_path=os.path.join("data", "processed", "duka.db")):
    """Write the clean tables to SQLite (dates stored as ISO text) and add indexes. Returns the path."""
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
    if os.path.exists(db_path):
        os.remove(db_path)
    with sqlite3.connect(db_path) as con:
        for name, df in clean.items():
            out = df.copy()
            for col in out.select_dtypes(include=["datetime"]).columns:
                out[col] = out[col].dt.strftime("%Y-%m-%d")
            out.to_sql(name, con, index=False)
        for stmt in [
            "CREATE UNIQUE INDEX ix_customers_id ON customers(customer_id)",
            "CREATE UNIQUE INDEX ix_products_id ON products(product_id)",
            "CREATE UNIQUE INDEX ix_orders_id ON orders(order_id)",
            "CREATE INDEX ix_orders_customer ON orders(customer_id)",
            "CREATE INDEX ix_orders_date ON orders(order_date)",
            "CREATE UNIQUE INDEX ix_items_line ON order_items(line_id)",
            "CREATE INDEX ix_items_order ON order_items(order_id)",
            "CREATE INDEX ix_items_product ON order_items(product_id)",
        ]:
            con.execute(stmt)
    return db_path


if __name__ == "__main__":
    raw = load_raw()
    clean, log = clean_data(raw)
    print(log[["step", "table", "issue", "rows_affected"]].to_string(index=False))
    print({k: len(v) for k, v in clean.items()})
