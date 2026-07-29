from pathlib import Path
from litellm import completion
from pydantic import ValidationError
from sweagent.utils.json_utils import extract_first_json, to_pretty_json

class BaseAgent:

    def __init__(self, cfg, name, token_tracker=None):
        self.cfg = cfg
        self.name = name
        self.agent_cfg = cfg.get('agents', {}).get(name, {})
        self.model = cfg.get('model', {}).get('name')
        self.temperature = cfg.get('model', {}).get('temperature', 0.2)
        self.max_tokens = cfg.get('model', {}).get('max_tokens', 4096)
        self.max_steps = self.agent_cfg.get('max_steps', 5)
        self.messages = []
        self.token_tracker = token_tracker

    def load_prompt(self, key):
        p = Path(self.agent_cfg.get(key, ''))
        return p.read_text(encoding='utf-8') if p.exists() else ''

    def call_model(self):
        res = completion(model=self.model, messages=self.messages, temperature=self.temperature, max_tokens=self.max_tokens)
        if self.token_tracker:
            self.token_tracker.add(self.name, getattr(res, 'usage', None))
        return res.choices[0].message.content

    def validated_call(self, schema):
        out = self.call_model()
        for attempt in range(2):
            try:
                return schema.model_validate(extract_first_json(out))
            except (Exception, ValidationError) as exc:
                if attempt == 1:
                    raise
                self.messages.append({'role': 'assistant', 'content': out})
                self.messages.append({'role': 'user', 'content': f'Return ONLY valid JSON matching schema. Error: {exc}'})
                out = self.call_model()

    @staticmethod
    def compact(data, limit=18000):
        text = to_pretty_json(data)
        return text[:limit] + ('\n...[truncated]' if len(text) > limit else '')
