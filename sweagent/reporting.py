from pathlib import Path
from datetime import datetime
import json

def write_execution_report(path, *, task, dry_run, memory, review, impact, token_tracker, diffs, plan_state=None):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    lines = ['# SWE Agent Execution Report', '', f'Generated: {datetime.now().isoformat()}', f'Dry run: {dry_run}', '', '## Task', task, '', '## Modified files']
    lines += [f'- {x}' for x in memory.modified_files] or ['None']
    if plan_state is not None:
        lines += ['', '## Plan state', '```json', json.dumps(plan_state.to_dict(), indent=2, ensure_ascii=False), '```']
    lines += ['', '## Test results', '```json', json.dumps(memory.test_results, indent=2, ensure_ascii=False), '```', '', '## Review', '```json', json.dumps(review, indent=2, ensure_ascii=False), '```', '', '## Impact analysis', '```json', json.dumps(impact, indent=2, ensure_ascii=False), '```', '', '## Token usage and cost', '```json', token_tracker.to_json(), '```', '', '## Diff summary']
    for repo, diff in diffs.items():
        lines += [f'### {repo}', f'Changed diff length: {len(diff)} characters']
    p.write_text('\n'.join(lines), encoding='utf-8')
    return p
