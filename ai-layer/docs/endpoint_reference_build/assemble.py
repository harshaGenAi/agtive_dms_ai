"""Merge everything into final.json for the Word build."""
import ast, collections, glob, json, os, re, datetime
import extract_routes as X
import inputs_models as IM

D = json.load(open("rows_full.json"))
rows = D["rows"]
OLD = json.load(open("olddoc.json"))
TJ = json.load(open("tools_join.json"))
UIH = json.load(open("ui_hits.json")) if os.path.exists("ui_hits.json") else {}
MENUS = json.load(open("menus_all.json")) if os.path.exists("menus_all.json") else []
RAW = {(r["file"], r["line"]): r for r in json.load(open("routes_raw.json"))}

# ---- agent outputs -------------------------------------------------------------------------
AG = {}
batches_found = []
for f in sorted(glob.glob("out/batch*.json")):
    try:
        j = json.load(open(f, encoding="utf8"))
    except Exception as e:
        print("BAD JSON", f, e)
        continue
    batches_found.append(os.path.basename(f))
    shapes = j.get("shapes", {})
    for rid, v in j.get("rows", {}).items():
        o = v.get("o", "")
        for _ in range(3):
            o = re.sub(r"@([A-Za-z0-9_]+)", lambda m: shapes.get(m.group(1), m.group(0)), o)
        v = dict(v)
        v["o"] = o
        AG[rid] = v
print("agent batches:", batches_found, "rows:", len(AG))

# ---- access re-verification corrections ---------------------------------------------------------
ACCFIX, ACCOK = {}, set()
for f in sorted(glob.glob("acc_out/acc*.json")):
    try:
        j = json.load(open(f, encoding="utf8"))
    except Exception as e:
        print("BAD ACC JSON", f, e)
        continue
    ACCFIX.update(j.get("fix", {}))
    ACCOK.update(j.get("ok", []))
print("access fixes:", len(ACCFIX), "confirmed ok:", len(ACCOK))

# ---- tool coverage -------------------------------------------------------------------------
tool_by_name = {t["name"]: t for t in TJ["tools"] if "name" in t}
UTN = {"PARTNER": "Partner", "DEALER": "Dealer", "SUB_DEALER": "Sub-Dealer", "RETAILER": "Retailer", "FARMER": "Farmer", "INFLUENCER": "Influencer", "FPO": "FPO"}


def tools_text(rid):
    names = TJ["join"].get(rid)
    if not names:
        return None
    by = collections.OrderedDict()
    unbound = []
    for n in names:
        t = tool_by_name[n]
        if not t.get("bound"):
            unbound.append(n)
            continue
        gate = ""
        if t["roles"]:
            gate = " [roles: " + ", ".join(t["roles"]) + "]"
        elif t["module"]:
            gate = " [menu " + t["module"] + "]"
        by.setdefault(UTN[t["user_type"]], []).append(n + gate)
    lines = []
    for ut, ns in by.items():
        lines.append(ut + ": " + "; ".join(ns))
    ub = ""
    if unbound:
        ub = "Built, not bound: " + ", ".join(unbound) + " (needs a confirmation step before it can be offered)"
    return lines, ub


def reason_for(row, ag):
    m = row["method"]
    p = row["path"].lower()
    acc = (row["access_text"] or "").lower()
    an = ((ag or {}).get("an") or "").lower() + " " + ((ag or {}).get("af") or "").lower()
    if m != "GET":
        return "No. Write action: the chat service only sends GET requests."
    if any(k in p for k in ("export", "download", "/template", "/pdf", "/qr-image", "/file", "/view")) or "file" in (ag or {}).get("o", "")[:12].lower():
        return "No. File or export: not useful as chat data."
    if "any id works" in an or "no ownership" in an:
        return "No. Not safe to expose: the backend does not check that the id belongs to the caller."
    if "super admin" in acc and "partner" not in acc and "dealer" not in acc and "org types" not in acc:
        return "No. Admin or platform only."
    if "org types: platform" in acc:
        return "No. Admin or platform only."
    if row["service"] in ("loyalty", "qr"):
        return "No. Loyalty and QR services use their own authentication that the chat service does not support yet."
    return "No. Not built yet (read route, no tool written)."


def humanize(name):
    s = re.sub(r"_+", " ", name or "").strip()
    return (s[:1].upper() + s[1:] + ".") if s else "(no description in the code)"


# ---- group ordering from old doc ------------------------------------------------------------
old_groups = collections.OrderedDict()
for o in OLD["rows"]:
    old_groups.setdefault(o["module_n"], collections.OrderedDict()).setdefault(o["group"], len(old_groups.get(o["module_n"], {})))
file_group = collections.defaultdict(collections.Counter)
for r in rows:
    if r.get("old_group"):
        file_group[r["file"]][(r["module_n"], r["old_group"])] += 1
