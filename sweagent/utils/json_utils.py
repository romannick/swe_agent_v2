import json
from json import JSONDecoder
from typing import Any

def extract_first_json(text: str) -> Any:
    if not text:
        raise ValueError('empty model response')
    stripped = text.strip()
    if stripped.startswith('```json'):
        stripped = stripped.removeprefix('```json').strip()
        if stripped.endswith('```'):
            stripped = stripped[:-3].strip()
    elif stripped.startswith('```'):
        stripped = stripped.removeprefix('```').strip()
        if stripped.endswith('```'):
            stripped = stripped[:-3].strip()
    try:
        return json.loads(stripped)
    except Exception:
        pass
    decoder = JSONDecoder()
    for idx, ch in enumerate(text):
        if ch not in '[{':
            continue
        try:
            obj, _ = decoder.raw_decode(text[idx:])
            return obj
        except Exception:
            continue
    raise ValueError('No valid JSON object or array found in model output')

def to_pretty_json(data: Any) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False)
