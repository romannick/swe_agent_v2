from pathlib import Path
SKIP_DIRS = {'.git', '.idea', '.vscode', '__pycache__', 'node_modules', 'target', 'build', 'dist', '.venv', 'venv', '.pytest_cache'}
TEXT_EXTENSIONS = {'.py', '.java', '.kt', '.js', '.ts', '.tsx', '.json', '.yaml', '.yml', '.xml', '.gradle', '.kts', '.md', '.properties'}

def should_skip(path: Path) -> bool:
    return any((part in SKIP_DIRS for part in path.parts))

def is_text_candidate(path: Path) -> bool:
    return path.suffix in TEXT_EXTENSIONS or path.name in {'pom.xml', 'build.gradle', 'build.gradle.kts', 'settings.gradle', 'settings.gradle.kts', 'package.json', 'pyproject.toml'}

def build_tree(root, max_files=4000):
    root = Path(root)
    out = []
    for p in sorted(root.rglob('*')):
        if should_skip(p) or not p.is_file():
            continue
        out.append(str(p.relative_to(root)).replace('\\', '/'))
        if len(out) >= max_files:
            out.append('...[truncated]')
            break
    return out

def format_tree(paths, max_lines=800):
    return '\n'.join(paths[:max_lines]) + ('\n...[truncated]' if len(paths) > max_lines else '')
