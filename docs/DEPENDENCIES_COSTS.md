# Dependencies and cost notes

This list covers the workforce extension's direct Python dependencies. The existing Next.js/Mastra app has its own dependencies in `package.json` and lockfile.

| Dependency | Use | Cost / operational note |
| --- | --- | --- |
| FastAPI, Uvicorn, Pydantic | Local HTTP API, schema validation, and ASGI server | Open source; local compute only. |
| LangChain, LangChain Core, LangGraph, LangGraph SQLite checkpointer | Model abstraction, message types, task graph, durable graph checkpoints | Open source; local compute only, subject to each package's license. |
| `langchain-ollama`, `langchain-openai`, `langchain-google-genai` | Ollama, OpenAI-compatible, and Google Gemini model adapters | Open source adapters; model inference may be local or billed by the selected provider. |
| `aiosqlite` | Async SQLite graph checkpoint storage | Open source; local disk. |
| `pandas` | CSV summaries and calculations | Open source; local CPU and memory. |
| `httpx` | GitHub, Tavily, and Slack HTTP requests | Open source; network use and service quotas apply. |
| `python-multipart` | CSV upload parsing | Open source; local CPU and disk. |
| `python-dotenv` | Load optional workforce settings from the root `.env` file | Open source; secrets remain local and `.env` is git-ignored. |

Ollama inference does not incur per-token API charges from a hosted model provider, but it uses local compute, memory, storage, and electricity. OpenAI-compatible hosted endpoints, Tavily, Slack, Composio, Browserbase, and other upstream services have provider-specific plan limits and costs. No prices are quoted because they depend on provider, region, plan, and usage; review each provider's current terms before enabling it.

Secrets are read from environment variables and must not be committed. Workforce task/run/checkpoint data and uploaded CSV files are stored locally under `data/workforce/` by default. The local demo binds the API to `127.0.0.1`; it has no authentication. Do not expose it on a network without adding a real authentication and authorization boundary.

The upstream MIT license and attribution are retained. Before redistribution, verify current license terms for every direct and transitive dependency, model, and external service. The presence of a package in the lockfile is not a license review.
