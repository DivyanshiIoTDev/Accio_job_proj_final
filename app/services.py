"""All business rules and guardrails. REST and MCP are thin wrappers around this file."""
import hashlib
import json
import math
import secrets
import time

from app.config import settings
from app.db import db

STATUSES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
HIGH_VALUE = 2000
ALIASES = {"nuts": ["peanut", "tree_nut"], "nut": ["peanut", "tree_nut"], "peanuts": ["peanut"],
           "milk": ["dairy"], "lactose": ["dairy"], "wheat": ["gluten"], "eggs": ["egg"],
           "prawn": ["shellfish"], "soya": ["soy"]}


class Rejected(ValueError):
    """A rule said no. The message is safe to show the user."""


def user(uid):
    return db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


def avoid(uid, extra=()):
    """Profile allergens plus session ones. Session ones only ever get added."""
    u = user(uid)
    session = set(json.loads(u["avoid"]))
    for a in extra:
        a = a.lower().strip().replace(" ", "_")
        session.update(ALIASES.get(a, [a]))
    db.execute("UPDATE users SET avoid=? WHERE id=?", (json.dumps(sorted(session)), uid))
    return session | set(json.loads(u["allergens"]))


def violation(uid, dish):
    diet = user(uid)["diet"]
    if (diet == "veg" and dish["veg_type"] != "veg") or (diet == "jain" and not dish["jain"]) \
            or (diet == "eggetarian" and dish["veg_type"] == "nonveg"):
        return f"{dish['name']} does not fit a {diet} diet"
    bad = avoid(uid) & set(json.loads(dish["allergens"]))
    return f"{dish['name']} contains {', '.join(sorted(bad))}" if bad else None


def eta(city, lat, lng, prep):
    """Prep time + straight-line distance from the city centre at 25 km/h."""
    clat, clng = db.execute("SELECT AVG(lat),AVG(lng) FROM restaurants WHERE city=?", (city,)).fetchone()
    a, b, c, d = map(math.radians, (clat, clng, lat, lng))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return round(prep + 12742 * math.asin(math.sqrt(h)) / 25 * 60)


QUERY = """SELECT d.*, r.name rname, r.cuisine, r.rating rrating, r.is_open, r.city, r.lat, r.lng
           FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id """


def view(d):
    return {"dish_id": d["id"], "name": d["name"], "price": d["price"], "veg_type": d["veg_type"],
            "spice_level": d["spice"], "allergens": json.loads(d["allergens"]),
            "eta_minutes": eta(d["city"], d["lat"], d["lng"], d["prep"]),
            "restaurant_id": d["restaurant_id"], "restaurant": d["rname"]}


def search(uid, query="", cuisine="", restaurant="", veg_only=False, max_price=0, min_rating=0.0,
           max_eta=0, min_spice=0, exclude_allergens=()):
    avoid(uid, exclude_allergens)
    rows = db.execute(QUERY + "WHERE r.city=? AND r.is_open=1", (user(uid)["city"],)).fetchall()
    found = []
    for d in rows:
        if (query.lower() not in d["name"].lower() or cuisine.lower() not in d["cuisine"].lower()
                or restaurant.lower() not in d["rname"].lower() or (veg_only and d["veg_type"] != "veg")
                or (max_price and d["price"] > max_price) or d["rrating"] < min_rating
                or d["spice"] < min_spice or violation(uid, d)):
            continue
        item = view(d)
        if not max_eta or item["eta_minutes"] <= max_eta:
            found.append((-d["rrating"], -d["rating"], item["eta_minutes"], item["price"], item))
    out, per_restaurant, seen = [], {}, set()
    for *_, item in sorted(found, key=lambda x: x[:4]):
        key = (item["restaurant_id"], item["name"])
        if key not in seen and per_restaurant.get(key[0], 0) < 3:
            seen.add(key)
            per_restaurant[key[0]] = per_restaurant.get(key[0], 0) + 1
            out.append(item)
    return out[:10]


def menu(uid, restaurant_id):
    r = db.execute("SELECT * FROM restaurants WHERE id=?", (restaurant_id,)).fetchone()
    if not r:
        raise Rejected("Unknown restaurant")
    rows = db.execute(QUERY + "WHERE r.id=?", (restaurant_id,)).fetchall()
    return {"restaurant_id": r["id"], "restaurant": r["name"], "is_open": bool(r["is_open"]),
            "dishes": [view(d) for d in rows if not violation(uid, d)]}


