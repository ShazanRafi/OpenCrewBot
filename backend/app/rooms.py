from typing import Any
from uuid import uuid4

from backend.app.schemas import AgentMessage, RoomMessage, utc_now
from backend.app.store import store


def list_room_messages(room_id: str, limit: int = 200) -> list[dict[str, Any]]:
    messages = [item for item in store.list("room_messages") if item.get("room_id") == room_id]
    messages.sort(key=lambda item: (item.get("created_at", ""), item.get("id", "")))
    return messages[-limit:]


def add_room_message(
    room_id: str,
    author_type: str,
    author_id: str,
    author_name: str,
    content: str,
    run_id: str | None = None,
    task_id: str | None = None,
    message_id: str | None = None,
) -> dict[str, Any]:
    message = RoomMessage(
        id=message_id or str(uuid4()),
        room_id=room_id,
        author_type=author_type,
        author_id=author_id,
        author_name=author_name,
        content=content[:20000],
        run_id=run_id,
        task_id=task_id,
        created_at=utc_now(),
    )
    payload = message.model_dump(mode="json")
    store.put("room_messages", message.id, payload)
    return payload


def append_task_result(room_id: str, run_id: str, task_id: str, agent: dict[str, Any], output: str) -> None:
    add_room_message(
        room_id,
        "agent",
        agent["id"],
        agent["name"],
        output,
        run_id=run_id,
        task_id=task_id,
        message_id=f"{run_id}:{task_id}",
    )


def append_final_result(room_id: str, run_id: str, output: str) -> None:
    chief = store.get("agents", "chief-of-staff") or {"id": "chief-of-staff", "name": "Chief of Staff"}
    add_room_message(
        room_id,
        "agent",
        chief["id"],
        chief["name"],
        output,
        run_id=run_id,
        message_id=f"{run_id}:final",
    )


def list_agent_messages(agent_id: str, limit: int = 200) -> list[dict[str, Any]]:
    messages = [item for item in store.list("agent_messages") if item.get("agent_id") == agent_id]
    messages.sort(key=lambda item: (item.get("created_at", ""), item.get("id", "")))
    return messages[-limit:]


def append_agent_message(agent_id: str, author_type: str, author_id: str, author_name: str, content: str, run_id: str | None = None, message_id: str | None = None) -> dict[str, Any]:
    message = AgentMessage(
        id=message_id or str(uuid4()),
        agent_id=agent_id,
        author_type=author_type,
        author_id=author_id,
        author_name=author_name,
        content=content[:20000],
        run_id=run_id,
    )
    payload = message.model_dump(mode="json")
    store.put("agent_messages", message.id, payload)
    return payload
