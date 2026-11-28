import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.app.config import settings
from backend.app.store import store

SECRET_PATTERN = re.compile(
    r"(?i)(api[_ -]?key|access[_ -]?token|password|secret|authorization)\s*[:=]\s*\S+"
)
SCOPE_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{1,80}$")
ALLOWED_SCOPES = {"agent", "room", "project", "user"}


class MemoryManager:
    def __init__(self, root: Path | None = None):
        self.root = root or settings.memory_dir

    def _paths(self, scope: str, scope_id: str) -> tuple[Path, Path]:
        if scope not in ALLOWED_SCOPES:
            raise ValueError("Memory scope must be agent, room, project, or user.")
        if not SCOPE_PATTERN.fullmatch(scope_id):
            raise ValueError("Memory id contains unsupported characters.")
        directory = self.root / scope
        return directory / f"{scope_id}.md", directory / f"{scope_id}.provenance.json"

    def read(self, scope: str, scope_id: str) -> dict[str, Any]:
        content_path, provenance_path = self._paths(scope, scope_id)
        content = content_path.read_text(encoding="utf-8") if content_path.exists() else ""
        provenance = json.loads(provenance_path.read_text(encoding="utf-8")) if provenance_path.exists() else []
        return {"scope": scope, "scope_id": scope_id, "content": content, "provenance": provenance}

    def write(self, scope: str, scope_id: str, content: str, reason: str) -> dict[str, Any]:
        content_path, provenance_path = self._paths(scope, scope_id)
        content_path.parent.mkdir(parents=True, exist_ok=True)
        redacted = SECRET_PATTERN.sub("[REDACTED]", content)
        previous = content_path.read_text(encoding="utf-8") if content_path.exists() else ""
        content_path.write_text(redacted, encoding="utf-8")
        provenance = json.loads(provenance_path.read_text(encoding="utf-8")) if provenance_path.exists() else []
        provenance.append(
            {
                "at": datetime.now(timezone.utc).isoformat(),
                "reason": reason,
                "previous_sha256": hashlib.sha256(previous.encode()).hexdigest(),
                "current_sha256": hashlib.sha256(redacted.encode()).hexdigest(),
                "characters": len(redacted),
            }
        )
        provenance_path.write_text(json.dumps(provenance, indent=2), encoding="utf-8")
        store.audit("user", "memory.updated", f"{scope}:{scope_id}", {"reason": reason})
        return self.read(scope, scope_id)

    def append(self, scope: str, scope_id: str, content: str, reason: str) -> dict[str, Any]:
        current = self.read(scope, scope_id)["content"]
        separator = "" if not current or current.endswith("\n") else "\n"
        return self.write(scope, scope_id, f"{current}{separator}{content.rstrip()}\n", reason)


memory_manager = MemoryManager()
