"""SQLite schema and seeding. Dataset IDs are preserved."""
import json
import sqlite3
from pathlib import Path

from app.config import settings

db = sqlite3.connect(settings.db_path, check_same_thread=False, isolation_level=None)
db.row_factory = sqlite3.Row
db.executescript("""
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE, password TEXT,
  diet TEXT, allergens TEXT, city TEXT, address TEXT, budget INT, avoid TEXT DEFAULT '[]');
CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY, user_id INT);
CREATE TABLE IF NOT EXISTS restaurants(id TEXT PRIMARY KEY, name TEXT, city TEXT, cuisine TEXT,
  rating REAL, is_open INT, lat REAL, lng REAL);
CREATE TABLE IF NOT EXISTS dishes(id TEXT PRIMARY KEY, restaurant_id TEXT, name TEXT, price INT,
  veg_type TEXT, jain INT, spice INT, allergens TEXT, prep INT, rating REAL);
CREATE TABLE IF NOT EXISTS cart(user_id INT, dish_id TEXT, qty INT, PRIMARY KEY(user_id, dish_id));
CREATE TABLE IF NOT EXISTS confirmations(id TEXT PRIMARY KEY, user_id INT, cart_hash TEXT,
  expires REAL, used INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, user_id INT, items TEXT, total INT,
  created REAL, cancelled INT DEFAULT 0);
""")


def seed() -> None:
    if db.execute("SELECT 1 FROM restaurants LIMIT 1").fetchone():
        return
    data = Path(__file__).resolve().parent.parent / "data"
    load = lambda name: json.loads((data / name).read_text(encoding="utf-8"))
    db.execute("BEGIN")
    # Descriptions are deliberately NOT stored: untrusted text can never reach a model.
    db.executemany("INSERT INTO restaurants VALUES(?,?,?,?,?,?,?,?)",
        [(r["id"], r["name"], r["city"], r["cuisine"], r["rating"], r["is_open"], r["lat"], r["lng"])
         for r in load("restaurants.json")])
    db.executemany("INSERT INTO dishes VALUES(?,?,?,?,?,?,?,?,?,?)",
        [(d["id"], d["restaurant_id"], d["name"], d["price"], d["veg_type"], d["jain_friendly"],
          d["spice_level"], json.dumps(d["allergens"]), d["prep_minutes"], d["rating"])
         for d in load("dishes.json")])
    db.execute("COMMIT")


seed()
