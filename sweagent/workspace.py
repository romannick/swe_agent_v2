from dataclasses import dataclass
from pathlib import Path
import json
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from sweagent.git_ops import GitOps
from sweagent.indexing.repo_index import RepoIndex
from sweagent.indexing.semantic_index import build_semantic_index, save_semantic_index, load_semantic_index
from sweagent.indexing.workspace_graph import build_workspace_graph


@dataclass
class RepositorySpec:
    name: str
    role: str
    repo_url: str
    local_path: Path
    default_branch: str = 'main'
    primary: bool = False
    branch_strategy: str = 'create'
    test_commands: list[str] | None = None
    edit_policy: dict | None = None

    @property
    def writable(self):
        return self.branch_strategy not in {'read_only', 'disabled'}


class Workspace:

    def __init__(self, cfg):
        self.cfg = cfg
        self.console = Console()
        self.index_root = Path(cfg['environment']['index_root'])
        self.repositories = []

        for r in cfg['repositories']:
            if r.get('branch_strategy', 'create') == 'disabled':
                continue

            self.repositories.append(
                RepositorySpec(
                    r['name'],
                    r.get('role', 'repository'),
                    r.get('repo_url', ''),
                    Path(r['local_path']),
                    r.get('default_branch', 'main'),
                    bool(r.get('primary')),
                    r.get('branch_strategy', 'create'),
                    r.get('test_commands', []),
                    r.get('edit_policy', {}),
                )
            )

        if not self.repositories:
            raise ValueError('No enabled repositories configured')

        self.by_name = {r.name: r for r in self.repositories}
        self.primary = next((r for r in self.repositories if r.primary), self.repositories[0])

    def repo_path(self, name=None):
        return (self.primary if name is None else self.by_name[name]).local_path

    def pull_all(self):
        with Progress(SpinnerColumn(), TextColumn('{task.description}'), console=self.console) as progress:
            for r in self.repositories:
                task = progress.add_task(f'Preparing repository {r.name}', total=None)

                if not r.local_path.exists():
                    if not r.repo_url:
                        raise ValueError(f'Missing repo_url for {r.name}')
                    self.console.log(f'Cloning {r.name}: {r.repo_url}')
                    GitOps.clone(r.repo_url, r.local_path)
                elif r.branch_strategy != 'read_only':
                    self.console.log(f'Refreshing {r.name} on {r.default_branch}')
                    GitOps(r.local_path).checkout_and_pull(r.default_branch)
                else:
                    self.console.log(f'Read-only repo {r.name}: keeping current checkout')

                progress.remove_task(task)

    def index_all(self):
        self.index_root.mkdir(parents=True, exist_ok=True)
        sem = self.cfg.get('semantic_index', {})
        workspace = {'repositories': [], 'workspace_graph': {}}

        with Progress(SpinnerColumn(), TextColumn('{task.description}'), console=self.console) as progress:
            for r in self.repositories:
                task = progress.add_task(f'Indexing {r.name}', total=None)
                self.console.log(f'Building tree, symbols, API routes, dependency graph for {r.name}')

                idx = RepoIndex(r.name, r.local_path, r.role).refresh()
                ip = self.index_root / f'{r.name}.json'
                idx.save(ip)

                sp = self.index_root / f'{r.name}-semantic.json'
                if sem.get('enabled', True):
                    self.console.log(f'Building semantic index for {r.name}')
                    save_semantic_index(
                        build_semantic_index(
                            r.local_path,
                            int(sem.get('chunk_size', 1200)),
                            int(sem.get('chunk_overlap', 150)),
                        ),
                        sp,
                    )

                workspace['repositories'].append(
                    {
                        'name': r.name,
                        'role': r.role,
                        'path': str(r.local_path),
                        'index_path': str(ip),
                        'semantic_index_path': str(sp),
                        'primary': r.primary,
                        'branch_strategy': r.branch_strategy,
                    }
                )
                progress.remove_task(task)

        workspace['workspace_graph'] = build_workspace_graph(self.repositories)
        (self.index_root / 'workspace_index.json').write_text(
            json.dumps(workspace, indent=2, ensure_ascii=False),
            encoding='utf-8',
        )
        return workspace

    def load_indexes(self):
        out = {}
        missing = []

        for r in self.repositories:
            p = self.index_root / f'{r.name}.json'
            if not p.exists():
                missing.append(r.name)
            else:
                out[r.name] = RepoIndex.from_dict(json.loads(p.read_text(encoding='utf-8')))

        if missing:
            self.console.log(f'Missing indexes for {missing}, rebuilding')
            self.index_all()
            return self.load_indexes()

        return out

    def load_semantic(self, repo):
        p = self.index_root / f'{repo}-semantic.json'
        if not p.exists():
            self.index_all()
        return load_semantic_index(p)

    def workspace_graph(self):
        p = self.index_root / 'workspace_index.json'
        if not p.exists():
            self.index_all()
        return json.loads(p.read_text(encoding='utf-8')).get('workspace_graph', {})

    def workspace_summary(self):
        idxs = self.load_indexes()
        parts = ['# Cross-repo graph\n' + json.dumps(self.workspace_graph(), indent=2, ensure_ascii=False)]

        for r in self.repositories:
            header = f'# Repository: {r.name}\nRole: {r.role}\nBranch strategy: {r.branch_strategy}\n'
            parts.append(header + idxs[r.name].summary())

        return '\n\n'.join(parts)

    def test_commands_for(self, repo_name=None):
        """
        Return a safe, minimal test command list for the selected repository.

        The previous config contained several alternatives:
            - ./mvnw test
            - mvn test
            - ./gradlew test
            - gradle test

        Many run_tests implementations treat this list as commands that all must pass,
        not as fallbacks. That caused ./mvnw test to fail when mvnw existed but
        .mvn/wrapper/maven-wrapper.properties was missing, even though mvn test worked.

        This method now returns one best command by default:
            1. Use Maven Wrapper only when it is complete and usable.
            2. Otherwise use system Maven when pom.xml exists.
            3. Use Gradle Wrapper only when it exists.
            4. Otherwise use system Gradle when a Gradle build file exists.
            5. Fall back to filtered explicit commands if no project type is detected.
        """
        r = self.primary if repo_name is None else self.by_name[repo_name]
        return self._resolve_test_commands(r)

    def _resolve_test_commands(self, repo: RepositorySpec):
        repo_path = repo.local_path
        configured = repo.test_commands or []

        if self._uses_auto_test_command(configured):
            return [self._auto_test_command(repo_path)]

        auto_command = self._auto_test_command(repo_path)
        if auto_command:
            return [auto_command]

        filtered = [
            command
            for command in configured
            if self._is_test_command_usable(repo_path, command)
        ]

        if filtered:
            return [filtered[0]]

        return []

    def _uses_auto_test_command(self, commands):
        return any(str(command).strip().lower() in {'auto', 'auto_test', 'auto test'} for command in commands)

    def _auto_test_command(self, repo_path: Path):
        pom = repo_path / 'pom.xml'
        mvnw = repo_path / 'mvnw'
        mvnw_properties = repo_path / '.mvn' / 'wrapper' / 'maven-wrapper.properties'

        gradlew = repo_path / 'gradlew'
        gradle_build_files = [
            repo_path / 'build.gradle',
            repo_path / 'build.gradle.kts',
            repo_path / 'settings.gradle',
            repo_path / 'settings.gradle.kts',
        ]

        if pom.exists():
            if mvnw.exists() and mvnw_properties.exists():
                return './mvnw test'
            return 'mvn test'

        if any(path.exists() for path in gradle_build_files):
            if gradlew.exists():
                return './gradlew test'
            return 'gradle test'

        return None

    def _is_test_command_usable(self, repo_path: Path, command: str):
        command = str(command).strip()

        if not command:
            return False

        if command.startswith('./mvnw'):
            return (
                (repo_path / 'mvnw').exists()
                and (repo_path / '.mvn' / 'wrapper' / 'maven-wrapper.properties').exists()
            )

        if command.startswith('./gradlew'):
            return (repo_path / 'gradlew').exists()

        return True
