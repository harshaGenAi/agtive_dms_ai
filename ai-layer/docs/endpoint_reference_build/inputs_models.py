"""Pydantic body models + inputs per row, and a draft output tier."""
import ast, json, re, collections
import extract_routes as X
import resolve_access as A

A.load()
ENVELOPE = {"success_response", "created_response", "paginated_response"}


def class_fields(path, cls, depth=0, seen=None):
    seen = seen or set()
    out = []
    if (path, cls.name) in seen or depth > 3:
        return out
    seen = seen | {(path, cls.name)}
    for b in cls.bases:
        bn = b.id if isinstance(b, ast.Name) else (b.attr if isinstance(b, ast.Attribute) else None)
        if bn and bn not in ("BaseModel", "object", "Enum", "str", "int"):
            r = find_class(path, bn)
            if r:
                out += class_fields(r[0], r[1], depth + 1, seen)
    for n in cls.body:
        if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            f = {"name": n.target.id, "type": ast.unparse(n.annotation), "required": True, "default": None, "desc": None, "constraints": ""}
            v = n.value
            if v is not None:
                f["required"] = False
                if isinstance(v, ast.Call) and getattr(v.func, "id", getattr(v.func, "attr", "")) == "Field":
                    kw = {k.arg: ast.unparse(k.value) for k in v.keywords if k.arg}
                    first = v.args[0] if v.args else None
                    if first is not None and isinstance(first, ast.Constant) and first.value is Ellipsis:
                        f["required"] = True
                    elif first is not None:
                        f["default"] = ast.unparse(first)
                    elif "default" in kw:
                        f["default"] = kw["default"]
                    elif "default_factory" not in kw:
                        f["required"] = True
                    f["desc"] = kw.get("description", "").strip("'\"") or None
                    f["constraints"] = ", ".join(f"{k}={kw[k]}" for k in kw if k in ("min_length", "max_length", "ge", "le", "gt", "lt", "pattern", "regex"))
                else:
                    f["default"] = ast.unparse(v)
            if "Optional" in f["type"] or "None" in f["type"]:
                f["required"] = False
            if isinstance(v, ast.Call) and getattr(v.func, "id", getattr(v.func, "attr", "")) == "Field":
                al = {k.arg: ast.unparse(k.value) for k in v.keywords if k.arg}.get("alias")
                if al:
                    f["alias"] = al.strip("'\"")
            out.append(f)
    return out


def find_class(path, name, depth=0):
    fi = X.get(path)
    if name in fi.classes:
        return (path, fi.classes[name])
    if depth < 5:
        if name in fi.imports:
            mod, orig = fi.imports[name]
            f = X.find_module(mod, X.roots_for(path))
            if f and orig:
                r = find_class(f, orig, depth + 1)
                if r:
                    return r
        for mod in fi.stars:
            f = X.find_module(mod, X.roots_for(path))
            if f:
                r = find_class(f, name, depth + 1)
                if r:
                    return r
    return None


def is_model(cls):
    return any((isinstance(b, ast.Name) and b.id in ("BaseModel",)) or (isinstance(b, ast.Attribute) and b.attr == "BaseModel") or isinstance(b, ast.Name) for b in cls.bases)


def strip_type(t):
    t = t or ""
    t = re.sub(r"\s*\|\s*None\b", "", t)
    t = re.sub(r"\bNone\s*\|\s*", "", t)
    t = re.sub(r"Optional\[(.*)\]", r"\1", t)
    t = re.sub(r"(List|list|Sequence)\[(.*)\]", r"\2", t)
    return t.strip().strip("'\"")


