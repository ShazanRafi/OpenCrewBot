# OpenCrewBot 2.0 — Assessment implementation plan

## Starting-point audit

The upstream MIT project is a Next.js 16 application backed by Mastra. It already has persistent SQLite storage, configurable bots, direct chat, rooms with routing and bounded @mention hand-offs, editable per-bot Markdown memory, tool approval cards, a scripted mock model, and integration extension points for Composio and MCP. Its README says the mock workflows and production build were exercised; live Composio, Browserbase, Jev, and model tool use still need credentials and verification.

At the starting audit, the architecture did not provide LangGraph orchestration, a durable business-task plan/execution dashboard, dynamically generated agent definitions, controlled-access limits, shared/project memory provenance, reusable skill management, scheduled workflows, or an execution-history UI. Model configuration was coupled to Nebius. Existing bot chat/room behavior and the MIT license were retained.

## Architecture decision

Keep the upstream Next.js product and its working bot/chat/room foundation. Add a local Python FastAPI service using LangChain and LangGraph for business-task planning and execution, rather than replacing the application with an unrelated frontend. The service will default to Ollama (`qwen3:8b`), allow provider/model configuration, persist structured execution state in SQLite, and keep editable Markdown memories and skill instructions as files. The browser-facing workforce workspace will call this service. Existing Composio/MCP functionality remains clearly separated from integrations that are newly implemented or verified.

## Execution plan

1. **Audit and preserve the foundation** — inspect upstream app, dependencies, storage, permissions, mock behavior, and licensing; retain original MIT attribution and useful existing modules.
2. **Create the workforce backend** — define typed agent/task/workflow schemas, provider configuration, persistence, agent registry/factory, skills catalog, and Markdown memory with provenance.
3. **Implement LangGraph execution** — plan a request into bounded tasks, represent dependencies, run independent tasks concurrently, route each task to a configured agent/tool, persist status/output/errors, enforce retries/timeouts/cancellation, and recover interrupted work.
4. **Enforce approval and tool boundaries** — implement Ask First, Controlled Access, and Full Access; make approval a hard gate before external/write actions; record previews, decisions, and audit events.
5. **Add workforce product surfaces** — expose task plans/history, agent creation, rooms, memory, skills/tools, models, integrations, approvals, and scheduled workflows through the existing product structure.
6. **Enable real business work safely** — provide explicit mock mode, read-only repository and spreadsheet analysis paths, and credential-backed integrations; never label unconfigured or simulated behavior as live.
7. **Verify and document** — add focused tests for graph planning/execution, parallelism, memory persistence, approvals, recovery, and mock mode; document setup, architecture, feature audit, costs/dependencies, live-vs-mocked status, limitations, and a demonstration checklist.

## Delivery status

Implemented in this workspace: the separate FastAPI/LangGraph service, eight seeded specialist agents and four seeded rooms, agent generation, bounded task plans, concurrent independent task execution, retry and timeout controls, SQLite records and LangGraph checkpoints, restart interruption recovery, explicit cancellation/resume, Markdown memory scopes with provenance, eight local skill files, approval records, scheduled requests, model-provider configuration, GitHub read-only inspection, Slack API checks, CSV calculations, and the `/workforce` dashboard.

The acceptance checkpoints below describe intended behavior. See `FEATURE_AUDIT.md` for code-present versus credential-verified status. The implementation remains a local assessment prototype: collaboration rooms now keep conversation and task outputs, but agents do not autonomously exchange free-form messages or delegate beyond the bounded plan. There is no comprehensive credential-backed tool router, and the live-service demo still needs local credentials and a recording.

## Acceptance checkpoints

- The original Next.js app and its existing conversation flow still run.
- A user can submit a business request and inspect the persisted plan, per-task status, outputs, errors, and execution history.
- At least two independent tasks can be run concurrently; failures are visible and bounded retries/recovery are testable.
- An approval-denied action is never invoked; permission mode is explicit and auditable.
- Agent and project memory survive process restart and remain editable Markdown.
- Ollama is configurable without committing secrets; mock mode runs without external credentials.
- Documentation distinguishes existing upstream functionality, newly implemented functionality, and anything that remains mocked/unverified.

This plan is a delivery sequence, not a claim that every assessment minimum or live integration has already been completed. Items requiring external credentials or a recorded screen demo must be verified by the operator.
