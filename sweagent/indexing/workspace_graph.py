import json, re

def _read(path):
    try:
        return path.read_text(encoding='utf-8', errors='ignore')
    except Exception:
        return ''

def build_workspace_graph(repos):
    nodes = [{'repo': r.name, 'role': r.role, 'path': str(r.local_path)} for r in repos]
    edges = []
    artifacts = {}
    for r in repos:
        pom = r.local_path / 'pom.xml'
        if pom.exists():
            m = re.search('<artifactId>([^<]+)</artifactId>', _read(pom))
            if m:
                artifacts[m.group(1)] = r.name
        pkg = r.local_path / 'package.json'
        if pkg.exists():
            try:
                name = json.loads(_read(pkg)).get('name')
                if name:
                    artifacts[name] = r.name
            except Exception:
                pass
    for r in repos:
        text = '\n'.join((_read(r.local_path / f) for f in ['pom.xml', 'build.gradle', 'build.gradle.kts', 'package.json', 'pyproject.toml'] if (r.local_path / f).exists()))
        for artifact, target in artifacts.items():
            if target != r.name and artifact in text:
                edges.append({'from_repo': r.name, 'to_repo': target, 'kind': 'declared_dependency', 'artifact': artifact})
        for other in repos:
            if other.name != r.name and other.name in text:
                edges.append({'from_repo': r.name, 'to_repo': other.name, 'kind': 'name_reference', 'artifact': other.name})
    return {'nodes': nodes, 'edges': edges}
