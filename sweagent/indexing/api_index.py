import re
from pathlib import Path
from .repo_tree import should_skip
HTTP = {'GetMapping': 'GET', 'PostMapping': 'POST', 'PutMapping': 'PUT', 'PatchMapping': 'PATCH', 'DeleteMapping': 'DELETE', 'RequestMapping': 'REQUEST'}

def _annotation_path(args):
    m = re.search('(?:value\\s*=\\s*)?["\\\']([^"\\\']+)["\\\']', args or '')
    return m.group(1) if m else ''

def _join(base, path):
    full = '/'.join([base.strip('/'), path.strip('/')]).strip('/')
    return '/' + full if full else '/'

def build_api_index(root):
    root = Path(root)
    routes = []
    for p in sorted(root.rglob('*.java')):
        if should_skip(p) or not p.is_file():
            continue
        text = p.read_text(encoding='utf-8', errors='ignore')
        if '@RestController' not in text and '@Controller' not in text:
            continue
        cm = re.search('\\bclass\\s+(\\w+)', text) or re.search('\\binterface\\s+(\\w+)', text)
        cls = cm.group(1) if cm else p.stem
        before = text[:text.find('class ') if 'class ' in text else 0]
        base = ''
        for _, args in re.findall('@(RequestMapping)\\s*(?:\\(([^)]*)\\))?', before):
            base = _annotation_path(args)
        pat = re.compile('@(?P<ann>GetMapping|PostMapping|PutMapping|PatchMapping|DeleteMapping|RequestMapping)\\s*(?:\\((?P<args>[^)]*)\\))?\\s*(?:public|private|protected)?\\s*[\\w<>.?]+\\s+(?P<handler>\\w+)\\s*\\(', re.S)
        for m in pat.finditer(text):
            ann = m.group('ann')
            args = m.group('args') or ''
            method = HTTP[ann]
            if ann == 'RequestMapping':
                mm = re.search('method\\s*=\\s*RequestMethod\\.(\\w+)', args)
                method = mm.group(1) if mm else 'REQUEST'
            routes.append({'method': method, 'path': _join(base, _annotation_path(args)), 'controller': cls, 'handler': m.group('handler'), 'file': str(p.relative_to(root)).replace('\\', '/')})
    return routes

def format_api_index(routes, max_routes=200):
    lines = [f"{r['method']} {r['path']} -> {r['controller']}.{r['handler']} ({r['file']})" for r in routes[:max_routes]]
    if len(routes) > max_routes:
        lines.append('...[truncated]')
    return '\n'.join(lines)