def inputs_for(rdef, models):
    full = X.ROOT + "/" + rdef["file"]
    ins = []
    for p in rdef.get("params", []):
        k = p["kind"]
        if k in ("dependency", "internal"):
            continue
        if k in ("body_or_query", "body"):
            base = strip_type(p.get("type"))
            r = None
            if re.match(r"^[A-Z]\w+$", base):
                r = find_class(full, base)
            elif re.match(r"^\w+\.[A-Z]\w+$", base):
                alias, cname = base.split(".")
                imp = X.get(full).imports.get(alias)
                if imp:
                    modname = imp[0] + ("." + imp[1] if imp[1] else "")
                    f2 = X.find_module(modname, X.roots_for(full))
                    if f2:
                        r = find_class(f2, cname)
            if r:
                key = rel(r[0]) + "::" + r[1].name
                if key not in models:
                    models[key] = class_fields(r[0], r[1])
                ins.append({"where": "body", "name": p["name"], "model": key, "type": p["type"], "required": p["required"]})
                continue
            kind = "query"
            if base in ("dict", "Dict", "Any") or p["name"] in ("payload", "body", "data") or (base.startswith("Dict")):
                kind = "body"
            ins.append({"where": kind, "name": p["name"], "type": p["type"], "required": p["required"], "default": p.get("default"), "desc": None, "constraints": ""})
            continue
        m = p.get("meta", {})
        wire = p["name"]
        al = (m.get("alias") or "").strip("'\"")
        if k in ("query", "header", "cookie") and al:
            wire = al
        elif k == "header":
            wire = p["name"].replace("_", "-")
        desc = (m.get("description") or "").strip("'\"") or None
        cons = ", ".join(f"{a}={m[a]}" for a in m if a in ("ge", "le", "gt", "lt", "min_length", "max_length", "pattern", "regex"))
        ins.append({"where": "path" if k == "path" else k, "name": wire, "py_name": p["name"], "type": p["type"], "required": p["required"], "default": p.get("default"), "desc": desc, "constraints": cons})
    return ins


def rel(p):
    return p.replace("\\", "/").replace(X.ROOT + "/", "")


def tier(rdef):
    r = set(rdef.get("returns", []))
    rm = (rdef.get("response_model") or "").strip()
    bare = re.match(r"^(dict|Dict|Any|object)(\[.*\])?$|^(list|List)$|^(list|List)\[(dict|Dict|Any|str|int)\b", rm)
    if rm and not bare:
        return "A", "response_model"
    if r & {"StreamingResponse", "FileResponse", "Response", "RedirectResponse", "HTMLResponse", "PlainTextResponse"} and not (r & ENVELOPE):
        return "A", "file_or_raw"
    return "B", "service"


if __name__ == "__main__":
    D = json.load(open("rows_access.json"))
    R = {(r["file"], r["line"]): r for r in json.load(open("routes_raw.json"))}
    models = {}
    fixmod = {}
    for row in D["rows"]:
        d0 = row["defs"][0]
        rd = R[(d0["file"], d0["line"])]
        row["inputs"] = inputs_for(rd, models)
        row["tier"], row["tier_why"] = tier(rd)
        row["returns"] = rd.get("returns", [])
        row["response_model"] = rd.get("response_model")
        row["summary"] = rd.get("summary")
        row["doc"] = rd.get("doc")
        row["func"] = rd.get("func")
        row["file"] = d0["file"]; row["line"] = d0["line"]
        row["status_code"] = rd.get("status_code")
        if row["module_n"] == 0:
            f = d0["file"]
            if "admin_service" in f: row["module_n"], row["module"] = 20, "Admin (Geography, Content, Directory)"
    # one more level: nested model classes inside model fields
    def expand(depth):
        for key in list(models.keys()):
            fpath = X.ROOT + "/" + key.split("::")[0]
            for f in models[key]:
                if f.get("nested") is not None:
                    continue
                base = strip_type(f["type"])
                base = re.sub(r"^(Dict|dict)\[.*,\s*(.*)\]$", r"\2", base).strip()
                if not re.match(r"^[A-Z]\w+$", base):
                    continue
                r = find_class(fpath, base)
                if not r:
                    continue
                nk = rel(r[0]) + "::" + r[1].name
                if nk == key:
                    continue
                if nk not in models:
                    models[nk] = class_fields(r[0], r[1])
                if models[nk]:
                    f["nested"] = nk
    for _ in range(2):
        expand(0)
    # re-render access with helper orgs
    for row in D["rows"]:
        txt, review = A.render(row["access_struct"], row["service"])
        row["access_text"], row["access_review"] = txt, review
    json.dump({"rows": D["rows"], "removed": D["removed"], "models": models}, open("rows_full.json", "w"), default=list)
    print("rows", len(D["rows"]), "models", len(models))
    print("tiers", collections.Counter(r["tier"] + ":" + r["tier_why"] for r in D["rows"]))
    print("unassigned:", sum(1 for r in D["rows"] if r["module_n"] == 0))
    print("access review rows:", sum(1 for r in D["rows"] if r["access_review"]))
