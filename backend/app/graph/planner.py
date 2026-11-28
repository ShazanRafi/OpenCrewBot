import json
import re
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from backend.app.agents.registry import list_agents
from backend.app.llm.provider import ainvoke_with_fallback, response_text
from backend.app.schemas import TaskRecord
from backend.app.skills.catalog import list_skills
from backend.app.store import store

ACTION_WORDS = re.compile(r"\b(send|publish|post|delete|modify|commit|purchase|transfer|email|update account)\b", re.I)


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end < start:
        raise ValueError("The planner returned no JSON object.")
    value = json.loads(cleaned[start : end + 1])
    if not isinstance(value, dict) or not isinstance(value.get("tasks"), list):
        raise ValueError("The planner response must contain a tasks array.")
    return value


def _normalize_model_tasks(values: list[dict[str, Any]]) -> list[TaskRecord]:
    """Normalize common model output where dependencies use task titles instead of IDs."""
    if not values:
        return []
    if len(values) > 6:
        raise ValueError("The planner returned more than six tasks; shorten the plan and retry.")
    canonical_ids: list[str] = []
    aliases: dict[str, str] = {}
    for index, value in enumerate(values, start=1):
        title = str(value.get("title", "")).strip()
        task_id = str(value.get("id") or f"task-{index}").strip()
        if not task_id or not title:
            raise ValueError("Every planned task must have a title and a stable id.")
        if task_id.casefold() in aliases:
            raise ValueError(f"Planner reused task id '{task_id}'.")
        if title.casefold() in aliases:
            raise ValueError(f"Planner reused task title '{title}'.")
        canonical_ids.append(task_id)
        aliases[task_id.casefold()] = task_id
        aliases[title.casefold()] = task_id
    tasks = []
    for index, value in enumerate(values, start=1):
        task_value = dict(value)
        task_id = canonical_ids[index - 1]
        dependencies = task_value.get("depends_on", [])
        if not isinstance(dependencies, list):
            raise ValueError(f"Task '{task_value['title']}' dependencies must be a list.")
        task_value["id"] = task_id
        task_value["depends_on"] = [aliases.get(str(dependency).strip().casefold(), str(dependency).strip()) for dependency in dependencies]
        tasks.append(TaskRecord.model_validate(task_value))
    return tasks


def _heuristic_plan(request: str) -> list[TaskRecord]:
    text = request.lower()
    if any(word in text for word in ("spreadsheet", "sales", "conversion", "csv", "excel", "revenue")):
        primary_agent, skill, focus = "data-analyst", "data-analysis", "Analyze supplied business data and surface measurable patterns"
    elif any(word in text for word in ("github", "repository", "repo", "code", "development")):
        primary_agent, skill, focus = "code-reviewer", "code-review", "Inspect the supplied repository and prioritize evidenced findings"
    elif any(word in text for word in ("campaign", "student", "marketing", "content calendar")):
        primary_agent, skill, focus = "campaign-strategist", "presentation-creation", "Develop the requested audience and campaign deliverable"
    else:
        primary_agent, skill, focus = "market-researcher", "market-research", "Identify the relevant evidence and unknowns for this request"
    approval_required = bool(ACTION_WORDS.search(request))
    return [
        TaskRecord(
            id="task-evidence",
            title="Gather task-specific evidence",
            description=f"{focus}. Use only the user's inputs and explicitly available live sources.",
            assigned_agent_id=primary_agent,
            skill=skill,
            approval_required=False,
        ),
        TaskRecord(
            id="task-independent-review",
            title="Review assumptions and risks",
            description="Independently identify missing inputs, unsupported claims, risks, and a useful verification approach.",
            assigned_agent_id="chief-of-staff",
            skill="market-research",
            approval_required=False,
        ),
        TaskRecord(
            id="task-deliverable",
            title="Prepare the requested deliverable",
            description="Combine the evidence and review into a clear, actionable response. Do not invent missing facts.",
            assigned_agent_id="content-writer",
            skill="presentation-creation",
            depends_on=["task-evidence", "task-independent-review"],
            approval_required=approval_required,
        ),
    ]


async def plan_request(request: str, mock: bool, room_id: str | None = None, agent_id: str | None = None) -> list[TaskRecord]:
    agents = list_agents()
    room = None
    if room_id:
        room = store.get("rooms", room_id)
        if not room:
            raise ValueError(f"Collaboration room '{room_id}' does not exist.")
        members = set(room.get("member_ids", []))
        agents = [agent for agent in agents if agent["id"] in members]
    if agent_id:
        selected = next((agent for agent in agents if agent["id"] == agent_id), None)
        if not selected:
            raise ValueError(f"Agent '{agent_id}' is not available for this request.")
        skills = list_skills()
        skill_ids = {skill["id"] for skill in skills}
        skill = next((skill_id for skill_id in selected.get("skills", []) if skill_id in skill_ids), "market-research")
        return [TaskRecord(
            id="agent-response",
            title=f"Respond as {selected['name']}",
            description="Answer the user's message directly using this agent's role, configured skills, tools, and memory. Ask concise clarifying questions when key facts are missing.",
            assigned_agent_id=selected["id"],
            skill=skill,
        )]
    if len(agents) < 1:
        raise RuntimeError("No agent definitions are available in this workspace/room.")
    skills = list_skills()
    if mock:
        tasks = _heuristic_plan(request)
        for index, task in enumerate(tasks):
            candidates = [agent for agent in agents if task.skill in agent.get("skills", [])]
            task.assigned_agent_id = (candidates or agents)[index % len(candidates or agents)]["id"]
    else:
        prompt = (Path(__file__).resolve().parents[3] / "prompts" / "planner.md").read_text(encoding="utf-8")
        context = {
            "request": request,
            "agents": [{"id": a["id"], "name": a["name"], "role": a["role"], "skills": a["skills"]} for a in agents],
            "skills": [{"id": skill["id"], "name": skill["name"]} for skill in skills],
            "room": {"name": room.get("name"), "topic": room.get("topic")} if room else None,
        }
        response = await ainvoke_with_fallback(
            [SystemMessage(content=prompt), HumanMessage(content=json.dumps(context, ensure_ascii=False))]
        )
        content = response_text(response)
        values = _extract_json(content)
        tasks = _normalize_model_tasks(values["tasks"])
    agent_ids = {agent["id"] for agent in agents}
    skill_ids = {skill["id"] for skill in skills}
    task_ids = {task.id for task in tasks}
    if not tasks or len(tasks) > 6:
        raise ValueError("A task plan must contain between one and six tasks.")
    for task in tasks:
        if task.assigned_agent_id not in agent_ids:
            raise ValueError(f"Planner assigned task '{task.title}' to an unknown agent.")
        if task.skill not in skill_ids:
            raise ValueError(f"Planner assigned an unknown skill '{task.skill}'.")
        if task.id in task.depends_on or set(task.depends_on) - task_ids:
            raise ValueError(f"Task '{task.title}' has an invalid dependency.")
    # Validate that dependency edges are acyclic before the executor accepts the plan.
    remaining = {task.id: set(task.depends_on) for task in tasks}
    resolved: set[str] = set()
    while remaining:
        ready = {task_id for task_id, deps in remaining.items() if deps <= resolved}
        if not ready:
            raise ValueError("Planner returned a cyclic task dependency graph.")
        resolved.update(ready)
        for task_id in ready:
            remaining.pop(task_id)
    return tasks
