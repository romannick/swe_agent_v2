# SWE Agent Multi-Repo

A Python-based multi-repository SWE agent framework for cloning repositories, building searchable indexes, executing software-engineering tasks through tool-based agents, running tests, reviewing diffs, and optionally creating pull requests.

This project is designed around a three-stage workflow:

1. **Pull repositories** into local workspaces.
2. **Index repositories** so agents can reason about files, symbols, routes, dependencies, and semantic matches.
3. **Execute a task** using planner, engineer, reviewer, tools, tests, repair loops, and reporting.

---

## What is included

- Multi-repository workspace management
- Repository roles, for example `Spring Boot API service`, `React frontend`, or `Shared contracts`
- Branch strategy per repository
- Global and per-repository protected-file policies
- Repository tree index
- Python, Java, Kotlin, JavaScript, TypeScript, and TSX symbol indexing
- Java/Spring annotations, dependency, repository-domain, and route indexing
- Local semantic search index based on sparse token vectors
- Cross-repository dependency graph
- Tool registry with read, write, and review phases
- Real patch support with `git apply --check` and `git apply`
- Test execution and repair loop
- Pydantic response schemas for agents
- Plan enforcement with `PlanState`
- Impact analysis from diffs and dependency graph
- Dry-run Markdown and JSON reports
- Token usage and estimated cost tracking
- Makefile shortcuts

---

## Repository layout

```text
.
├── main.py
├── config.yaml
├── Makefile
├── requirements.txt
├── scripts/
│   ├── pull_repositories.py
│   ├── index_repositories.py
│   └── execute_task.py
├── prompts/
│   ├── architect_system.md
│   ├── architect_instance.md
│   ├── backend_system.md
│   ├── backend_instance.md
│   ├── reviewer_system.md
│   └── reviewer_instance.md
├── sweagent/
│   ├── agents/
│   ├── analysis/
│   ├── context/
│   ├── indexing/
│   ├── memory/
│   ├── planning/
│   ├── telemetry/
│   ├── tools/
│   ├── utils/
│   ├── config.py
│   ├── git_ops.py
│   ├── reporting.py
│   ├── runner.py
│   ├── schemas.py
│   └── workspace.py
└── tests/
```

---

## Installation

Create a virtual environment and install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

If you use Ollama, make sure it is running and the configured model is available:

```bash
ollama pull llama3.1:8b
ollama serve
```

---

## Configuration

The main configuration file is:

```text
config.yaml
```

Example single-repo configuration:

```yaml
model:
  name: ollama/llama3.1:8b
  temperature: 0.2
  max_tokens: 4096

repositories:
  - name: app
    role: Spring Boot API service
    repo_url: git@github.com:romannick/java-spring-playground.git
    local_path: ./workspaces/java-spring-playground
    default_branch: main
    primary: true
    branch_strategy: create
    test_commands:
      - ./mvnw test
      - mvn test
      - ./gradlew test
      - gradle test
```

Example multi-repo configuration:

```yaml
repositories:
  - name: backend
    role: Spring Boot API service
    repo_url: git@github.com:org/backend.git
    local_path: ./workspaces/backend
    default_branch: main
    primary: true
    branch_strategy: create
    test_commands:
      - ./mvnw test
      - mvn test

  - name: contracts
    role: Shared DTOs and OpenAPI contracts
    repo_url: git@github.com:org/contracts.git
    local_path: ./workspaces/contracts
    default_branch: main
    primary: false
    branch_strategy: read_only

  - name: frontend
    role: React web UI
    repo_url: git@github.com:org/frontend.git
    local_path: ./workspaces/frontend
    default_branch: main
    primary: false
    branch_strategy: reuse
    test_commands:
      - npm test
```

---

## Repository branch strategies

Each repository can define how the agent handles branches:

```yaml
branch_strategy: create
```

Supported values:

- `create`: create a fresh feature branch for the task.
- `reuse`: try to checkout the feature branch if it exists, otherwise create it.
- `read_only`: pull/index/read the repo, but block writes, commits, pushes, and PRs.
- `disabled`: ignore the repo entirely.

Use `read_only` for context repositories such as shared contracts or libraries that should influence reasoning but should not be modified.

---

## Edit and protected-file policy

Global protected files are defined under `environment.protected_files`:

```yaml
environment:
  protected_files:
    - .git/**
    - .github/workflows/**
    - pom.xml
    - build.gradle
    - build.gradle.kts
    - package-lock.json
    - yarn.lock
  allow_protected_edits: false
```

