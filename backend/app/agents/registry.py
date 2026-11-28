import json
import re
from pathlib import Path
from typing import Any
from uuid import uuid4

from langchain_core.messages import HumanMessage, SystemMessage

from backend.app.config import settings
from backend.app.llm.provider import ainvoke_with_fallback, response_text
from backend.app.schemas import AVAILABLE_AGENT_TOOLS, AgentCreate, AgentDefinition, PermissionLevel
from backend.app.skills.catalog import list_skills
from backend.app.store import store

AGENT_SEEDS = [
    ("chief-of-staff", "Chief of Staff", "Orchestration", "Plans work, assigns specialists, tracks risks, and consolidates deliverables.", ["market-research", "data-analysis", "presentation-creation"]),
    ("market-researcher", "Market Researcher", "Market intelligence", "Finds and compares evidence from public sources; cites sources and flags unknowns.", ["market-research", "competitor-analysis", "lead-generation"]),
    ("campaign-strategist", "Campaign Strategist", "Marketing", "Develops audience insight, campaign concepts, channel strategy, and content calendars.", ["market-research", "presentation-creation", "lead-generation"]),
    ("data-analyst", "Data Analyst", "Business analysis", "Analyzes supplied spreadsheets, segments, conversion funnels, and performance.", ["data-analysis", "financial-modelling"]),
    ("financial-analyst", "Financial Analyst", "Financial modelling", "Builds transparent models from supplied data with formulas and assumptions.", ["financial-modelling", "data-analysis"]),
    ("code-reviewer", "Code Reviewer", "Development", "Reviews supplied repositories and diffs, prioritizing actionable technical findings.", ["code-review", "data-analysis"]),
    ("content-writer", "Content Writer", "Communications", "Creates audience-appropriate campaign assets, presentations, and email drafts.", ["presentation-creation", "email-drafting"]),
    ("operations-coordinator", "Operations Coordinator", "Operations", "Coordinates workflows, lead research, handoffs, and follow-up recommendations.", ["lead-generation", "email-drafting", "market-research"]),
]

ROOM_SEEDS = [
    ("meet-university-market", "Market Intelligence", "Competitors, public evidence, and strategic opportunities", ["chief-of-staff", "market-researcher", "financial-analyst"]),
    ("meet-university-growth", "Aspirations Campaign", "Class 11 audience research and campaign assets", ["chief-of-staff", "campaign-strategist", "content-writer"]),
    ("meet-university-analysis", "Business Analysis", "Sales funnel, segments, and revenue opportunities", ["chief-of-staff", "data-analyst", "financial-analyst"]),
    ("development-review", "Development Team", "Repository inspection, prioritization, and approval-gated changes", ["chief-of-staff", "code-reviewer", "operations-coordinator"]),
]


def seed_agents_and_rooms() -> None:
    for agent_id, name, role, persona, skills in AGENT_SEEDS:
        if store.get("agents", agent_id):
            continue
        agent = AgentDefinition(
            id=agent_id,
            name=name,
            role=role,
            persona=persona,
            provider=settings.provider,
            model=settings.model,
            skills=skills,
            tools=["github_read", "spreadsheet_read", "web_search", "memory_read"],
            permission_level=PermissionLevel.ASK_FIRST,
        )
        store.put("agents", agent.id, agent.model_dump(mode="json"))
    for room_id, name, topic, member_ids in ROOM_SEEDS:
        if not store.get("rooms", room_id):
            store.put(
                "rooms",
                room_id,
                {"id": room_id, "name": name, "topic": topic, "member_ids": member_ids, "created_at": ""},
            )


def list_agents() -> list[dict[str, Any]]:
    return store.list("agents")


def create_agent(agent: AgentDefinition) -> AgentDefinition:
    available_skills = {skill["id"] for skill in list_skills()}
    unknown = set(agent.skills) - available_skills
    if unknown:
        raise ValueError(f"Agent has unknown skills: {', '.join(sorted(unknown))}")
    store.put("agents", agent.id, agent.model_dump(mode="json"))
    store.audit("user", "agent.created", agent.id, {"name": agent.name, "role": agent.role})
    return agent


def update_agent(agent_id: str, definition: AgentDefinition) -> AgentDefinition:
    existing = store.get("agents", agent_id)
    if not existing:
        raise KeyError(agent_id)
    available_skills = {skill["id"] for skill in list_skills()}
    unknown = set(definition.skills) - available_skills
    if unknown:
        raise ValueError(f"Agent has unknown skills: {', '.join(sorted(unknown))}")
    updated = definition.model_copy(update={"id": agent_id, "created_at": existing.get("created_at", definition.created_at)})
    store.put("agents", agent_id, updated.model_dump(mode="json"))
    store.audit("user", "agent.updated", agent_id, {"name": updated.name, "role": updated.role})
    return updated


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end < start:
        raise ValueError("The model did not return a JSON agent definition.")
    value = json.loads(cleaned[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("The model returned an invalid agent definition.")
    return value


async def create_from_description(request: AgentCreate) -> AgentDefinition:
    skill_catalog = list_skills()
    if settings.mock_mode:
        description = request.description.strip()
        matched = [
            item["id"]
            for item in skill_catalog
            if any(word in description.lower() for word in item["name"].lower().split())
        ]
        if not matched:
            matched = ["market-research"]
        words = re.findall(r"[A-Za-z0-9]+", description)
        name = " ".join(words[:3]).title() or "New Specialist"
        definition = AgentDefinition(
            id=str(uuid4()),
            name=name[:60],
            role="Specialist (mock-generated draft)",
            persona=description,
            provider=request.provider or settings.provider,
            model=request.model or settings.model,
            tools=["github_read", "spreadsheet_read", "web_search", "memory_read"],
            skills=matched[:3],
            permission_level=PermissionLevel.ASK_FIRST,
        )
    else:
        prompt = (Path(__file__).resolve().parents[3] / "prompts" / "agent_factory.md").read_text(encoding="utf-8")
        system = (
            f"{prompt}\nAvailable skills: {json.dumps([s['id'] for s in skill_catalog])}. "
            f"Available tools: {json.dumps(sorted(AVAILABLE_AGENT_TOOLS))}. "
            "Supported memory_scope values: individual, room, project, user."
        )
        response = await ainvoke_with_fallback(
            [SystemMessage(content=system), HumanMessage(content=request.description)],
            request.provider,
            request.model,
        )
        content = response_text(response)
        values = _extract_json(content)
        values["id"] = str(uuid4())
        values["provider"] = request.provider or values.get("provider", settings.provider)
        values["model"] = request.model or values.get("model", settings.model)
        values["permission_level"] = PermissionLevel.ASK_FIRST
        definition = AgentDefinition.model_validate(values)
        unknown = set(definition.skills) - {s["id"] for s in skill_catalog}
        if unknown:
            raise ValueError(f"Agent factory returned unknown skills: {', '.join(sorted(unknown))}")
    return create_agent(definition)
