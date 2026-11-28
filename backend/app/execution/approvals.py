from uuid import uuid4

from backend.app.integrations.service import send_slack_message
from backend.app.schemas import ApprovalRecord, RunRecord, RunStatus, TaskStatus, utc_now
from backend.app.store import store

def list_approvals() -> list[dict]:
    approvals = store.list("approvals")
    approvals.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return approvals


def create_slack_approval(channel: str, text: str) -> dict:
    if not channel.strip() or not text.strip() or len(text) > 20000:
        raise ValueError("Slack channel and message are required and must be within the supported size.")
    approval = ApprovalRecord(
        id=str(uuid4()), run_id="manual-action", task_id="slack-post", action="slack_post",
        preview=f"Channel: {channel.strip()}\n\n{text.strip()}",
        reason="Posting to Slack is an external action. Nothing will be sent until approved.",
    ).model_dump(mode="json")
    approval["action_payload"] = {"channel": channel.strip(), "text": text.strip()}
    store.put("approvals", approval["id"], approval)
    store.audit("user", "approval.requested", approval["id"], {"action": "slack_post", "channel": channel.strip()})
    return approval


async def decide_approval(approval_id: str, approve: bool, note: str | None = None) -> dict:
    approval = store.get("approvals", approval_id)
    if not approval:
        raise KeyError("Approval request not found.")
    if approval.get("status") != "pending":
        raise ValueError(f"Approval is already {approval.get('status')}.")

    approval["status"] = "approved" if approve else "rejected"
    approval["decided_at"] = utc_now()
    approval["decision_note"] = note
    store.put("approvals", approval_id, approval)
    store.audit("user", f"approval.{approval['status']}", approval_id, {"action": approval["action"], "note": note})

    if not approve:
        if approval.get("action") == "task_execution":
            raw_run = store.get("runs", approval["run_id"])
            if raw_run:
                run = RunRecord.model_validate(raw_run)
                for task in run.tasks:
                    if task.id == approval["task_id"]:
                        task.status = TaskStatus.DENIED
                        task.error = "Human approval was rejected; protected action was not run."
                        task.completed_at = utc_now()
                run.status = RunStatus.COMPLETED_WITH_ERRORS
                run.output = "A protected action was rejected. It was not executed."
                run.completed_at = utc_now()
                store.put("runs", run.id, run.model_dump(mode="json"))
        return approval

    if approval.get("action") == "slack_post":
        payload = approval.get("action_payload")
        if not isinstance(payload, dict):
            raise ValueError("Approved Slack request has no action payload.")
        result = await send_slack_message(payload["channel"], payload["text"])
        approval["execution"] = result
        store.put("approvals", approval_id, approval)
        store.audit("system", "action.executed", approval_id, {"action": "slack_post", "channel": result["channel"]})
        return approval

    if approval.get("action") == "task_execution":
        raw_run = store.get("runs", approval["run_id"])
        if not raw_run:
            raise KeyError("The related run no longer exists.")
        run = RunRecord.model_validate(raw_run)
        for task in run.tasks:
            if task.id == approval["task_id"]:
                task.status = TaskStatus.PENDING
                task.approval_required = False
                task.error = None
        run.status = RunStatus.WAITING_APPROVAL
        store.put("runs", run.id, run.model_dump(mode="json"))
        from backend.app.execution.engine import resume_run

        resume_run(run.id)
    return approval
