"""Alternatives check evaluation set and scorer for `devops roadmap eval alternatives` (#8051).

Loads committed YAML case files under `src/devops_cli/roadmap/evals/alternatives/`, evaluates
each case through `plan_alternatives` against an in-memory read-only store populated from the
local checkout's `pyproject.toml` dependencies and `docs/adr/` records, and scores each case
against its expected `(verdict, tool)` using `pydantic-evals` (`Dataset`, `Case`,
`EqualsExpected`).
"""

from __future__ import annotations

import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, cast

import yaml
from packaging.requirements import Requirement
from pydantic import BaseModel, ConfigDict, Field

from devops_cli.core.repo import find_repo_root
from devops_cli.exceptions import ConfigurationError, GitHubFileNotFoundError
from devops_cli.roadmap.alternatives import Check, CheckFailure, plan_alternatives
from devops_cli.roadmap.references.step import open_reference_step
from devops_cli.roadmap.stores.store import Item, RoadmapStore

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pydantic_evals import Dataset

DEFAULT_CASES_DIR: Final[Path] = Path(__file__).resolve().parent / "evals" / "alternatives"
DEFAULT_EVAL_REPO: Final[str] = "dan-petty/devops-cli"


class AlternativesEvalInput(BaseModel):
    """Input payload for one alternatives evaluation case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    item_number: int = Field(ge=1)
    title: str = Field(min_length=1)
    body: str = Field(min_length=1)
    repo: str = DEFAULT_EVAL_REPO


class AlternativesEvalOutput(BaseModel):
    """Normalized verdict and tool name produced by `plan_alternatives`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    verdict: str
    tool: str | None = None


