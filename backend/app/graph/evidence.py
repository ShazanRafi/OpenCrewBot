import re
from typing import Any

import pandas as pd
import httpx

from backend.app.config import settings
from backend.app.integrations.service import inspect_github_repository

GITHUB_URL = re.compile(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?")


def analyze_csv(attachment_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[a-f0-9-]{36}", attachment_id):
        raise ValueError("Invalid uploaded data id.")
    path = settings.upload_dir / f"{attachment_id}.csv"
    if not path.is_file():
        raise FileNotFoundError("The uploaded CSV is no longer available.")
    frame = pd.read_csv(path)
    summary: dict[str, Any] = {
        "source": "uploaded CSV; calculations performed with pandas",
        "rows": int(len(frame)),
        "columns": [
            {"name": str(column), "dtype": str(frame[column].dtype), "missing": int(frame[column].isna().sum())}
            for column in frame.columns
        ],
        "numeric_summary": {},
        "categorical_counts": {},
    }
    for column in frame.select_dtypes(include="number").columns:
        values = frame[column].dropna()
        summary["numeric_summary"][str(column)] = {
            "count": int(values.count()),
            "sum": float(values.sum()),
            "mean": float(values.mean()) if len(values) else None,
            "min": float(values.min()) if len(values) else None,
            "max": float(values.max()) if len(values) else None,
        }
    for column in frame.select_dtypes(exclude="number").columns:
        summary["categorical_counts"][str(column)] = {
            str(key): int(value) for key, value in frame[column].fillna("(missing)").value_counts().head(20).items()
        }
    return summary


async def gather_evidence(
    request: str,
    skill: str,
    attachment_id: str | None,
    tools: set[str] | None = None,
) -> list[dict[str, Any]]:
    evidence: list[dict[str, Any]] = []
    enabled = tools if tools is not None else {"github_read", "spreadsheet_read", "web_search"}
    if attachment_id and skill == "data-analysis" and "spreadsheet_read" in enabled:
        evidence.append(analyze_csv(attachment_id))
    if "github_read" in enabled and skill in {"code-review", "data-analysis"}:
        match = GITHUB_URL.search(request)
        if match:
            evidence.append(await inspect_github_repository(match.group(0)))
    if "web_search" in enabled and skill in {"market-research", "competitor-analysis", "lead-generation"} and settings.tavily_api_key:
        async with httpx.AsyncClient(timeout=25) as client:
            response = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": settings.tavily_api_key,
                    "query": request[:500],
                    "search_depth": "basic",
                    "max_results": 5,
                    "include_answer": False,
                },
            )
            response.raise_for_status()
            payload = response.json()
        evidence.append(
            {
                "source": "live Tavily search",
                "results": [
                    {"title": result.get("title"), "url": result.get("url"), "content": result.get("content", "")[:1500]}
                    for result in payload.get("results", [])
                ],
            }
        )
    return evidence
