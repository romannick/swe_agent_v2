Create a safe implementation plan for the task.
Prefer existing project patterns. Identify repositories, files to inspect, tests to run, and risks.
Schema:
{
  "status": "ok",
  "summary": "short summary",
  "repo_plan": [
    {"repo": "name", "role": "why this repo matters", "steps": ["step"]}
  ],
  "files_to_inspect": [
    {"repo": "name", "path": "relative/path", "reason": "why"}
  ],
  "risks": ["risk"]
}