class AlternativesEvalCaseSpec(BaseModel):
    """Validated YAML schema for one alternatives evaluation case file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1)
    item_number: int = Field(ge=1)
    title: str = Field(min_length=1)
    body: str = Field(min_length=1)
    repo: str = DEFAULT_EVAL_REPO
    expected: AlternativesEvalOutput


@dataclass(frozen=True)
class AlternativesEvalCaseResult:
    """Outcome of evaluating one case in the alternatives set."""

    name: str
    passed: bool
    expected: AlternativesEvalOutput
    actual: AlternativesEvalOutput
    detail: str = ""


@dataclass(frozen=True)
class AlternativesEvalReport:
    """Aggregate report for one run of `devops roadmap eval alternatives`."""

    cases: tuple[AlternativesEvalCaseResult, ...]
    passed: bool


def _read_pyproject_purls(repo_root: Path) -> tuple[str, ...]:
    """Extract `pkg:pypi/<name>` PURLs from `pyproject.toml` dependencies."""
    pyproject = repo_root / "pyproject.toml"
    if not pyproject.is_file():
        return ()
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    project = data.get("project", {})
    raw_deps: list[str] = list(project.get("dependencies") or ())
    for group in (project.get("optional-dependencies") or {}).values():
        raw_deps.extend(group or ())
    purls: list[str] = []
    seen: set[str] = set()
    for spec in raw_deps:
        name = Requirement(spec).name.lower().replace("_", "-")
        if name not in seen:
            seen.add(name)
            purls.append(f"pkg:pypi/{name}")
    return tuple(sorted(purls))


class _EvalRoadmapStore:
    """Minimal read-only store serving one evaluation item plus local checkout inventory & ADRs."""

    def __init__(self, *, repo: str, item: Item, repo_root: Path) -> None:
        self._repo = repo
        self._item = item
        self._repo_root = repo_root
        self._purls = _read_pyproject_purls(repo_root)

    def item(self, number: int, *, fresh: bool = False) -> Item | None:
        del fresh
        return self._item if number == self._item.number else None

    def items(self, *, state: Any = None, fresh: bool = False) -> list[Item]:
        del state, fresh
        return [self._item]

    def comments_on(self, number: int) -> list[Any]:
        del number
        return []

    def read_issue_body(self, number: int) -> str:
        if number == self._item.number:
            return self._item.body
        raise GitHubFileNotFoundError(f"Issue #{number} not found")

    def repository_is_private(self) -> bool:
        return False

    def dependency_purls(self) -> tuple[str, ...]:
        return self._purls

    def repository_file_texts(
        self, directory: str, *, wanted: Callable[[str], bool]
    ) -> dict[str, str]:
        target = self._repo_root / directory
        if not target.is_dir():
            raise GitHubFileNotFoundError(f"Directory not found: {directory}")
        files = {
            path.relative_to(self._repo_root).as_posix(): path
            for path in sorted(target.iterdir())
            if path.is_file()
        }
        return {
            name: path.read_text(encoding="utf-8") for name, path in files.items() if wanted(name)
        }

    def repository_file(self, path: str) -> str:
        target = self._repo_root / path
        if not target.is_file():
            raise GitHubFileNotFoundError(f"File not found: {path}")
        return target.read_text(encoding="utf-8")

    def repository_facts(self, slug: str) -> Any:
        del slug
        return None

    def search_code(self, query: str, *, limit: int = 10) -> tuple[Any, ...]:
        del query, limit
        return ()


def _normalized_tool(check: Check) -> str | None:
    if check.tool is None:
        return None
    raw = check.tool_name or check.tool.name
    return raw.rsplit("/", 1)[-1].strip().casefold() or None


def load_alternatives_dataset(
    cases_dir: Path | None = None,
) -> Dataset[AlternativesEvalInput, AlternativesEvalOutput, None]:
    """Load all YAML cases from `cases_dir` into a `pydantic-evals` `Dataset`."""
    from pydantic_evals import Case, Dataset
    from pydantic_evals.evaluators import EqualsExpected

    directory = cases_dir or DEFAULT_CASES_DIR
    if not directory.is_dir():
        raise ConfigurationError(
            f"Alternatives eval cases directory is missing: {directory}",
            details={"path": str(directory)},
        )
    files = sorted(directory.glob("*.yaml"))
    if not files:
        raise ConfigurationError(
            f"No YAML case files found in {directory}",
            details={"path": str(directory)},
        )
    cases: list[Case[AlternativesEvalInput, AlternativesEvalOutput, None]] = []
    for path in files:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        spec = AlternativesEvalCaseSpec.model_validate(raw)
        cases.append(
            Case(
                name=spec.name,
                inputs=AlternativesEvalInput(
                    item_number=spec.item_number,
                    title=spec.title,
                    body=spec.body,
                    repo=spec.repo,
                ),
                expected_output=spec.expected,
            )
        )
    return Dataset(
        name="alternatives_eval_set",
        cases=cases,
        evaluators=[EqualsExpected()],
    )


def evaluate_alternatives_dataset(
    dataset: Dataset[AlternativesEvalInput, AlternativesEvalOutput, None],
    *,
    investigator: Any = None,
    source: Path | None = None,
    now: datetime | None = None,
) -> AlternativesEvalReport:
    """Run `plan_alternatives` over `dataset` and score each case with `pydantic-evals`."""
    root = source or find_repo_root()
    moment = now or datetime.now(UTC)
    details: dict[str, str] = {}

    def _run_case(case_input: AlternativesEvalInput) -> AlternativesEvalOutput:
        item = Item(
            number=case_input.item_number,
            title=case_input.title,
            url=f"https://github.com/{case_input.repo}/issues/{case_input.item_number}",
            body=case_input.body,
            priority="P2-Medium",
            status="New",
        )
        store = cast(
            "RoadmapStore",
            _EvalRoadmapStore(repo=case_input.repo, item=item, repo_root=root),
        )
        with open_reference_step(store, mode="off", private=False) as no_refs:
            plan = plan_alternatives(
                store,
                repo=case_input.repo,
                item_number=case_input.item_number,
                now=moment,
                investigator=investigator,
                source=root,
                reference_step=no_refs,
            )
        if plan.off_reason:
            details[str(case_input.item_number)] = plan.off_reason
            return AlternativesEvalOutput(verdict="off", tool=None)
        if plan.checks:
            check = plan.checks[0]
            return AlternativesEvalOutput(
                verdict=check.verdict.value,
                tool=_normalized_tool(check),
            )
        if plan.failures:
            failure: CheckFailure = plan.failures[0]
            details[str(case_input.item_number)] = failure.reason
            return AlternativesEvalOutput(verdict="failed", tool=None)
        details[str(case_input.item_number)] = "item was not selected"
        return AlternativesEvalOutput(verdict="unselected", tool=None)

    actuals: dict[int, AlternativesEvalOutput] = {
        case.inputs.item_number: _run_case(case.inputs) for case in dataset.cases
    }
    eval_report = dataset.evaluate_sync(
        lambda case_input: actuals[case_input.item_number],
        max_concurrency=1,
        progress=False,
    )
    results: list[AlternativesEvalCaseResult] = []
    for case_result in eval_report.cases:
        expected = case_result.expected_output or AlternativesEvalOutput(verdict="", tool=None)
        actual = case_result.output
        assertion_values = [bool(res.value) for res in case_result.assertions.values()]
        passed = bool(assertion_values) and all(assertion_values)
        detail = details.get(str(case_result.inputs.item_number), "")
        results.append(
            AlternativesEvalCaseResult(
                name=case_result.name,
                passed=passed,
                expected=expected,
                actual=actual,
                detail=detail,
            )
        )
    for failure in eval_report.failures:
        expected = failure.expected_output or AlternativesEvalOutput(verdict="", tool=None)
        results.append(
            AlternativesEvalCaseResult(
                name=failure.name,
                passed=False,
                expected=expected,
                actual=AlternativesEvalOutput(verdict="error", tool=None),
                detail=failure.error_message,
            )
        )
    return AlternativesEvalReport(
        cases=tuple(results),
        passed=bool(results) and all(c.passed for c in results),
    )


def render_alternatives_dry_run(
    dataset: Dataset[AlternativesEvalInput, AlternativesEvalOutput, None],
) -> str:
    """Render a dry-run summary listing each case without calling any model or search provider."""
    lines = [f"Alternatives eval dry-run: {len(dataset.cases)} case(s)"]
    for case in dataset.cases:
        exp = case.expected_output
        verdict = exp.verdict if exp is not None else "none"
        tool = exp.tool if exp is not None and exp.tool else "none"
        lines.append(f"- {case.name}: expected verdict={verdict} tool={tool}")
    return "\n".join(lines) + "\n"


def render_alternatives_report(report: AlternativesEvalReport) -> str:
    """Render a per-case summary naming pass/fail, expected, and actual verdict and tool."""
    passed_count = sum(1 for case in report.cases if case.passed)
    lines = [f"Alternatives eval: {passed_count}/{len(report.cases)} passed"]
    for case in report.cases:
        state = "pass" if case.passed else "fail"
        exp_tool = case.expected.tool or "none"
        act_tool = case.actual.tool or "none"
        row = (
            f"- {case.name}: {state} "
            f"(expected verdict={case.expected.verdict} tool={exp_tool}, "
            f"actual verdict={case.actual.verdict} tool={act_tool})"
        )
        if case.detail:
            row = f"{row} [{case.detail}]"
        lines.append(row)
    return "\n".join(lines) + "\n"


def list_case_names(cases_dir: Path | None = None) -> Sequence[str]:
    """Return sorted case names in the alternatives evaluation set."""
    dataset = load_alternatives_dataset(cases_dir)
    return tuple(case.name for case in dataset.cases if case.name is not None)


__all__ = [
    "DEFAULT_CASES_DIR",
    "DEFAULT_EVAL_REPO",
    "AlternativesEvalCaseResult",
    "AlternativesEvalCaseSpec",
    "AlternativesEvalInput",
    "AlternativesEvalOutput",
    "AlternativesEvalReport",
    "evaluate_alternatives_dataset",
    "list_case_names",
    "load_alternatives_dataset",
    "render_alternatives_dry_run",
    "render_alternatives_report",
]
