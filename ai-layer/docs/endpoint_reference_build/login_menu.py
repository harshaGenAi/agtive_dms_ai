"""Read-only: log in once per test account (the only write-type call), then GET /auth/menu and /users/me.
Credentials come from the ACCOUNTS env var and are never written to disk. Tokens are never printed or saved."""
import json, os, sys, urllib.request, urllib.error

BASE = "https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1"


def call(method, path, token=None, body=None):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except Exception:
            return e.code, {}
    except Exception as e:
        return 0, {"error": type(e).__name__}


def flat_menu(items, depth=0):
    out = []
    for it in items or []:
        perms = it.get("permissions") or {}
        view = any(str(k).lower() == "view" and v for k, v in perms.items())
        out.append({"module_id": it.get("module_id"), "name": it.get("name") or it.get("module_name"), "route": it.get("nav_route") or it.get("route"),
                    "view": view, "perms": sorted(k for k, v in perms.items() if v), "depth": depth})
        out += flat_menu(it.get("sub_links"), depth + 1)
    return out


accounts = json.loads(os.environ["ACCOUNTS"])
result = []
for a in accounts:
    s, b = call("POST", "/auth/login", body={"email": a["email"], "password": a["password"]})
    data = (b or {}).get("data") or {}
    tok = data.get("access_token")
    rec = {"label": a["label"], "login_status": s}
    if not tok:
        rec["note"] = "2FA or login failed: " + str((b or {}).get("message") or data.get("requires_2fa") or "")[:80]
        result.append(rec)
        continue
    rec["login_role"] = data.get("role")
    rec["login_org_type"] = data.get("org_type")
    s2, m = call("GET", "/auth/menu", tok)
    s3, me = call("GET", "/users/me", tok)
    med = (me or {}).get("data") or {}
    role = med.get("role")
    rec["me_role"] = role.get("name") if isinstance(role, dict) else role
    rec["me_role_id"] = role.get("role_id") if isinstance(role, dict) else None
    rec["me_org_type"] = med.get("org_type")
    rec["menu_status"] = s2
    rec["menu"] = flat_menu((m or {}).get("data") or [])
    result.append(rec)
json.dump(result, open("menus.json", "w"), indent=0)
for r in result:
    if "menu" in r:
        mods = [x["module_id"] + ":" + str(x["name"]) for x in r["menu"] if x["view"]]
        print(r["label"], "| role:", r["me_role"], r["me_role_id"], "| org:", r["me_org_type"], "| view modules (%d):" % len(mods), "; ".join(mods)[:400])
    else:
        print(r["label"], "|", r.get("login_status"), r.get("note"))
