from dataclasses import dataclass, field, asdict
import json

@dataclass
class UsageRecord:
    agent: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

@dataclass
class TokenTracker:
    input_per_1m: float = 0.0
    output_per_1m: float = 0.0
    records: list[UsageRecord] = field(default_factory=list)

    def add(self, agent: str, usage):
        if not usage:
            return
        if isinstance(usage, dict):
            prompt = usage.get('prompt_tokens', 0) or 0
            comp = usage.get('completion_tokens', 0) or 0
            total = usage.get('total_tokens', prompt + comp) or 0
        else:
            prompt = getattr(usage, 'prompt_tokens', 0) or 0
            comp = getattr(usage, 'completion_tokens', 0) or 0
            total = getattr(usage, 'total_tokens', prompt + comp) or 0
        self.records.append(UsageRecord(agent, prompt, comp, total))

    def totals(self):
        prompt = sum((r.prompt_tokens for r in self.records))
        comp = sum((r.completion_tokens for r in self.records))
        total = sum((r.total_tokens for r in self.records))
        cost = prompt / 1000000 * self.input_per_1m + comp / 1000000 * self.output_per_1m
        return {'prompt_tokens': prompt, 'completion_tokens': comp, 'total_tokens': total, 'estimated_cost': cost}

    def to_json(self):
        return json.dumps({'totals': self.totals(), 'records': [asdict(r) for r in self.records]}, indent=2)