Per-repository edit policy can further constrain writes:

```yaml
repositories:
  - name: app
    edit_policy:
      allow:
        - src/main/**
        - src/test/**
      require_approval:
        - pom.xml
        - build.gradle
      deny:
        - secrets/**
        - '**/production.properties'
```

Policy behavior:

- `deny` blocks writes unconditionally.
- `require_approval` blocks writes unless `allow_protected_edits: true` is set.
- `allow` creates an allow-list for writable paths.
- Global `protected_files` blocks dangerous paths by default.

---

## Semantic index configuration

The project includes local semantic search using sparse token vectors:

```yaml
semantic_index:
  enabled: true
  chunk_size: 1200
  chunk_overlap: 150
  top_k: 8
```

This is lightweight and offline. It is not an embedding model, but it gives the agent a better search tool than exact string matching.

---

## Execution configuration

```yaml
execution:
  max_repair_attempts: 3
  require_review_approval_to_commit: true
```

- `max_repair_attempts` controls how many times the engineer may attempt to fix failing tests.
- `require_review_approval_to_commit` prevents commits and PRs if the reviewer does not approve the diff.

---

## Cost tracking configuration

```yaml
costs:
  input_per_1m: 1.25
  output_per_1m: 10.0
```

Set this to your model provider's token prices. The execution report will include token counts and estimated cost when token usage is returned by the model provider.

---

# How to use the project

You can use either the `Makefile`, the stage scripts, or the `main.py` dispatcher.

---

## Option 1: Use Makefile shortcuts

Install dependencies:

```bash
make install
```

Pull repositories:

```bash
make pull
```

Build indexes:

```bash
make index
```

Run a dry task execution:

```bash
make dry-run TASK="Add validation to user creation endpoint"
```

Run a real task execution:

```bash
make execute TASK="Add validation to user creation endpoint"
```

Run tests for this SWE-agent project:

```bash
make test
```

Compile-check Python files:

```bash
make syntax
```

---

## Option 2: Use stage scripts directly

### 1. Pull all repositories

```bash
python scripts/pull_repositories.py --config config.yaml
```

This will:

- clone missing repositories
- refresh existing repositories unless their strategy is `read_only`
- use each repository's configured `default_branch`

### 2. Build all indexes

```bash
python scripts/index_repositories.py --config config.yaml
```

This creates index files under:

```text
.sweagent/indexes/
```

Generated index files include:

```text
.sweagent/indexes/<repo>.json
.sweagent/indexes/<repo>-semantic.json
.sweagent/indexes/workspace_index.json
```

The standard repo index contains:

- file tree
- symbol index
- API routes
- dependency graph
- git SHA

The semantic index contains local lexical chunks used by the `semantic_search` tool.

### 3. Execute a task safely with dry-run

```bash
python scripts/execute_task.py \
  --config config.yaml \
  --task "Add validation to user creation endpoint" \
  --dry-run
```

Dry-run mode still lets the agent inspect, edit, test, and report, but skips:

- git commit
- git push
- GitHub PR creation

### 4. Execute a task and allow commit/push/PR

```bash
python scripts/execute_task.py \
  --config config.yaml \
  --task "Add validation to user creation endpoint"
```

### 5. Execute without pushing

```bash
python scripts/execute_task.py \
  --config config.yaml \
  --task "Add validation to user creation endpoint" \
  --no-push
```

### 6. Execute without creating a PR

```bash
python scripts/execute_task.py \
  --config config.yaml \
  --task "Add validation to user creation endpoint" \
  --no-pr
```

### 7. Execute with a custom branch name

```bash
python scripts/execute_task.py \
  --config config.yaml \
  --task "Add validation to user creation endpoint" \
  --branch feature/user-validation
```

---

## Option 3: Use `main.py` dispatcher

Pull repositories:

```bash
python main.py pull --config config.yaml
```

Index repositories:

```bash
python main.py index --config config.yaml
```

Run a dry task:

```bash
python main.py execute \
  --config config.yaml \
  --task "Add validation to user creation endpoint" \
  --dry-run
```

Run a real task:

```bash
python main.py execute \
  --config config.yaml \
  --task "Add validation to user creation endpoint"
```

Run without push:

```bash
python main.py execute \
  --config config.yaml \
  --task "Add validation to user creation endpoint" \
  --no-push
```

