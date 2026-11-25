import json
J = json.load(open("final.json"))
R = json.load(open("routes_raw.json")); F = json.load(open("rows_full.json"))["rows"]
mounted = [r for r in R if r["mounts"]]
merged = sum(len(r["defs"]) - 1 for r in F)
J["meta"]["recon"] = {"defs": len(R), "unmounted": len(R) - len(mounted), "mounted": len(mounted), "merged": merged, "rows": len(F),
                      "extra": len(F) - (len(mounted) - merged)}
json.dump(J, open("final.json", "w"), default=list)
print(J["meta"]["recon"])
