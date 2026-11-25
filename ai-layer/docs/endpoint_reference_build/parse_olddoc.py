import re, json
L = [l.strip() for l in open("api.txt", encoding="utf8").read().split("\n")]
L = [l for l in L]
mod = None; grp = None; rows = []; modules = []
i = 0
while i < len(L):
    l = L[i]
    m = re.match(r"^(\d+)\. (.+): (\d+) endpoints?$", l)
    if m:
        mod = (int(m.group(1)), m.group(2)); modules.append({"n": mod[0], "title": mod[1], "count": int(m.group(3)), "desc": L[i+1] if i+1 < len(L) else ""})
    g = re.match(r"^(.+) \((\d+)\)$", l)
    if g and mod:
        j = i+1
        while j < len(L) and L[j] == "": j += 1
        if j < len(L) and L[j] == "Method":
            grp = (g.group(1), int(g.group(2)))
    if l in ("GET","POST","PUT","PATCH","DELETE") and mod and i+1 < len(L) and L[i+1].startswith("/"):
        rows.append({"module_n": mod[0], "module": mod[1], "group": grp[0] if grp else None, "method": l, "path": L[i+1], "desc": L[i+2] if i+2 < len(L) else ""})
    i += 1
def norm(p):
    p = re.sub(r"{[^}/]+}", "{}", p); p = re.sub(r"/+", "/", p); return p.rstrip("/") or "/"
for r in rows: r["key"] = [r["method"], norm(r["path"])]
json.dump({"modules": modules, "rows": rows}, open("olddoc.json","w"), indent=0)
print("modules", len(modules), "rows", len(rows), "unique", len({tuple(r['key']) for r in rows}))
for m in modules: 
    n = sum(1 for r in rows if r["module_n"]==m["n"])
    print(m["n"], m["title"], m["count"], n, "" if n==m["count"] else "<-- mismatch")
