"""Local mock-mode integration and regression tests for the workforce service."""

from __future__ import annotations

import asyncio
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

_TEST_DATA = tempfile.TemporaryDirectory(prefix="opencrewbot-workforce-test-")
os.environ["WORKFORCE_DATA_DIR"] = _TEST_DATA.name
os.environ["WORKFORCE_MOCK_MODE"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.execution.engine import recover_interrupted_runs  # noqa: E402
from backend.app.graph.workflow import _execute_node  # noqa: E402
from backend.app.schemas import RunRecord, RunStatus, TaskRecord, TaskStatus  # noqa: E402
from backend.app.store import store  # noqa: E402
from backend.app.main import app  # noqa: E402


class WorkforceIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client_context = TestClient(app)
        cls.client = cls.client_context.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client_context.__exit__(None, None, None)
        _TEST_DATA.cleanup()

    def test_seeded_acceptance_minimums_and_health(self) -> None:
        health = self.client.get("/api/v1/health").json()
        self.assertTrue(health["ok"])
        self.assertEqual(health["mode"], "mock")
        self.assertGreaterEqual(len(self.client.get("/api/v1/agents").json()), 8)
        self.assertGreaterEqual(len(self.client.get("/api/v1/rooms").json()), 4)
        self.assertGreaterEqual(len(self.client.get("/api/v1/skills").json()), 8)

    def test_model_fallback_is_used_after_primary_failure(self) -> None:
        from backend.app.llm.provider import ainvoke_with_fallback

        store.put("configuration", "llm", {
            "provider": "ollama", "model": "primary", "fallback_provider": "openai-compatible", "fallback_model": "backup",
        })
        primary = AsyncMock()
        primary.ainvoke.side_effect = RuntimeError("primary unavailable")
        fallback = AsyncMock()
        fallback.ainvoke.return_value = type("Response", (), {"content": "fallback response"})()
        with patch("backend.app.llm.provider.get_chat_model", side_effect=[primary, fallback]):
            result = asyncio.run(ainvoke_with_fallback(["test message"]))
        self.assertEqual(result.content, "fallback response")
        primary.ainvoke.assert_awaited_once()
        fallback.ainvoke.assert_awaited_once()

    def test_google_gemini_provider_accepts_requested_model_without_exposing_key(self) -> None:
        from types import SimpleNamespace
        from backend.app.llm.provider import get_chat_model

        with (
            patch("backend.app.llm.provider.settings", SimpleNamespace(google_api_key="test-key", ollama_base_url="http://localhost")),
            patch("langchain_google_genai.ChatGoogleGenerativeAI") as gemini,
        ):
            get_chat_model("google-genai", "gemini-3.5-flash-lite")
        gemini.assert_called_once_with(model="gemini-3.5-flash-lite", api_key="test-key")

        invalid = self.client.put(
            "/api/v1/models",
            json={"provider": "google-genai", "model": "gemini-3.5-flash-lite"},
        )
        self.assertEqual(invalid.status_code, 200, invalid.text)
        saved = self.client.get("/api/v1/models").json()
        self.assertEqual(saved["provider"], "google-genai")
        self.assertEqual(saved["model"], "gemini-3.5-flash-lite")

    def test_gemini_content_blocks_are_normalized_to_plain_text(self) -> None:
        from types import SimpleNamespace
        from backend.app.llm.provider import response_text

        response = SimpleNamespace(content=[{"type": "text", "text": "A clean answer."}, {"type": "image", "data": "ignored"}])
        self.assertEqual(response_text(response), "A clean answer.")

    def test_configured_model_rates_produce_transparent_cost_estimates(self) -> None:
        from backend.app.llm.provider import estimate_cost_usd

        self.assertEqual(estimate_cost_usd(1_000_000, 500_000, 0.5, 1.25), 1.125)
        self.assertIsNone(estimate_cost_usd(100, 50, 0.5, None))

    def test_live_planner_title_dependencies_are_normalized_to_task_ids(self) -> None:
        from backend.app.graph.planner import _normalize_model_tasks

        tasks = _normalize_model_tasks([
            {"id": "evidence", "title": "Research official sources", "description": "Search sources", "assigned_agent_id": "market-researcher", "skill": "market-research", "depends_on": []},
            {"id": "pricing", "title": "Compare public prices", "description": "Compare prices", "assigned_agent_id": "financial-analyst", "skill": "competitor-analysis", "depends_on": ["Research official sources"]},
        ])
        self.assertEqual(tasks[1].depends_on, ["evidence"])
        with self.assertRaisesRegex(ValueError, "reused task id"):
            _normalize_model_tasks([
                {"id": "same", "title": "Research", "description": "", "assigned_agent_id": "market-researcher", "skill": "market-research"},
                {"id": "same", "title": "Price", "description": "", "assigned_agent_id": "market-researcher", "skill": "market-research"},
            ])

    def test_dynamic_agent_factory_and_manual_workflow_execution(self) -> None:
        generated = self.client.post(
            "/api/v1/agents/generate",
            json={"description": "Create a specialist market researcher who compares university competitors."},
        )
        self.assertEqual(generated.status_code, 201, generated.text)
        agent = generated.json()
        self.assertEqual(agent["permission_level"], "ask_first")
        self.assertIn("spreadsheet_read", agent["tools"])
        self.assertTrue(agent["id"])
        self.assertIn(agent["id"], {item["id"] for item in self.client.get("/api/v1/agents").json()})
        invalid = self.client.post("/api/v1/agents", json={"name": "Unsafe", "role": "Test", "tools": ["shell_exec"]})
        self.assertEqual(invalid.status_code, 422)
        invalid_skill = self.client.post("/api/v1/agents", json={"name": "Unsafe", "role": "Test", "skills": ["unknown-skill"]})
        self.assertEqual(invalid_skill.status_code, 400)

        workflow = self.client.post(
            "/api/v1/workflows",
            json={"name": "Test routine", "request": "Summarize the current test task.", "interval_minutes": 1440},
        )
        self.assertEqual(workflow.status_code, 201, workflow.text)
        run = self.client.post(f"/api/v1/workflows/{workflow.json()['id']}/run")
        self.assertEqual(run.status_code, 202, run.text)
        run_id = run.json()["id"]
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            state = self.client.get(f"/api/v1/runs/{run_id}").json()
            if state["status"] in {"completed", "completed_with_errors", "failed", "waiting_approval"}:
                break
            time.sleep(0.1)
        self.assertEqual(state["status"], "completed", state)

    def test_agent_editor_room_membership_and_direct_agent_chat(self) -> None:
        agents = self.client.get("/api/v1/agents").json()
        agent = next(item for item in agents if item["id"] == "market-researcher")
        original_created_at = agent["created_at"]
        agent["persona"] = "Compare public sources and label uncertainty clearly."
        agent["model"] = "gemini-test-model"
        updated = self.client.put(f"/api/v1/agents/{agent['id']}", json=agent)
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["model"], "gemini-test-model")
        self.assertEqual(updated.json()["created_at"], original_created_at)
        invalid_agent = {**agent, "skills": ["not-a-real-skill"]}
        self.assertEqual(self.client.put(f"/api/v1/agents/{agent['id']}", json=invalid_agent).status_code, 400)

        room = self.client.get("/api/v1/rooms").json()[0]
        room_update = self.client.put(
            f"/api/v1/rooms/{room['id']}",
            json={"name": room["name"], "topic": "Updated room topic", "member_ids": [agent["id"]]},
        )
        self.assertEqual(room_update.status_code, 200, room_update.text)
        self.assertEqual(room_update.json()["member_ids"], [agent["id"]])
        self.assertEqual(room_update.json()["topic"], "Updated room topic")
        bad_members = self.client.put(
            f"/api/v1/rooms/{room['id']}",
            json={"name": room["name"], "topic": "Invalid member", "member_ids": ["missing-agent"]},
        )
        self.assertEqual(bad_members.status_code, 400)

        started = self.client.post(
            f"/api/v1/agents/{agent['id']}/messages",
            json={"content": "Summarize a safe research question."},
        )
        self.assertEqual(started.status_code, 202, started.text)
        run_id = started.json()["run"]["id"]
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            run = self.client.get(f"/api/v1/runs/{run_id}").json()
            if run["status"] in {"completed", "completed_with_errors", "failed", "waiting_approval"}:
                break
            time.sleep(0.1)
        self.assertEqual(run["status"], "completed", run)
        self.assertEqual(run["agent_id"], agent["id"])
        self.assertEqual(len(run["tasks"]), 1)
        self.assertEqual(run["tasks"][0]["assigned_agent_id"], agent["id"])
        messages = self.client.get(f"/api/v1/agents/{agent['id']}/messages").json()
        self.assertEqual({item["author_type"] for item in messages}, {"user", "agent"})
        self.assertTrue(any(item.get("run_id") == run_id for item in messages))

    def test_room_message_runs_member_agents_and_persists_collaboration(self) -> None:
        room = self.client.get("/api/v1/rooms").json()[0]
        started = self.client.post(
            f"/api/v1/rooms/{room['id']}/messages",
            json={"content": "Review market evidence needs and prepare a concise recommendation."},
        )
        self.assertEqual(started.status_code, 202, started.text)
        run_id = started.json()["run"]["id"]
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            run = self.client.get(f"/api/v1/runs/{run_id}").json()
            if run["status"] in {"completed", "completed_with_errors", "failed", "waiting_approval"}:
                break
            time.sleep(0.1)
        self.assertEqual(run["status"], "completed", run)
        messages = self.client.get(f"/api/v1/rooms/{room['id']}/messages").json()
        self.assertGreaterEqual(len(messages), 3)
        agent_ids = {agent["id"] for agent in self.client.get("/api/v1/agents").json()}
        members = set(room["member_ids"])
        self.assertTrue(all(message["author_id"] in agent_ids | {"owner"} for message in messages))
        self.assertTrue(all(message["author_id"] in members | {"owner"} for message in messages))
        self.assertTrue(any(message.get("task_id") for message in messages))

    def test_memory_roundtrip_and_provenance(self) -> None:
        saved = self.client.put(
            "/api/v1/memories/user/test-user",
            json={"content": "# Preferences\nKeep answers concise.", "reason": "integration test"},
        )
        self.assertEqual(saved.status_code, 200)
        read = self.client.get("/api/v1/memories/user/test-user").json()
        self.assertIn("Keep answers concise", read["content"])
        self.assertEqual(read["provenance"][-1]["reason"], "integration test")

    def test_slack_actions_require_approval_and_only_approved_message_is_sent(self) -> None:
        preview_response = self.client.post(
            "/api/v1/actions/slack/preview",
            json={"channel": "C-test", "text": "Review the launch plan."},
        )
        self.assertEqual(preview_response.status_code, 202, preview_response.text)
        preview = preview_response.json()["approval"]
        self.assertEqual(preview["status"], "pending")
        with patch("backend.app.execution.approvals.send_slack_message", new_callable=AsyncMock) as sender:
            rejected = self.client.post(f"/api/v1/approvals/{preview['id']}", json={"approve": False})
            self.assertEqual(rejected.status_code, 200, rejected.text)
            sender.assert_not_awaited()

            second = self.client.post(
                "/api/v1/actions/slack/preview",
                json={"channel": "C-test", "text": "Approved update."},
            ).json()["approval"]
            sender.return_value = {"sent": True, "channel": "C-test", "message_ts": "123.456", "source": "mock Slack API"}
            accepted = self.client.post(f"/api/v1/approvals/{second['id']}", json={"approve": True})
            self.assertEqual(accepted.status_code, 200, accepted.text)
            sender.assert_awaited_once_with("C-test", "Approved update.")
            self.assertTrue(accepted.json()["execution"]["sent"])

    def test_csv_upload_performs_real_pandas_calculations(self) -> None:
        csv_path = Path(__file__).parents[1] / "samples" / "meetuniversity_synthetic_sales.csv"
        response = self.client.post(
            "/api/v1/files/csv",
            files={"file": (csv_path.name, csv_path.read_bytes(), "text/csv")},
        )
        self.assertEqual(response.status_code, 201, response.text)
        from backend.app.graph.evidence import analyze_csv
        from backend.app.graph.evidence import gather_evidence

        summary = analyze_csv(response.json()["id"])
        self.assertEqual(summary["rows"], 12)
        self.assertEqual(summary["numeric_summary"]["revenue_inr"]["sum"], 112000)
        self.assertIn("SYNTHETIC DEMO ONLY", summary["categorical_counts"]["sample_notice"])
        denied_evidence = asyncio.run(gather_evidence("Analyze the sales spreadsheet", "data-analysis", response.json()["id"], {"github_read"}))
        allowed_evidence = asyncio.run(gather_evidence("Analyze the sales spreadsheet", "data-analysis", response.json()["id"], {"spreadsheet_read"}))
        self.assertEqual(denied_evidence, [])
        self.assertEqual(allowed_evidence[0]["rows"], 12)

    def test_interrupted_runs_are_recoverable_and_waiting_approval_keeps_dependents_pending(self) -> None:
        interrupted = RunRecord(
            id="recovery-test-run",
            request="Recover this task safely.",
            project_id="test",
            permission_level="ask_first",
            mock=True,
            status=RunStatus.RUNNING,
            tasks=[TaskRecord(id="recovery-task", title="Do work", description="Work", assigned_agent_id="chief-of-staff", skill="market-research", status=TaskStatus.RUNNING)],
        )
        store.put("runs", interrupted.id, interrupted.model_dump(mode="json"))
        recover_interrupted_runs()
        recovered = store.get("runs", interrupted.id)
        self.assertEqual(recovered["status"], "interrupted")
        self.assertEqual(recovered["tasks"][0]["status"], "pending")

        run = RunRecord(
            id="approval-dependency-test",
            request="Publish the report after drafting.",
            project_id="test",
            permission_level="ask_first",
            mock=True,
            status=RunStatus.RUNNING,
        )
        gate = TaskRecord(id="gate", title="Sensitive action", description="Wait", assigned_agent_id="chief-of-staff", skill="market-research", approval_required=True)
        dependent = TaskRecord(id="dependent", title="Follow-up", description="After gate", assigned_agent_id="chief-of-staff", skill="market-research", depends_on=["gate"])
        run.tasks = [gate, dependent]
        store.put("runs", run.id, run.model_dump(mode="json"))

        async def wait_for_approval(_run, task, _dependencies):
            task.status = TaskStatus.WAITING_APPROVAL
            return task

        with patch("backend.app.graph.workflow._run_single_task", new=wait_for_approval):
            result = asyncio.run(_execute_node({"run": run.model_dump(mode="json"), "tasks": [gate.model_dump(mode="json"), dependent.model_dump(mode="json")]}))
        result_tasks = {task["id"]: task for task in result["tasks"]}
        self.assertEqual(result_tasks["gate"]["status"], "waiting_approval")
        self.assertEqual(result_tasks["dependent"]["status"], "pending")

    def test_independent_tasks_execute_in_parallel_and_retry_a_failure(self) -> None:
        run = RunRecord(
            id="parallel-retry-test",
            request="Compare two independent topics.",
            project_id="test",
            permission_level="ask_first",
            mock=True,
            status=RunStatus.RUNNING,
        )
        tasks = [
            TaskRecord(id=f"independent-{index}", title=f"Task {index}", description="Independent", assigned_agent_id="chief-of-staff", skill="market-research")
            for index in range(2)
        ]
        run.tasks = tasks
        store.put("runs", run.id, run.model_dump(mode="json"))
        state = {"run": run.model_dump(mode="json"), "tasks": [task.model_dump(mode="json") for task in tasks]}
        active = 0
        peak = 0
        attempts: dict[str, int] = {}

        async def fake_worker(_run, task, _dependencies):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            attempts[task.id] = attempts.get(task.id, 0) + 1
            await asyncio.sleep(0.05)
            active -= 1
            if task.id == "independent-0" and attempts[task.id] == 1:
                task.status = TaskStatus.ERROR
                task.error = "transient failure"
            else:
                task.status = TaskStatus.DONE
                task.error = None
                task.output = "completed"
            return task

        with patch("backend.app.graph.workflow._run_single_task", new=fake_worker):
            result = asyncio.run(_execute_node(state))
        self.assertEqual(peak, 2)
        self.assertEqual(attempts["independent-0"], 2)
        self.assertTrue(all(task["status"] == "done" for task in result["tasks"]))


if __name__ == "__main__":
    unittest.main()
