"""Per-handler data-flow hints: the returned data expression and the service method(s) behind it."""
import ast, json, re, collections, os
import extract_routes as X

ENV = {"success_response", "created_response", "paginated_response"}
_def_index = None


def def_index():
    """method/function name -> [(relfile, line)] over all service/repository/helper files."""
    global _def_index
    if _def_index is not None:
        return _def_index
    idx = collections.defaultdict(list)
    for p in X.py_files():
        fi = X.get(p)
        for node in ast.walk(fi.tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                idx[node.name].append((p.replace(X.ROOT + "/", ""), node.lineno))
    _def_index = idx
    return idx


def chain(rdef):
    full = X.ROOT + "/" + rdef["file"]
    fi = X.get(full)
    fn = None
    for n in ast.walk(fi.tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == rdef.get("func") and n.lineno == rdef["line"]:
            fn = n
            break
    if fn is None:
        return {"data_expr": None, "calls": [], "direct_keys": None, "envelope": None}
    assigns = {}
    for n in ast.walk(fn):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            assigns.setdefault(n.targets[0].id, n.value)
    data_expr, env, direct = None, None, None
    for n in ast.walk(fn):
        if isinstance(n, ast.Return) and isinstance(n.value, ast.Call):
            f = n.value.func
            nm = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
            if nm in ENV:
                env = nm
                kw = {k.arg: k.value for k in n.value.keywords if k.arg}
                v = kw.get("data") or (n.value.args[0] if n.value.args else None)
                if v is not None:
                    data_expr = ast.unparse(v)
                    if isinstance(v, ast.Dict) and v.keys and all(isinstance(k, ast.Constant) for k in v.keys):
                        direct = [k.value for k in v.keys]
                    tot = kw.get("total")
                    if tot is not None:
                        data_expr += "  [total=" + ast.unparse(tot) + "]"
                break
    calls = []
    seen = set()
    for n in ast.walk(fn):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            m = n.func.attr
            base = ast.unparse(n.func.value)
            if m in ENV or m in ("get", "append", "items", "keys", "values", "model_dump", "dict", "join", "strip", "split", "lower", "upper", "format"):
                continue
            if re.match(r"^(svc|service|self\.svc|self\.service|\w*[sS]ervice\(.*\)|\w+_svc|\w*Service)", base) or "Service(" in base or base.endswith("svc") or "repo" in base.lower():
                if m not in seen:
                    seen.add(m)
                    calls.append({"call": ast.unparse(n)[:160], "method": m})
    idx = def_index()
    svc_dir = rdef["file"].split("/")
    prefer = "/".join(svc_dir[:2]) if len(svc_dir) > 2 else ""
    for c in calls:
        cands = idx.get(c["method"], [])
        near = [f"{f}:{l}" for f, l in cands if prefer and f.startswith(prefer)]
        c["defs"] = (near or [f"{f}:{l}" for f, l in cands])[:3]
    return {"data_expr": data_expr, "calls": calls[:6], "direct_keys": direct, "envelope": env}


if __name__ == "__main__":
    D = json.load(open("rows_full.json"))
    R = {(r["file"], r["line"]): r for r in json.load(open("routes_raw.json"))}
    n_direct = 0
    for row in D["rows"]:
        rd = R[(row["file"], row["line"])]
        row["chain"] = chain(rd)
        if row["tier"] == "B" and row["chain"]["direct_keys"]:
            row["tier"], row["tier_why"] = "A", "dict_literal"
            n_direct += 1
    json.dump(D, open("rows_full.json", "w"), default=list)
    print("dict-literal rows promoted to tier A:", n_direct)
    c = collections.Counter(r["tier"] for r in D["rows"]); print(c)
    by = collections.defaultdict(lambda: collections.Counter())
    for r in D["rows"]:
        by[(r["module_n"], r["module"])][r["tier"]] += 1
    for k in sorted(by): print(k, dict(by[k]))
