import asyncio
import json
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph

from backend.app.config import settings
from backend.app.graph.evidence import gather_evidence
from backend.app.graph.planner import plan_request
from backend.app.graph.state import WorkforceState
from backend.app.llm.provider import ainvoke_with_fallback, estimate_cost_usd, response_text
from backend.app.memory.manager import memory_manager
from backend.app.rooms import append_agent_message, append_final_result, append_task_result, list_room_messages
from backend.app.schemas import RunRecord, RunStatus, TaskRecord, TaskStatus, utc_now
from backend.app.skills.catalog import get_skill
from backend.app.store import store

_checkpoint_context = None
_compiled_graph = None


def _builder():
    builder = StateGraph(WorkforceState)
    builder.add_node("plan", _plan_node)
    builder.add_node("execute", _execute_node)
    builder.add_node("synthesize", _synthesize_node)
    builder.add_edge(START, "plan")
    builder.add_edge("plan", "execute")
    builder.add_edge("execute", "synthesize")
    builder.add_edge("synthesize", END)
    return builder


async def initialize_graph():
    global _checkpoint_context, _compiled_graph
    if _compiled_graph is not None:
        return _compiled_graph
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    _checkpoint_context = AsyncSqliteSaver.from_conn_string(
        str(settings.data_dir / "langgraph-checkpoints.sqlite3")
    )
    checkpointer = await _checkpoint_context.__aenter__()
    await checkpointer.setup()
    _compiled_graph = _builder().compile(checkpointer=checkpointer)
    return _compiled_graph


async def close_graph():
    global _checkpoint_context, _compiled_graph
    if _checkpoint_context is not None:
        await _checkpoint_context.__aexit__(None, None, None)
    _checkpoint_context = None
    _compiled_graph = None


async def _plan_node(state: WorkforceState) -> dict[str, Any]:
    run = RunRecord.model_validate(state["run"])
    store.put("runs", run.id, run.model_dump(mode="json") | {"status": RunStatus.PLANNING.value})
    tasks = state.get("tasks") or [task.model_dump(mode="json") for task in await plan_request(run.request, run.mock, run.room_id, run.agent_id)]
    current = RunRecord.model_validate(store.get("runs", run.id) or run.model_dump(mode="json"))
    current.status = RunStatus.RUNNING
    current.started_at = current.started_at or utc_now()
    current.tasks = [TaskRecord.model_validate(task) for task in tasks]
    store.put("runs", current.id, current.model_dump(mode="json"))
    return {"run": current.model_dump(mode="json"), "tasks": [task.model_dump(mode="json") for task in current.tasks]}


async def _run_single_task(
    run: RunRecord,
    task: TaskRecord,
    dependency_outputs: list[dict[str, str]] | None = None,
) -> TaskRecord:
    agent = store.get("agents", task.assigned_agent_id)
    skill = get_skill(task.skill)
    if not agent:
        task.status = TaskStatus.ERROR
        task.error = f"Assigned agent '{task.assigned_agent_id}' no longer exists."
        task.completed_at = utc_now()
        return task
    if task.approval_required and run.permission_level != "full_access":
        task.status = TaskStatus.WAITING_APPROVAL
        task.error = "Human approval is required before this task can proceed."
        return task
    task.status = TaskStatus.RUNNING
    task.started_at = task.started_at or utc_now()
    task.attempts += 1
    try:
        if run.mock:
            task.output = (
                "MOCK MODE — no live model, web source, spreadsheet, or external integration was used. "
                f"This is a simulation of the assigned work only. Request: {run.request}"
            )
        else:
            agent_tools = set(agent.get("tools", []))
            evidence = await gather_evidence(run.request, task.skill, run.attachment_id, agent_tools)
            agent_memory = memory_manager.read("agent", task.assigned_agent_id)["content"]
            project_memory = memory_manager.read("project", run.project_id)["content"]
            user_memory = memory_manager.read("user", "default")["content"]
            room_memory = memory_manager.read("room", run.room_id)["content"] if run.room_id else ""
            room_history = list_room_messages(run.room_id, 12) if run.room_id else []
            room_context = "\n".join(
                f"{message['author_name']}: {message['content'][:1200]}" for message in room_history
            )[-8000:]
            prompt = (Path(__file__).resolve().parents[3] / "prompts" / "task_worker.md").read_text(encoding="utf-8")
            response = await ainvoke_with_fallback(
                [
                    SystemMessage(
                        content=(
                            f"{prompt}\nAgent role: {agent['role']}\nPersona: {agent['persona']}\n"
                            f"Expected output format: {agent.get('output_format', 'Markdown')}\n"
                            f"Authorized tools: {', '.join(sorted(agent_tools)) or 'none'}\n"
                            f"Memory scope: {agent.get('memory_scope', 'individual')}\n"
                            f"Skill guidance: {skill['instructions'] if skill else 'No extra skill instructions.'}\n"
                            f"Agent memory:\n{agent_memory[:6000]}\nProject memory:\n{project_memory[:6000]}\n"
                            f"User preferences:\n{user_memory[:4000]}\n"
                            f"Room memory:\n{room_memory[:4000]}\nRecent room collaboration:\n{room_context}\n"
                            f"Completed prerequisite work:\n{json.dumps(dependency_outputs or [], ensure_ascii=False)[:10000]}\n"
                            f"Evidence (may be empty): {json.dumps(evidence, ensure_ascii=False)[:20000]}\n"
                            "Use prerequisite outputs as intermediate work: verify claims, identify disagreement, and improve them. "
                            "If no evidence is provided, do not claim independent verification."
                        )
                    ),
                    HumanMessage(content=f"User request:\n{run.request}\n\nAssigned task:\n{task.title}\n{task.description}"),
                ],
                agent.get("provider"),
                agent.get("model"),
            )
            task.output = response_text(response)
            usage = getattr(response, "usage_metadata", None) or {}
            task.usage = {
                "input_tokens": int(usage.get("input_tokens", 0)),
                "output_tokens": int(usage.get("output_tokens", 0)),
            }
            config = store.get("configuration", "llm") or {}
            input_rate = config.get("input_cost_usd_per_million")
            output_rate = config.get("output_cost_usd_per_million")
            if input_rate is None:
                input_rate = settings.llm_input_cost_usd_per_million
            if output_rate is None:
                output_rate = settings.llm_output_cost_usd_per_million
            task.estimated_cost_usd = estimate_cost_usd(
                task.usage["input_tokens"], task.usage["output_tokens"],
                float(input_rate) if input_rate is not None else None,
                float(output_rate) if output_rate is not None else None,
            )
            if evidence:
                task.output = f"Evidence available to this task:\n{json.dumps(evidence, ensure_ascii=False)}\n\n{task.output}"
            else:
                task.output = f"LLM-GENERATED — not independently verified.\n\n{task.output}"
        task.status = TaskStatus.DONE
        task.error = None
    except asyncio.CancelledError:
        task.status = TaskStatus.CANCELLED
        task.error = "Run was cancelled."
        raise
    except Exception as exc:
        task.status = TaskStatus.ERROR
        task.error = f"{type(exc).__name__}: {exc}"
    task.completed_at = utc_now()
    return task


