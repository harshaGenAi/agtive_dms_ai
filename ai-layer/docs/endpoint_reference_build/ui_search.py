"""Text search of the local frontend source (dms_ui-main, last changed Nov 19) for API path strings."""
import json, os, re, collections

SRC = r"d:/Projects/poc/project-analyzer/dms_ui-main/src"
STR = re.compile(r"""(['"`])(/[A-Za-z0-9_\-/${}.:?=&]*)\1""")
CONST = re.compile(r"""const\s+(\w+)\s*=\s*(['"`])(/[A-Za-z0-9_\-/]*)\2""")


def norm(p):
    p = p.split("?")[0]
    p = re.sub(r"\$\{[^}]*\}", "{}", p)
    p = re.sub(r"{[^}/]+}", "{}", p)
    p = re.sub(r"/+", "/", p)
    return p.rstrip("/") or "/"


def label(path):
    rel = path.replace("\\", "/").replace(SRC + "/", "")
    parts = rel.split("/")
    if parts[0] == "api's" and len(parts) > 1:
        return "api layer: " + parts[1]
    if parts[0] == "features" and len(parts) > 1:
        return "feature: " + parts[1]
    if parts[0] == "portals" and len(parts) > 1:
        return "portal: " + parts[1]
    if parts[0] == "services":
        return "services: " + parts[-1]
    return parts[0]


hits = collections.defaultdict(set)   # normalised path -> labels
for dp, dn, fn in os.walk(SRC):
    dn[:] = [d for d in dn if d not in ("node_modules", "assets", "i18n")]
    for f in fn:
        if not f.endswith((".js", ".jsx", ".ts", ".tsx")):
            continue
        p = os.path.join(dp, f)
        t = open(p, encoding="utf8", errors="replace").read()
        consts = {m.group(1): m.group(3) for m in CONST.finditer(t)}
        lab = label(p)
        for m in re.finditer(r"""(['"`])([^'"`\n]*\$\{(?:BASE_URL|BASE|API_BASE|BASE_PATH)\}[^'"`\n]*)\1""", t):
            s = m.group(2)
            for k, v in consts.items():
                s = s.replace("${" + k + "}", v)
            if s.startswith("/"):
                hits[norm(s)].add(lab)
        for m in STR.finditer(t):
            s = m.group(2)
            if len(s) > 2 and re.match(r"^/[a-z]", s):
                hits[norm(s)].add(lab)
        for k, v in consts.items():
            hits[norm(v)].add(lab)

rows = json.load(open("rows_full.json"))["rows"]
out = {}
for r in rows:
    p = r["path"]
    short = re.sub(r"^/api/v1", "", p) or "/"
    k = norm(short)
    labs = hits.get(k)
    if labs:
        out[r["id"]] = sorted(labs)[:4]
json.dump(out, open("ui_hits.json", "w"))
print("frontend path strings:", len(hits), "| rows with a source hit:", len(out), "of", len(rows))
c = collections.Counter(l for v in out.values() for l in v)
print(c.most_common(12))
