from pathlib import Path
import json
from .repo_tree import build_tree, format_tree
from .symbol_index import build_symbol_index, format_symbol_index
from .dependency_graph import build_dependency_graph, format_dependency_graph
from .api_index import build_api_index, format_api_index
from sweagent.utils.shell import run_command

class RepoIndex:

    def __init__(self, repo_name, repo_root, role=''):
        self.repo_name = repo_name
        self.repo_root = Path(repo_root)
        self.role = role
        self.tree = []
        self.symbols = {}
        self.graph = {}
        self.api_routes = []
        self.git_sha = ''

    def refresh(self):
        self.tree = build_tree(self.repo_root)
        self.symbols = build_symbol_index(self.repo_root)
        self.graph = build_dependency_graph(self.repo_root)
        self.api_routes = build_api_index(self.repo_root)
        res = run_command(['git', 'rev-parse', 'HEAD'], cwd=self.repo_root)
        self.git_sha = res.stdout.strip() if res.ok else ''
        return self

    def to_dict(self):
        return {'repo': self.repo_name, 'role': self.role, 'path': str(self.repo_root), 'git_sha': self.git_sha, 'tree': self.tree, 'symbols': self.symbols, 'graph': self.graph, 'api_routes': self.api_routes}

    @classmethod
    def from_dict(cls, d):
        o = cls(d['repo'], d['path'], d.get('role', ''))
        o.git_sha = d.get('git_sha', '')
        o.tree = d.get('tree', [])
        o.symbols = d.get('symbols', {})
        o.graph = d.get('graph', {})
        o.api_routes = d.get('api_routes', [])
        return o

    def save(self, path):
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding='utf-8')

    def summary(self):
        return '\n\n'.join([f'# Repository: {self.repo_name}\nRole: {self.role}', '## Tree\n' + format_tree(self.tree), '## Symbols\n' + format_symbol_index(self.symbols), '## API routes\n' + format_api_index(self.api_routes), '## Dependency graph\n' + format_dependency_graph(self.graph)])
