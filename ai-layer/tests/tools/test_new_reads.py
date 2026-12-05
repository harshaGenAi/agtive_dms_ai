"""The user-facing reads added from the endpoint list: parent products, returnable orders, categories, brands."""
import pytest

from app.session.context import UserContext
from tests.helpers import BASE_PATH, BY_NAME, invoke, ok_handler


class Seen:
    def __init__(self):
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        return ok_handler(request)


def ctx(org_type, role=None):
    return UserContext(token="t", user_id="u1", org_id="ORG1", org_type=org_type, role=role, allowed_modules=set())


# (tool, args, ctx, path the tool must call, query it must send)
CASES = [
    ("list_my_partners", {}, ctx("DEALER"), "/indents/my-partners", {}),
    ("list_my_partner_products", {"partner_id": "PRT1"}, ctx("DEALER"), "/indents/partner-products", {"partner_id": "PRT1"}),
    ("list_my_returnable_orders", {}, ctx("DEALER"), "/returns/orders", {}),
    ("get_my_returnable_order", {"order_id": "ORD9", "return_reason": "EXPIRED"}, ctx("DEALER"),
     "/returns/orders/ORD9", {"return_reason": "EXPIRED"}),
    ("list_sub_dealer_parent_products", {"parent_id": "DLR1"}, ctx("SUB_DEALER", "Sub-Dealer"),
     "/indents/parent-products", {"parent_id": "DLR1"}),
    ("list_sub_dealer_returnable_orders", {}, ctx("SUB_DEALER", "Sub-Dealer"), "/returns/orders", {}),
    ("get_sub_dealer_returnable_order", {"order_id": "ORD9"}, ctx("SUB_DEALER", "Sub-Dealer"), "/returns/orders/ORD9", {}),
    ("list_retailer_parent_products", {"parent_id": "DLR1"}, ctx("RETAILER", "Retailer"),
     "/indents/parent-products", {"parent_id": "DLR1"}),
    ("list_retailer_returnable_orders", {}, ctx("RETAILER", "Retailer"), "/returns/orders", {}),
    ("get_retailer_returnable_order", {"order_id": "ORD9"}, ctx("RETAILER", "Retailer"), "/returns/orders/ORD9", {}),
    # the catalog list tools look up names first (a second request), then make the main call: 25 rows unless a limit is given
    ("list_categories", {"only_roots": True}, ctx("PARTNER"), "/categories/", {"only_roots": "true", "limit": "25"}),
    ("list_brands", {"search": "abc"}, ctx("PARTNER"), "/brands/", {"search": "abc", "limit": "25"}),
]


@pytest.mark.parametrize("name,args,c,path,query", CASES, ids=[c[0] for c in CASES])
def test_tool_calls_the_right_get_endpoint(name, args, c, path, query):
    seen = Seen()
    msg = invoke(name, args, seen, ctx=c)
    assert msg.artifact["ok"] is True
    assert seen.requests and all(r.method == "GET" and r.headers["authorization"] == "Bearer t" for r in seen.requests)
    req = seen.requests[-1]                       # the main call; a tool may look something up first
    assert req.url.path == BASE_PATH + path
    assert dict(req.url.params) == query


def test_each_new_tool_is_offered_only_to_its_own_portal_and_role():
    roles = {"DEALER": "dealer", "SUB_DEALER": "sub-dealer", "RETAILER": "retailer", "PARTNER": "partner admin"}
    for name, _, c, _, _ in CASES:
        owner = c.org_type
        for portal, role in roles.items():
            offered = {t.name for t in __import__("tools").tools_for(portal, {m for m in
                       {(x.metadata or {}).get("module") for x in BY_NAME.values()} if m}, role)}
            assert (name in offered) == (portal == owner), f"{name} for {portal}"
