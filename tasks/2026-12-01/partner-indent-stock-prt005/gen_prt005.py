"""Writes tools-md-rows.md (TOOLS.md rows) and the PRT005 module file from the live tool registry. Run from ai-layer."""
import sys, pathlib
sys.path.insert(0, ".")
import tools

OUT = pathlib.Path("../tasks/2026-12-01/partner-indent-stock-prt005")
EP = {
 "get_indent_summary": "GET /indents/indent-summary", "list_indents": "GET /indents/list-indents", "get_indent": "GET /indents/get-indent/{indent_id}",
 "get_indent_analytics": "GET /indents/list-indents (read page by page; the backend /indents/analytics refuses a partner)", "list_indent_audit_logs": "GET /indents/audit-logs",
 "get_inventory_dashboard": "GET /inventories/dashboard; GET /inventories/entity/{org_id}/critical-alerts", "get_critical_stock_alerts": "GET /inventories/entity/{org_id}/critical-alerts",
 "get_stock_aging": "GET /inventories/entity/{org_id}/stock-aging", "list_warehouses": "GET /inventories/warehouses", "get_stock_report": "GET /inventories/entity/{org_id}/stock-report",
 "get_stock_totals": "GET /inventories/entity/{org_id}/stock-report", "get_stock_adjustments": "GET /inventories/entity/{org_id}/stock-adjustments",
 "get_stock_transfers": "GET /inventories/entity/{org_id}/stock-transfers", "get_inventory_analytics": "GET /inventories/analytics", "get_inventory_audit_logs": "GET /inventories/audit-logs",
 "list_warehouse_details": "GET /inventories/warehouses-management; GET /inventories/warehouses", "list_warehouse_managers": "GET /inventories/warehouses-management/managers",
}
GROUPS = [("Indents", ["get_indent_summary", "list_indents", "get_indent", "get_indent_analytics", "list_indent_audit_logs"]),
          ("Inventory", ["get_inventory_dashboard", "get_critical_stock_alerts", "get_stock_aging", "list_warehouses", "get_stock_report", "get_stock_totals",
                         "get_stock_adjustments", "get_stock_transfers", "get_inventory_analytics", "get_inventory_audit_logs"]),
          ("Warehouse", ["list_warehouse_details", "list_warehouse_managers"])]
by = {t.name: t for t in tools.REGISTRY}


def inputs(t):
    props = t.args_schema.model_json_schema().get("properties", {}) if hasattr(t.args_schema, "model_json_schema") else t.args_schema.get("properties", {})
    return "<br>".join(f"`{k}` ({v.get('type', 'text')}, optional): {v.get('description', '')}" for k, v in props.items()) or "None"


rows = []
for title, names in GROUPS:
    rows.append(f"## {title} (menu module PRT005)\n\n| Tool | What it does | Inputs | Output | Backend endpoint |\n|---|---|---|---|---|")
    for n in names:
        d = " ".join(by[n].description.split())
        rows.append(f"| `{n}` | {d} | {inputs(by[n])} | See the description: the fields, the worked-out fields and the note totals are listed there. | `{EP[n]}` |")
    rows.append("")
(OUT / "tools-md-rows.md").write_text("# TOOLS.md rows for PRT005 (Indent & Stock): paste over the rows of the same tools\n\n" + "\n".join(rows), encoding="utf-8")
print("rows written")
