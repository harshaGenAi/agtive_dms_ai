import ast, json, re, os, collections
import extract_routes as X

ORGS = {"PARTNER", "DEALER", "SUB_DEALER", "RETAILER", "FARMER", "INFLUENCER", "FPO", "PLATFORM", "DISTRIBUTOR"}
LOGIN = {"get_current_user": "any logged-in user", "get_current_user_allow_inactive": "any logged-in user (inactive accounts allowed)",
         "get_current_user_optional": "optional login (public)", "get_current_user_or_none": "optional login (public)"}
NOISE = {"get_db", "get_tenant_db", "get_partner_code", "get_session", "get_redis"}
ROLE_IDS = {"R001": "Super Admin", "R004": "Partner Admin", "R005": "Partner", "R006": "Dealer Admin", "R007": "Dealer",
            "R008": "Sub-Dealer Admin", "R009": "Sub-Dealer", "R010": "Retailer Admin", "R011": "Retailer"}


def load():
    for p in X.py_files():
        X.get(p)
    pat = re.compile(r'"(R\d{3})"\s*,?\s*#\s*([^\n]+)')
    seen = collections.defaultdict(collections.Counter)
    for p, fi in X.FILES.items():
        for m in pat.finditer(fi.src):
            txt = m.group(2).strip()
            if re.match(r"^[A-Z][A-Za-z\- ]{2,30}$", txt):
                seen[m.group(1)][txt] += 1
    for rid, c in seen.items():
        ROLE_IDS.setdefault(rid, c.most_common(1)[0][0])


def find_assign(path, name, depth=0):
    fi = X.get(path)
    if name in fi.assigns:
        return fi.assigns[name]
    if name in fi.imports and depth < 4:
        mod, orig = fi.imports[name]
        f = X.find_module(mod, X.roots_for(path))
        if f and orig:
            return find_assign(f, orig, depth + 1)
    return None


def find_func(path, name, depth=0):
    fi = X.get(path)
    if name in fi.funcs:
        return (path, fi.funcs[name])
    if name in fi.imports and depth < 4:
        mod, orig = fi.imports[name]
        f = X.find_module(mod, X.roots_for(path))
        if f and orig:
            return find_func(f, orig, depth + 1)
    return None


def lit_list(path, node, depth=0):
    if depth > 3 or node is None:
        return []
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        out = []
        for e in node.elts:
            if isinstance(e, ast.Constant) and isinstance(e.value, str):
                out.append(e.value)
            elif isinstance(e, ast.Name):
                out += lit_list(path, find_assign(path, e.id), depth + 1)
            elif isinstance(e, ast.Starred):
                out += lit_list(path, e.value, depth + 1)
        return out
    if isinstance(node, ast.Name):
        return lit_list(path, find_assign(path, node.id), depth + 1)
    if isinstance(node, ast.BinOp):
        return lit_list(path, node.left, depth + 1) + lit_list(path, node.right, depth + 1)
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("set", "list", "tuple", "frozenset") and node.args:
        return lit_list(path, node.args[0], depth + 1)
    return []


def checker_from_call(path, call):
    fn = call.func
    nm = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
    if nm in ("RoleChecker", "RoleIdChecker") and call.args:
        return nm, lit_list(path, call.args[0])
    return None


def raises_msgs(fn):
    msgs = []
    for n in ast.walk(fn):
        if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call):
            nm = n.exc.func.id if isinstance(n.exc.func, ast.Name) else getattr(n.exc.func, "attr", "")
            if nm in ("ForbiddenException", "UnauthorizedException", "HTTPException", "PermissionError") and n.exc.args:
                a = n.exc.args[-1] if nm == "HTTPException" and len(n.exc.args) > 1 else n.exc.args[0]
                if isinstance(a, ast.Constant) and isinstance(a.value, str):
                    msgs.append(a.value)
                elif isinstance(a, ast.JoinedStr):
                    msgs.append(ast.unparse(a))
    return msgs


