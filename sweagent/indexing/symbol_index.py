import ast, re
from pathlib import Path
from .repo_tree import should_skip
SUPPORTED = {'.py', '.java', '.kt', '.js', '.ts', '.tsx'}

def parse_python(path):
    out = {'imports': [], 'classes': [], 'functions': [], 'dependencies': []}
    try:
        tree = ast.parse(path.read_text(encoding='utf-8', errors='ignore'))
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                out['imports'] += [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                out['imports'].append(n.module or '')
            elif isinstance(n, ast.ClassDef):
                out['classes'].append(n.name)
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out['functions'].append(n.name)
    except Exception:
        pass
    return out

def parse_java_like(path):
    text = path.read_text(encoding='utf-8', errors='ignore')
    out = {'package': None, 'imports': [], 'classes': [], 'functions': [], 'annotations': [], 'dependencies': [], 'fields': [], 'repository_domain': None, 'repository_id_type': None}
    m = re.search('^\\s*package\\s+([\\w.]+)\\s*;?', text, re.M)
    out['package'] = m.group(1) if m else None
    out['imports'] = re.findall('^\\s*import\\s+(?:static\\s+)?([\\w.*]+)\\s*;?', text, re.M)
    out['annotations'] = sorted(set(re.findall('@(RestController|Controller|Service|Repository|Entity|Configuration|Component|Bean|Mapper|RequiredArgsConstructor|Autowired)\\b', text)))
    out['classes'] = re.findall('\\b(?:class|interface|record|enum)\\s+(\\w+)', text)
    out['functions'] = re.findall('\\b(?:public|private|protected|internal|fun|suspend)\\s+[\\w<>.?]+\\s+(\\w+)\\s*\\(', text)
    fields = re.findall('(?:private|protected|public)\\s+(?:final\\s+)?([A-Z]\\w+(?:<[^;]+>)?)\\s+(\\w+)\\s*;', text)
    out['fields'] = [{'type': t, 'name': n} for t, n in fields]
    deps = [re.sub('<.*>', '', t) for t, _ in fields if t and t[0].isupper()]
    for cls in out['classes']:
        for params in re.findall(f'\\b{re.escape(cls)}\\s*\\(([^)]*)\\)', text):
            deps += re.findall('\\b([A-Z]\\w+)\\s+\\w+', params)
    out['dependencies'] = sorted(set(deps))
    repo = re.search('extends\\s+(?:JpaRepository|CrudRepository|PagingAndSortingRepository)\\s*<\\s*(\\w+)\\s*,\\s*([\\w<>]+)', text)
    if repo:
        out['repository_domain'] = repo.group(1)
        out['repository_id_type'] = repo.group(2)
    return out

def parse_ts_like(path):
    text = path.read_text(encoding='utf-8', errors='ignore')
    imports = re.findall('from\\s+[\'\\"]([^\'\\"]+)[\'\\"]', text) + re.findall('import\\s+[\'\\"]([^\'\\"]+)[\'\\"]', text)
    return {'imports': imports, 'classes': re.findall('\\bclass\\s+(\\w+)', text), 'functions': re.findall('\\bfunction\\s+(\\w+)\\s*\\(', text) + re.findall('\\bconst\\s+(\\w+)\\s*=\\s*(?:async\\s*)?\\(', text), 'components': re.findall('\\b(?:function|const)\\s+([A-Z]\\w+)', text), 'dependencies': []}

def parse_file(path):
    if path.suffix == '.py':
        return parse_python(path)
    if path.suffix in {'.java', '.kt'}:
        return parse_java_like(path)
    if path.suffix in {'.js', '.ts', '.tsx'}:
        return parse_ts_like(path)
    return {}

def build_symbol_index(root):
    root = Path(root)
    idx = {}
    for p in sorted(root.rglob('*')):
        if should_skip(p) or not p.is_file() or p.suffix not in SUPPORTED:
            continue
        data = parse_file(p)
        if data:
            idx[str(p.relative_to(root)).replace('\\', '/')] = data
    return idx

def format_symbol_index(index, max_files=450):
    lines = []
    for i, (path, data) in enumerate(index.items()):
        if i >= max_files:
            lines.append('...[truncated]')
            break
        lines.append(f'FILE: {path}')
        for k in ['package', 'annotations', 'classes', 'functions', 'dependencies', 'repository_domain', 'repository_id_type', 'components']:
            v = data.get(k)
            if v:
                lines.append(f'  {k}: {(v[:30] if isinstance(v, list) else v)}')
    return '\n'.join(lines)
