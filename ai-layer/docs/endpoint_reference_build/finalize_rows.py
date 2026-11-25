import json
D = json.load(open("rows_full.json"))
for r in D["rows"]:
    r["id"] = r["method"] + " " + r["path"] + ("" if r["service"] == "core" else " [" + r["service"] + "]")
for r in D["rows"]:
    ch = r.get("chain") or {}
    if r["tier"] == "B" and ch.get("envelope") and ch.get("data_expr") is None:
        r["tier"], r["tier_why"] = "A", "message_only"
json.dump(D, open("rows_full.json", "w"), default=list)
print("tiers", __import__("collections").Counter(r["tier"] for r in D["rows"]))
