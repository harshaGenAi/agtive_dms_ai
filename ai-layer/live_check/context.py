"""The live data a run works from: every order, the orders picked for the questions, the audit log and the
status history of the open orders. Read once, before any question is asked."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from live_check import truth as T
from live_check.client import Backend

MAX_TRACKED = 60


@dataclass
class Context:
    orders: list[dict[str, Any]]
    today: date
    tracking: dict[str, dict[str, Any]] = field(default_factory=dict)     # order_id -> raw tracking
    audit: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)       # the backend's own order-summary
    picks: dict[str, Any] = field(default_factory=dict)

    @property
    def universe(self) -> list[str]:
        return [o["order_number"] for o in self.orders]

    @property
    def month_start(self) -> date:
        return self.today.replace(day=1)

    @property
    def last_month(self) -> tuple[date, date]:
        end = self.month_start - timedelta(days=1)
        return end.replace(day=1), end

    def warnings(self) -> list[str]:
        """Disagreements inside the backend itself, so a FAIL caused by them can be told from a model mistake."""
        found = []
        if self.summary and int(self.summary.get("total") or 0) != len(self.orders):
            counts = T.status_counts(self.orders)
            found.append(f"The backend disagrees with itself: order-summary says {self.summary.get('total')} orders, list-orders returns "
                         f"{len(self.orders)}. Questions answered from the summary (A1 to A4) are checked against the summary; "
                         f"questions answered from the list are checked against the list. List statuses: {dict(counts)}.")
        return found

    def order(self, number: str) -> dict[str, Any]:
        return next(o for o in self.orders if o["order_number"] == number)


def pick(orders: list[dict[str, Any]], today: date) -> dict[str, Any]:
    """Concrete things for the question prompts to name. A pick is None when the data has none (that question is skipped)."""
    open_orders = [o for o in orders if T.is_open(o)]
    in_transit = [o for o in open_orders if o["order_status"] == "In Transit"]
    delivered = [o for o in orders if T.delivered_on(o)]
    cancelled = [o for o in orders if T.is_cancelled(o)]
    with_indent = [o for o in orders if o.get("source_indent_id")]
    dealers = Counter(o.get("dealer_name") for o in orders if o.get("requester_type") not in ("FARMER", "FPO", "INFLUENCER", "CUSTOMER")
                      and o.get("dealer_name"))
    products = T.product_totals(orders)
    statuses = Counter(o["order_status"] for o in open_orders)
    return {
        "open_order": (in_transit or open_orders or [None])[0],
        "delivered_order": delivered[0] if delivered else None,
        "cancelled_order": cancelled[0] if cancelled else None,
        "indent_order": with_indent[0] if with_indent else None,
        "dealer": dealers.most_common(1)[0][0] if dealers else None,
        "product": max(products, key=lambda p: products[p]["quantity"]) if products else None,
        "open_status": statuses.most_common(1)[0][0] if statuses else None,
        "territory": (Counter(o.get("territory") for o in orders if o.get("territory")).most_common(1) or [(None, 0)])[0][0],
    }


async def build(backend: Backend) -> Context:
    orders = await backend.all_orders()
    today = T.today_ist()
    picks = pick(orders, today)
    ctx = Context(orders=orders, today=today, picks=picks)

    wanted = [picks[k] for k in ("open_order", "delivered_order", "cancelled_order") if picks[k]]
    open_orders = sorted((o for o in orders if T.is_open(o)), key=lambda o: str(o.get("updated_at") or ""))[:MAX_TRACKED]
    for o in wanted + open_orders:
        if o["order_id"] not in ctx.tracking:
            try:
                ctx.tracking[o["order_id"]] = await backend.tracking(o["order_id"])
            except Exception:                      # one unreadable order must not stop the run
                ctx.tracking[o["order_id"]] = {}
    try:
        ctx.audit = await backend.audit_logs()
    except Exception:
        ctx.audit = []
    try:
        ctx.summary = await backend.summary()
    except Exception:
        ctx.summary = {}
    return ctx
