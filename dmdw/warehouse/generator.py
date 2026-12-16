"""Synthetic OLTP data for a Sri Lankan retail chain.

Generates categories, products, customers, store locations and sales lines
with realistic behaviour: popular products sell more, December and the
April New-Year season peak, weekends are busier, and the line total is
always ``quantity * unit_price * (1 - discount)``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from dmdw import config

CATEGORIES = {
    "Electronics": (["Smartphone", "Laptop", "Headphones", "Smart Watch", "Tablet", "Bluetooth Speaker"], (15_000, 350_000)),
    "Home Appliances": (["Rice Cooker", "Blender", "Electric Kettle", "Ceiling Fan", "Iron", "Microwave"], (3_000, 60_000)),
    "Groceries": (["Basmati Rice 5kg", "Ceylon Tea 400g", "Coconut Oil 1L", "Milk Powder 1kg", "Dhal 1kg", "Sugar 1kg"], (300, 3_500)),
    "Clothing": (["Batik Shirt", "Saree", "Denim Jeans", "Kids T-Shirt", "Sarong", "Sports Shoes"], (1_500, 18_000)),
    "Health & Beauty": (["Herbal Soap", "Shampoo", "Face Cream", "Toothpaste", "Sunscreen", "Perfume"], (250, 9_000)),
    "Toys": (["Building Blocks", "Remote Car", "Board Game", "Doll House", "Puzzle 500pc", "Cricket Set"], (900, 15_000)),
}
BRANDS = ["Lanka", "Ceylon Co", "IslandPro", "Serendib", "Ruhunu", "Apex", "Nova", "Orion"]

STORES = [
    ("Colombo City Centre", "Colombo", "Western", "West", "Flagship"),
    ("Colombo Fort", "Colombo", "Western", "West", "Standard"),
    ("Nugegoda", "Nugegoda", "Western", "West", "Standard"),
    ("Negombo", "Negombo", "Western", "West", "Standard"),
    ("Gampaha", "Gampaha", "Western", "West", "Express"),
    ("Kalutara", "Kalutara", "Western", "West", "Express"),
    ("Kandy City", "Kandy", "Central", "Central", "Flagship"),
    ("Nuwara Eliya", "Nuwara Eliya", "Central", "Central", "Express"),
    ("Matale", "Matale", "Central", "Central", "Express"),
    ("Galle Fort", "Galle", "Southern", "South", "Standard"),
    ("Matara", "Matara", "Southern", "South", "Standard"),
    ("Hambantota", "Hambantota", "Southern", "South", "Express"),
    ("Jaffna", "Jaffna", "Northern", "North", "Standard"),
    ("Vavuniya", "Vavuniya", "Northern", "North", "Express"),
    ("Trincomalee", "Trincomalee", "Eastern", "East", "Standard"),
    ("Batticaloa", "Batticaloa", "Eastern", "East", "Express"),
    ("Kurunegala", "Kurunegala", "North Western", "North", "Standard"),
    ("Anuradhapura", "Anuradhapura", "North Central", "North", "Standard"),
    ("Ratnapura", "Ratnapura", "Sabaragamuwa", "Central", "Express"),
    ("Badulla", "Badulla", "Uva", "Central", "Express"),
]
STORE_TRAFFIC = {"Flagship": 3.0, "Standard": 1.6, "Express": 1.0}

FIRST = ["Nimal", "Kamal", "Sunil", "Anura", "Ruwan", "Kasun", "Amali", "Nadeesha", "Sanduni", "Ishara",
         "Dilani", "Hiruni", "Priya", "Arjun", "Fathima", "Ayesha", "Mohamed", "Tharindu", "Chamari", "Lahiru"]
LAST = ["Perera", "Fernando", "Silva", "Jayasinghe", "Bandara", "Dissanayake", "Herath", "Kumara",
        "Mendis", "Ranasinghe", "Wijesinghe", "Gunasekara", "Rahman", "Nair", "Senanayake"]


def generate_oltp_data(
    n_customers: int = config.WAREHOUSE_NUM_CUSTOMERS,
    n_products: int = config.WAREHOUSE_NUM_PRODUCTS,
    n_sales: int = config.WAREHOUSE_NUM_SALES,
    start_date: str = config.WAREHOUSE_START_DATE,
    end_date: str = config.WAREHOUSE_END_DATE,
    seed: int = config.RANDOM_SEED,
) -> dict[str, pd.DataFrame]:
    """Return a dict of DataFrames keyed by OLTP table name."""
    rng = np.random.default_rng(seed)

    # ---- category & product ------------------------------------------------
    category = pd.DataFrame({"category_id": range(1, len(CATEGORIES) + 1), "category_name": list(CATEGORIES)})
    rows = []
    for pid in range(1, n_products + 1):
        cat_id = int(rng.integers(1, len(CATEGORIES) + 1))
        names, (lo, hi) = CATEGORIES[category.loc[cat_id - 1, "category_name"]]
        brand = str(rng.choice(BRANDS))
        price = float(np.exp(rng.uniform(np.log(lo), np.log(hi)))).__round__(-1)
        rows.append((pid, f"{brand} {rng.choice(names)} #{pid:03d}", cat_id, brand, max(price, 10.0)))
    product = pd.DataFrame(rows, columns=["product_id", "product_name", "category_id", "brand", "unit_price"])

    # ---- customer -----------------------------------------------------------
    gender = rng.choice(["M", "F"], size=n_customers)
    names = [f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(n_customers)]
    reg_days = rng.integers(0, 3 * 365, size=n_customers)
    customer = pd.DataFrame(
        {
            "customer_id": range(1, n_customers + 1),
            "customer_name": names,
            "gender": gender,
            "email": [f"customer{i}@example.com" for i in range(1, n_customers + 1)],
            "phone": [f"07{rng.integers(0, 9)}{rng.integers(1_000_000, 9_999_999)}" for _ in range(n_customers)],
            "segment": rng.choice(["Regular", "Loyalty Member", "Corporate"], size=n_customers, p=[0.6, 0.32, 0.08]),
            "registration_date": (pd.Timestamp("2021-01-01") + pd.to_timedelta(reg_days, unit="D")).strftime("%Y-%m-%d"),
        }
    )

    # ---- location -------------------------------------------------------------
    location = pd.DataFrame(STORES, columns=["store_name", "city", "province", "region", "store_type"])
    location.insert(0, "location_id", range(1, len(location) + 1))

    # ---- sales ----------------------------------------------------------------
    days = pd.date_range(start_date, end_date, freq="D")
    month_season = np.array([1.0, 0.9, 0.95, 1.35, 1.0, 0.95, 0.95, 1.0, 0.95, 1.0, 1.15, 1.6])
    weekday = np.array([0.9, 0.85, 0.9, 0.95, 1.1, 1.35, 1.25])  # Mon..Sun
    growth = np.linspace(1.0, 1.25, len(days))
    day_w = month_season[days.month - 1] * weekday[days.day_of_week] * growth
    day_idx = rng.choice(len(days), size=n_sales, p=day_w / day_w.sum())

    # Popularity follows a Zipf-like curve; cheap products sell more often.
    popularity = 1 / np.arange(1, n_products + 1) ** 0.8
    popularity = rng.permutation(popularity) / np.sqrt(product["unit_price"].to_numpy() / 1000 + 1)
    product_ix = rng.choice(n_products, size=n_sales, p=popularity / popularity.sum())

    store_w = location["store_type"].map(STORE_TRAFFIC).to_numpy()
    location_ix = rng.choice(len(location), size=n_sales, p=store_w / store_w.sum())

    customer_ix = rng.integers(0, n_customers, size=n_sales)
    is_grocery = product["category_id"].to_numpy()[product_ix] == category.index[category["category_name"] == "Groceries"][0] + 1
    quantity = np.where(is_grocery, rng.integers(1, 11, size=n_sales), rng.choice([1, 1, 1, 2, 2, 3], size=n_sales))
    unit_price = product["unit_price"].to_numpy()[product_ix]
    discount_pct = rng.choice([0, 0, 0, 5, 10, 15], size=n_sales).astype(float)
    total = np.round(quantity * unit_price * (1 - discount_pct / 100), 2)

    sales = pd.DataFrame(
        {
            "sales_id": range(1, n_sales + 1),
            "product_id": product["product_id"].to_numpy()[product_ix],
            "customer_id": customer["customer_id"].to_numpy()[customer_ix],
            "location_id": location["location_id"].to_numpy()[location_ix],
            "transaction_date": days[day_idx].strftime("%Y-%m-%d"),
            "quantity": quantity,
            "unit_price": unit_price,
            "discount_pct": discount_pct,
            "total_amount": total,
            "payment_method": rng.choice(["Cash", "Card", "Mobile Wallet", "Bank Transfer"], size=n_sales, p=[0.4, 0.4, 0.15, 0.05]),
            "sales_channel": rng.choice(["In-Store", "Online", "Phone Order"], size=n_sales, p=[0.72, 0.23, 0.05]),
        }
    ).sort_values(["transaction_date", "sales_id"])
    sales["sales_id"] = range(1, n_sales + 1)

    return {"category": category, "product": product, "customer": customer, "location": location, "sales": sales}
