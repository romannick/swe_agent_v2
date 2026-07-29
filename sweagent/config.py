from pathlib import Path
import yaml

def _migrate_legacy(data):
    if data.get('repositories'):
        return data
    gh = data.get('github', {})
    env = data.get('environment', {})
    if gh.get('repo_url'):
        name = gh.get('local_repo_name') or Path(gh['repo_url']).stem.replace('.git', '')
        data['repositories'] = [{'name': 'app', 'role': 'primary application repository', 'repo_url': gh['repo_url'], 'local_path': str(Path(env.get('workspace_root', './workspaces')) / name), 'default_branch': gh.get('default_branch', 'main'), 'primary': True, 'branch_strategy': 'create', 'test_commands': env.get('test_commands', [])}]
    return data

def load_config(path):
    p = Path(path)
    data = yaml.safe_load(p.read_text(encoding='utf-8')) or {}
    data = _migrate_legacy(data)
    if not data.get('repositories'):
        raise ValueError('No repositories configured')
    if not any((r.get('primary') for r in data['repositories'])):
        data['repositories'][0]['primary'] = True
    for r in data['repositories']:
        r.setdefault('role', 'repository')
        r.setdefault('default_branch', 'main')
        r.setdefault('branch_strategy', 'create')
        r.setdefault('test_commands', [])
        r.setdefault('edit_policy', {})
    data.setdefault('model', {})
    data['model'].setdefault('name', 'ollama/llama3.1:8b')
    data['model'].setdefault('temperature', 0.2)
    data['model'].setdefault('max_tokens', 4096)
    data.setdefault('semantic_index', {})
    data['semantic_index'].setdefault('enabled', True)
    data['semantic_index'].setdefault('chunk_size', 1200)
    data['semantic_index'].setdefault('chunk_overlap', 150)
    data['semantic_index'].setdefault('top_k', 8)
    data.setdefault('execution', {})
    data['execution'].setdefault('max_repair_attempts', 3)
    data['execution'].setdefault('require_review_approval_to_commit', True)
    data.setdefault('environment', {})
    data['environment'].setdefault('index_root', './.sweagent/indexes')
    data['environment'].setdefault('git_enabled', True)
    data['environment'].setdefault('protected_files', [])
    data['environment'].setdefault('allow_protected_edits', False)
    data.setdefault('logging', {})
    data['logging'].setdefault('log_dir', './logs')
    data.setdefault('github', {})
    data['github'].setdefault('create_pr', True)
    data.setdefault('costs', {})
    data['costs'].setdefault('input_per_1m', 0.0)
    data['costs'].setdefault('output_per_1m', 0.0)
    return data
