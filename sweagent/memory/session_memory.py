from dataclasses import dataclass, field, asdict
from pathlib import Path
from datetime import datetime, timezone
import json

@dataclass
class SessionMemory:
    task: str
    decisions: list[str] = field(default_factory=list)
    modified_files: list[str] = field(default_factory=list)
    tool_results: list[dict] = field(default_factory=list)
    reviews: list[str] = field(default_factory=list)
    test_results: list[dict] = field(default_factory=list)
    reports: dict = field(default_factory=dict)

    def add_modified_file(self, repo, path):
        item = f'{repo}:{path}'
        if item not in self.modified_files:
            self.modified_files.append(item)

    def add_tool_result(self, tool, args, result):
        text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
        self.tool_results.append({'tool': tool, 'args': args, 'result': text[:6000] + ('\n...[truncated]' if len(text) > 6000 else '')})
        self.tool_results = self.tool_results[-40:]

    def summary_text(self):
        return json.dumps({'task': self.task, 'decisions': self.decisions[-20:], 'modified_files': self.modified_files, 'recent_tool_results': self.tool_results[-12:], 'reviews': self.reviews[-10:], 'test_results': self.test_results[-10:]}, indent=2, ensure_ascii=False)

    def save(self, path):
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = asdict(self)
        payload['saved_at'] = datetime.now(timezone.utc).isoformat()
        p.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding='utf-8')
