"""Static route extraction for dms_backend-UAT (read-only, no imports of the app).

Output: routes.json (one record per route definition with computed full paths, inputs, raw guards)
and models.json (Pydantic classes referenced as bodies). Pure AST.
"""
import ast, json, os, re, sys
from collections import defaultdict

ROOT = r"d:/Projects/poc/project-analyzer/dms_backend-UAT".replace("\\", "/")
OUT = os.path.dirname(os.path.abspath(__file__))
SKIP_DIRS = {"tests", "test", "venv", ".venv", "__pycache__", "node_modules", "migrations", "media", "cache", "_debug_uploads", "geo_export", ".github", "bulk_upload_templates"}
METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}
LOY = ROOT + "/services/loyalty_service/LoyalityManagement"
QR = ROOT + "/services/qr_services/QRCodeManagement"


def rel(p):
    return p.replace("\\", "/").replace(ROOT + "/", "")


def py_files():
    for dp, dn, fn in os.walk(ROOT):
        dn[:] = [d for d in dn if d not in SKIP_DIRS and not d.startswith(".")]
        for f in fn:
            if f.endswith(".py"):
                yield (dp + "/" + f).replace("\\", "/")


def roots_for(path):
    if path.startswith(LOY + "/"):
        return [LOY, ROOT]
    if path.startswith(QR + "/"):
        return [QR, ROOT]
    return [ROOT]


def find_module(mod, roots):
    parts = mod.split(".")
    for r in roots:
        base = r + "/" + "/".join(parts)
        if os.path.isfile(base + ".py"):
            return base + ".py"
        if os.path.isfile(base + "/__init__.py"):
            return base + "/__init__.py"
    return None


