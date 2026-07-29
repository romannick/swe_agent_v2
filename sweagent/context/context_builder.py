class ContextBuilder:

    def __init__(self, max_chars: int=32000):
        self.max_chars = max_chars

    def compact(self, sections: list[tuple[str, str]]) -> str:
        out = []
        remaining = self.max_chars
        for title, content in sections:
            text = str(content)
            header = f'\n\n## {title}\n'
            budget = max(0, remaining - len(header))
            if budget <= 0:
                break
            chunk = text[:budget]
            out.append(header + chunk + ('\n...[truncated]' if len(text) > budget else ''))
            remaining -= len(out[-1])
        return ''.join(out).strip()
