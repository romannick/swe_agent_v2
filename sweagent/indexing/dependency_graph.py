from pathlib import Path
import json
from .symbol_index import build_symbol_index

def _simple(n):
    return n.split('.')[-1].split('/')[-1].replace('*', '')

def build_dependency_graph(root):
    idx = build_symbol_index(root)
    owners = {}
    for path, data in idx.items():
        for cls in data.get('classes', []) + data.get('components', []):
            owners[cls] = path
        owners.setdefault(Path(path).stem, path)
    nodes = []
    edges = []
    for path, data in idx.items():
        nodes.append({'id': path, 'classes': data.get('classes', []), 'annotations': data.get('annotations', [])})
        for imp in data.get('imports', []) or []:
            target = owners.get(_simple(imp))
            if target and target != path:
                edges.append({'from': path, 'to': target, 'kind': 'import', 'symbol': _simple(imp)})
        for dep in data.get('dependencies', []) or []:
            target = owners.get(dep)
            if target and target != path:
                edges.append({'from': path, 'to': target, 'kind': 'dependency', 'symbol': dep})
        domain = data.get('repository_domain')
        if domain and owners.get(domain):
            edges.append({'from': path, 'to': owners[domain], 'kind': 'repository_domain', 'symbol': domain})
    return {'nodes': nodes, 'edges': edges}

def format_dependency_graph(graph, max_edges=500):
    return json.dumps({'nodes': graph.get('nodes', [])[:300], 'edges': graph.get('edges', [])[:max_edges]}, indent=2, ensure_ascii=False)