class FileInfo:
    def __init__(self, path):
        self.path = path
        self.src = open(path, encoding="utf8", errors="replace").read()
        try:
            self.tree = ast.parse(self.src)
        except SyntaxError:
            self.tree = ast.parse("")
        self.imports = {}      # alias -> (module, name|None)
        self.routers = {}      # var -> dict(prefix, dependencies, line)
        self.classes = {}      # name -> ClassDef
        self.funcs = {}        # name -> FunctionDef
        self.assigns = {}      # name -> value node (module level)
        self.includes = []     # (owner_var, child_expr, prefix, deps_src, line)
        self.routes = []       # decorated functions
        self.app_vars = set()
        self.stars = []
        self._scan()

    def _pkg(self):
        for r in roots_for(self.path):
            if self.path.startswith(r + "/"):
                parts = self.path[len(r) + 1:-3].split("/")
                if parts[-1] == "__init__":
                    parts = parts[:-1]
                    return ".".join(parts)
                return ".".join(parts[:-1])
        return ""

    def _abs(self, level, module):
        if not level:
            return module or ""
        pkg = self._pkg().split(".") if self._pkg() else []
        pkg = pkg[: len(pkg) - (level - 1)] if level > 1 else pkg
        return ".".join(pkg + ([module] if module else []))

    def _scan(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    self.imports[a.asname or a.name.split(".")[0]] = (a.name if a.asname else a.name.split(".")[0], None)
            elif isinstance(node, ast.ImportFrom):
                mod = self._abs(node.level, node.module)
                for a in node.names:
                    if a.name == '*':
                        self.stars.append(mod)
                    else:
                        self.imports[a.asname or a.name] = (mod, a.name)
        for node in self.tree.body:
            if isinstance(node, ast.ClassDef):
                self.classes[node.name] = node
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.funcs[node.name] = node
            elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                self.assigns[node.targets[0].id] = node.value
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Call):
                fn = node.value.func
                nm = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
                if nm == "APIRouter":
                    kw = {k.arg: k.value for k in node.value.keywords if k.arg}
                    self.routers[node.targets[0].id] = {
                        "prefix": const_str(kw.get("prefix")), "prefix_dynamic": ("prefix" in kw and const_str(kw.get("prefix")) is None),
                        "dependencies": unparse(kw.get("dependencies")), "line": node.lineno}
                elif nm == "FastAPI":
                    self.app_vars.add(node.targets[0].id)
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "include_router" and isinstance(node.func.value, ast.Name):
                if not node.args:
                    continue
                kw = {k.arg: k.value for k in node.keywords if k.arg}
                self.includes.append((node.func.value.id, node.args[0], const_str(kw.get("prefix")), "prefix" in kw and const_str(kw.get("prefix")) is None, unparse(kw.get("dependencies")), node.lineno))
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_api_route" and isinstance(node.func.value, ast.Name):
                self.routes.append({"kind": "add_api_route", "var": node.func.value.id, "node": node, "line": node.lineno})
        for node in ast.walk(self.tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and isinstance(dec.func.value, ast.Name):
                        m = dec.func.attr
                        if m in METHODS or m == "api_route":
                            self.routes.append({"kind": "decorator", "var": dec.func.value.id, "method": m, "dec": dec, "fn": node, "line": node.lineno})


def const_str(n):
    if isinstance(n, ast.Constant) and isinstance(n.value, str):
        return n.value
    return None


def unparse(n):
    if n is None:
        return None
    try:
        return ast.unparse(n)
    except Exception:
        return "<?>"


FILES = {}


def get(path):
    if path not in FILES:
        FILES[path] = FileInfo(path)
    return FILES[path]


def resolve_router(path, name, depth=0):
    """(file, var) of the router object that `name` (a Name in `path`) refers to."""
    if depth > 6:
        return None
    fi = get(path)
    if name in fi.routers or name in fi.app_vars:
        return (path, name)
    if name in fi.imports:
        mod, orig = fi.imports[name]
        f = find_module(mod, roots_for(path))
        if f and orig:
            return resolve_router(f, orig, depth + 1)
    return None


def resolve_expr(path, expr):
    if isinstance(expr, ast.Name):
        return resolve_router(path, expr.id)
    if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
        fi = get(path)
        al = expr.value.id
        if al in fi.imports:
            mod, orig = fi.imports[al]
            full = mod + ("." + orig if orig else "")
            f = find_module(full, roots_for(path)) or (find_module(mod, roots_for(path)) if False else None)
            if f:
                return resolve_router(f, expr.attr)
            # `from pkg import submodule` where submodule is a package attr
            f2 = find_module(mod, roots_for(path))
            if f2 and orig:
                sub = find_module(mod + "." + orig, roots_for(path))
                if sub:
                    return resolve_router(sub, expr.attr)
    return None


def join(*parts):
    s = "/".join(p.strip("/") for p in parts if p and p.strip("/"))
    return "/" + s if s else "/"


def main():
    for p in py_files():
        get(p)
    # include graph: parent (file,var) -> [(child, prefix, dyn, deps)]
    edges = defaultdict(list)
    unresolved = []
    for p, fi in list(FILES.items()):
        for owner, child, pref, dyn, deps, line in fi.includes:
            parent = resolve_router(p, owner)
            ch = resolve_expr(p, child)
            if not parent or not ch:
                unresolved.append((rel(p), line, unparse(child)))
                continue
            edges[parent].append((ch, pref or "", dyn, deps, rel(p), line))
    # roots: every FastAPI app var
    apps = [(p, v) for p, fi in FILES.items() for v in fi.app_vars]
    # traverse
    mounts = defaultdict(list)   # router id -> [(prefix, entry_app_file, dyn flag, deps)]
    def walk(node, prefix, entry, dyn, deps, seen):
        for ch, pref, d, dp, f, ln in edges.get(node, []):
            if (node, ch) in seen:
                continue
            own = get(ch[0]).routers.get(ch[1], {})
            full = join(prefix, pref, own.get("prefix") or "")
            dd = dyn or d or own.get("prefix_dynamic", False)
            mounts[ch].append((full, entry, dd, (deps or "") + (" | " + dp if dp else "") + (" | " + own["dependencies"] if own.get("dependencies") else "")))
            walk(ch, full, entry, dd, (deps or "") , seen | {(node, ch)})
    for a in apps:
        mounts[a].append(("", rel(a[0]), False, ""))
        walk(a, "", rel(a[0]), False, "", set())
    # collect routes
    routes = []
    models_needed = {}
    for p, fi in FILES.items():
        for r in fi.routes:
            rid = resolve_router(p, r["var"]) or (p, r["var"])
            if r["kind"] == "decorator":
                dec, fn = r["dec"], r["fn"]
                meths = [r["method"].upper()]
                if r["method"] == "api_route":
                    kw = {k.arg: k.value for k in dec.keywords if k.arg}
                    ml = kw.get("methods")
                    meths = [e.value.upper() for e in getattr(ml, "elts", []) if isinstance(e, ast.Constant)] or ["ANY"]
                path_n = dec.args[0] if dec.args else next((k.value for k in dec.keywords if k.arg == "path"), None)
                kws = {k.arg: k.value for k in dec.keywords if k.arg}
            else:
                nd = r["node"]
                path_n = nd.args[0] if nd.args else None
                kws = {k.arg: k.value for k in nd.keywords if k.arg}
                fnname = unparse(nd.args[1]) if len(nd.args) > 1 else None
                fn = fi.funcs.get(fnname) if fnname else None
                ml = kws.get("methods")
                meths = [e.value.upper() for e in getattr(ml, "elts", []) if isinstance(e, ast.Constant)] or ["GET"]
            dpath = const_str(path_n)
            dyn_path = dpath is None
            if dpath is None:
                dpath = ""
            params = extract_params(p, fn, dpath) if fn else []
            doc = (ast.get_docstring(fn) or "").strip().split("\n")[0] if fn else ""
            rec = {
                "file": rel(p), "line": r["line"], "router_var": r["var"], "func": getattr(fn, "name", None),
                "methods": meths, "dec_path": dpath, "dyn_path": dyn_path,
                "summary": const_str(kws.get("summary")), "response_model": unparse(kws.get("response_model")),
                "dec_dependencies": unparse(kws.get("dependencies")), "status_code": unparse(kws.get("status_code")),
                "doc": doc, "params": params,
                "router_dependencies": get(rid[0]).routers.get(rid[1], {}).get("dependencies") if rid else None,
                "mounts": [], "returns": returns_summary(fn) if fn else [],
            }
            ms = mounts.get(rid, [])
            for full, entry, dyn, deps in ms:
                rec["mounts"].append({"prefix": full, "entry": entry, "dyn": dyn, "mount_deps": deps})
            routes.append(rec)
    json.dump(routes, open(OUT + "/routes_raw.json", "w"), indent=0)
    json.dump([(a[0] and rel(a[0]), a[1]) for a in apps], open(OUT + "/apps.json", "w"))
    json.dump(unresolved, open(OUT + "/unresolved_includes.json", "w"), indent=0)
    print("files", len(FILES), "route defs", len(routes), "apps", len(apps), "unresolved includes", len(unresolved))


def returns_summary(fn):
    out = []
    for n in ast.walk(fn):
        if isinstance(n, ast.Return) and n.value is not None:
            v = n.value
            if isinstance(v, ast.Call):
                f = v.func
                nm = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "?")
                out.append(nm)
            else:
                out.append(type(v).__name__)
    return sorted(set(out))


