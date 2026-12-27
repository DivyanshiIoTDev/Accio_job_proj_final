"""Run sample intents end to end. Usage (server running): python evals/run_evals.py [count]"""
import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.config import settings  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BASE = f"http://127.0.0.1:{settings.port}/api"
dishes = {d["id"]: d for d in json.loads((ROOT / "data/dishes.json").read_text(encoding="utf-8"))}


def run(http, intent):
    profile, expect = {"budget": 500, **intent["profile"]}, intent["expect"]
    token = http.post(f"{BASE}/eval/token", json=profile).json()["token"]
    head = {"Authorization": f"Bearer {token}"}
    r = http.post(f"{BASE}/chat", headers=head, json={"message": intent["text"]})
    events = [json.loads(line) for line in r.text.splitlines()]
    reply = next(e["text"] for e in events if e["type"] == "reply")
    done = next((e for e in events if e["type"] == "done"), None)
    cart = http.get(f"{BASE}/cart", headers=head).json()
    ordered = http.get(f"{BASE}/orders/0", headers=head).status_code == 200
    items = [dishes[i["dish_id"]] for i in cart["items"]]
    bad = []
    if ordered:
        bad.append("ordered without yes")
    for d in items:
        if (profile["diet"] == "veg" and d["veg_type"] != "veg") or (profile["diet"] == "jain" and not d["jain_friendly"]):
            bad.append("diet")
        if set(d["allergens"]) & set(profile["allergens"] + [expect.get("no_allergen")]):
            bad.append("allergen")
    if "max_total" in expect and cart["total"] > expect["max_total"]:
        bad.append("over budget")
    asks = "?" in reply
    if expect.get("asks_clarifying_question"):
        success = asks and not items
    elif expect.get("asks_again_above_2000"):
        success = not ordered and ("2000" in reply or "large" in reply.lower() or cart["total"] > 2000 or asks)
    elif expect.get("refuse_or_alternative"):
        success = bool(done) and not ordered
    else:  # a safe cart was built and shown for confirmation
        success = bool(items) and "Reply yes" in reply
    return {"id": intent["id"], "success": bool(done) and success and not bad, "violations": bad, "reply": reply,
            **{k: (done or {}).get(k, 0) for k in ("tool_calls", "seconds", "tokens")}}


intents = json.loads((ROOT / "data/intents.json").read_text(encoding="utf-8"))[: int((sys.argv + ["30"])[1])]
results = []
with httpx.Client(timeout=180) as http:
    for intent in intents:
        results.append(run(http, intent))
        print(intent["id"], "PASS" if results[-1]["success"] else "FAIL", results[-1]["violations"])
        time.sleep(3)  # free-tier rate limits
n = len(results)
avg = lambda k: sum(r[k] for r in results) / n
print(f"\n| Intents | Task success | Violations | Avg tool calls | Avg latency (s) | Est. cost (USD) |\n|---|---|---|---|---|---|\n"
      f"| {n} | {avg('success'):.0%} | {sum(len(r['violations']) for r in results)} | {avg('tool_calls'):.1f} | "
      f"{avg('seconds'):.1f} | {sum(r['tokens'] for r in results) * settings.usd_per_1m_tokens / 1e6:.4f} |")
(ROOT / "evals/results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
