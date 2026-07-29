from __future__ import annotations

import re
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from sweagent.agents.architect_agent import ArchitectAgent
from sweagent.agents.engineer_agent import EngineerAgent
from sweagent.agents.reviewer_agent import ReviewerAgent
from sweagent.analysis.impact import changed_files_from_diff, impact_for_repo
from sweagent.context.context_builder import ContextBuilder
from sweagent.git_ops import GitOps, slugify_branch
from sweagent.memory.session_memory import SessionMemory
from sweagent.planning.plan_state import PlanState
from sweagent.reporting import write_execution_report
from sweagent.telemetry.token_tracker import TokenTracker
from sweagent.tools.registry import MultiRepoToolRegistry


ARCHITECT_ROLE = "solutions_architect"
ENGINEER_ROLE = "backend_engineer"
REVIEWER_ROLE = "reviewer"

DEFAULT_MAX_PANEL_CHARS = 6000
SECRET_REDACTION_PATTERNS = [
    re.compile(r"(?i)(authorization\s*[:=]\s*)([^\s]+)"),
    re.compile(r"(?i)(bearer\s+)([a-z0-9._\-]+)"),
    re.compile(r"(?i)(token\s*[:=]\s*)([^\s]+)"),
    re.compile(r"(?i)(password\s*[:=]\s*)([^\s]+)"),
    re.compile(r"(?i)(secret\s*[:=]\s*)([^\s]+)"),
    re.compile(r"(?i)(api[_-]?key\s*[:=]\s*)([^\s]+)"),
    re.compile(r"(?i)(access[_-]?key\s*[:=]\s*)([^\s]+)"),
    re.compile(r"(?i)(private[_-]?key\s*[:=]\s*)(.+)"),
]


