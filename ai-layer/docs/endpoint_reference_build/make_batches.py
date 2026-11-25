import json, collections, os, re
D = json.load(open("rows_full.json"))
rows = D["rows"]
for i, r in enumerate(rows):
    r["id"] = f"{r['method']} {r['path']}" + ("" if r["service"] == "core" else f" [{r['service']}]")
# message-only envelope responses are script-only
n = 0
for r in rows:
    ch = r.get("chain") or {}
    if r["tier"] == "B" and ch.get("envelope") and ch.get("data_expr") is None:
        r["tier"], r["tier_why"] = "A", "message_only"; n += 1
print("message-only promoted:", n)
json.dump(D, open("rows_full.json", "w"), default=list)

B = [r for r in rows if r["tier"] == "B"]
print("tier B:", len(B))
groups = [
    [2], [20], [10, 8, 9],
    [15, 28, 27, 26, 30, 29, 23],
    [6, 5, 3],
    [11, 12],
    [4, 7, 1, 22],
    [13, 14, 16, 24],
    [17, 18, 19, 21, 25],
]
os.makedirs("briefs", exist_ok=True); os.makedirs("out", exist_ok=True)
assigned = set()
for gi, mods in enumerate(groups, 1):
    items = []
    for r in B:
        if r["module_n"] in mods:
            assigned.add(r["id"])
            ins = []
            for x in r["inputs"]:
                if x["where"] == "body" and x.get("model"):
                    ins.append("body:" + x["model"].split("::")[-1])
                else:
                    ins.append(f"{x['where']}:{x['name']}")
            ch = r["chain"]
            items.append({
                "id": r["id"], "module": r["module"], "group": r.get("old_group"),
                "handler": f"{r['file']}:{r['line']} {r['func']}",
                "purpose_seed": r.get("old_desc") or r.get("summary") or r.get("doc") or None,
                "purpose_needed": not (r.get("old_desc") or r.get("summary")),
                "inputs": ins,
                "access_draft": r["access_text"], "access_review": r["access_review"],
                "returns_envelope": ch.get("envelope"), "data_expr": ch.get("data_expr"),
                "service_calls": [{"call": c["call"], "defs": c["defs"]} for c in ch.get("calls", [])],
                "response_model": r.get("response_model"), "returns_calls": r.get("returns"),
            })
    json.dump(items, open(f"briefs/batch{gi}.json", "w"), indent=0)
    print("batch", gi, mods, len(items))
missing = [r["id"] for r in B if r["id"] not in assigned]
print("tier B rows not in any batch:", len(missing), missing[:5])
