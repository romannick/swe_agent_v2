import tempfile
from fnmatch import fnmatch
from pathlib import Path

from sweagent.tools.base import ToolResult
from sweagent.utils.paths import normalize_repo_path, relpath, is_protected
from sweagent.indexing.repo_tree import should_skip, build_tree
from sweagent.indexing.semantic_index import semantic_search
from sweagent.utils.shell import run_command


READ_TOOLS = {
    'read_file',
    'search',
    'list_files',
    'semantic_search',
    'git_status',
}

WRITE_TOOLS = {
    'write_file',
    'replace_text',
    'apply_patch',
    'run_tests',
    'git_status',
    'git_diff',
    'read_file',
    'search',
    'list_files',
    'semantic_search',
}

REVIEW_TOOLS = {
    'read_file',
    'git_diff',
    'git_status',
    'search',
    'semantic_search',
    'list_files',
}


class MultiRepoToolRegistry:

    def __init__(self, workspace, cfg, phase='write'):
        self.workspace = workspace
        self.cfg = cfg
        self.phase = phase
        env = cfg.get('environment', {})
        self.global_protected = env.get('protected_files', [])
        self.allow = bool(env.get('allow_protected_edits', False))

    def allowed(self):
        return {
            'read': READ_TOOLS,
            'write': WRITE_TOOLS,
            'review': REVIEW_TOOLS,
        }[self.phase]

    def describe(self):
        return '\n'.join((f'- {t}' for t in sorted(self.allowed())))

    def _repo(self, args):
        name = args.get('repo') or self.workspace.primary.name
        if name not in self.workspace.by_name:
            raise ValueError(f'Unknown repo: {name}')
        r = self.workspace.by_name[name]
        return (r, r.local_path)

    def _match_any(self, path, patterns):
        return any((fnmatch(path, p) or path == p.rstrip('/**') for p in patterns or []))

    def _ensure_writable(self, repo, path=None):
        if not repo.writable:
            raise PermissionError(
                f'Repository {repo.name} is not writable because branch_strategy={repo.branch_strategy}'
            )

        if not path:
            return

        clean = path.replace('\\', '/').lstrip('/')
        policy = repo.edit_policy or {}

        if self._match_any(clean, policy.get('deny', [])):
            raise PermissionError(f'File denied by repo edit_policy: {clean}')

        if is_protected(clean, self.global_protected) and not self.allow:
            raise PermissionError(f'Protected file cannot be edited: {clean}')

        allow = policy.get('allow', [])
        if allow and not self._match_any(clean, allow) and not self.allow:
            raise PermissionError(f'File not allowed by repo edit_policy: {clean}')

        if self._match_any(clean, policy.get('require_approval', [])) and not self.allow:
            raise PermissionError(f'File requires approval: {clean}')

    def run(self, name, args=None):
        args = args or {}
        if name not in self.allowed():
            return ToolResult(False, '', f'Tool {name} is not allowed during {self.phase} phase')

        try:
            return getattr(self, '_' + name)(args)
        except Exception as exc:
            return ToolResult(False, '', str(exc))

    def _read_file(self, args):
        _, root = self._repo(args)
        path = args['path']
        full = normalize_repo_path(root, path)

        if not full.exists() or not full.is_file():
            return ToolResult(False, '', f'File not found: {path}')

        text = full.read_text(encoding='utf-8', errors='ignore')
        return ToolResult(
            True,
            text[:30000] + ('\n...[truncated]' if len(text) > 30000 else ''),
        )

    def _write_file(self, args):
        repo, root = self._repo(args)
        path = args['path'].lstrip('/')
        self._ensure_writable(repo, path)

        full = normalize_repo_path(root, path)
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(args.get('content', ''), encoding='utf-8')

        return ToolResult(True, {'repo': repo.name, 'written': relpath(root, full)})

    def _replace_text(self, args):
        repo, root = self._repo(args)
        path = args['path'].lstrip('/')
        self._ensure_writable(repo, path)

        full = normalize_repo_path(root, path)
        text = full.read_text(encoding='utf-8', errors='ignore')
        old = args['old']
        new = args['new']
        count = int(args.get('count', 1))

        if old not in text:
            return ToolResult(False, '', 'Old text not found')

        full.write_text(text.replace(old, new, count), encoding='utf-8')

        return ToolResult(
            True,
            {
                'repo': repo.name,
                'replaced': relpath(root, full),
                'occurrences': min(count, text.count(old)),
            },
        )

    def _apply_patch(self, args):
        repo, root = self._repo(args)
        self._ensure_writable(repo)

        patch = args.get('patch', '')
        if not patch.strip():
            return ToolResult(False, '', 'patch is required')

        touched = []
        for line in patch.splitlines():
            if line.startswith('+++ b/') or line.startswith('--- a/'):
                p = line[6:]
                if p != '/dev/null':
                    touched.append(p)

        for p in set(touched):
            self._ensure_writable(repo, p)

        with tempfile.NamedTemporaryFile('w', delete=False, encoding='utf-8') as f:
            f.write(patch)
            patch_file = f.name

        check = run_command(['git', 'apply', '--check', patch_file], cwd=root)
        if not check.ok:
            return ToolResult(False, check.combined, 'Patch check failed')

        res = run_command(['git', 'apply', patch_file], cwd=root)
        return ToolResult(
            res.ok,
            {
                'repo': repo.name,
                'touched': sorted(set(touched)),
                'output': res.combined[:10000],
            },
            res.stderr,
        )

    def _search(self, args):
        _, root = self._repo(args)
        pattern = args.get('pattern', '')

        if not pattern:
            return ToolResult(False, '', 'pattern required')

        hits = []
        for p in root.rglob('*'):
            if should_skip(p) or not p.is_file():
                continue

            try:
                if pattern.lower() in p.read_text(encoding='utf-8', errors='ignore').lower():
                    hits.append(str(p.relative_to(root)).replace('\\', '/'))
            except Exception:
                pass

            if len(hits) >= int(args.get('max_results', 100)):
                break

        return ToolResult(True, hits)

    def _semantic_search(self, args):
        repo, _ = self._repo(args)
        top_k = int(args.get('top_k', self.cfg.get('semantic_index', {}).get('top_k', 8)))
        return ToolResult(
            True,
            semantic_search(self.workspace.load_semantic(repo.name), args.get('query', ''), top_k),
        )

    def _list_files(self, args):
        _, root = self._repo(args)
        prefix = args.get('prefix', '').strip('/')
        paths = build_tree(root, int(args.get('max_results', 300)))
        return ToolResult(True, [p for p in paths if not prefix or p.startswith(prefix)])

    def _git_diff(self, args):
        _, root = self._repo(args)
        res = run_command(['git', 'diff'], cwd=root)
        return ToolResult(res.ok, res.stdout[:30000], res.stderr)

    def _git_status(self, args):
        _, root = self._repo(args)
        res = run_command(['git', 'status', '--porcelain'], cwd=root)
        return ToolResult(res.ok, res.stdout, res.stderr)

    def _run_tests(self, args):
        """
        Run tests for a repository using safe fallback semantics.

        Important behavior:
        - Command lists are treated as fallback candidates, not as commands that all
          have to pass.
        - Broken local wrappers are skipped before execution when possible.
        - ./mvnw is used only if .mvn/wrapper/maven-wrapper.properties exists.
        - ./gradlew is used only if gradlew exists.
        - If a command is unavailable, the next candidate is tried.
        - If a command actually runs and fails, that failure is returned.
        """
        repo, root = self._repo(args)
        timeout = int(args.get('timeout', 600))
        commands = self._test_commands(repo, root, args)
        attempted = []

        if not commands:
            return ToolResult(
                False,
                {
                    'repo': repo.name,
                    'cwd': str(root),
                    'attempted': attempted,
                },
                'No test command configured or detected',
            )

        for cmd in commands:
            skip_reason = self._skip_test_command_reason(root, cmd)
            if skip_reason:
                attempted.append(
                    {
                        'repo': repo.name,
                        'cwd': str(root),
                        'command': cmd,
                        'skipped': True,
                        'reason': skip_reason,
                    }
                )
                continue

            res = run_command(cmd, cwd=root, timeout=timeout)
            record = {
                'repo': repo.name,
                'cwd': str(root),
                'command': cmd,
                'returncode': res.returncode,
                'output': res.combined[:30000],
            }
            attempted.append(record)

            if res.ok:
                return ToolResult(True, record)

            if self._should_try_next_test_command(res, cmd):
                continue

            return ToolResult(False, record, res.stderr)

        return ToolResult(
            False,
            {
                'repo': repo.name,
                'cwd': str(root),
                'attempted': attempted,
            },
            'No usable test command could run',
        )

    def _test_commands(self, repo, root: Path, args):
        if args.get('command'):
            command = args['command']
            if isinstance(command, list):
                return command
            return [command]

        configured = self.workspace.test_commands_for(repo.name) or []
        if configured:
            return configured

        return self._auto_test_commands(root)

    def _auto_test_commands(self, root: Path):
        pom = root / 'pom.xml'
        mvnw = root / 'mvnw'
        mvnw_properties = root / '.mvn' / 'wrapper' / 'maven-wrapper.properties'

        gradlew = root / 'gradlew'
        gradle_files = [
            root / 'build.gradle',
            root / 'build.gradle.kts',
            root / 'settings.gradle',
            root / 'settings.gradle.kts',
        ]

        if pom.exists():
            if mvnw.exists() and mvnw_properties.exists():
                return ['./mvnw test', 'mvn test']
            return ['mvn test']

        if any(path.exists() for path in gradle_files):
            if gradlew.exists():
                return ['./gradlew test', 'gradle test']
            return ['gradle test']

        return ['pytest', 'npm test']

    def _skip_test_command_reason(self, root: Path, cmd):
        command = str(cmd).strip()

        if not command:
            return 'empty command'

        if command.startswith('./mvnw'):
            if not (root / 'mvnw').exists():
                return './mvnw does not exist'
            if not (root / '.mvn' / 'wrapper' / 'maven-wrapper.properties').exists():
                return './mvnw exists but .mvn/wrapper/maven-wrapper.properties is missing'

        if command.startswith('./gradlew') and not (root / 'gradlew').exists():
            return './gradlew does not exist'

        return None

    def _should_try_next_test_command(self, res, cmd):
        output = (res.combined or '').lower()
        command = str(cmd).strip()

        if res.returncode == 127:
            return True

        if command.startswith('./mvnw') and (
            'maven-wrapper.properties' in output
            or 'cannot read distributionurl' in output
            or 'no such file or directory' in output
        ):
            return True

        if command.startswith('./gradlew') and 'no such file or directory' in output:
            return True

        return False
