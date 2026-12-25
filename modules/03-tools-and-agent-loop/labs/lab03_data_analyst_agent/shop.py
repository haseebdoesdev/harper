"""Builds the demo database: a small shop with one quarter of orders. Provided, no need to edit."""

import random
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, country TEXT);
CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price_cents INTEGER);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY, customer_id INTEGER, product_id INTEGER,
    quantity INTEGER, status TEXT, ordered_on TEXT
);
"""
PRODUCTS = [
    ("Desk lamp", "lighting", 4_500),
    ("Floor lamp", "lighting", 12_000),
    ("Oak desk", "furniture", 45_000),
    ("Chair", "furniture", 18_000),
    ("Notebook", "stationery", 600),
]


def build_shop(path: str | Path) -> Path:
    """Create the database at `path`. The same data every time."""
    rng = random.Random(7)
    path = Path(path)
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    countries = ["DE", "FR", "US"]
    db.executemany(
        "INSERT INTO customers VALUES (?, ?, ?)",
        [(i, f"Customer {i}", rng.choice(countries)) for i in range(1, 41)],
    )
    db.executemany(
        "INSERT INTO products VALUES (?, ?, ?, ?)", [(i, *p) for i, p in enumerate(PRODUCTS, 1)]
    )
    orders = [
        (
            i,
            rng.randint(1, 40),
            rng.randint(1, len(PRODUCTS)),
            rng.randint(1, 4),
            rng.choices(["shipped", "returned", "cancelled"], [8, 1, 1])[0],
            f"2026-{rng.randint(7, 9):02}-{rng.randint(1, 28):02}",
        )
        for i in range(1, 301)
    ]
    db.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)", orders)
    db.commit()
    db.close()
    return path
