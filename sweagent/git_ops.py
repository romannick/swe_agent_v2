from pathlib import Path
import re
from sweagent.utils.shell import run_command

def slugify_branch(task):
    slug = re.sub('[^a-zA-Z0-9._-]+', '-', task.lower()).strip('-')[:80]
    return f"feature/{slug or 'swe-agent-change'}"

class GitOps:

    def __init__(self, repo_path):
        self.repo_path = Path(repo_path)

    @staticmethod
    def clone(repo_url, repo_path):
        repo_path = Path(repo_path)
        repo_path.parent.mkdir(parents=True, exist_ok=True)
        res = run_command(['git', 'clone', repo_url, str(repo_path)])
        if not res.ok:
            raise RuntimeError(res.combined)

    def checkout_and_pull(self, branch):
        for cmd in (['git', 'reset', '--hard'], ['git', 'clean', '-fd'], ['git', 'checkout', branch], ['git', 'pull']):
            run_command(cmd, cwd=self.repo_path)

    def create_branch(self, branch, strategy='create'):
        if strategy in {'read_only', 'disabled'}:
            return
        if strategy == 'reuse' and run_command(['git', 'checkout', branch], cwd=self.repo_path).ok:
            return
        run_command(['git', 'branch', '-D', branch], cwd=self.repo_path)
        res = run_command(['git', 'checkout', '-b', branch], cwd=self.repo_path)
        if not res.ok:
            raise RuntimeError(res.combined)

    def has_changes(self):
        return bool(run_command(['git', 'status', '--porcelain'], cwd=self.repo_path).stdout.strip())

    def diff(self):
        return run_command(['git', 'diff'], cwd=self.repo_path).stdout

    def commit(self, msg):
        run_command(['git', 'add', '.'], cwd=self.repo_path)
        if not self.has_changes():
            return False
        res = run_command(['git', 'commit', '-m', msg], cwd=self.repo_path)
        if not res.ok:
            raise RuntimeError(res.combined)
        return True

    def push(self, branch):
        res = run_command(['git', 'push', '-u', 'origin', branch], cwd=self.repo_path)
        if not res.ok:
            raise RuntimeError(res.combined)

    def create_pr(self, title, body):
        return run_command(['gh', 'pr', 'create', '--title', title, '--body', body], cwd=self.repo_path)
