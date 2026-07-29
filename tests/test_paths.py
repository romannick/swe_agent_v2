from sweagent.utils.paths import normalize_repo_path, is_protected
import pytest

def test_normalize_inside(tmp_path):
    p = normalize_repo_path(tmp_path, 'a/b.txt')
    assert tmp_path.resolve() in p.parents

def test_normalize_escape(tmp_path):
    with pytest.raises(ValueError):
        normalize_repo_path(tmp_path, '../x')

def test_protected():
    assert is_protected('.github/workflows/ci.yml', ['.github/workflows/**'])