async def _execute_node(state: WorkforceState) -> dict[str, Any]:
    run = RunRecord.model_validate(state["run"])
    tasks = [TaskRecord.model_validate(value) for value in state["tasks"]]
    task_map = {task.id: task for task in tasks}
    pending = {task.id for task in tasks if task.status in {TaskStatus.PENDING, TaskStatus.ERROR}}
    semaphore = asyncio.Semaphore(settings.max_parallel_tasks)

    async def execute_limited(task: TaskRecord) -> TaskRecord:
        async with semaphore:
            dependency_outputs = [
                {
                    "task": task_map[dependency].title,
                    "agent_id": task_map[dependency].assigned_agent_id,
                    "output": task_map[dependency].output or "",
                }
                for dependency in task.depends_on
                if task_map[dependency].status == TaskStatus.DONE
            ]
            for attempt in range(settings.max_task_retries + 1):
                try:
                    result = await asyncio.wait_for(
                        _run_single_task(run, task, dependency_outputs),
                        timeout=min(run.timeout_seconds, settings.default_task_timeout),
                    )
                except asyncio.TimeoutError:
                    result = task
                    result.status = TaskStatus.ERROR
                    result.error = f"Task exceeded its {min(run.timeout_seconds, settings.default_task_timeout)} second timeout."
                    result.completed_at = utc_now()
                if result.status != TaskStatus.ERROR or attempt == settings.max_task_retries:
                    return result
                result.completed_at = None
            return task

    while pending:
        run = RunRecord.model_validate(store.get("runs", run.id) or run.model_dump(mode="json"))
        if run.status == RunStatus.CANCELLED:
            for task_id in pending:
                task_map[task_id].status = TaskStatus.CANCELLED
            break
        ready = [
            task_map[task_id]
            for task_id in pending
            if all(task_map[dependency].status == TaskStatus.DONE for dependency in task_map[task_id].depends_on)
        ]
        blocked = [
            task_id
            for task_id in pending
            if any(task_map[dependency].status in {TaskStatus.ERROR, TaskStatus.BLOCKED, TaskStatus.DENIED} for dependency in task_map[task_id].depends_on)
        ]
        for task_id in blocked:
            task_map[task_id].status = TaskStatus.BLOCKED
            task_map[task_id].error = "A prerequisite task did not complete successfully."
            task_map[task_id].completed_at = utc_now()
            pending.remove(task_id)
        if not ready:
            waiting_for_approval = any(
                task_map[dependency].status == TaskStatus.WAITING_APPROVAL
                for task_id in pending
                for dependency in task_map[task_id].depends_on
            ) or any(task_map[task_id].status == TaskStatus.WAITING_APPROVAL for task_id in pending)
            if pending and not waiting_for_approval:
                for task_id in pending:
                    task_map[task_id].status = TaskStatus.BLOCKED
                    task_map[task_id].error = "Task is waiting for human approval or an unresolved dependency."
                    task_map[task_id].completed_at = utc_now()
            break
        finished = await asyncio.gather(*(execute_limited(task) for task in ready))
        for task in finished:
            task_map[task.id] = task
            pending.discard(task.id)
            agent = store.get("agents", task.assigned_agent_id)
            if run.room_id and task.status == TaskStatus.DONE and agent and task.output:
                append_task_result(run.room_id, run.id, task.id, agent, task.output)
            if task.status == TaskStatus.WAITING_APPROVAL:
                approval = {
                    "id": f"task-approval-{run.id}-{task.id}",
                    "run_id": run.id,
                    "task_id": task.id,
                    "action": "task_execution",
                    "preview": f"{task.title}: {task.description}",
                    "status": "pending",
                    "reason": "The request includes an external or sensitive action.",
                    "created_at": utc_now(),
                    "decided_at": None,
                    "decision_note": None,
                }
                store.put("approvals", approval["id"], approval)
        run.tasks = list(task_map.values())
        run.status = (
            RunStatus.WAITING_APPROVAL
            if any(task.status == TaskStatus.WAITING_APPROVAL for task in run.tasks)
            else RunStatus.RUNNING
        )
        store.put("runs", run.id, run.model_dump(mode="json"))
    run.tasks = list(task_map.values())
    store.put("runs", run.id, run.model_dump(mode="json"))
    return {"run": run.model_dump(mode="json"), "tasks": [task.model_dump(mode="json") for task in run.tasks]}


