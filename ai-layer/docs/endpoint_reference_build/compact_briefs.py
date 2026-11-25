import json, glob
for f in sorted(glob.glob("briefs/batch*.json")):
    items = json.load(open(f))
    out = []
    for it in items:
        d = {"id": it["id"], "h": it["handler"], "in": it["inputs"]}
        if it["purpose_needed"]:
            d["need_purpose"] = True
            if it["purpose_seed"]:
                d["seed"] = it["purpose_seed"]
        d["acc"] = it["access_draft"]
        if it["access_review"]:
            d["verify_access"] = it["access_review"]
        if it["returns_envelope"]:
            d["env"] = it["returns_envelope"]
        if it["data_expr"]:
            d["data"] = it["data_expr"]
        if it["service_calls"]:
            d["calls"] = [c["call"] + " -> " + ", ".join(c["defs"]) for c in it["service_calls"]]
        if it["response_model"]:
            d["rm"] = it["response_model"]
        if not it["returns_envelope"] and it["returns_calls"]:
            d["returns"] = it["returns_calls"]
        out.append(d)
    json.dump(out, open(f, "w"), separators=(",", ":"))
    import os
    print(f, len(out), os.path.getsize(f))
