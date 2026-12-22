"""SQLite storage with made-up orders and stock. No real data."""

import sqlite3
from datetime import date, timedelta

SCHEMA = """
CREATE TABLE products (
    product_id TEXT PRIMARY KEY,
    name       TEXT NOT NULL
);
CREATE TABLE orders (
    order_id      TEXT PRIMARY KEY,
    customer_name TEXT NOT NULL,
    product_id    TEXT NOT NULL REFERENCES products(product_id),
    size          TEXT NOT NULL,
    status        TEXT NOT NULL CHECK (status IN ('processing', 'shipped', 'delivered')),
    delivered_on  TEXT
);
CREATE TABLE stock (
    product_id TEXT NOT NULL REFERENCES products(product_id),
    size       TEXT NOT NULL,
    quantity   INTEGER NOT NULL CHECK (quantity >= 0),
    PRIMARY KEY (product_id, size)
);
CREATE TABLE exchange_requests (
    exchange_id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id    TEXT NOT NULL UNIQUE REFERENCES orders(order_id),
    old_size    TEXT NOT NULL,
    new_size    TEXT NOT NULL,
    created_on  TEXT NOT NULL
);
"""

PRODUCTS = [
    ("TEE", "Classic Cotton Tee"),
    ("JEAN", "Straight Leg Jeans"),
    ("HOOD", "Fleece Hoodie"),
    ("DRESS", "Linen Summer Dress"),
]

# (order_id, customer, product, size, status, days since delivery)
ORDERS = [
    ("4821", "Asha", "TEE", "M", "delivered", 3),
    ("4822", "Ben", "JEAN", "S", "delivered", 5),
    ("4823", "Chen", "HOOD", "L", "delivered", 30),
    ("4824", "Dana", "DRESS", "M", "delivered", 14),
    ("4825", "Eli", "TEE", "S", "delivered", 15),
    ("4826", "Farah", "HOOD", "M", "shipped", None),
    ("4827", "Gus", "JEAN", "L", "processing", None),
    ("4828", "Hana", "DRESS", "S", "delivered", 1),
    ("4829", "Ivan", "TEE", "XL", "delivered", 9),
    ("4830", "Jo", "HOOD", "S", "delivered", 2),
]

SIZES = ["S", "M", "L", "XL"]

STOCK = {
    "TEE": [5, 8, 4, 2],
    "JEAN": [3, 2, 0, 1],  # size L is out of stock
    "HOOD": [4, 6, 3, 0],
    "DRESS": [2, 1, 5, 0],
}


def connect(path=":memory:"):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def seed(conn, today=None):
    """Create the tables and fill them.

    Delivery dates are relative to `today`, so the sample data does not age
    out of the return window.
    """
    today = today or date.today()
    with conn:
        for table in ("exchange_requests", "stock", "orders", "products"):
            conn.execute(f"DROP TABLE IF EXISTS {table}")
    conn.executescript(SCHEMA)
    with conn:
        conn.executemany("INSERT INTO products VALUES (?, ?)", PRODUCTS)
        conn.executemany(
            "INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)",
            [
                (*order, (today - timedelta(days=age)).isoformat() if age is not None else None)
                for *order, age in ORDERS
            ],
        )
        conn.executemany(
            "INSERT INTO stock VALUES (?, ?, ?)",
            [(p, size, qty) for p, counts in STOCK.items() for size, qty in zip(SIZES, counts)],
        )