async def _synthesize_node(state: WorkforceState) -> dict[str, Any]:
    run = RunRecord.model_validate(store.get("runs", state["run"]["id"]) or state["run"])
    tasks = [TaskRecord.model_validate(value) for value in state.get("tasks", [])]
    if any(task.status == TaskStatus.WAITING_APPROVAL for task in tasks):
        run.status = RunStatus.WAITING_APPROVAL
        run.output = "Execution is paused. Review the pending approval request before continuing."
    elif run.mock:
        outputs = "\n\n".join(f"### {task.title}\n{task.output or task.error or task.status}" for task in tasks)
        run.output = (
            "MOCK MODE — this report contains no live research or verified business findings.\n\n"
            f"User request: {run.request}\n\n{outputs}"
        )
        run.status = RunStatus.COMPLETED_WITH_ERRORS if any(t.status in {TaskStatus.ERROR, TaskStatus.BLOCKED} for t in tasks) else RunStatus.COMPLETED
    else:
        prompt = (Path(__file__).resolve().parents[3] / "prompts" / "synthesis.md").read_text(encoding="utf-8")
        outputs = [
            {"title": task.title, "status": task.status, "output": task.output, "error": task.error}
            for task in tasks
        ]
        response = await ainvoke_with_fallback(
            [SystemMessage(content=prompt), HumanMessage(content=json.dumps({"request": run.request, "tasks": outputs}, ensure_ascii=False))]
        )
        run.output = response_text(response)
        run.status = RunStatus.COMPLETED_WITH_ERRORS if any(t.status in {TaskStatus.ERROR, TaskStatus.BLOCKED} for t in tasks) else RunStatus.COMPLETED
    run.completed_at = utc_now() if run.status not in {RunStatus.WAITING_APPROVAL, RunStatus.RUNNING} else None
    run.tasks = tasks
    run.usage = {
        "input_tokens": sum(task.usage.get("input_tokens", 0) for task in tasks),
        "output_tokens": sum(task.usage.get("output_tokens", 0) for task in tasks),
    }
    run.estimated_cost_usd = (
        sum(task.estimated_cost_usd or 0.0 for task in tasks)
        if tasks and all(task.estimated_cost_usd is not None for task in tasks)
        else None
    )
    store.put("runs", run.id, run.model_dump(mode="json"))
    if run.room_id and run.status not in {RunStatus.WAITING_APPROVAL, RunStatus.RUNNING} and run.output:
        append_final_result(run.room_id, run.id, run.output)
    if run.agent_id and run.status not in {RunStatus.WAITING_APPROVAL, RunStatus.RUNNING} and run.output:
        agent = store.get("agents", run.agent_id) or {"id": run.agent_id, "name": "Agent"}
        append_agent_message(run.agent_id, "agent", agent["id"], agent["name"], run.output, run.id, f"{run.id}:final")
    return {"run": run.model_dump(mode="json"), "tasks": [task.model_dump(mode="json") for task in tasks], "final_output": run.output or ""}


def compile_workforce_graph():
    if _compiled_graph is None:
        raise RuntimeError("Initialize the LangGraph checkpoint store before serving requests.")
    return _compiled_graph


async def invoke_workforce_graph(run: RunRecord, tasks: list[TaskRecord] | None = None) -> RunRecord:
    graph = compile_workforce_graph()
    graph_state: WorkforceState = {
        "run": run.model_dump(mode="json"),
        "tasks": [task.model_dump(mode="json") for task in (tasks or run.tasks)],
    }
    result = await graph.ainvoke(
        graph_state,
        config={"configurable": {"thread_id": f"{run.id}:{utc_now()}"}},
    )
    return RunRecord.model_validate(result["run"])
