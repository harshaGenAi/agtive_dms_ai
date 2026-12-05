"""Made-up influencer tickets for tests/test_influencer_support.py, behind a fake backend.

The routes are the farmer and FPO ones (support_service/router.py scopes an influencer to its own user id), so the ticket rows and the
fake routes come from tests/fpo_content_support_fixture.py; only who raised the ticket (INFLUENCER) and who it is assigned to (a
retailer) change. "Today" is 2026-12-04.
"""
from __future__ import annotations

from tests.fixtures.fpo import content_support as base

TODAY = base.TODAY
PHONE, EMAIL = base.PHONE, base.EMAIL
day = base.day
CONTACT = base.CONTACT


def _influencer(t):
    t = dict(t, raised_by_org_type="INFLUENCER", raised_by_org_id="user-inf", raised_by_name="Ravi Influencer",
             raised_by_code="INF001", raised_by_user_name="Ravi")
    if t.get("assigned_role"):
        t.update(assigned_role="RETAILER", assigned_name="Kisan Agro Shop", assigned_code="R1")
    return t


def make_tickets(extra=125):
    return [_influencer(t) for t in base.make_tickets(extra)]


TICKETS = make_tickets()


class Backend(base.Backend):
    def __init__(self, tickets=None, broken_dashboard=False):
        super().__init__(TICKETS if tickets is None else tickets, broken_dashboard)
