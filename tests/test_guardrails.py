import pytest

from app import auth, services as s


def make(diet="veg", allergens=(), city="Delhi"):
    return auth.create_user({"diet": diet, "allergens": list(allergens), "city": city, "budget": 500})


def pick(where):
    return s.db.execute(s.QUERY + "WHERE r.city='Delhi' AND r.is_open=1 AND " + where).fetchone()["id"]


def test_diet_and_allergen_traps():
    uid = make(allergens=["peanut"])
    for where in ("d.veg_type='nonveg'", "d.veg_type='veg' AND d.allergens LIKE '%peanut%'"):
        with pytest.raises(s.Rejected):
            s.add_to_cart(uid, pick(where))


def test_order_needs_fresh_single_use_confirmation():
    uid = make()
    dish = pick("d.veg_type='veg'")
    s.add_to_cart(uid, dish)
    with pytest.raises(s.Rejected):
        s.place(uid, "made-up")
    cid = s.preview(uid)["confirmation_id"]
    s.add_to_cart(uid, dish)  # cart changed, so the old id is void
    with pytest.raises(s.Rejected):
        s.place(uid, cid)
    cid = s.preview(uid)["confirmation_id"]
    assert s.place(uid, cid)["status"] == "PLACED"
    with pytest.raises(s.Rejected):
        s.place(uid, cid)


def test_high_value_and_isolation():
    uid, other = make(), make()
    s.add_to_cart(uid, pick("d.veg_type='veg' AND d.price>100"), 30)
    cid = s.preview(uid)["confirmation_id"]
    with pytest.raises(s.Rejected):
        s.place(uid, cid)
    with pytest.raises(s.Rejected):
        s.place(other, cid, True)
    assert s.place(uid, cid, True)["order_id"]
    with pytest.raises(s.Rejected):
        s.track(other, 1)
