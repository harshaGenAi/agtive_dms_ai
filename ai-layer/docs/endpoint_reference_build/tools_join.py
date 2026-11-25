import ast, json, os, re, collections

TOOLS_DIR = r"d:/Projects/poc/project-analyzer/ai-chat-service/tools"
UT = {"partner_tool": "PARTNER", "partner_action_tool": "PARTNER", "dealer_tool": "DEALER", "sub_dealer_tool": "SUB_DEALER",
      "retailer_tool": "RETAILER", "farmer_tool": "FARMER", "influencer_tool": "INFLUENCER", "fpo_tool": "FPO"}
ROLE_NAMES = {"PARTNER": {"partner admin", "partner"}, "DEALER": {"dealer admin", "dealer"}, "SUB_DEALER": {"sub-dealer admin", "sub-dealer"},
              "RETAILER": {"retailer admin", "retailer"}, "FARMER": {"farmer"}, "INFLUENCER": {"influencer"}, "FPO": {"fpo"}}


def norm(p):
    p = re.sub(r"{[^}/]+}", "{}", p)
    p = re.sub(r"/+", "/", p)
    return p.rstrip("/") or "/"


def lit(n):
    if isinstance(n, ast.Constant):
        return n.value
    if isinstance(n, (ast.Tuple, ast.List)):
        return [lit(e) for e in n.elts]
    return None


tools = []
for dp, dn, fn in os.walk(TOOLS_DIR):
    dn[:] = [d for d in dn if d != "__pycache__"]
    for f in fn:
        if not f.endswith(".py") or f.startswith("_") or f == "__init__.py":
            continue
        path = (dp + "/" + f).replace("\\", "/")
        src = open(path, encoding="utf8").read()
        tree = ast.parse(src)
        for node in tree.body:
            if not isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)):
                continue
            deco = None
            for d in node.decorator_list:
                if isinstance(d, ast.Call) and isinstance(d.func, ast.Name) and d.func.id in UT:
                    deco = d
            if deco is None:
                continue
            module = None
            roles = []
            if deco.args:
                module = lit(deco.args[0])
            for k in deco.keywords:
                if k.arg == "module":
                    module = lit(k.value)
                if k.arg == "roles":
                    roles = lit(k.value) or []
            if deco.func.id in ("farmer_tool", "influencer_tool", "fpo_tool") and deco.args and isinstance(lit(deco.args[0]), list):
                roles = lit(deco.args[0]); module = None
            calls = []
            for n in ast.walk(node):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("call", "write_call") and len(n.args) >= 2:
                    p = lit(n.args[1])
                    ctx = any(k.arg == "context_query" for k in n.keywords)
                    calls.append((n.func.id, p, ctx))
            if not calls:
                tools.append({"name": node.name, "file": path.replace(TOOLS_DIR + "/", ""), "error": "no call found"})
                continue
            kind, p, ctx = calls[-1]
            tools.append({
                "name": node.name, "file": path.replace(TOOLS_DIR + "/", ""), "user_type": UT[deco.func.id],
                "decorator": deco.func.id, "module": module, "roles": roles, "method": "GET" if kind == "call" else "POST",
                "path": p, "context_query": ctx, "bound": deco.func.id != "partner_action_tool",
                "key": ["GET" if kind == "call" else "POST", "/api/v1" + norm(p)] if p else None,
            })

rows = json.load(open("rows_full.json"))["rows"]
bykey = collections.defaultdict(list)
for r in rows:
    if r["service"] == "core":
        bykey[(r["method"], norm(r["path"]))].append(r)
join = collections.defaultdict(list)
unmatched = []
for t in tools:
    if t.get("key") is None:
        unmatched.append(t)
        continue
    k = (t["key"][0], norm(t["key"][1]))
    if k in bykey:
        for r in bykey[k]:
            join[r["id"]].append(t)
    else:
        unmatched.append(t)

mismatch = []
for rid, ts in join.items():
    r = next(x for x in rows if x["id"] == rid)
    a = r["access_struct"]
    orgs = set(a["orgs"]) | {o for h in a["helpers"] for o in h["orgs"]}
    roles = {x.lower() for x in a["roles"] + a["role_names_from_ids"]}
    for t in ts:
        why = []
        if orgs and t["user_type"] not in orgs:
            why.append("route guard names org types " + ", ".join(sorted(orgs)))
        if roles and not (ROLE_NAMES[t["user_type"]] & roles):
            why.append("route guard names roles " + ", ".join(sorted(a["roles"] + a["role_names_from_ids"])))
        if why:
            mismatch.append({"tool": t["name"], "user_type": t["user_type"], "route": rid, "why": "; ".join(why)})

json.dump({"tools": tools, "join": {k: [t["name"] for t in v] for k, v in join.items()}, "unmatched": unmatched, "mismatch": mismatch},
          open("tools_join.json", "w"), indent=0)
print("tools", len(tools), "bound", sum(1 for t in tools if t.get("bound")), "unbound", sum(1 for t in tools if t.get("bound") is False))
print("distinct (method,path):", len({tuple(t["key"]) for t in tools if t.get("key")}))
print("rows with >=1 tool:", len(join), "| tool paths with no UAT row:", len(unmatched))
for u in unmatched[:20]:
    print("  UNMATCHED", u.get("name"), u.get("method"), u.get("path"), u.get("error", ""))
print("possible guard mismatches:", len(mismatch))
for m in mismatch[:25]:
    print("  ", m["tool"], m["user_type"], "->", m["route"], "|", m["why"])
