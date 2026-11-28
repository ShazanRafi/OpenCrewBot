# Verification record

Environment: Windows, Python 3.12 virtual environment, Node.js with the lockfile-installed Next.js 16.4.0 packages. Recorded 27 November 2026.

## Automated checks

| Check | Result | Coverage |
| --- | --- | --- |
| `.venv\Scripts\python.exe -m unittest discover -s tests -v` | **Passed: 14 tests (28 November 2026)** | Backend workforce integration and unit coverage. |
| `npm.cmd run lint` | **Passed** | ESLint across the Next.js application. |
| `npm.cmd run build` | **Passed** | Next.js production compile, TypeScript, static page generation, including `/workforce`. |
| `.venv\Scripts\python.exe -m pip check` | **Passed** | Python environment has no broken requirements. |
| Production HTTP `GET /workforce` | **200 OK** | Served AI Workforce page through `next start`. |
| `git diff --check` | **Passed** | No whitespace errors in the change set. |

Latest smoke checks on 28 November 2026: the existing Next.js development server returned HTTP 200 for `/` and `/workforce`; FastAPI `/api/v1/health` returned `ok: true` in live mode with `google-genai` configured. The integration inventory contained five entries. No fresh live model request was made during this check.

## Runtime checks

- Started the FastAPI service with `WORKFORCE_MOCK_MODE=true` and an isolated data directory. The health endpoint reported mock mode; API counts were 8 agents, 4 rooms, and 8 skills.
- Posted a task to a seeded room and observed a completed run with five persisted messages (user input, three task outputs, and final response).
- Wrote and read user memory; provenance was present. Rejected Slack approvals do not call the sender; mocked approval of a Slack post invokes the dispatcher once.
- Uploaded the synthetic sample CSV and verified pandas reported 12 rows and INR 112,000 total revenue. All values are fictional fixture data, not business findings.
- Called the read-only GitHub integration against `Studio1-OSS/OpenCrewBot`; the live GitHub REST API returned repository metadata, README, and issue data successfully. This and the Slack/Tavily checks verify three read-only integration paths.
- Made a minimal live Gemini API call to `gemini-3.5-flash-lite`; the request succeeded and returned provider usage metadata (8 input tokens, 1 output token). The API key was not printed.
- Read-only live checks succeeded for Slack `auth.test` and Tavily search; no Slack message was sent.
- Two live Gemini/Tavily workforce runs completed: market intelligence (`efa33985-4c87-46f8-8ea7-3b6a9e06c42d`, four tasks, 11,856 input / 5,736 output tokens) and the Class 11 campaign (`e4aa8836-5f1a-456d-b1a6-c1496d4bf18d`, four tasks, 9,065 input / 6,421 output tokens). Estimated cost is null because token rates are not configured. Source-backed reports are in `docs/demos/`.
- Read-only upstream GitHub inspection produced the prioritized report in `docs/demos/development_team_review.md`; no upstream writes were made.
- Created the active weekly MeetUniversity competitor monitor (`6622b0b2-e289-40e8-9913-7ffc5d2cca82`) and completed a four-task Run now execution (`1c1ed954-a7b7-411d-877c-041420e1b769`). Its workflow, first-run history, and unverified-claim caveat are documented in `docs/demos/autonomous_competitor_monitor.md`. The scheduler requires the API to stay running; a full weekly recurrence has not yet elapsed.

## Not verified in this environment

- Ollama at `http://127.0.0.1:11434` did not respond; the workforce uses Gemini for live runs.
- No MeetUniversity-provided sales spreadsheet, campaign guardrails, screen recording, or deployment URL was supplied/created. Do not present the synthetic CSV as MeetUniversity facts. Deployment and recording are outside the requested code-completion scope.
- The suite verifies interruption recovery state transitions and retry behavior. It does not guarantee exactly-once execution or test irreversible real-world actions.
