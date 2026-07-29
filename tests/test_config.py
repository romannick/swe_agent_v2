from pathlib import Path
from sweagent.config import load_config

def test_legacy_config_migrates(tmp_path):
    cfg = tmp_path / 'config.yaml'
    cfg.write_text('\ngithub:\n  repo_url: git@example.com:org/repo.git\n  local_repo_name: repo\nenvironment:\n  workspace_root: ./workspaces\n')
    data = load_config(cfg)
    assert data['repositories'][0]['name'] == 'app'
    assert data['repositories'][0]['primary'] is True