Run without PR creation:

```bash
python main.py execute \
  --config config.yaml \
  --task "Add validation to user creation endpoint" \
  --no-pr
```

Run with a custom branch:

```bash
python main.py execute \
  --config config.yaml \
  --task "Add validation to user creation endpoint" \
  --branch feature/user-validation
```

---

# How execution works

## 1. Workspace check

The runner checks that configured repositories exist locally. Missing repositories are cloned.

## 2. Index loading/building

Indexes are loaded from `.sweagent/indexes`. Missing indexes are rebuilt automatically.

## 3. Architect phase

The architect receives compacted context and read-only tools. It returns structured JSON with:

- summary
- repo plan
- files to inspect
- risks

## 4. Plan enforcement

The architect output is converted to a `PlanState`. The engineer is expected to complete plan steps through `completed_steps`.

## 5. Engineer phase

The engineer uses write-phase tools:

- `read_file`
- `search`
- `semantic_search`
- `list_files`
- `write_file`
- `replace_text`
- `apply_patch`
- `run_tests`
- `git_diff`
- `git_status`

## 6. Patch application

The `apply_patch` tool validates a patch before applying it:

```bash
git apply --check patch.diff
git apply patch.diff
```

It also checks repository write policy before applying the patch.

## 7. Test and repair loop

After implementation, tests are run. If they fail, the test output is given back to the engineer for repair.

## 8. Impact analysis

The runner uses Git diff and the dependency graph to estimate:

- changed files
- affected files
- related tests

## 9. Reviewer phase

The reviewer receives:

- diffs by repository
- impact analysis
- memory summary
- test results

If `require_review_approval_to_commit` is enabled, a negative review blocks commit/push/PR.

## 10. Reporting

Each run writes reports under:

```text
logs/
```

The report includes:

- task
- modified files
- plan state
- test results
- review result
- impact analysis
- token usage and estimated cost
- diff summary

---

# Available tools

## Read phase tools

```text
read_file
search
semantic_search
list_files
git_status
```

## Write phase tools

```text
read_file
search
semantic_search
list_files
write_file
replace_text
apply_patch
run_tests
git_diff
git_status
```

## Review phase tools

```text
read_file
search
semantic_search
list_files
git_diff
git_status
```

---

# Example tool calls

Read a file:

```json
{
  "tool": "read_file",
  "args": {
    "repo": "app",
    "path": "src/main/java/com/example/UserController.java"
  }
}
```

Search text:

```json
{
  "tool": "search",
  "args": {
    "repo": "app",
    "pattern": "UserService",
    "max_results": 20
  }
}
```

Semantic search:

```json
{
  "tool": "semantic_search",
  "args": {
    "repo": "app",
    "query": "where user creation validation happens",
    "top_k": 8
  }
}
```

Apply a patch:

```json
{
  "tool": "apply_patch",
  "args": {
    "repo": "app",
    "patch": "diff --git a/src/main/java/App.java b/src/main/java/App.java\n--- a/src/main/java/App.java\n+++ b/src/main/java/App.java\n@@ -1,3 +1,4 @@\n class App {\n+  // change\n }\n"
  }
}
```

Run tests:

```json
{
  "tool": "run_tests",
  "args": {
    "repo": "app"
  }
}
```

Run a specific command:

```json
{
  "tool": "run_tests",
  "args": {
    "repo": "app",
    "command": "mvn test",
    "timeout": 600
  }
}
```

---

# Development commands

Run unit tests:

```bash
pytest -q
```

Compile all Python files:

```bash
python -m py_compile $(find . -name '*.py' -not -path './workspaces/*')
```

Remove generated files manually:

```bash
find . -name '__pycache__' -type d -prune -exec rm -rf {} +
find . -name '*.pyc' -delete
rm -rf .pytest_cache
```

---

# Recommended workflow

For normal development:

```bash
make pull
make index
make dry-run TASK="Describe your change here"
```

Review the generated report under:

```text
logs/
```

If the dry run looks good:

```bash
make execute TASK="Describe your change here"
```

---

# Limitations

- Java/Spring parsing is heuristic and regex-based.
- Semantic search uses local lexical vectors, not true embeddings.
- Review is model-based and should not replace human review for high-risk changes.
- The agent should be run first with `--dry-run` on repositories you care about.
- GitHub PR creation requires the `gh` CLI to be installed and authenticated.
# swe_agent_v2
