import asyncio
from uuid import uuid4

from backend.app.config import settings
from backend.app.graph.workflow import invoke_workforce_graph
from backend.app.schemas import RunCreate, RunRecord, RunStatus, TaskStatus, utc_now
from backend.app.store import store

_active: dict[str, asyncio.Task] = {}


async def _execute(run_id: str) -> None:
    try:
        raw = store.get("runs", run_id)
        if not raw:
            raise RuntimeError("Run record disappeared before execution.")
        run = RunRecord.model_validate(raw)
        result = await invoke_workforce_graph(run, run.tasks)
        store.audit("system", "run.finished", run.id, {"status": result.status})
    except asyncio.CancelledError:
        raw = store.get("runs", run_id)
        if raw:
            run = RunRecord.model_validate(raw)
            run.status = RunStatus.CANCELLED
            run.completed_at = utc_now()
            for task in run.tasks:
                if task.status in {TaskStatus.PENDING, TaskStatus.RUNNING}:
                    task.status = TaskStatus.CANCELLED
            store.put("runs", run.id, run.model_dump(mode="json"))
        raise
    except Exception as exc:
        raw = store.get("runs", run_id)
        if raw:
            run = RunRecord.model_validate(raw)
            run.status = RunStatus.FAILED
            run.error = f"{type(exc).__name__}: {exc}"
            run.completed_at = utc_now()
            store.put("runs", run.id, run.model_dump(mode="json"))
            store.audit("system", "run.failed", run.id, {"error": run.error})
    finally:
        _active.pop(run_id, None)


def _schedule(run_id: str) -> None:
    existing = _active.get(run_id)
    if existing and not existing.done():
        return
    _active[run_id] = asyncio.create_task(_execute(run_id), name=f"workforce-run-{run_id}")


def create_run(request: RunCreate) -> RunRecord:
    is_mock = settings.mock_mode if request.mock is None else request.mock
    run = RunRecord(
        id=str(uuid4()),
        request=request.request.strip(),
        project_id=request.project_id,
        room_id=request.room_id,
        agent_id=request.agent_id,
        permission_level=request.permission_level,
        mock=is_mock,
        status=RunStatus.QUEUED,
        attachment_id=request.attachment_id,
        timeout_seconds=request.timeout_seconds,
    )
    store.put("runs", run.id, run.model_dump(mode="json"))
    store.audit("user", "run.created", run.id, {"mock": is_mock, "permission_level": run.permission_level})
    _schedule(run.id)
    return run


def get_run(run_id: str) -> RunRecord | None:
    raw = store.get("runs", run_id)
    return RunRecord.model_validate(raw) if raw else None


def list_runs(limit: int = 100) -> list[RunRecord]:
    runs = [RunRecord.model_validate(item) for item in store.list("runs")]
    runs.sort(key=lambda item: item.created_at, reverse=True)
    return runs[:limit]


def cancel_run(run_id: str) -> RunRecord:
    run = get_run(run_id)
    if not run:
        raise KeyError("Run not found.")
    if run.status in {RunStatus.COMPLETED, RunStatus.COMPLETED_WITH_ERRORS, RunStatus.FAILED, RunStatus.CANCELLED}:
        return run
    run.status = RunStatus.CANCELLED
    run.completed_at = utc_now()
    store.put("runs", run.id, run.model_dump(mode="json"))
    active = _active.get(run_id)
    if active and not active.done():
        active.cancel()
    store.audit("user", "run.cancelled", run.id, {})
    return run


def resume_run(run_id: str) -> RunRecord:
    run = get_run(run_id)
    if not run:
        raise KeyError("Run not found.")
    if run.status not in {
        RunStatus.INTERRUPTED,
        RunStatus.FAILED,
        RunStatus.WAITING_APPROVAL,
        RunStatus.COMPLETED_WITH_ERRORS,
    }:
        raise ValueError(f"Run with status '{run.status}' cannot be resumed.")
    unresolved = [a for a in store.list("approvals") if a.get("run_id") == run_id and a.get("status") == "pending"]
    if unresolved:
        raise ValueError("Resolve pending approvals before resuming the run.")
    for task in run.tasks:
        if task.status in {TaskStatus.RUNNING, TaskStatus.ERROR}:
            task.status = TaskStatus.PENDING
            task.error = None
            task.completed_at = None
    run.status = RunStatus.QUEUED
    run.error = None
    run.completed_at = None
    store.put("runs", run.id, run.model_dump(mode="json"))
    store.audit("user", "run.resumed", run.id, {"remaining_tasks": [t.id for t in run.tasks if t.status == TaskStatus.PENDING]})
    _schedule(run.id)
    return run


def recover_interrupted_runs() -> None:
    for item in store.list("runs"):
        run = RunRecord.model_validate(item)
        if run.status not in {RunStatus.QUEUED, RunStatus.PLANNING, RunStatus.RUNNING}:
            continue
        run.status = RunStatus.INTERRUPTED
        run.error = "Process restarted while this run was active. Resume it after reviewing task status."
        for task in run.tasks:
            if task.status == TaskStatus.RUNNING:
                task.status = TaskStatus.PENDING
        store.put("runs", run.id, run.model_dump(mode="json"))
        store.audit("system", "run.interrupted", run.id, {})
