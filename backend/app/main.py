import asyncio
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from backend.app.agents.registry import create_agent, create_from_description, list_agents, seed_agents_and_rooms, update_agent
from backend.app.config import settings
from backend.app.execution.approvals import create_slack_approval, decide_approval, list_approvals
from backend.app.execution.engine import (
    cancel_run,
    create_run,
    get_run,
    list_runs,
    recover_interrupted_runs,
    resume_run,
)
from backend.app.execution.scheduler import (
    create_workflow,
    list_workflows,
    run_workflow_now,
    scheduler_loop,
    update_workflow,
)
from backend.app.graph.workflow import close_graph, initialize_graph
from backend.app.integrations.service import (
    inspect_github_repository,
    integration_statuses,
    test_slack,
    test_tavily,
)
from backend.app.llm.provider import model_status
from backend.app.llm.provider import _create_chat_model
from backend.app.memory.manager import memory_manager
from backend.app.rooms import add_room_message, append_agent_message, list_agent_messages, list_room_messages
from backend.app.schemas import (
    AgentCreate,
    AgentDefinition,
    ApprovalDecision,
    GithubInspectRequest,
    MemoryWrite,
    ModelConfigUpdate,
    RoomDefinition,
    RoomMessageCreate,
    RoomUpdate,
    RunCreate,
    SlackActionPreview,
    WorkflowCreate,
)
from backend.app.skills.catalog import list_skills
from backend.app.store import store


@asynccontextmanager
async def lifespan(_: FastAPI):
    seed_agents_and_rooms()
    recover_interrupted_runs()
    await initialize_graph()
    scheduler = asyncio.create_task(scheduler_loop(), name="workforce-scheduler")
    try:
        yield
    finally:
        scheduler.cancel()
        try:
            await scheduler
        except asyncio.CancelledError:
            pass
        await close_graph()


app = FastAPI(
    title="OpenCrewBot Workforce API",
    version="0.2.0",
    description="Local LangGraph task-orchestration service for the OpenCrewBot application.",
    lifespan=lifespan,
)
allowed_origins = [
    "http://127.0.0.1:3000",
    "http://localhost:3000",
    *(
        origin.strip()
        for origin in os.getenv("OPENCREWBOT_ALLOWED_ORIGINS", "").split(",")
        if origin.strip()
    ),
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
)


def _http_error(error: Exception) -> HTTPException:
    if isinstance(error, KeyError):
        return HTTPException(status_code=404, detail=str(error).strip("'"))
    if isinstance(error, ValueError):
        return HTTPException(status_code=400, detail=str(error))
    if isinstance(error, FileNotFoundError):
        return HTTPException(status_code=404, detail=str(error))
    return HTTPException(status_code=502, detail=f"{type(error).__name__}: {error}")


@app.get("/api/v1/health")
async def health() -> dict[str, Any]:
    return {
        "ok": True,
        "service": "OpenCrewBot Workforce",
        "mode": "mock" if settings.mock_mode else "live",
        "provider": model_status(),
        "data_dir": str(settings.data_dir),
    }


@app.get("/api/v1/agents")
async def agents() -> list[dict[str, Any]]:
    return list_agents()


@app.post("/api/v1/agents", status_code=201)
async def add_agent(agent: AgentDefinition) -> dict[str, Any]:
    try:
        return create_agent(agent).model_dump(mode="json")
    except Exception as exc:
        raise _http_error(exc) from exc


@app.put("/api/v1/agents/{agent_id}")
async def edit_agent(agent_id: str, agent: AgentDefinition) -> dict[str, Any]:
    try:
        return update_agent(agent_id, agent).model_dump(mode="json")
    except Exception as exc:
        raise _http_error(exc) from exc


@app.post("/api/v1/agents/generate", status_code=201)
async def generate_agent(request: AgentCreate) -> dict[str, Any]:
    try:
        return (await create_from_description(request)).model_dump(mode="json")
    except Exception as exc:
        raise _http_error(exc) from exc


@app.get("/api/v1/agents/{agent_id}/messages")
async def agent_messages(agent_id: str, limit: int = 200) -> list[dict[str, Any]]:
    if not store.get("agents", agent_id):
        raise HTTPException(status_code=404, detail="Agent not found.")
    return list_agent_messages(agent_id, max(1, min(limit, 500)))