class PipelineRunner:
    def __init__(self, cfg, workspace, task, branch, push, create_pr, dry_run):
        self.cfg = cfg
        self.workspace = workspace
        self.task = task
        self.branch = branch or slugify_branch(task)
        self.push_enabled = push
        self.pr_enabled = create_pr and cfg.get("github", {}).get("create_pr", True)
        self.dry_run = dry_run

        logging_cfg = cfg.get("logging", {})
        self.verbose = bool(logging_cfg.get("verbose", True))
        self.max_panel_chars = int(
            logging_cfg.get("max_panel_chars", DEFAULT_MAX_PANEL_CHARS)
        )
        self.save_console_html = bool(logging_cfg.get("save_console_html", True))
        self.save_console_text = bool(logging_cfg.get("save_console_text", True))

        self.console = Console(record=True)
        self.run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.phase_timings: dict[str, float] = {}

        costs = cfg.get("costs", {})
        self.tokens = TokenTracker(
            float(costs.get("input_per_1m", 0)),
            float(costs.get("output_per_1m", 0)),
        )

        self.memory = SessionMemory(task)
        self.log_dir = Path(logging_cfg.get("log_dir", "./logs"))
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def run(self):
        run_start = time.perf_counter()

        try:
            return self._run_impl(run_start)
        except Exception:
            self._save_failure_snapshot()
            raise
        finally:
            self._save_console_logs()

    def _run_impl(self, run_start: float):
        self.console.rule("SWE Agent Multi-Repo Upgraded")
        self._validate_preflight()
        self._log_startup()

        summary = self._initialize_workspace()
        context, read_tools, write_tools, read_tools_description = (
            self._build_context_and_tools(summary)
        )

        arch = self._run_architect(context, read_tools_description)
        plan = self._create_plan(arch)
        engineer = self._run_engineer(arch, context, write_tools, plan)

        self.console.rule("Post-Engineer Diff Snapshot")
        post_engineer_diffs = self._collect_diffs()
        self._log_diffs(post_engineer_diffs)

        tests_ok, outputs = self._validate_and_repair(
            engineer=engineer,
            write_tools=write_tools,
            plan=plan,
        )

        diffs = self._collect_diffs()
        non_empty = self._filter_non_empty_diffs(diffs)
        self._log_diffs(diffs)

        diff_dir = self._save_diffs(non_empty)
        if diff_dir:
            self._log_event("diffs_saved", path=diff_dir)

        impact = self._impact(non_empty)
        review = self._review_changes(non_empty, impact)
        report = self._write_reports(review, impact, non_empty, plan)

        self._log_execution_summary(
            tests_ok=tests_ok,
            non_empty=non_empty,
            review=review,
            report=report,
        )

        if not non_empty:
            self._log_event("commit_skipped", reason="no_changes")
            total_duration = time.perf_counter() - run_start
            self._log_event("runner_finished", duration_seconds=f"{total_duration:.2f}")
            return

        self._commit_push_pr(review, tests_ok)

        total_duration = time.perf_counter() - run_start
        self._log_event("runner_finished", duration_seconds=f"{total_duration:.2f}")

    def _validate_preflight(self):
        if not self.task or not str(self.task).strip():
            raise ValueError("Task cannot be empty")

        repositories = getattr(self.workspace, "repositories", None)
        if not repositories:
            raise ValueError("Workspace has no repositories")

        for repo in repositories:
            if not getattr(repo, "name", None):
                raise ValueError("Repository is missing name")
            if not getattr(repo, "local_path", None):
                raise ValueError(f"Repository {repo.name} is missing local_path")

    def _log_startup(self):
        self._log_event("startup", run_id=self.run_id)
        self._log_event("startup", task=self.task)
        self._log_event("startup", branch=self.branch)
        self._log_event("startup", dry_run=self.dry_run)
        self._log_event("startup", push_enabled=self.push_enabled)
        self._log_event("startup", pr_enabled=self.pr_enabled)
        self._log_event("startup", log_dir=self.log_dir)
        self._log_event("startup", verbose=self.verbose)

    def _initialize_workspace(self):
        with Progress(
            SpinnerColumn(),
            TextColumn("{task.description}"),
            console=self.console,
        ) as progress:
            progress_task = progress.add_task(
                "Checking repositories and indexes",
                total=None,
            )

            missing_repos = [
                repo
                for repo in self.workspace.repositories
                if not repo.local_path.exists()
            ]

            if missing_repos:
                self._log_event(
                    "missing_repositories",
                    repos=[repo.name for repo in missing_repos],
                )
                self._timed("workspace.pull_all", self.workspace.pull_all)
            else:
                self._log_event("repositories_present")

            summary = self._timed(
                "workspace.workspace_summary",
                self.workspace.workspace_summary,
            )

            self._prepare_branches()
            progress.remove_task(progress_task)

        return summary

    def _build_context_and_tools(self, summary):
        memory_text = self.memory.summary_text()

        context = self._timed(
            "ContextBuilder.compact",
            ContextBuilder().compact,
            [
                ("Task", self.task),
                ("Workspace summary", summary),
                ("Memory", memory_text),
            ],
        )

        read_tools = self._timed(
            "MultiRepoToolRegistry read init",
            MultiRepoToolRegistry,
            self.workspace,
            self.cfg,
            "read",
        )

        write_tools = self._timed(
            "MultiRepoToolRegistry write init",
            MultiRepoToolRegistry,
            self.workspace,
            self.cfg,
            "write",
        )

        read_tools_description = self._timed(
            "read_tools.describe",
            read_tools.describe,
        )

        self._log_context_stats(
            context=context,
            memory_text=memory_text,
            read_tools_description=read_tools_description,
        )

        return context, read_tools, write_tools, read_tools_description

    def _run_architect(self, context, read_tools_description):
        self.console.rule("Architect")

        memory_text = self.memory.summary_text()
        architect_context = context + "\nREAD TOOLS:\n" + read_tools_description

        self._log_event(
            "architect_context_prepared",
            context_chars=len(architect_context),
            memory_chars=len(memory_text),
        )

        arch = self._timed(
            "ArchitectAgent.run",
            ArchitectAgent(self.cfg, ARCHITECT_ROLE, self.tokens).run,
            self.task,
            architect_context,
            memory_text,
        )

        self._log_architecture(arch)
        self._log_tokens("Architect")

        self.memory.decisions.append(
            str(arch.get("summary", "Architecture plan created"))
            if isinstance(arch, dict)
            else "Architecture plan created"
        )

        return arch

    def _create_plan(self, arch):
        plan = self._timed(
            "PlanState.from_architecture",
            PlanState.from_architecture,
            arch,
        )
        self._log_plan(plan)
        return plan

    def _run_engineer(self, arch, context, write_tools, plan):
        self.console.rule("Engineer")

        engineer = EngineerAgent(self.cfg, ENGINEER_ROLE, self.tokens)

        self._timed(
            "EngineerAgent.run",
            engineer.run,
            self.task,
            arch,
            context,
            self.memory,
            write_tools,
            plan,
        )

        self._log_tokens("Engineer")
        return engineer

    def _validate_and_repair(self, engineer, write_tools, plan):
        self.console.rule("Validation and Repair Loop")

        tests_ok, outputs = self._run_tests_all(write_tools, phase="initial")
        max_repair_attempts = int(
            self.cfg.get("execution", {}).get("max_repair_attempts", 3)
        )

        for attempt in range(1, max_repair_attempts + 1):
            if tests_ok:
                self._log_event("tests_passed", phase="initial_or_repair")
                break

            self.console.rule(f"Repair Attempt {attempt}")

            failure = "\n\n".join(
                f"Repo {repo} ok={ok}\n{payload}"
                for repo, ok, payload in outputs
                if not ok
            )

            self._log_event(
                "repair_context_prepared",
                attempt=attempt,
                failure_chars=len(failure),
            )

            self._timed(
                f"EngineerAgent.repair attempt={attempt}",
                engineer.repair,
                self.task,
                failure,
                self.memory,
                write_tools,
                plan,
            )

            self._log_tokens(f"Repair attempt {attempt}")

            repair_diffs = self._collect_diffs()
            self._log_diffs(repair_diffs)

            tests_ok, outputs = self._run_tests_all(
                write_tools,
                phase=f"repair_attempt_{attempt}",
            )

        if not tests_ok:
            self._log_event("tests_failed_after_repairs", attempts=max_repair_attempts)

        return tests_ok, outputs

    def _review_changes(self, non_empty, impact):
        self.console.rule("Reviewer")

        if not non_empty:
            review = {
                "approved": True,
                "issues": [],
                "recommendations": [],
                "status": "no_changes",
            }
            self._log_event("review_skipped", reason="no_changes")
        else:
            review = self._timed(
                "ReviewerAgent.run",
                ReviewerAgent(self.cfg, REVIEWER_ROLE, self.tokens).run,
                self.task,
                non_empty,
                impact,
                self.memory.summary_text(),
            )

        self._log_review(review)
        self._log_tokens("Reviewer")
        self.memory.reviews.append(str(review))
        return review

    def _write_reports(self, review, impact, non_empty, plan):
        self.memory.reports["token_usage"] = self._safe_token_totals()
        self.memory.reports["phase_timings"] = self.phase_timings
        self.memory.reports["run_id"] = self.run_id

        memory_path = self.log_dir / f"run-{self.run_id}.json"
        report_path = self.log_dir / f"run-{self.run_id}.md"

        self._timed(
            f"SessionMemory.save path={memory_path}",
            self.memory.save,
            memory_path,
        )

        report = self._timed(
            f"write_execution_report path={report_path}",
            write_execution_report,
            report_path,
            task=self.task,
            dry_run=self.dry_run,
            memory=self.memory,
            review=review,
            impact=impact,
            token_tracker=self.tokens,
            diffs=non_empty,
            plan_state=plan,
        )

        self._log_event("report_written", path=report)
        return report

    def _timed(self, name: str, func: Callable[..., Any], *args, **kwargs):
        self._log_event("phase_started", name=name)
        start = time.perf_counter()

        try:
            result = func(*args, **kwargs)
        except Exception as exc:
            duration = time.perf_counter() - start
            self.phase_timings[name] = duration
            self._log_event(
                "phase_failed",
                name=name,
                duration_seconds=f"{duration:.2f}",
                error=exc,
            )
            self.console.print(
                Panel(
                    self._truncate(self._redact(traceback.format_exc())),
                    title=f"{name} exception",
                    border_style="red",
                )
            )
            raise

        duration = time.perf_counter() - start
        self.phase_timings[name] = duration
        self._log_event("phase_finished", name=name, duration_seconds=f"{duration:.2f}")
        return result

    def _log_event(self, event: str, **fields):
        field_text = " ".join(
            f"{key}={self._format_log_value(value)}" for key, value in fields.items()
        )
        if field_text:
            self.console.log(f"[blue]{event}[/blue] {field_text}")
        else:
            self.console.log(f"[blue]{event}[/blue]")

    def _debug(self, message: str):
        if self.verbose:
            self.console.log(message)

    def _format_log_value(self, value):
        text = self._redact(value)
        text = text.replace("\n", "\\n")
        if len(text) > 500:
            return text[:500] + "..."
        return text

    def _redact(self, value) -> str:
        if value is None:
            return ""

        text = str(value)
        for pattern in SECRET_REDACTION_PATTERNS:
            text = pattern.sub(r"\1[REDACTED]", text)
        return text

    def _truncate(self, value, limit: Optional[int] = None) -> str:
        limit = limit or self.max_panel_chars
        text = self._redact(value)
        if len(text) <= limit:
            return text
        return text[:limit] + f"\n... truncated to {limit} chars ..."

    def _safe_token_totals(self):
        try:
            totals = self.tokens.totals()
            return totals if isinstance(totals, dict) else {}
        except Exception as exc:
            self._log_event("token_totals_unavailable", error=exc)
            return {}

    def _token_value(self, totals, *keys, default=0):
        for key in keys:
            value = totals.get(key)
            if value is not None:
                return value
        return default

    def _log_tokens(self, phase: str):
        totals = self._safe_token_totals()
        input_tokens = self._token_value(
            totals,
            "input_tokens",
            "prompt_tokens",
            "input",
            default=0,
        )
        output_tokens = self._token_value(
            totals,
            "output_tokens",
            "completion_tokens",
            "output",
            default=0,
        )
        estimated_cost = self._token_value(
            totals,
            "estimated_cost",
            "cost",
            "total_cost",
            default=0,
        )

        self._log_event(
            "token_usage",
            phase=phase,
            input_tokens=f"{int(input_tokens):,}",
            output_tokens=f"{int(output_tokens):,}",
            estimated_cost=f"${float(estimated_cost):.4f}",
        )

    def _log_context_stats(self, context, memory_text, read_tools_description=None):
        self.console.rule("Context Stats")

        self._log_event("context_stats", task_chars=len(self.task))
        self._log_event("context_stats", context_chars=len(context))
        self._log_event("context_stats", memory_chars=len(memory_text))

        if read_tools_description is not None:
            self._log_event(
                "context_stats",
                read_tools_description_chars=len(read_tools_description),
            )

        repositories = getattr(self.workspace, "repositories", [])
        self._log_event("workspace_stats", repositories=len(repositories))

        for repo in repositories:
            self._debug(
                "Repo "
                f"name={repo.name} "
                f"primary={getattr(repo, 'primary', False)} "
                f"writable={getattr(repo, 'writable', False)} "
                f"path={repo.local_path}"
            )

    def _log_architecture(self, arch):
        self.console.rule("Architecture Output")

        if not isinstance(arch, dict):
            self.console.print(
                Panel(
                    self._truncate(arch),
                    title="Architecture raw output",
                    border_style="yellow",
                )
            )
            return

        summary = arch.get("summary", "No summary returned")
        self.console.print(
            Panel(
                self._truncate(summary),
                title="Architecture Summary",
                border_style="cyan",
            )
        )

        self._log_event("architecture_fields", fields=list(arch.keys()))

    def _log_plan(self, plan):
        self.console.rule("Plan State")

        try:
            plan_items = getattr(plan, "items", None)
            if plan_items is None:
                self._log_event("plan_items_unavailable")
                return

            self._log_event("plan_items", count=len(plan_items))

            if self.verbose:
                for idx, item in enumerate(plan_items, start=1):
                    self._debug(f"Plan item {idx}: {self._truncate(item, limit=1000)}")
        except Exception as exc:
            self._log_event("plan_logging_failed", error=exc)

    def _prepare_branches(self):
        if self.dry_run or not self.cfg.get("environment", {}).get("git_enabled", True):
            self._log_event(
                "branch_creation_skipped",
                reason="dry_run_or_git_disabled",
            )
            return

        for repo in self.workspace.repositories:
            self._log_event(
                "branch_prepare",
                repo=repo.name,
                branch=self.branch,
                strategy=repo.branch_strategy,
            )
            self._timed(
                f"GitOps.create_branch repo={repo.name}",
                GitOps(repo.local_path).create_branch,
                self.branch,
                repo.branch_strategy,
            )

    def _collect_diffs(self) -> dict[str, str]:
        self.console.rule("Collecting Diffs")

        diffs = {}
        for repo in self.workspace.repositories:
            diff = self._timed(
                f"GitOps.diff repo={repo.name}",
                GitOps(repo.local_path).diff,
            )
            diffs[repo.name] = diff
            self._log_event(
                "diff_collected",
                repo=repo.name,
                diff_lines=len(diff.splitlines()) if diff else 0,
            )

        return diffs

    def _filter_non_empty_diffs(self, diffs: dict[str, str]) -> dict[str, str]:
        return {
            repo: diff
            for repo, diff in diffs.items()
            if diff and diff.strip()
        }

    def _log_diffs(self, diffs: dict[str, str]):
        self.console.rule("Changed Files")

        for repo, diff in diffs.items():
            if not diff or not diff.strip():
                self._log_event("repo_unchanged", repo=repo)
                continue

            changed = changed_files_from_diff(diff)
            self._log_event(
                "repo_changed",
                repo=repo,
                changed_files=len(changed),
                diff_lines=len(diff.splitlines()),
            )

            if self.verbose:
                for file_path in changed:
                    self._debug(f"  - {file_path}")

    def _save_diffs(self, diffs: dict[str, str]):
        if not diffs:
            return None

        diff_dir = self.log_dir / f"diffs-{self.run_id}"
        diff_dir.mkdir(parents=True, exist_ok=True)

        for repo, diff in diffs.items():
            safe_repo = self._safe_filename(repo)
            path = diff_dir / f"{safe_repo}.diff"
            path.write_text(diff, encoding="utf-8")
            self._log_event("diff_saved", repo=repo, path=path)

        return diff_dir

    def _safe_filename(self, value: str) -> str:
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", str(value)).strip("-")
        return safe or "repo"

    def _run_tests_all(self, tools, phase: str = "initial") -> tuple[bool, list]:
        self.console.rule(f"Running Tests: {phase}")

        ok = True
        outputs = []

        for repo in self.workspace.repositories:
            if not repo.writable and not repo.primary:
                self._log_event(
                    "test_skipped",
                    phase=phase,
                    repo=repo.name,
                    reason="not_writable_and_not_primary",
                )
                continue

            self._log_event("test_started", phase=phase, repo=repo.name)
            start = time.perf_counter()

            try:
                res = tools.run("run_tests", {"repo": repo.name})
            except Exception as exc:
                duration = time.perf_counter() - start
                payload = {
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                }

                self._record_test_result(
                    phase=phase,
                    repo=repo.name,
                    ok=False,
                    duration=duration,
                    payload=payload,
                )

                self._log_event(
                    "test_error",
                    phase=phase,
                    repo=repo.name,
                    duration_seconds=f"{duration:.2f}",
                )
                self.console.print(
                    Panel(
                        self._truncate(payload),
                        title=f"{repo.name} test exception",
                        border_style="red",
                    )
                )

                outputs.append((repo.name, False, payload))
                ok = False
                continue

            duration = time.perf_counter() - start
            payload = (
                res.output
                if res.ok
                else {
                    "error": res.error,
                    "output": res.output,
                }
            )

            self._record_test_result(
                phase=phase,
                repo=repo.name,
                ok=res.ok,
                duration=duration,
                payload=payload,
            )

            if res.ok:
                self._log_event(
                    "test_passed",
                    phase=phase,
                    repo=repo.name,
                    duration_seconds=f"{duration:.2f}",
                )
            else:
                self._log_event(
                    "test_failed",
                    phase=phase,
                    repo=repo.name,
                    duration_seconds=f"{duration:.2f}",
                )
                self.console.print(
                    Panel(
                        self._truncate(payload),
                        title=f"{repo.name} failure output",
                        border_style="red",
                    )
                )

            outputs.append((repo.name, res.ok, payload))
            ok = ok and res.ok

        self._log_event("tests_completed", phase=phase, passed=ok)
        return ok, outputs

    def _record_test_result(self, phase: str, repo: str, ok: bool, duration: float, payload):
        test_record = {
            "phase": phase,
            "repo": repo,
            "ok": ok,
            "duration_seconds": duration,
            "result": payload,
        }

        self.memory.test_results.append(test_record)
        self.memory.add_tool_result(
            "run_tests",
            {
                "repo": repo,
                "phase": phase,
            },
            payload,
        )

    def _impact(self, diffs: dict[str, str]) -> dict[str, Any]:
        self.console.rule("Impact Analysis")

        if not diffs:
            self._log_event("impact_skipped", reason="no_changes")
            return {}

        idxs = self._timed("workspace.load_indexes", self.workspace.load_indexes)
        out = {}

        for repo, diff in diffs.items():
            if not diff.strip():
                self._log_event("impact_skipped", repo=repo, reason="empty_diff")
                continue

            changed_files = changed_files_from_diff(diff)
            self._log_event(
                "impact_started",
                repo=repo,
                changed_files=len(changed_files),
            )

            if repo not in idxs:
                self._log_event("impact_skipped", repo=repo, reason="missing_index")
                continue

            out[repo] = self._timed(
                f"impact_for_repo repo={repo}",
                impact_for_repo,
                idxs[repo],
                changed_files,
            )

        return out

    def _log_review(self, review):
        self.console.rule("Review Result")

        if not isinstance(review, dict):
            self.console.print(
                Panel(
                    self._truncate(review),
                    title="Reviewer raw output",
                    border_style="yellow",
                )
            )
            return

        issues = review.get("issues", []) or []
        recommendations = review.get("recommendations", []) or []

        self._log_event(
            "review_result",
            approved=review.get("approved", False),
            status=review.get("status", "unknown"),
            issues=len(issues),
            recommendations=len(recommendations),
        )

        if self.verbose:
            for issue in issues:
                self.console.log(f"[red]Issue:[/red] {self._truncate(issue, 1000)}")
            for recommendation in recommendations:
                self.console.log(
                    f"[yellow]Recommendation:[/yellow] "
                    f"{self._truncate(recommendation, 1000)}"
                )

    def _commit_push_pr(self, review, tests_ok: bool):
        self.console.rule("Commit, Push, PR")

        if self.dry_run:
            self._log_event("git_publish_skipped", reason="dry_run")
            return

        allow_commit_with_failing_tests = self.cfg.get("execution", {}).get(
            "allow_commit_with_failing_tests",
            False,
        )

        if not tests_ok and not allow_commit_with_failing_tests:
            self._log_event("git_publish_skipped", reason="tests_failed")
            return

        require_approval = self.cfg.get("execution", {}).get(
            "require_review_approval_to_commit",
            True,
        )

        if require_approval and not review.get("approved", False):
            self._log_event("git_publish_skipped", reason="review_not_approved")
            return

        for repo in self.workspace.repositories:
            if not repo.writable:
                self._log_event("repo_publish_skipped", repo=repo.name, reason="not_writable")
                continue

            git = GitOps(repo.local_path)
            has_changes = self._timed(
                f"GitOps.has_changes repo={repo.name}",
                git.has_changes,
            )

            if not has_changes:
                self._log_event("repo_publish_skipped", repo=repo.name, reason="no_changes")
                continue

            self._log_event("commit_started", repo=repo.name, branch=self.branch)
            committed = self._timed(
                f"GitOps.commit repo={repo.name}",
                git.commit,
                self.task,
            )
            self._log_event("commit_finished", repo=repo.name, committed=committed)

            if committed and self.push_enabled:
                self._log_event("push_started", repo=repo.name, branch=self.branch)
                self._timed(
                    f"GitOps.push repo={repo.name}",
                    git.push,
                    self.branch,
                )
                self._log_event("push_finished", repo=repo.name, branch=self.branch)

            if committed and self.pr_enabled:
                self._log_event("pr_started", repo=repo.name)
                body = (
                    "Auto-generated PR by SWE Agent\n\n"
                    + self.memory.summary_text()[:6000]
                )
                pr_result = self._timed(
                    f"GitOps.create_pr repo={repo.name}",
                    git.create_pr,
                    self.task,
                    body,
                )
                self.console.print(self._redact(pr_result.combined))
                self._log_event("pr_finished", repo=repo.name)

    def _log_execution_summary(self, tests_ok, non_empty, review, report=None):
        totals = self._safe_token_totals()
        input_tokens = self._token_value(
            totals,
            "input_tokens",
            "prompt_tokens",
            "input",
            default=0,
        )
        output_tokens = self._token_value(
            totals,
            "output_tokens",
            "completion_tokens",
            "output",
            default=0,
        )
        estimated_cost = self._token_value(
            totals,
            "estimated_cost",
            "cost",
            "total_cost",
            default=0,
        )

        self.console.rule("Execution Summary")
        self._log_event("summary", run_id=self.run_id)
        self._log_event("summary", task=self.task)
        self._log_event("summary", branch=self.branch)
        self._log_event("summary", dry_run=self.dry_run)
        self._log_event("summary", push_enabled=self.push_enabled)
        self._log_event("summary", pr_enabled=self.pr_enabled)
        self._log_event("summary", tests_passed=tests_ok)
        self._log_event("summary", repos_modified=len(non_empty))
        self._log_event(
            "summary",
            review_approved=review.get("approved", False)
            if isinstance(review, dict)
            else "unknown",
        )
        self._log_event(
            "summary",
            review_status=review.get("status", "unknown")
            if isinstance(review, dict)
            else "unknown",
        )
        self._log_event("summary", input_tokens=f"{int(input_tokens):,}")
        self._log_event("summary", output_tokens=f"{int(output_tokens):,}")
        self._log_event("summary", estimated_cost=f"${float(estimated_cost):.4f}")
        self._log_event("summary", phase_count=len(self.phase_timings))

        if report:
            self._log_event("summary", execution_report=report)

        if non_empty:
            self._log_event("summary", modified_repos=list(non_empty.keys()))

    def _save_failure_snapshot(self):
        try:
            self.memory.reports["token_usage"] = self._safe_token_totals()
            self.memory.reports["phase_timings"] = self.phase_timings
            self.memory.reports["run_id"] = self.run_id
            failure_path = self.log_dir / f"failed-{self.run_id}.json"
            self.memory.save(failure_path)
            self._log_event("failure_snapshot_saved", path=failure_path)
        except Exception as exc:
            self._log_event("failure_snapshot_failed", error=exc)

    def _save_console_logs(self):
        try:
            if self.save_console_html:
                html_path = self.log_dir / f"console-{self.run_id}.html"
                self.console.save_html(str(html_path))
                self._log_event("console_html_saved", path=html_path)

            if self.save_console_text:
                text_path = self.log_dir / f"console-{self.run_id}.txt"
                self.console.save_text(str(text_path))
                self._log_event("console_text_saved", path=text_path)
        except Exception as exc:
            try:
                self.console.log(f"Could not save console logs: {exc}")
            except Exception:
                pass
