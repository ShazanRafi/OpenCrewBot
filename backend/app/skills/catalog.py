from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[3] / "skills"


def list_skills() -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    if SKILL_ROOT.exists():
        for path in sorted(SKILL_ROOT.glob("*.md")):
            entries.append(
                {
                    "id": path.stem.replace("_", "-"),
                    "name": path.stem.replace("_", " ").title(),
                    "instructions": path.read_text(encoding="utf-8").strip(),
                    "source": "local markdown",
                }
            )
    return entries


def get_skill(skill_id: str) -> dict[str, str] | None:
    return next((skill for skill in list_skills() if skill["id"] == skill_id), None)