def _kwsrc(call):
    return {k.arg: unparse(k.value) for k in call.keywords if k.arg}


def extract_params(path, fn, dpath):
    ph = set(re.findall(r"{(\w+)(?::[^}]*)?}", dpath))
    out = []
    args = fn.args
    pos = args.posonlyargs + args.args
    defaults = [None] * (len(pos) - len(args.defaults)) + list(args.defaults)
    allp = list(zip(pos, defaults)) + list(zip(args.kwonlyargs, args.kw_defaults))
    for a, d in allp:
        ann = unparse(a.annotation)
        if a.arg in ("self", "cls") or (ann or "").split(".")[-1] in ("Request", "Response", "BackgroundTasks", "WebSocket", "HTTPConnection"):
            continue
        entry = {"name": a.arg, "type": ann, "kind": None, "required": d is None, "default": None, "meta": {}}
        if d is not None:
            if isinstance(d, ast.Call):
                fnm = d.func.id if isinstance(d.func, ast.Name) else (d.func.attr if isinstance(d.func, ast.Attribute) else "")
                if fnm == "Depends":
                    entry["kind"] = "dependency"
                    entry["default"] = unparse(d)
                    out.append(entry)
                    continue
                if fnm in ("Query", "Path", "Header", "Cookie", "Form", "File", "Body"):
                    entry["kind"] = fnm.lower()
                    entry["meta"] = _kwsrc(d)
                    first = d.args[0] if d.args else None
                    entry["required"] = (first is not None and isinstance(first, ast.Constant) and first.value is Ellipsis) or (first is None and "default" not in entry["meta"] and not d.args)
                    if first is not None and not (isinstance(first, ast.Constant) and first.value is Ellipsis):
                        entry["default"] = unparse(first)
                        entry["required"] = False
                    elif "default" in entry["meta"]:
                        entry["default"] = entry["meta"]["default"]; entry["required"] = False
                    out.append(entry)
                    continue
            entry["default"] = unparse(d)
            entry["required"] = False
        if entry["kind"] is None:
            if a.arg in ph:
                entry["kind"] = "path"; entry["required"] = True
            elif ann and re.search(r"UploadFile", ann):
                entry["kind"] = "file"
            elif ann and re.search(r"AsyncSession|Session|User$", ann or ""):
                entry["kind"] = "internal"
            else:
                base = (ann or "").replace("Optional[", "").replace("]", "")
                entry["kind"] = "body_or_query"
                entry["model"] = base
        if ann and ("Optional" in ann or "None" in ann):
            entry["required"] = False if entry["kind"] != "path" else True
        out.append(entry)
    return out


if __name__ == "__main__":
    main()