for r in rows:
    g = r.get("old_group")
    if not g:
        c = file_group.get(r["file"])
        cand = [(k, v) for k, v in (c or {}).items() if k[0] == r["module_n"]]
        g = max(cand, key=lambda kv: kv[1])[0][1] if cand else "Other routes"
    r["group"] = g
    og = old_groups.setdefault(r["module_n"], collections.OrderedDict())
    if g not in og:
        og[g] = len(og)
MRANK = {"GET": 0, "POST": 1, "PUT": 2, "PATCH": 3, "DELETE": 4, "HEAD": 5, "OPTIONS": 6}
MODNAMES = {m["n"]: m["title"] for m in OLD["modules"]}
MODNAMES[30] = "System (health and root)"
MODDESC = {m["n"]: m["desc"] for m in OLD["modules"]}
MODDESC[30] = "Service health checks and root paths served by each application."


def skey(r):
    return (r["module_n"], old_groups[r["module_n"]][r["group"]], re.sub(r"\{[^}]*\}", "~", r["path"]).lower(), MRANK.get(r["method"], 9))


rows.sort(key=skey)
cnt = collections.Counter()


def fmt_input(x, models):
    parts = [x["type"] or ""]
    parts.append("required" if x["required"] else "optional")
    if x.get("default") not in (None, "None", ""):
        parts.append("default " + str(x["default"]))
    if x.get("constraints"):
        parts.append(x["constraints"])
    line = f"{x['name']} ({', '.join(p for p in parts if p)})"
    if x.get("desc"):
        line += " - " + x["desc"]
    return line


def model_lines(models, key, indent, seen, depth=0):
    out = []
    for f in models.get(key, []):
        parts = [f["type"], "required" if f["required"] else "optional"]
        if f.get("default") not in (None, "None"):
            parts.append("default " + str(f["default"]))
        if f.get("constraints"):
            parts.append(f["constraints"])
        nm = f.get("alias") or f["name"]
        s = indent + nm + " (" + ", ".join(parts) + ")"
        if f.get("desc"):
            s += " - " + f["desc"]
        out.append(s)
        nk = f.get("nested")
        if nk and nk not in seen and depth < 2:
            out += model_lines(models, nk, indent + "   ", seen | {nk}, depth + 1)
    return out


def inputs_lines(row, models):
    lines = []
    groups = collections.OrderedDict()
    for x in row["inputs"]:
        w = x["where"]
        if w == "body" and x.get("model"):
            lines.append("Body (" + x["model"].split("::")[-1] + "), JSON object:")
            ml = model_lines(models, x["model"], "   ", {x["model"]})
            lines += ml if ml else ["   (fields not found in code)"]
            continue
        groups.setdefault(w, []).append(x)
    label = {"path": "Path", "query": "Query", "header": "Header", "cookie": "Cookie", "form": "Form", "file": "File upload", "body": "Body (JSON, untyped)"}
    out = []
    for w in ("path", "query", "header", "cookie", "form", "file", "body"):
        for x in groups.get(w, []):
            out.append(label[w] + ": " + fmt_input(x, models))
    return out + lines if out or lines else ["None"]


def tier_a_output(row, models):
    ch = row.get("chain") or {}
    why = row.get("tier_why")
    if why == "message_only":
        return "Standard response {code, status, message}; data is empty (message only).", "exact"
    if why == "dict_literal":
        keys = ch.get("direct_keys") or []
        env = ch.get("envelope")
        extra = " plus top-level total" if env == "paginated_response" else ""
        return "Standard response {code, status, message, data}" + extra + ". data object keys: " + ", ".join(map(str, keys)) + " (values built in the handler).", "exact"
    if why == "response_model":
        rm = row.get("response_model")
        base = re.sub(r"^(List|list)\[(.*)\]$", r"\2", rm or "").strip()
        full = X.ROOT + "/" + row["file"]
        r = IM.find_class(full, base) if re.match(r"^[A-Z]\w+$", base) else None
        if r:
            fs = IM.class_fields(r[0], r[1])
            body = ", ".join(f"{f['name']}:{f['type']}" for f in fs)
            kind = "list of " if rm.lower().startswith("list") else ""
            return f"Response model {rm}: {kind}{{{body}}}", "exact"
        return f"Response model {rm}.", "exact"
    if why == "file_or_raw":
        ret = ", ".join(row.get("returns") or []) or "raw response"
        return f"Not the standard JSON envelope: returns {ret} (file download or raw response).", "exact"
    return "(see code)", "unclear"


