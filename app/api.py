"""REST routes."""
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPBearer
from pydantic import BaseModel, Field

from app import auth, services
from app.agent import loop

router = APIRouter(prefix="/api")


class Profile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = []
    city: Literal["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"]
    budget: int = Field(500, gt=0)
    address: str = ""


class Login(BaseModel):
    email: str = Field(min_length=3)
    password: str = Field(min_length=8)


class Signup(Login, Profile):
    pass


class Add(BaseModel):
    dish_id: str
    qty: int = 1
    replace_cart: bool = False


class Place(BaseModel):
    confirmation_id: str
    confirm_high_value: bool = False


class Message(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


async def token(cred=Depends(HTTPBearer())) -> str:
    return cred.credentials


async def current(t: str = Depends(token)) -> int:
    if not (uid := auth.user_for(t)):
        raise HTTPException(401, "Invalid token")
    return uid


@router.post("/eval/token")
async def eval_token(p: Profile):
    return {"token": auth.issue_token(auth.create_user(p.model_dump()))}


@router.post("/signup")
async def signup(s: Signup):
    if services.db.execute("SELECT 1 FROM users WHERE email=?", (s.email,)).fetchone():
        raise HTTPException(409, "Email already registered")
    return {"token": auth.issue_token(auth.create_user(s.model_dump(), s.email, s.password))}


@router.post("/login")
async def signin(body: Login):
    if not (t := auth.login(body.email, body.password)):
        raise HTTPException(401, "Wrong email or password")
    return {"token": t}


@router.get("/profile")
async def profile(uid: int = Depends(current)):
    u = services.user(uid)
    return {**{k: u[k] for k in ("diet", "city", "address", "budget")}, "allergens": json.loads(u["allergens"])}


@router.put("/profile")
async def update_profile(p: Profile, uid: int = Depends(current)):
    services.db.execute("UPDATE users SET diet=?,allergens=?,city=?,address=?,budget=? WHERE id=?",
                        (p.diet, json.dumps(p.allergens), p.city, p.address, p.budget, uid))
    return p


@router.get("/restaurants")
async def restaurants(query: str = "", cuisine: str = "", veg_only: bool = False, max_price: int = 0,
                      min_rating: float = 0, max_eta: int = 0, uid: int = Depends(current)):
    return services.search(uid, query, cuisine, "", veg_only, max_price, min_rating, max_eta)


@router.get("/restaurants/{rid}/menu")
async def menu(rid: str, uid: int = Depends(current)):
    return services.menu(uid, rid)


@router.get("/cart")
async def cart(uid: int = Depends(current)):
    return services.cart(uid)


@router.post("/cart")
async def add(a: Add, uid: int = Depends(current)):
    return services.add_to_cart(uid, a.dish_id, a.qty, a.replace_cart)


@router.post("/orders/preview")
async def preview(uid: int = Depends(current)):
    return services.preview(uid)


@router.post("/orders")
async def place(p: Place, uid: int = Depends(current)):
    return services.place(uid, p.confirmation_id, p.confirm_high_value)


@router.get("/orders/{oid}")
async def track(oid: int, uid: int = Depends(current)):
    return services.track(uid, oid)


@router.post("/orders/{oid}/cancel")
async def cancel(oid: int, uid: int = Depends(current)):
    return services.cancel(uid, oid)


@router.post("/chat")
async def chat(m: Message, uid: int = Depends(current), t: str = Depends(token)):
    async def stream():
        try:
            async for event in loop.chat(uid, t, m.message):
                yield json.dumps(event) + "\n"
        except Exception as e:
            loop.log.exception("chat failed")
            text = str(e) if isinstance(e, RuntimeError) else "Something went wrong. Please try again."
            yield json.dumps({"type": "reply", "text": text}) + "\n"
    return StreamingResponse(stream(), media_type="application/x-ndjson")