def org_tokens(path, fn):
    toks = set()
    for n in ast.walk(fn):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value in ORGS:
            toks.add(n.value)
        if isinstance(n, ast.Name):
            a = find_assign(path, n.id)
            if a is not None and isinstance(a, (ast.Tuple, ast.List, ast.Set)):
                for s in lit_list(path, a):
                    if s in ORGS:
                        toks.add(s)
    return sorted(toks)


def role_tokens(path, fn):
    out = set()
    pat = re.compile(r'[\'"]([A-Z][A-Za-z\- ]+)[\'"]')
    for n in ast.walk(fn):
        if isinstance(n, ast.Compare):
            src = ast.unparse(n)
            if "role" in src.lower():
                for s in pat.findall(src):
                    out.add(s)
        if isinstance(n, ast.Name) and re.search(r"ROLE", n.id):
            for s in lit_list(path, find_assign(path, n.id)):
                out.add(s)
    return sorted(out)


def new_res():
    return {"login": None, "roles": [], "role_ids": [], "orgs": [], "msgs": [], "helpers": [], "unresolved": []}


def merge(res, sub):
    for k in ("roles", "role_ids", "orgs", "msgs", "helpers", "unresolved"):
        res[k] += sub[k]
    res["login"] = res["login"] or sub["login"]


def analyze_dep(path, expr, depth=0, seen=None):
    seen = seen or set()
    res = new_res()
    if isinstance(expr, ast.Call):
        c = checker_from_call(path, expr)
        if c:
            (res["roles"] if c[0] == "RoleChecker" else res["role_ids"]).extend(c[1])
        return res
    name = expr.id if isinstance(expr, ast.Name) else (expr.attr if isinstance(expr, ast.Attribute) else None)
    if name is None or name in NOISE:
        return res
    if name in LOGIN:
        res["login"] = LOGIN[name]
        return res
    a = find_assign(path, name)
    if isinstance(a, ast.Call):
        c = checker_from_call(path, a)
        if c:
            (res["roles"] if c[0] == "RoleChecker" else res["role_ids"]).extend(c[1])
            return res
    ff = find_func(path, name)
    if ff and (ff[0], name) not in seen and depth < 4:
        fp, fn = ff
        seen = seen | {(fp, name)}
        res["helpers"].append({"name": name, "orgs": org_tokens(fp, fn), "roles": role_tokens(fp, fn), "msgs": raises_msgs(fn)})
        args = fn.args
        pos = args.posonlyargs + args.args
        defs = [None] * (len(pos) - len(args.defaults)) + list(args.defaults)
        for a_, d in list(zip(pos, defs)) + list(zip(args.kwonlyargs, args.kw_defaults)):
            if isinstance(d, ast.Call) and getattr(d.func, "id", getattr(d.func, "attr", "")) == "Depends" and d.args:
                merge(res, analyze_dep(fp, d.args[0], depth + 1, seen))
        return res
    if a is not None and isinstance(a, ast.Name):
        return analyze_dep(path, a, depth + 1, seen)
    res["unresolved"].append(name)
    return res


def deps_of(src):
    if not src:
        return []
    try:
        t = ast.parse(src, mode="eval").body
    except Exception:
        return []
    out = []
    for n in ast.walk(t):
        if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) == "Depends" and n.args:
            out.append(n.args[0])
    return out


