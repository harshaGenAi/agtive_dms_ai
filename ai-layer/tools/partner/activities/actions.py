"""Activity approval actions (PRT006): activity_service/router.py, Partner Admin only.

BUILT BUT NOT BOUND. These tools change data (POST), so they use @partner_action_tool, which does
not add them to REGISTRY, and this module is deliberately NOT imported in partner/__init__.py.
tools_for() therefore never offers them to the model. Do not bind them until a confirmation step
(show what will change, wait for an explicit yes) is in place in the chat loop.

The backend enforces the role (_svc_admin -> Partner Admin) and scopes the activity to the
caller's partner, so a non-admin or another partner's activity gets a refusal from the backend.
"""
from langchain_core.runnables import RunnableConfig

from tools._base import Required, Text, partner_action_tool, write_call

_ID = Required("Activity id as shown in list_activities, for example ACT00001")


@partner_action_tool(module="PRT006")
async def approve_activity(config: RunnableConfig, activity_id: _ID, remarks: Text("Optional note recorded with the approval") = None):
    """CHANGES DATA. Approves one pending activity, with an optional remark. Partner Admin only. Call only after the user has explicitly confirmed this exact activity. Needs the activity id from list_activities."""
    return await write_call(config, "/activities/{activity_id}/approve", dict(
            activity_id=activity_id, remarks=remarks), ("remarks",))


@partner_action_tool(module="PRT006")
async def reject_activity(config: RunnableConfig, activity_id: _ID, reason: Required("Why the activity is rejected")):
    """CHANGES DATA. Rejects one pending activity and records the reason. Partner Admin only. Call only after the user has explicitly confirmed this exact activity and reason. Needs the activity id from list_activities."""
    return await write_call(config, "/activities/{activity_id}/reject", dict(
            activity_id=activity_id, reason=reason), ("reason",))


@partner_action_tool(module="PRT006")
async def complete_activity(config: RunnableConfig, activity_id: _ID, remarks: Text("Optional note recorded with the completion") = None):
    """CHANGES DATA. Approves a pending completion request and marks the activity completed, with an optional remark. Partner Admin only. Call only after the user has explicitly confirmed this exact activity. Needs the activity id."""
    return await write_call(config, "/activities/{activity_id}/complete", dict(
            activity_id=activity_id, remarks=remarks), ("remarks",))


@partner_action_tool(module="PRT006")
async def reject_activity_completion(config: RunnableConfig, activity_id: _ID, reason: Required("Why the completion request is rejected")):
    """CHANGES DATA. Rejects a pending completion request on an activity and records the reason. Partner Admin only. Call only after the user has explicitly confirmed this exact activity and reason. Needs the activity id."""
    return await write_call(config, "/activities/{activity_id}/reject-completion", dict(
            activity_id=activity_id, reason=reason), ("reason",))