@app.post("/api/v1/agents/{agent_id}/messages", status_code=202)
async def send_agent_message(agent_id: str, message: RoomMessageCreate) -> dict[str, Any]:
    agent = store.get("agents", agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")
    user_message = append_agent_message(agent_id, "user", "owner", "You", message.content)
    run = create_run(RunCreate(
        request=message.content,
        project_id=f"agent-{agent_id}",
        agent_id=agent_id,
        permission_level="ask_first",
    ))
    user_message["run_id"] = run.id
    store.put("agent_messages", user_message["id"], user_message)
    store.audit("user", "agent.message_sent", agent_id, {"run_id": run.id, "message_id": user_message["id"]})
    return {"message": user_message, "run": run.model_dump(mode="json")}


@app.get("/api/v1/rooms")
async def rooms() -> list[dict[str, Any]]:
    return store.list("rooms")


@app.post("/api/v1/rooms", status_code=201)
async def add_room(room: RoomDefinition) -> dict[str, Any]:
    agent_ids = {agent["id"] for agent in list_agents()}
    unknown = set(room.member_ids) - agent_ids
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown room members: {', '.join(sorted(unknown))}")
    store.put("rooms", room.id, room.model_dump(mode="json"))
    store.audit("user", "room.created", room.id, {"members": room.member_ids})
    return room.model_dump(mode="json")


@app.put("/api/v1/rooms/{room_id}")
async def edit_room(room_id: str, update: RoomUpdate) -> dict[str, Any]:
    existing = store.get("rooms", room_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Room not found.")
    agent_ids = {agent["id"] for agent in list_agents()}
    unknown = set(update.member_ids) - agent_ids
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown room members: {', '.join(sorted(unknown))}")
    updated = {**existing, **update.model_dump(), "id": room_id}
    updated["member_ids"] = list(dict.fromkeys(updated["member_ids"]))
    store.put("rooms", room_id, updated)
    store.audit("user", "room.updated", room_id, {"members": updated["member_ids"]})
    return updated


@app.get("/api/v1/rooms/{room_id}/messages")
async def room_messages(room_id: str, limit: int = 200) -> list[dict[str, Any]]:
    if not store.get("rooms", room_id):
        raise HTTPException(status_code=404, detail="Room not found.")
    return list_room_messages(room_id, max(1, min(limit, 500)))


@app.post("/api/v1/rooms/{room_id}/messages", status_code=202)
async def send_room_message(room_id: str, message: RoomMessageCreate) -> dict[str, Any]:
    room = store.get("rooms", room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found.")
    if not room.get("member_ids"):
        raise HTTPException(status_code=400, detail="Add at least one agent to the room before starting work.")
    user_message = add_room_message(room_id, "user", "owner", "You", message.content)
    run = create_run(
        RunCreate(
            request=message.content,
            project_id=f"room-{room_id}",
            room_id=room_id,
            permission_level="ask_first",
        )
    )
    store.audit("user", "room.message_sent", room_id, {"run_id": run.id, "message_id": user_message["id"]})
    return {"message": user_message, "run": run.model_dump(mode="json")}


@app.get("/api/v1/skills")
async def skills() -> list[dict[str, str]]:
    return list_skills()


@app.get("/api/v1/runs")
async def runs(limit: int = 100) -> list[dict[str, Any]]:
    return [run.model_dump(mode="json") for run in list_runs(max(1, min(limit, 500)))]


@app.post("/api/v1/runs", status_code=202)
async def start_run(request: RunCreate) -> dict[str, Any]:
    if request.attachment_id and not (settings.upload_dir / f"{request.attachment_id}.csv").is_file():
        raise HTTPException(status_code=404, detail="Uploaded CSV not found.")
    return create_run(request).model_dump(mode="json")


@app.get("/api/v1/runs/{run_id}")
async def run_detail(run_id: str) -> dict[str, Any]:
    run = get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    return run.model_dump(mode="json")


@app.post("/api/v1/runs/{run_id}/cancel")
async def stop_run(run_id: str) -> dict[str, Any]:
    try:
        return cancel_run(run_id).model_dump(mode="json")
    except Exception as exc:
        raise _http_error(exc) from exc


@app.post("/api/v1/runs/{run_id}/resume", status_code=202)
async def continue_run(run_id: str) -> dict[str, Any]:
    try:
        return resume_run(run_id).model_dump(mode="json")
    except Exception as exc:
        raise _http_error(exc) from exc


@app.get("/api/v1/approvals")
async def approvals() -> list[dict[str, Any]]:
    return list_approvals()


@app.post("/api/v1/approvals/{approval_id}")
async def decide(approval_id: str, decision: ApprovalDecision) -> dict[str, Any]:
    try:
        return await decide_approval(approval_id, decision.approve, decision.note)
    except Exception as exc:
        raise _http_error(exc) from exc


@app.post("/api/v1/actions/slack/preview", status_code=202)
async def preview_slack_action(request: SlackActionPreview) -> dict[str, Any]:
    try:
        approval = create_slack_approval(request.channel, request.text)
        return {"approval": approval, "message": "Preview created. No Slack message has been sent; it requires an explicit approval decision."}
    except Exception as exc:
        raise _http_error(exc) from exc


@app.get("/api/v1/memories/{scope}/{scope_id}")
async def read_memory(scope: str, scope_id: str) -> dict[str, Any]:
    try:
        return memory_manager.read(scope, scope_id)
    except Exception as exc:
        raise _http_error(exc) from exc


@app.put("/api/v1/memories/{scope}/{scope_id}")
async def write_memory(scope: str, scope_id: str, request: MemoryWrite) -> dict[str, Any]:
    try:
        return memory_manager.write(scope, scope_id, request.content, request.reason)
    except Exception as exc:
        raise _http_error(exc) from exc


@app.get("/api/v1/integrations")
async def integrations() -> list[dict[str, Any]]:
    return integration_statuses()


@app.post("/api/v1/integrations/github/inspect")
async def github_inspect(request: GithubInspectRequest) -> dict[str, Any]:
    try:
        return await inspect_github_repository(request.url)
    except Exception as exc:
        raise _http_error(exc) from exc


@app.post("/api/v1/integrations/{integration_id}/test")
async def test_integration(integration_id: str) -> dict[str, Any]:
    """Run the read-only connection check requested by the workforce UI."""
    try:
        if integration_id == "github":
            return {
                "ok": True,
                "source": "GitHub public API integration",
                "mode": "live read-only public repository access",
                "message": "Enter a public repository URL below to inspect it. Private repositories require GITHUB_TOKEN.",
            }
        if integration_id == "slack":
            return await test_slack()
        if integration_id == "tavily":
            return await test_tavily()
        raise ValueError(f"No connection test is available for '{integration_id}'.")
    except Exception as exc:
        raise _http_error(exc) from exc


@app.get("/api/v1/models")
async def models() -> dict[str, Any]:
    return {
        **model_status(),
        "supported_providers": ["ollama", "openai", "openai-compatible", "google-genai"],
        "cost_tracking": "Hosted provider cost is not calculated by this local workforce service.",
    }


@app.put("/api/v1/models")
async def update_models(request: ModelConfigUpdate) -> dict[str, Any]:
    config = request.model_dump()
    if config["input_cost_usd_per_million"] is None:
        config["input_cost_usd_per_million"] = settings.llm_input_cost_usd_per_million
    if config["output_cost_usd_per_million"] is None:
        config["output_cost_usd_per_million"] = settings.llm_output_cost_usd_per_million
    store.put("configuration", "llm", config)
    for raw in store.list("agents"):
        raw["provider"] = request.provider
        raw["model"] = request.model
        if request.ollama_base_url:
            raw["ollama_base_url"] = request.ollama_base_url
        store.put("agents", raw["id"], raw)
    _create_chat_model.cache_clear()
    store.audit("user", "model.default_updated", "llm", {"provider": request.provider, "model": request.model})
    configured = {
        "ollama": True,
        "openai": bool(settings.openai_api_key),
        "openai-compatible": bool(settings.openai_api_key),
        "google-genai": bool(settings.google_api_key),
    }.get(request.provider, False)
    return {
        **config,
        "configured": configured,
        "mode": "mock" if settings.mock_mode else "live",
        "note": "The connection is not verified until a model call succeeds.",
    }


@app.get("/api/v1/workflows")
async def workflows() -> list[dict[str, Any]]:
    return [workflow.model_dump(mode="json") for workflow in list_workflows()]


@app.post("/api/v1/workflows", status_code=201)
async def add_workflow(request: WorkflowCreate) -> dict[str, Any]:
    return create_workflow(request).model_dump(mode="json")


@app.post("/api/v1/workflows/{workflow_id}/run", status_code=202)
async def run_workflow(workflow_id: str) -> dict[str, Any]:
    try:
        return run_workflow_now(workflow_id).model_dump(mode="json")
    except Exception as exc:
        raise _http_error(exc) from exc


@app.patch("/api/v1/workflows/{workflow_id}")
async def toggle_workflow(workflow_id: str, active: bool) -> dict[str, Any]:
    try:
        return update_workflow(workflow_id, active).model_dump(mode="json")
    except Exception as exc:
        raise _http_error(exc) from exc


@app.get("/api/v1/history")
async def history(limit: int = 200) -> dict[str, Any]:
    return {
        "runs": [run.model_dump(mode="json") for run in list_runs(max(1, min(limit, 500)))],
        "audit": store.list_audit(max(1, min(limit, 500))),
    }


@app.post("/api/v1/files/csv", status_code=201)
async def upload_csv(file: UploadFile = File(...)) -> dict[str, Any]:
    if not file.filename or Path(file.filename).suffix.lower() != ".csv":
        raise HTTPException(status_code=400, detail="Upload a .csv file.")
    content = await file.read(10 * 1024 * 1024 + 1)
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="CSV uploads are limited to 10 MB.")
    try:
        import io
        import pandas as pd

        pd.read_csv(io.BytesIO(content), nrows=5)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid CSV: {exc}") from exc
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    attachment_id = str(uuid.uuid4())
    target = settings.upload_dir / f"{attachment_id}.csv"
    target.write_bytes(content)
    store.audit(
        "user",
        "spreadsheet.uploaded",
        attachment_id,
        {"filename": Path(file.filename).name, "bytes": len(content)},
    )
    return {"id": attachment_id, "filename": Path(file.filename).name, "size_bytes": len(content)}
