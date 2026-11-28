import asyncio
from datetime import datetime, timedelta, timezone
from backend.app.execution.engine import create_run
from backend.app.schemas import RunCreate, RunRecord, WorkflowCreate, WorkflowRecord
from backend.app.store import store


def create_workflow(request: WorkflowCreate) -> WorkflowRecord:
    workflow = WorkflowRecord(**request.model_dump())
    store.put("workflows", workflow.id, workflow.model_dump(mode="json"))
    store.audit("user", "workflow.created", workflow.id, {"interval_minutes": workflow.interval_minutes})
    return workflow


def list_workflows() -> list[WorkflowRecord]:
    return [WorkflowRecord.model_validate(item) for item in store.list("workflows")]


def update_workflow(workflow_id: str, active: bool) -> WorkflowRecord:
    raw = store.get("workflows", workflow_id)
    if not raw:
        raise KeyError("Workflow not found.")
    workflow = WorkflowRecord.model_validate(raw)
    workflow.active = active
    store.put("workflows", workflow.id, workflow.model_dump(mode="json"))
    store.audit("user", "workflow.resumed" if active else "workflow.paused", workflow.id, {})
    return workflow


def run_workflow_now(workflow_id: str) -> RunRecord:
    raw = store.get("workflows", workflow_id)
    if not raw:
        raise KeyError("Workflow not found.")
    workflow = WorkflowRecord.model_validate(raw)
    run = create_run(
        RunCreate(
            request=workflow.request,
            project_id=f"workflow-{workflow.id}",
            permission_level=workflow.permission_level,
            mock=None,
        )
    )
    workflow.last_run_id = run.id
    workflow.last_error = None
    store.put("workflows", workflow.id, workflow.model_dump(mode="json"))
    store.audit("user", "workflow.run_requested", workflow.id, {"run_id": run.id})
    return run


async def scheduler_loop() -> None:
    while True:
        now = datetime.now(timezone.utc)
        for raw in store.list("workflows"):
            workflow = WorkflowRecord.model_validate(raw)
            if workflow.last_run_id:
                last_run = store.get("runs", workflow.last_run_id)
                if last_run and last_run.get("status") in {"failed", "completed_with_errors"}:
                    failure = last_run.get("error") or "; ".join(
                        task.get("error", "")
                        for task in last_run.get("tasks", [])
                        if task.get("error")
                    ) or "The scheduled run completed with errors."
                    if workflow.last_error != failure:
                        workflow.last_error = failure
                        store.put("workflows", workflow.id, workflow.model_dump(mode="json"))
                elif last_run and last_run.get("status") == "completed" and workflow.last_error:
                    workflow.last_error = None
                    store.put("workflows", workflow.id, workflow.model_dump(mode="json"))
            try:
                due_at = datetime.fromisoformat(workflow.next_run_at)
            except ValueError:
                continue
            if not workflow.active or due_at > now:
                continue
            try:
                run = create_run(
                    RunCreate(
                        request=workflow.request,
                        project_id=f"workflow-{workflow.id}",
                        permission_level=workflow.permission_level,
                        mock=None,
                    )
                )
                workflow.last_run_id = run.id
                workflow.last_error = None
            except Exception as exc:
                workflow.last_error = f"{type(exc).__name__}: {exc}"
            workflow.next_run_at = (now + timedelta(minutes=workflow.interval_minutes)).isoformat()
            store.put("workflows", workflow.id, workflow.model_dump(mode="json"))
        await asyncio.sleep(10)
