Implement the task using tools.
Every file tool supports a repo arg. If repo is omitted, the primary repo is used.

Working schema:
{
  "status": "ok",
  "thought": "brief operational note",
  "actions": [
    {"tool": "read_file", "args": {"repo": "app", "path": "..."}}
  ]
}

Completion schema:
{
  "status": "done",
  "summary": "what changed",
  "tests": "what was run"
}
