import json, re, collections
R = json.load(open("routes_raw.json"))
def norm(p):
    p = re.sub(r"{[^}/]+}", "{}", p)
    p = re.sub(r"/+", "/", p)
    return p.rstrip("/") or "/"
def join(a, b):
    s = "/".join(x.strip("/") for x in (a, b) if x and x.strip("/"))
    return "/" + s
rows = {}
orphans = []
for r in R:
    if not r["mounts"]:
        orphans.append(r); continue
    for m in r["mounts"]:
        for meth in r["methods"]:
            full = join(m["prefix"], r["dec_path"])
            key = (meth, norm(full))
            row = rows.setdefault(key, {"method": meth, "path": full.rstrip("/") if full != "/" else "/", "path_raw": full, "defs": [], "entries": set(), "dyn": False})
            d = (r["file"], r["line"])
            if d not in [(x["file"], x["line"]) for x in row["defs"]]:
                row["defs"].append(r)
            row["entries"].add(m["entry"]); row["dyn"] = row["dyn"] or m["dyn"] or r["dyn_path"]
print("unique (method,path):", len(rows))
print("orphan route defs (not mounted by any app):", len(orphans))
for o in orphans[:40]: print("  ", o["file"], o["line"], o["router_var"], o["methods"], o["dec_path"])
dup = [k for k, v in rows.items() if len(v["defs"]) > 1]
print("keys with >1 route def (shadowed/duplicate):", len(dup))
for k in dup[:15]: print("  ", k, [(d["file"], d["line"]) for d in rows[k]["defs"]])
print("dynamic path/prefix:", sum(1 for v in rows.values() if v["dyn"]))
c = collections.Counter(v["method"] for v in rows.values()); print(dict(c))