INPUT_PATCH = {"GET /api/v1/brand-requests": [("Pending | Approved | Rejected", "Pending Review | Approved | Rejected | Expired (the stored value is Pending Review; sending Pending matches nothing)")]}
final = []
for r in rows:
    r["seq"] = cnt[r["module_n"]] = cnt[r["module_n"]] + 1
    ag = AG.get(r["id"])
    # outputs
    if r["tier"] == "A":
        o, c = tier_a_output(r, D["models"])
    elif ag:
        o, c = ag["o"], ag.get("c", "partial")
    else:
        o, c = "PENDING: output not traced.", "unclear"
    # purpose
    p = r.get("old_desc") or (ag or {}).get("p") or r.get("summary") or r.get("doc") or humanize(r.get("func"))
    # access
    acc = r["access_text"]
    if ag and ag.get("af"):
        acc = ag["af"]
    note = (ag or {}).get("an")
    verified = False
    fx = ACCFIX.get(r["id"])
    if fx:
        acc = fx.get("access") or acc
        note = fx.get("note") if "note" in fx else note
        verified = True
    elif r["id"] in ACCOK:
        verified = True
    ui = UIH.get(r["id"])
    # tools
    tt = tools_text(r["id"])
    if tt:
        lines, ub = tt
        tools_lines = (["Yes"] if lines else []) + lines + ([ub] if ub else [])
        tag = "Yes" if lines else "Built, not bound"
        if not lines:
            tools_lines = [ub]
    else:
        tools_lines = [reason_for(r, ag)]
        tag = "No"
    final.append({
        "id": r["id"], "n": f"{r['module_n']}.{r['seq']}", "module_n": r["module_n"], "module": MODNAMES[r["module_n"]], "group": r["group"],
        "method": r["method"], "path": r["path"], "service": r["service"], "new": not r["old"],
        "purpose": p, "access": acc, "access_note": note, "ui": ui, "inputs": [(lambda l, pt=INPUT_PATCH.get(r["id"], []): __import__("functools").reduce(lambda s, op: s.replace(op[0], op[1]), pt, l))(l) for l in inputs_lines(r, D["models"])],
        "outputs": o, "confidence": c, "tools": tools_lines, "tag": tag, "file": r["file"], "line": r["line"],
        "status_code": r.get("status_code"), "review": bool(r["access_review"]) and not (ag and ag.get("af")) and not verified,
    })

# ---- sections: modules/groups --------------------------------------------------------------
modules = []
for n in sorted({f["module_n"] for f in final}):
    fs = [f for f in final if f["module_n"] == n]
    groups = collections.OrderedDict()
    for f in fs:
        groups.setdefault(f["group"], []).append(f)
    modules.append({"n": n, "title": MODNAMES[n], "desc": MODDESC.get(n, ""), "count": len(fs), "groups": [{"name": g, "rows": v} for g, v in groups.items()]})

# ---- summaries -------------------------------------------------------------------------------
summary = []
for m in modules:
    fs = [f for g in m["groups"] for f in g["rows"]]
    mc = collections.Counter(f["method"] for f in fs)
    tc = collections.Counter(f["tag"] for f in fs)
    summary.append({"n": m["n"], "title": m["title"], "total": len(fs), "GET": mc["GET"], "POST": mc["POST"], "PUT": mc["PUT"], "PATCH": mc["PATCH"], "DELETE": mc["DELETE"],
                    "other": len(fs) - sum(mc[k] for k in ("GET", "POST", "PUT", "PATCH", "DELETE")), "yes": tc["Yes"], "unbound": tc["Built, not bound"], "no": tc["No"],
                    "new": sum(1 for f in fs if f["new"])})

orph = [r for r in json.load(open("routes_raw.json")) if not r["mounts"]]
final_meta = {
    "snapshot": datetime.date.today().isoformat(), "rows": len(final), "decorators": len(json.load(open("routes_raw.json"))),
    "orphans": [{"file": o["file"], "line": o["line"], "methods": o["methods"], "path": o["dec_path"]} for o in orph],
    "removed": D["removed"], "menus": MENUS, "tool_mismatch": TJ["mismatch"], "tools": [t for t in TJ["tools"] if "name" in t],
    "confidence": collections.Counter(f["confidence"] for f in final), "review_rows": sum(1 for f in final if f["review"]),
}
json.dump({"meta": final_meta, "modules": modules, "summary": summary}, open("final.json", "w"), default=list)
print("final rows", len(final), "| pending outputs:", sum(1 for f in final if f["outputs"].startswith("PENDING")), "| confidence:", dict(final_meta["confidence"]))
print("tags:", collections.Counter(f["tag"] for f in final))


# ---- appendix D: effect of the live menus on tool exposure -------------------------------------
eff = []
tb = [t for t in TJ["tools"] if t.get("bound")]
for a in MENUS:
    org = a["me_org_type"]
    role = (a["me_role"] or "").lower()
    mods = {x["module_id"] for x in a["menu"] if x["view"]}
    mine = [t for t in tb if t["user_type"] == org]
    offered = [t for t in mine if not (t["module"] and t["module"] not in mods) and not (t["roles"] and role not in [x.lower() for x in t["roles"]])]
    hid = collections.Counter(t["module"] for t in mine if t["module"] and t["module"] not in mods)
    eff.append({"label": a["label"], "role": a["me_role"], "role_id": a.get("me_role_id"), "org": org, "tools_for_type": len(mine), "offered": len(offered),
                "hidden": dict(hid), "view_modules": [x["module_id"] + " " + str(x["name"]) for x in a["menu"] if x["view"]]})
J = json.load(open("final.json"))
J["meta"]["menu_effect"] = eff
json.dump(J, open("final.json", "w"), default=list)
print("menu effect rows", len(eff))