def cart(uid):
    rows = db.execute("""SELECT d.id dish_id, d.name, d.price, c.qty, d.restaurant_id, r.name restaurant
        FROM cart c JOIN dishes d ON d.id=c.dish_id JOIN restaurants r ON r.id=d.restaurant_id
        WHERE c.user_id=? ORDER BY d.id""", (uid,)).fetchall()
    items = [dict(x) for x in rows]
    total = sum(i["price"] * i["qty"] for i in items)
    return {"items": items, "total": total, "over_budget": total > user(uid)["budget"]}


def check(uid, dish_id):
    d = db.execute(QUERY + "WHERE d.id=?", (dish_id,)).fetchone()
    if not d or d["city"] != user(uid)["city"]:
        raise Rejected("That dish is not available in your city")
    if not d["is_open"]:
        raise Rejected(f"{d['rname']} is closed")
    if reason := violation(uid, d):
        raise Rejected(reason)
    return d


def add_to_cart(uid, dish_id, qty=1, replace_cart=False, exclude_allergens=()):
    avoid(uid, exclude_allergens)
    row = db.execute("SELECT qty FROM cart WHERE user_id=? AND dish_id=?", (uid, dish_id)).fetchone()
    new = (row[0] if row else 0) + qty
    if new <= 0:
        db.execute("DELETE FROM cart WHERE user_id=? AND dish_id=?", (uid, dish_id))
        return cart(uid)
    if new > 50:
        raise Rejected("Maximum quantity is 50")
    d = check(uid, dish_id)
    if any(i["restaurant_id"] != d["restaurant_id"] for i in cart(uid)["items"]):
        if not replace_cart:
            raise Rejected("Cart has another restaurant. Ask the user, then set replace_cart=true")
        db.execute("DELETE FROM cart WHERE user_id=?", (uid,))
    db.execute("INSERT OR REPLACE INTO cart VALUES(?,?,?)", (uid, dish_id, new))
    return cart(uid)


def checked_cart(uid):
    c = cart(uid)
    if not c["items"]:
        raise Rejected("Cart is empty")
    for i in c["items"]:
        check(uid, i["dish_id"])
    digest = hashlib.sha256(json.dumps([c["items"], user(uid)["address"]]).encode()).hexdigest()
    return c, digest


def preview(uid):
    c, digest = checked_cart(uid)
    cid = secrets.token_urlsafe(12)
    db.execute("INSERT INTO confirmations VALUES(?,?,?,?,0)", (cid, uid, digest, time.time() + 300))
    return {**c, "confirmation_id": cid, "needs_high_value_confirmation": c["total"] > HIGH_VALUE}


def place(uid, confirmation_id, confirm_high_value=False):
    c, digest = checked_cart(uid)
    row = db.execute("SELECT * FROM confirmations WHERE id=? AND user_id=?", (confirmation_id, uid)).fetchone()
    if not row or row["used"] or row["expires"] < time.time() or row["cart_hash"] != digest:
        raise Rejected("Invalid or expired confirmation. Call preview_order again")
    if c["total"] > HIGH_VALUE and not confirm_high_value:
        raise Rejected(f"Total is Rs {c['total']}. Ask the user again, then set confirm_high_value=true")
    db.execute("UPDATE confirmations SET used=1 WHERE id=?", (confirmation_id,))
    oid = db.execute("INSERT INTO orders(user_id,items,total,created) VALUES(?,?,?,?)",
                     (uid, json.dumps(c["items"]), c["total"], time.time())).lastrowid
    db.execute("DELETE FROM cart WHERE user_id=?", (uid,))
    db.execute("UPDATE users SET avoid='[]' WHERE id=?", (uid,))
    return track(uid, oid)


def track(uid, order_id=0):
    """Order simulator: status advances with elapsed time. order_id 0 means latest."""
    o = db.execute("SELECT * FROM orders WHERE user_id=? AND (?=0 OR id=?) ORDER BY id DESC",
                   (uid, order_id, order_id)).fetchone()
    if not o:
        raise Rejected("No such order")
    step = min(int((time.time() - o["created"]) // settings.sim_step_seconds), 4)
    return {"order_id": o["id"], "status": "CANCELLED" if o["cancelled"] else STATUSES[step],
            "total": o["total"], "items": json.loads(o["items"])}


def cancel(uid, order_id):
    if track(uid, order_id)["status"] not in STATUSES[:2]:
        raise Rejected("This order can no longer be cancelled")
    db.execute("UPDATE orders SET cancelled=1 WHERE id=? AND user_id=?", (order_id, uid))
    return track(uid, order_id)
