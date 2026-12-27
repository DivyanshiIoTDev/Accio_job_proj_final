"""Passwords are salted scrypt hashes; only token hashes are stored."""
import hashlib
import hmac
import json
import secrets

from app.db import db

sha = lambda s: hashlib.sha256(s.encode()).hexdigest()


def hash_password(password: str, salt: str = "") -> str:
    salt = salt or secrets.token_hex(16)
    key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return f"{salt}:{key.hex()}"


def issue_token(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    db.execute("INSERT INTO tokens VALUES(?,?)", (sha(token), user_id))
    return token


def user_for(token: str) -> int | None:
    row = db.execute("SELECT user_id FROM tokens WHERE hash=?", (sha(token),)).fetchone()
    return row[0] if row else None


def create_user(profile: dict, email: str | None = None, password: str | None = None) -> int:
    return db.execute(
        "INSERT INTO users(email,password,diet,allergens,city,address,budget) VALUES(?,?,?,?,?,?,?)",
        (email, hash_password(password) if password else None, profile["diet"],
         json.dumps(profile["allergens"]), profile["city"], profile.get("address", ""),
         profile["budget"])).lastrowid


def login(email: str, password: str) -> str | None:
    row = db.execute("SELECT id,password FROM users WHERE email=?", (email,)).fetchone()
    if row and hmac.compare_digest(row["password"], hash_password(password, row["password"].split(":")[0])):
        return issue_token(row["id"])
    return None
