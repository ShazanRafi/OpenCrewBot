# Local demonstration guide

This guide is a checklist for recording the product. A 19-case local regression suite is included at `tests/test_workforce.py`; it does not verify every credential-backed flow, model quality, or every assessment acceptance criterion. Label each recording segment with the observed backend mode and avoid presenting mock text as research.

## Before recording

1. Confirm the configured Gemini API key and model are ready, or choose another configured provider. If a live provider is unavailable, set `WORKFORCE_MOCK_MODE=true` and label the run as simulated.
2. Start the workforce API and Next.js app using the README instructions. Open `/workforce` and show the backend status.
3. For live web research, configure `TAVILY_API_KEY`. For repository inspection, use a public GitHub URL or configure `GITHUB_TOKEN`. Slack checks require `SLACK_BOT_TOKEN`. Current read-only checks for GitHub, Slack authentication, and Tavily search have succeeded. Do not expose credentials in the recording.
4. Use a non-sensitive sample CSV for spreadsheet analysis. `samples/meetuniversity_synthetic_sales.csv` is fictional test data, not MeetUniversity data; the upload is stored in `data/workforce/uploads/`.

## Suggested recording sequence

1. **Workforce and planning:** submit a multi-part task, show the persisted plan, assigned specialists, task states, and consolidated output. Run once with mock enabled if demonstrating the mock label.
2. **Dynamic agent and room setup:** create an agent from a natural-language description and show the stored definition; open a seeded room, send a task, and show member-agent messages and the consolidated result in persistent room history.
3. **Market and campaign work:** submit a MeetUniversity research or Class 11 Aspirations campaign request with live web search configured. Show source URLs returned as evidence. Separate sourced facts from model recommendations and unsupported assumptions.
4. **Spreadsheet work:** upload a sample sales CSV, request funnel and segment analysis, and show the pandas summary in the run. Recommendations should be tied to the supplied columns and calculations.
5. **Repository review:** inspect a GitHub repository and show returned metadata, README excerpt, and open issues. This integration is read-only; it does not edit the repository.
6. **Scheduled workflow:** create an interval workflow, use **Run now**, show its next run, pause and resume it, and show a run in history. The scheduler only runs while the API process is active.
7. **Memory:** edit project or user Markdown memory, reload the dashboard (and, if desired, restart both services), then show the file content and provenance entries.
8. **Approval enforcement:** create a Slack preview. Reject it and show the audit status; rejection must not call Slack. If demonstrating an approved post, use a test channel and explicitly show approval first; valid credentials and channel permissions are required.
9. **Recovery:** interrupt the API during a non-sensitive run, restart it, show the run marked interrupted, then resume and inspect task history. Re-execution is at-least-once for unfinished tasks, so do not use this demonstration with irreversible actions.

## Evidence to retain

- Screen recording (5–10 minutes) and its date/environment.
- Output of `GET /api/v1/health` with `mode` and provider state.
- Example task history with task statuses, attempts, and outputs.
- Approval record and audit event for a rejected action.
- Memory Markdown and provenance after restart.
- The synthetic CSV fixture and its calculation output used in the recording.
- A list of which integration credentials were configured and which checks succeeded, with secrets redacted.

The public-source market report and campaign draft are in `docs/demos/`; they are not internal MeetUniversity findings. The sales analysis remains synthetic until an approved company CSV is supplied. Campaign guardrails, cancellation/retry demonstrations, and the screen recording require separate operator steps.
