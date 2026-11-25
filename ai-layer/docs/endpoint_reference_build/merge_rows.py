import json, re, collections
R = json.load(open("routes_raw.json")); OLD = json.load(open("olddoc.json"))
def norm(p):
    p = re.sub(r"{[^}/]+}", "{}", p); p = re.sub(r"/+", "/", p); return p.rstrip("/") or "/"
def join(a, b):
    s = "/".join(x.strip("/") for x in (a, b) if x and x.strip("/")); return "/" + s
def grp(entry):
    return "loyalty" if "loyalty_service" in entry else ("qr" if "qr_services" in entry else "core")
rows = {}
orphans = []
for r in R:
    if not r["mounts"]: orphans.append(r); continue
    for m in r["mounts"]:
        for meth in r["methods"]:
            full = join(m["prefix"], r["dec_path"]); g = grp(m["entry"])
            key = (g, meth, norm(full))
            row = rows.setdefault(key, {"service": g, "method": meth, "path": full if full == "/" else full.rstrip("/"), "defs": [], "entries": set(), "mount_deps": set()})
            if (r["file"], r["line"]) not in [(d["file"], d["line"]) for d in row["defs"]]:
                row["defs"].append(r)
            row["entries"].add(m["entry"])
            if m.get("mount_deps"): row["mount_deps"].add(m["mount_deps"])
oldmap = {tuple(o["key"]): o for o in OLD["rows"]}
file_mod = collections.defaultdict(collections.Counter)
for key, row in rows.items():
    o = oldmap.get((key[1], key[2]))
    if o and key[0] == "core":
        for d in row["defs"]: file_mod[d["file"]][o["module_n"]] += 1
for key, row in rows.items():
    o = oldmap.get((key[1], key[2]))
    row["old"] = bool(o)
    if o: row["old_group"] = o["group"]; row["old_desc"] = o["desc"]; row["module_n"] = o["module_n"]; row["module"] = o["module"]
    if key[0] == "loyalty": row["module_n"], row["module"] = 10, "Loyalty"
    elif key[0] == "qr" and not o: row["module_n"], row["module"] = 15, "QR Codes"
    if "module_n" not in row:
        f = row["defs"][0]["file"]
        c = file_mod.get(f)
        if c: n = c.most_common(1)[0][0]; row["module_n"] = n; row["module"] = next(m["title"] for m in OLD["modules"] if m["n"] == n)
        elif re.search(r"(^|/)(main|\w+_main)\.py$", f): row["module_n"], row["module"] = 30, "System (health and root)"
        else: row["module_n"], row["module"] = 0, "UNASSIGNED"
    row["entries"] = sorted(row["entries"]); row["mount_deps"] = sorted(row["mount_deps"])
matched = {(k[1], k[2]) for k, v in rows.items() if v["old"]}
removed = [o for o in OLD["rows"] if tuple(o["key"]) not in {(k[1], k[2]) for k in rows}]
new = [k for k, v in rows.items() if not v["old"]]
print("UAT unique rows (service,method,path):", len(rows))
print("matched to old doc:", sum(1 for v in rows.values() if v["old"]), " | new since old doc:", len(new), " | old rows gone:", len(removed))
print("by module:", sorted(collections.Counter(v["module_n"] for v in rows.values()).items()))
print("UNASSIGNED:", [(k, rows[k]["defs"][0]["file"]) for k in rows if rows[k]["module_n"] == 0][:20])
print("\nNEW rows by file:")
cf = collections.Counter(rows[k]["defs"][0]["file"] for k in new)
for f, n in cf.most_common(25): print("  ", n, f)
print("\nREMOVED sample:"); 
for o in removed[:25]: print("  ", o["method"], o["path"])
json.dump({"rows": [{**v, "key": list(k)} for k, v in rows.items()], "removed": removed}, open("rows_merged.json", "w"), default=list)
