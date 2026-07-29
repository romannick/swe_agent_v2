from pathlib import Path
from fnmatch import fnmatch

def normalize_repo_path(repo_root: Path, path: str) -> Path:
    if not path or '\x00' in path:
        raise ValueError('Invalid empty or NUL-containing path')
    rel = Path(path.lstrip('/'))
    full = (repo_root / rel).resolve()
    root = repo_root.resolve()
    if full != root and root not in full.parents:
        raise ValueError(f'Path escapes repository root: {path}')
    return full

def relpath(repo_root: Path, path: Path) -> str:
    return str(path.resolve().relative_to(repo_root.resolve())).replace('\\', '/')

def is_protected(path: str, patterns: list[str]) -> bool:
    p = path.replace('\\', '/').lstrip('/')
    return any((fnmatch(p, pat) or p == pat.rstrip('/**') for pat in patterns))