def route_access(rdef):
    full = X.ROOT + "/" + rdef["file"]
    agg = new_res()
    for src in (rdef.get("dec_dependencies"), rdef.get("router_dependencies")):
        for e in deps_of(src):
            merge(agg, analyze_dep(full, e))
    for m in rdef.get("mounts", []):
        for part in (m.get("mount_deps") or "").split(" | "):
            for e in deps_of(part):
                merge(agg, analyze_dep(full, e))
    for p in rdef.get("params", []):
        if p.get("kind") == "dependency" and p.get("default"):
            try:
                call = ast.parse(p["default"], mode="eval").body
                if call.args:
                    merge(agg, analyze_dep(full, call.args[0]))
            except Exception:
                pass
    fi = X.get(full)
    fn = None
    if rdef.get("func"):
        for n in ast.walk(fi.tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == rdef["func"] and n.lineno == rdef["line"]:
                fn = n
                break
    inl_msgs, inl_orgs, inline = [], [], False
    if fn is not None:
        inl_msgs = raises_msgs(fn)
        body_src = ast.unparse(fn)
        body = body_src.split("\n", 1)[-1]
        if re.search(r"org_type|\.role\b|role\.name|role_id|_is_admin\(|_require_", body):
            inl_orgs = org_tokens(full, fn)
            inline = True
        else:
            inline = bool(inl_msgs)
    for k in ("roles", "role_ids", "orgs", "msgs"):
        agg[k] = sorted(set(agg[k]))
    agg["inline_msgs"] = sorted(set(inl_msgs))
    agg["inline_orgs"] = inl_orgs
    agg["inline"] = inline
    agg["role_names_from_ids"] = [ROLE_IDS.get(i, i) for i in agg["role_ids"]]
    return agg


def render(a, service):
    parts, review = [], []
    if a["roles"] or a["role_ids"]:
        parts.append("Roles: " + ", ".join(dict.fromkeys(a["roles"] + a["role_names_from_ids"])))
    if a["orgs"]:
        parts.append("Org types: " + ", ".join(a["orgs"]))
    hint = [h for h in a["helpers"] if h["msgs"]]
    h_orgs = sorted({o for h in a["helpers"] for o in h["orgs"]})
    h_roles = sorted({o for h in a["helpers"] for o in h["roles"]})
    names = ", ".join(dict.fromkeys(h["name"] for h in a["helpers"]))
    if a["helpers"] and not parts:
        bits = []
        if h_orgs:
            bits.append("Org types: " + ", ".join(h_orgs))
        if h_roles:
            bits.append("Roles: " + ", ".join(h_roles))
        if hint:
            bits.append("guard says: " + hint[0]["msgs"][0])
        if bits:
            parts.append("; ".join(bits) + " (via " + names + ")")
        else:
            review.append("helper guard not understood: " + names)
    rate = [h["name"] for h in a["helpers"] if "rate" in h["name"].lower() or "limit" in h["name"].lower()]
    if rate and not parts and not a["login"]:
        parts.append("No login required; limited per IP address (" + ", ".join(dict.fromkeys(rate)) + ")")
        review = [x for x in review if not x.startswith("helper guard not understood")]
    if a["login"] and not parts:
        parts.append("Any logged-in user" if "optional" not in a["login"] else "Public (login optional)")
    if not a["login"] and not parts and not a["helpers"]:
        parts.append("No login check in the route")
        review.append("service uses middleware or headers, check policy" if service in ("loyalty", "qr") else "no decorator guard; confirm public or inline check")
    if a["inline"] and (a["inline_msgs"] or a["inline_orgs"]):
        review.append("inline checks in handler")
    if a["unresolved"]:
        review.append("unresolved dependency: " + ",".join(sorted(set(a["unresolved"]))))
    return "; ".join(parts), review


if __name__ == "__main__":
    load()
    M = json.load(open("rows_merged.json"))
    R = json.load(open("routes_raw.json"))
    by = {(r["file"], r["line"]): r for r in R}
    out = []
    for row in M["rows"]:
        d0 = row["defs"][0]
        rd = by[(d0["file"], d0["line"])]
        a = route_access(rd)
        txt, review = render(a, row["service"])
        row["access_struct"] = a
        row["access_text"] = txt
        row["access_review"] = review
        out.append(row)
    json.dump({"rows": out, "removed": M["removed"]}, open("rows_access.json", "w"), default=list)
    rv = sum(1 for r in out if r["access_review"])
    print("rows", len(out), "needing access review:", rv)
    c = collections.Counter(r["access_text"].split(":")[0] if r["access_text"] else "(none)" for r in out)
    print(c.most_common(12))
    import random
    random.seed(3)
    for r in random.sample(out, 12):
        print(r["method"], r["path"], "->", r["access_text"], "|", r["access_review"])
