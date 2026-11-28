import base64
import re
from typing import Any
from urllib.parse import urlparse

import httpx

from backend.app.config import settings
from backend.app.schemas import IntegrationStatus

GITHUB_REPOSITORY = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


def integration_statuses() -> list[dict[str, Any]]:
    return [
        IntegrationStatus(
            id="github",
            name="GitHub",
            state="available",
            mode="live read-only public API",
            required_env=["GITHUB_TOKEN (optional; recommended for private repositories)"],
            description="Public repository inspection works without a token; private repositories need GITHUB_TOKEN.",
        ).model_dump(),
        IntegrationStatus(
            id="slack",
            name="Slack",
            state="configured" if settings.slack_bot_token else "unconfigured",
            mode="live API when configured",
            required_env=["SLACK_BOT_TOKEN"],
            description="Connection test uses auth.test. No messages are sent by the test.",
        ).model_dump(),
        IntegrationStatus(
            id="tavily",
            name="Tavily Search",
            state="configured" if settings.tavily_api_key else "unconfigured",
            mode="live API when configured",
            required_env=["TAVILY_API_KEY"],
            description="Used for source-backed web research; results are not available in mock mode.",
        ).model_dump(),
        IntegrationStatus(
            id="composio",
            name="Composio (upstream)",
            state="upstream-extension-point",
            mode="not verified here",
            required_env=["COMPOSIO_API_KEY"],
            description="Preserved from OpenCrewBot; authenticated actions require the original app configuration and verification.",
        ).model_dump(),
        IntegrationStatus(
            id="mcp",
            name="MCP servers (upstream)",
            state="upstream-extension-point",
            mode="not verified here",
            required_env=[],
            description="Preserved from OpenCrewBot; configured MCP servers are not counted as live until tested.",
        ).model_dump(),
    ]


def _github_repository_path(url: str) -> tuple[str, str]:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.netloc.lower() != "github.com":
        raise ValueError("Only https://github.com/{owner}/{repository} URLs are accepted.")
    match = GITHUB_REPOSITORY.fullmatch(url.rstrip("/"))
    if not match:
        raise ValueError("Provide a GitHub repository URL without a branch or file path.")
    owner, repository = match.groups()
    return owner, repository


async def inspect_github_repository(url: str) -> dict[str, Any]:
    owner, repository = _github_repository_path(url)
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    async with httpx.AsyncClient(timeout=20, headers=headers) as client:
        repo_response = await client.get(f"https://api.github.com/repos/{owner}/{repository}")
        repo_response.raise_for_status()
        repo = repo_response.json()
        readme_response = await client.get(f"https://api.github.com/repos/{owner}/{repository}/readme")
        readme = ""
        if readme_response.is_success:
            payload = readme_response.json()
            if payload.get("encoding") == "base64":
                readme = base64.b64decode(payload.get("content", "")).decode("utf-8", errors="replace")[:12000]
        issues_response = await client.get(
            f"https://api.github.com/repos/{owner}/{repository}/issues",
            params={"state": "open", "per_page": 10},
        )
        issues_response.raise_for_status()
        issues = [
            {"title": item["title"], "url": item["html_url"], "labels": [label["name"] for label in item["labels"]]}
            for item in issues_response.json()
            if "pull_request" not in item
        ]
    return {
        "source": "live GitHub REST API",
        "repository": repo.get("full_name"),
        "description": repo.get("description"),
        "stars": repo.get("stargazers_count"),
        "primary_language": repo.get("language"),
        "default_branch": repo.get("default_branch"),
        "url": repo.get("html_url"),
        "readme_excerpt": readme,
        "open_issues": issues,
    }


async def test_slack() -> dict[str, Any]:
    if not settings.slack_bot_token:
        raise ValueError("Set SLACK_BOT_TOKEN to test the Slack integration.")
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(
            "https://slack.com/api/auth.test",
            headers={"Authorization": f"Bearer {settings.slack_bot_token}"},
        )
        response.raise_for_status()
        payload = response.json()
    if not payload.get("ok"):
        raise ValueError(f"Slack rejected the connection test: {payload.get('error', 'unknown error')}")
    return {"ok": True, "team": payload.get("team"), "user": payload.get("user"), "source": "live Slack API"}


async def test_tavily() -> dict[str, Any]:
    if not settings.tavily_api_key:
        raise ValueError("Set TAVILY_API_KEY to test Tavily Search.")
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(
            "https://api.tavily.com/search",
            json={
                "api_key": settings.tavily_api_key,
                "query": "Tavily API connectivity check",
                "search_depth": "basic",
                "max_results": 1,
                "include_answer": False,
            },
        )
        response.raise_for_status()
        payload = response.json()
    return {
        "ok": True,
        "source": "live Tavily Search API",
        "result_count": len(payload.get("results", [])),
    }


async def send_slack_message(channel: str, text: str) -> dict[str, Any]:
    if not settings.slack_bot_token:
        raise ValueError("Set SLACK_BOT_TOKEN to send through Slack.")
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(
            "https://slack.com/api/chat.postMessage",
            headers={"Authorization": f"Bearer {settings.slack_bot_token}"},
            json={"channel": channel, "text": text},
        )
        response.raise_for_status()
        payload = response.json()
    if not payload.get("ok"):
        raise ValueError(f"Slack rejected the message: {payload.get('error', 'unknown error')}")
    return {"sent": True, "channel": payload.get("channel", channel), "message_ts": payload.get("ts"), "source": "live Slack API"}
