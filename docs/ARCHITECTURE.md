# OpenCrewBot 2.0 architecture

OpenCrewBot keeps the upstream Next.js/Mastra bot application and adds a local Python service for the assessment's business-workforce execution. Both services run on loopback during local use and store their own data under `data/`.

```mermaid
flowchart LR
  U[Business user] --> N[Next.js 16 workspace]
  N -->|HTTP localhost:8000| F[FastAPI workforce API]
  N --> M[Original Mastra bot API]
  F --> S[SQLite run, agent, room, workflow, approval and audit records]
  F --> G[LangGraph planner, task executor and synthesizer]
  G --> L[LangChain provider adapter]
  L --> GM3[Google Gemini API]
  L --> O[Ollama local model]
  L --> H[Optional OpenAI-compatible endpoint]
  G --> E[Evidence adapters]
  E --> GH[GitHub read API]
  E --> TV[Tavily search]
  E --> CSV[Pandas CSV calculations]
  G --> MM[Editable Markdown agent, room, project and user memory]
  F --> Q[Approval gate and audit trail]
  F --> SC[Persistent interval scheduler]
  SC --> G
```

## Request execution

1. A dashboard task or room message creates a persistent `RunRecord` and returns a run ID.
2. LangGraph plans at most six tasks. It validates the agent/skill IDs and the dependency graph. Room plans assign tasks only to room members.
3. Tasks without unresolved dependencies run concurrently up to `WORKFORCE_MAX_PARALLEL_TASKS`. Each task uses its agent persona, selected skill guidance, memory, evidence, room history, and completed prerequisite outputs.
4. Failures retry up to `WORKFORCE_MAX_TASK_RETRIES`; each attempt is bounded by the run timeout and configured task timeout. Cancellation and restart recovery update durable run/task status.
5. The synthesis node assembles outputs and usage. Room runs append intermediate task results and the final result to persistent room messages. Direct agent conversations use a single-agent run and persist both sides of the exchange.

LangGraph checkpoints live in `data/workforce/langgraph-checkpoints.sqlite3`; application records are in `data/workforce/workforce.sqlite3`. Memory content is plain Markdown under `data/workforce/memories/`; provenance is stored beside each Markdown file. Uploaded CSV files are stored under `data/workforce/uploads/`.

## Approval and integrations

Slack posting is isolated behind a pending approval record. Rejecting the record marks it rejected and returns without calling Slack. Approval is required before the sender is invoked. GitHub inspection is read-only. Tavily search and Slack checks require credentials from `.env`; the integration panel identifies missing configuration. Composio and MCP remain upstream features and are not counted as verified workforce integrations.

The Workforce service uses FastAPI CORS allow-origins for the two local Next.js addresses and must be launched bound to `127.0.0.1`. CORS is not authentication: the local service has no user sign-in and must not be exposed to an untrusted network.

## Provider and mock behavior

LangChain initializes Google Gemini, Ollama, OpenAI, or OpenAI-compatible chat models from runtime configuration. The saved workforce default is Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`); agent definitions can select a provider/model, and hosted token usage is recorded when returned. If both `LLM_INPUT_COST_USD_PER_MILLION` and `LLM_OUTPUT_COST_USD_PER_MILLION` are configured, the service records a token-based USD estimate; the estimate excludes any provider-specific fees outside those rates. Mock mode is explicit per run or configured by `WORKFORCE_MOCK_MODE`; it labels simulated outputs and uses a deterministic plan. Mock output is not evidence of research, model quality, or live integration behavior. The upstream chat app continues to use its original runtime.

See [the feature audit](FEATURE_AUDIT.md) for implemented versus unverified capabilities and [the dependency/cost notes](DEPENDENCIES_COSTS.md) for operating costs and external services.
