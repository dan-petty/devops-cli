"""Unit tests for Ruff, mypy, and C901 complexity review evidence integration (#873)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.review.flags import ReviewStageFlags
from devops_cli.ai.review.pipeline import ReviewPipelineOrchestrator
from devops_cli.ai.review_schema import Finding, ReviewSessionPayload
from devops_cli.config.commands import BIN_RUFF
from devops_cli.config.constants import (
    CONST_COMPLEXITY_SOURCE,
)
from devops_cli.core.code_metrics import FunctionComplexity
from devops_cli.security.base import ScanOutcome
from devops_cli.security.complexity import (
    compute_complexity_deltas,
    evaluate_single_function_delta,
)
from devops_cli.security.mypy import (
    parse_mypy_output,
    run_mypy_scan,
    verify_uv_lock_match,
)
from devops_cli.security.ruff import (
    RuffScanner,
    filter_or_group_advisories,
    run_ruff_scan,
)
from tests.support.fakes.git import GitFake
from tests.support.fakes.process import ProcessAnswer
from tests.support.fakes.scanners import ScannerFake
from tests.support.fakes.tool_executor import ToolAnswer, ToolExecutorFake
from tests.support.paths import FIXTURES

# The recorded output of the Ruff canary, and the directory that Ruff ran in, which its URIs name.
_RECORDED_CANARY_OUTPUTS = FIXTURES / "review_canary" / "recorded_outputs.json"
_RECORDED_RUFF_URI = "file:///workspace/canary.py"
_B006_HELP_URI = "https://docs.astral.sh/ruff/rules/mutable-argument-default"

# The report of a scan; no group analysis, so no model sees the admitted findings.
_NO_GROUP_ANALYSIS = ReviewStageFlags(group_analysis=False)

# ── Acceptance Criterion 1 & 2: C901 Complexity Deltas ───────────────────────


def test_complexity_delta_hardcoded_function_going_from_3_to_12_and_unchanged() -> None:
    """Verify C901 delta records function going from 3 to 12 and omits unchanged one (#873)."""
    # Function going from 3 to 12
    fn_changing_base = FunctionComplexity(
        name="calculate_metrics",
        cyclomatic_complexity=3,
        line_number=10,
        end_line_number=20,
    )
    fn_changing_head = FunctionComplexity(
        name="calculate_metrics",
        cyclomatic_complexity=12,
        line_number=10,
        end_line_number=35,
    )

    delta_changed, finding_changed = evaluate_single_function_delta(
        rel_path="src/metrics.py",
        name="calculate_metrics",
        base_fn=fn_changing_base,
        head_fn=fn_changing_head,
        cap=10,
        max_increase=None,
    )

    # Unchanged function (5 to 5)
    fn_unchanged_base = FunctionComplexity(
        name="helper_func",
        cyclomatic_complexity=5,
        line_number=40,
        end_line_number=50,
    )
    fn_unchanged_head = FunctionComplexity(
        name="helper_func",
        cyclomatic_complexity=5,
        line_number=40,
        end_line_number=50,
    )

    delta_unchanged, finding_unchanged = evaluate_single_function_delta(
        rel_path="src/metrics.py",
        name="helper_func",
        base_fn=fn_unchanged_base,
        head_fn=fn_unchanged_head,
        cap=10,
        max_increase=None,
    )

    expected_delta = {
        "file": "src/metrics.py",
        "function": "calculate_metrics",
        "before": 3,
        "after": 12,
        "source": CONST_COMPLEXITY_SOURCE,
    }

    assert (delta_changed, delta_unchanged, finding_unchanged) == (
        expected_delta,
        None,
        None,
    )
    assert finding_changed is not None
    assert (
        finding_changed.location,
        finding_changed.title,
        finding_changed.severity,
    ) == (
        "src/metrics.py:10",
        "High Cyclomatic Complexity in `calculate_metrics` (12 > 10)",
        "MEDIUM",
    )


def test_complexity_deltas_added_and_removed_functions() -> None:
    """Verify added function has before: None and removed has after: None."""
    base_src = """
def kept_func():
    return 1

def old_func():
    a = 1
    if a:
        return 2
    return 3
"""
    head_src = """
def kept_func():
    return 1

def new_func():
    x = 10
    if x > 5:
        return 1
    return 0
"""
    deltas, _findings = compute_complexity_deltas(
        {"app.py": base_src},
        {"app.py": head_src},
        cap=10,
    )

    delta_funcs = {d["function"]: (d["before"], d["after"], d["source"]) for d in deltas}

    assert (
        "kept_func" in delta_funcs,
        delta_funcs.get("new_func"),
        delta_funcs.get("old_func"),
    ) == (
        False,
        (None, 2, CONST_COMPLEXITY_SOURCE),
        (2, None, CONST_COMPLEXITY_SOURCE),
    )


def test_complexity_table_rendering_in_markdown(tmp_path: Path) -> None:
    """Verify review.md gets a before/after Complexity table (#873)."""
    orchestrator = ReviewPipelineOrchestrator(session_id="test-c901", target_dir=tmp_path)
    orchestrator.complexity_deltas = [
        {
            "file": "src/app.py",
            "function": "complex_worker",
            "before": 3,
            "after": 12,
            "source": CONST_COMPLEXITY_SOURCE,
        },
        {
            "file": "src/app.py",
            "function": "new_helper",
            "before": None,
            "after": 4,
            "source": CONST_COMPLEXITY_SOURCE,
        },
        {
            "file": "src/old.py",
            "function": "deleted_func",
            "before": 7,
            "after": None,
            "source": CONST_COMPLEXITY_SOURCE,
        },
    ]

    report = orchestrator.generate_consolidated_report([], stage_flags=_NO_GROUP_ANALYSIS)[1]

    assert "## Complexity" in report
    complexity_section = report.split("## Complexity\n", 1)[1].split("\n\n", 1)[0]
    expected_rows = [
        "| File | Function | Before | After |",
        "|---|---|---|---|",
        "| `src/app.py` | `complex_worker` | 3 | 12 |",
        "| `src/app.py` | `new_helper` | — | 4 |",
        "| `src/old.py` | `deleted_func` | 7 | — |",
    ]
    assert complexity_section.splitlines() == expected_rows


# ── Acceptance Criterion 3: Ruff SARIF Parsing ───────────────────────────────


def _ruff_tree(tmp_path: Path) -> Path:
    """A tree that a review gives Ruff: a project that names its Python version, and one file."""
    tree = (tmp_path / "tree").resolve()
    tree.mkdir()
    (tree / "pyproject.toml").write_text('[project]\nrequires-python = ">=3.14"\n', "utf-8")
    # The recorded Ruff output names line 21 of the file.
    (tree / "canary.py").write_text("x = 1\n" * 20 + "def f(x=[]):\n    return x\n", "utf-8")
    return tree


def _recorded_ruff_sarif(tree: Path, uri: str = "canary.py") -> dict[str, Any]:
    """The SARIF that Ruff 0.16.8 printed for its canary, as
    `tests/fixtures/review_canary/recorded_outputs.json` holds it, with its absolute `file` URI
    moved from the directory that Ruff ran in to `uri` under `tree`."""
    recorded = json.loads(_RECORDED_CANARY_OUTPUTS.read_text(encoding="utf-8"))
    text = json.dumps(recorded["ruff"]["output"])
    sarif: dict[str, Any] = json.loads(text.replace(_RECORDED_RUFF_URI, f"{tree.as_uri()}/{uri}"))
    return sarif


def _scan_with_ruff_output(tree: Path, stdout: str, exit_code: int = 1) -> ScanOutcome:
    """The Ruff scan of a review over `tree`, whose Ruff answers `stdout`."""
    executor = ToolExecutorFake()
    executor.script(BIN_RUFF, ToolAnswer(exit_code=exit_code, stdout=stdout))
    return run_ruff_scan(
        [tree / "canary.py"],
        isolated=True,
        tree=tree,
        require_version=True,
        tool_executor=executor,
    )


def _b006(location: str, fix: str) -> Finding:
    """The display finding of the B006 result of the recorded Ruff output at `location`."""
    return Finding(
        severity="HIGH",
        location=location,
        title="[B006] Do not use mutable data structures for argument defaults",
        description="Do not use mutable data structures for argument defaults",
        fix=fix,
        references=[_B006_HELP_URI],
    )


def test_a_ruff_finding_names_its_file_relative_to_the_scanned_tree(tmp_path: Path) -> None:
    """Ruff names each file with an absolute `file` URI. The scan reads it as a path relative to
    the tree, so review admission finds the file in the commit."""
    tree = _ruff_tree(tmp_path)

    outcome = _scan_with_ruff_output(tree, json.dumps(_recorded_ruff_sarif(tree)))

    assert (outcome.status, outcome.findings) == (
        "ran",
        [_b006("canary.py:21", f"See {_B006_HELP_URI}")],
    )


def test_the_recorded_ruff_run_gives_its_findings_relative_to_the_tree(
    tmp_path: Path, scanner_fake: ScannerFake
) -> None:
    """Ruff 0.17.6 names its file with an absolute `file` URI and offers a fix for F401 only. The
    scan reads each finding at its path in the tree, with the fix that Ruff offers, else the page
    of its rule."""
    tree = _ruff_tree(tmp_path)
    (tree / "app.py").write_text("import os\n", encoding="utf-8")
    scanner_fake.script_run_with_findings("ruff", tree=tree)

    outcome = RuffScanner().scan([tree / "app.py"], isolated=True, tree=tree)

    assert (outcome.status, outcome.findings) == (
        "ran",
        [
            Finding(
                severity="HIGH",
                location="app.py:1",
                title="[F401] `os` imported but unused",
                description="`os` imported but unused",
                fix="Remove unused import: `os`",
                references=["https://docs.astral.sh/ruff/rules/unused-import"],
            ),
            Finding(
                severity="HIGH",
                location="app.py:7",
                title="[BLE001] Do not catch blind exception: `Exception`",
                description="Do not catch blind exception: `Exception`",
                fix="See https://docs.astral.sh/ruff/rules/blind-except",
                references=["https://docs.astral.sh/ruff/rules/blind-except"],
            ),
        ],
    )


def test_a_percent_encoded_ruff_uri_names_the_decoded_file(tmp_path: Path) -> None:
    """Ruff percent-encodes the path in a URI: `%40` is `@`, and `%2520` is `%20` in the name."""
    tree = _ruff_tree(tmp_path)
    (tree / "sub@dir").mkdir()
    (tree / "sub@dir" / "b%20.py").write_text("x = 1\n", encoding="utf-8")
    sarif = _recorded_ruff_sarif(tree, uri="sub%40dir/b%2520.py")

    outcome = _scan_with_ruff_output(tree, json.dumps(sarif))

    assert [finding.location for finding in outcome.findings] == ["sub@dir/b%20.py:21"]


def test_the_fix_of_a_ruff_finding_is_the_fix_that_ruff_offers(tmp_path: Path) -> None:
    """The description of a Ruff finding is its message, and its fix is the description of the
    first fix of its result. The `help` of a Ruff rule is the message template, such as
    'Do not catch blind exception: `{name}`', so the scan never reads it."""
    tree = _ruff_tree(tmp_path)
    sarif = _recorded_ruff_sarif(tree)
    sarif["runs"][0]["tool"]["driver"]["rules"][0]["help"] = {"text": "Template: `{name}`"}
    sarif["runs"][0]["results"][0]["fixes"] = [
        {"description": {"text": "Replace with `None`; initialize within function"}}
    ]

    outcome = _scan_with_ruff_output(tree, json.dumps(sarif))

    assert outcome.findings == [
        _b006("canary.py:21", "Replace with `None`; initialize within function")
    ]


@pytest.mark.parametrize(
    ("stdout", "outcome"),
    [
        ("", ("ran", [], "")),
        (
            "[]",
            ("failed", [], "Scanner execution failed: SARIF document must be a JSON object"),
        ),
        (
            "{}",
            (
                "failed",
                [],
                "Scanner execution failed: Unsupported SARIF version 'None'; expected 2.1.0",
            ),
        ),
        (
            "Ruff printed no SARIF",
            ("failed", [], "Scanner execution failed: SARIF document must be a JSON object"),
        ),
    ],
    ids=["empty", "list", "object", "text"],
)
def test_a_ruff_output_that_is_not_sarif_is_a_failed_scan(
    tmp_path: Path, stdout: str, outcome: tuple[str, list[Finding], str]
) -> None:
    """Only an empty output is a clean scan. Any other output that is not a SARIF 2.1.0 object
    fails the scan, also when Ruff exits 0."""
    scan = _scan_with_ruff_output(_ruff_tree(tmp_path), stdout, exit_code=0)

    assert (scan.status, scan.findings, scan.reason) == outcome


def test_ruff_command_selects_the_advisory_rules_and_writes_sarif(tmp_path: Path) -> None:
    """RuffScanner asks Ruff for SARIF, with the advisory rules on top of the configured rules."""
    sample_file = tmp_path / "pricing.py"
    sample_file.write_text("x = 1\n", encoding="utf-8")

    cmd = RuffScanner().build_command(
        sample_file, advisory_rules=["BLE001"], config_path="pyproject.toml"
    )

    assert ("--extend-select=BLE001" in cmd, "--output-format=sarif" in cmd) == (True, True)


def test_a_ruff_finding_in_a_changed_file_passes_review_admission(
    tmp_path: Path, scanner_fake: ScannerFake
) -> None:
    """The review admits the Ruff finding of a changed file with the path of the file in the
    commit."""
    tree = _ruff_tree(tmp_path)
    scanner_fake.script(
        BIN_RUFF, ToolAnswer(exit_code=1, stdout=json.dumps(_recorded_ruff_sarif(tree)))
    )
    orchestrator = ReviewPipelineOrchestrator(
        session_id="ruff-admission", target_dir=tree, tool_executor=scanner_fake
    )

    by_file = orchestrator._run_review_evidence(["canary.py"])

    assert [
        (finding.producer, finding.location, finding.title) for finding in by_file["canary.py"]
    ] == [
        ("ruff", "canary.py:21", "[B006] Do not use mutable data structures for argument defaults")
    ]


# ── Acceptance Criterion 4: Advisory Rules Filtering ─────────────────────────


def test_advisory_rules_filtered_to_diff_hunks_on_pr_or_branch() -> None:
    """Verify advisory findings report only inside diff hunks for branch and PR reviews."""
    findings = [
        Finding(
            severity="MEDIUM",
            location="src/pricing.py:55",
            title="[BLE001] Do not catch blind exception",
            description="desc",
            fix="fix",
        ),
        Finding(
            severity="MEDIUM",
            location="src/pricing.py:120",
            title="[BLE001] Do not catch blind exception outside hunk",
            description="desc",
            fix="fix",
        ),
        Finding(
            severity="HIGH",
            location="src/pricing.py:200",
            title="[E999] SyntaxError outside hunk",
            description="desc",
            fix="fix",
        ),
    ]

    diff_hunks = {"src/pricing.py": [(50, 60)]}

    filtered = filter_or_group_advisories(
        findings,
        advisory_rules=["BLE001"],
        diff_hunks=diff_hunks,
        is_branch_or_pr=True,
    )

    # BLE001 at line 55 is kept; BLE001 at line 120 is filtered out; non-advisory E999 is kept
    locations = [f.location for f in filtered]
    assert locations == ["src/pricing.py:200", "src/pricing.py:55"]


def test_advisory_rules_grouped_per_rule_and_file_on_path_review() -> None:
    """Verify advisory findings are grouped one per (rule, file) on path reviews."""
    findings = [
        Finding(
            severity="MEDIUM",
            location="src/pricing.py:55",
            title="[BLE001] Do not catch blind exception at 55",
            description="desc1",
            fix="fix",
        ),
        Finding(
            severity="MEDIUM",
            location="src/pricing.py:67",
            title="[BLE001] Do not catch blind exception at 67",
            description="desc2",
            fix="fix",
        ),
    ]

    grouped = filter_or_group_advisories(
        findings,
        advisory_rules=["BLE001"],
        is_branch_or_pr=False,
    )

    assert len(grouped) == 1
    g = grouped[0]
    assert (
        g.location,
        g.severity,
        g.title,
        "line(s): 55, 67" in g.description,
    ) == (
        "src/pricing.py:55",
        "LOW",
        "[BLE001] 2 advisory finding(s) in src/pricing.py",
        True,
    )


# ── Acceptance Criterion 5: mypy uv.lock & Environment Isolation ─────────────


def test_mypy_lock_matching_and_coverage_gap(tmp_path: Path) -> None:
    """Verify mypy flags coverage gap when worktree uv.lock differs from checkout."""
    wt_dir = tmp_path / "worktree"
    co_dir = tmp_path / "checkout"
    wt_dir.mkdir()
    co_dir.mkdir()

    # Case 1: Mismatched uv.lock
    (wt_dir / "uv.lock").write_text("lock-version-worktree", encoding="utf-8")
    (co_dir / "uv.lock").write_text("lock-version-checkout", encoding="utf-8")

    assert verify_uv_lock_match(wt_dir, co_dir) is False

    outcome_mismatch = run_mypy_scan(
        target=[wt_dir / "app.py"],
        tree=wt_dir,
        checkout_root=co_dir,
    )
    assert (outcome_mismatch.status, outcome_mismatch.reason) == (
        "coverage_gap",
        "worktree uv.lock hash does not match checkout; uv sync never runs on a reviewed tree",
    )

    # Case 2: Matching uv.lock
    (wt_dir / "uv.lock").write_text("identical-lock-content", encoding="utf-8")
    (co_dir / "uv.lock").write_text("identical-lock-content", encoding="utf-8")

    assert verify_uv_lock_match(wt_dir, co_dir) is True


def test_mypy_runs_over_one_tree_share_a_cache_in_the_data_directory(
    tmp_path: Path, isolate_data_dir: Path, tool_executor_fake: ToolExecutorFake
) -> None:
    """Two mypy runs over one tree use one cache in the data directory, so the second is warm (#2034).

    A new empty cache made mypy check the whole import graph on every review: 71 s for one file
    of this repository, against 2 s with a warm cache. Another tree gets a cache of its own, and
    no cache is in a reviewed tree.
    """
    trees: dict[str, Path] = {}
    for name in ("tree-a", "tree-b"):
        tree = tmp_path / name
        tree.mkdir()
        (tree / "pyproject.toml").write_text(
            '[tool.mypy]\npython_version = "3.14"\n', encoding="utf-8"
        )
        (tree / "uv.lock").write_text("lock", encoding="utf-8")
        (tree / "app.py").write_text("x: int = 1\n", encoding="utf-8")
        trees[name] = tree

    statuses = [
        run_mypy_scan(
            [trees[name] / "app.py"],
            tree=trees[name],
            checkout_root=trees[name],
            tool_executor=tool_executor_fake,
        ).status
        for name in ("tree-a", "tree-a", "tree-b")
    ]

    first, second, other = (
        Path(request.env["MYPY_CACHE_DIR"]) for request in tool_executor_fake.requests
    )
    assert (statuses, first == second, first == other) == (["ran", "ran", "ran"], True, False)
    assert [
        (path.is_relative_to(isolate_data_dir / "cache"), path.is_relative_to(tmp_path / "tree-a"))
        for path in (first, other)
    ] == [(True, False), (True, False)]


def _answer_clone_git(git_fake: GitFake) -> None:
    """The fake git answers for the commit that the tool runs record of the clone."""
    git_fake.answer(
        lambda call: bool(call.argv and "rev-parse" in call.argv),
        ProcessAnswer(stdout="0123456789abcdef0123456789abcdef01234567\n"),
    )
    git_fake.answer(
        lambda call: bool(call.argv and "ls-files" in call.argv),
        ProcessAnswer(stdout="canary.py\0"),
    )
    git_fake.answer(
        lambda call: bool(call.argv and "status" in call.argv),
        ProcessAnswer(stdout=""),
    )
    git_fake.answer(
        lambda call: bool(call.argv and "config" in call.argv),
        ProcessAnswer(returncode=1),
    )


def _workspace_with_clone(tmp_path: Path) -> tuple[Path, Path]:
    """A workspace with `AGENTS.md`, `.git`, a project and its lock, and a clone under `repos/`
    with a different lock, its Python interpreter and a canary file (#11838)."""
    workspace = (tmp_path / "workspace").resolve()
    workspace.mkdir(parents=True)
    (workspace / ".git").mkdir()
    (workspace / "AGENTS.md").write_text("# Workspace\n", encoding="utf-8")
    (workspace / "pyproject.toml").write_text(
        '[project]\nrequires-python = ">=3.14"\n\n[tool.mypy]\npython_version = "3.14"\n',
        encoding="utf-8",
    )
    (workspace / "uv.lock").write_text("lock-version-workspace", encoding="utf-8")
    clone = workspace / "repos" / "owner" / "name"
    clone.mkdir(parents=True)
    (clone / ".git").mkdir()
    (clone / "pyproject.toml").write_text(
        '[project]\nrequires-python = ">=3.14"\n\n[tool.mypy]\npython_version = "3.15"\n',
        encoding="utf-8",
    )
    (clone / "uv.lock").write_text("lock-version-clone", encoding="utf-8")
    (clone / ".venv" / "bin").mkdir(parents=True)
    (clone / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
    (clone / "canary.py").write_text("x = 1\n" * 20 + "def f(x=[]):\n    return x\n", "utf-8")
    return workspace, clone


def test_a_review_of_a_workspace_clone_runs_mypy_with_the_clone_interpreter(
    tmp_path: Path, scanner_fake: ScannerFake, isolate_data_dir: Path, git_fake: GitFake
) -> None:
    """The review compares the clone's `uv.lock` with the clone main checkout and selects the
    clone interpreter, not the workspace one (#11838)."""
    _answer_clone_git(git_fake)
    _, clone = _workspace_with_clone(tmp_path)
    scanner_fake.script(
        BIN_RUFF, ToolAnswer(exit_code=1, stdout=json.dumps(_recorded_ruff_sarif(clone)))
    )
    orchestrator = ReviewPipelineOrchestrator(
        session_id="mypy-workspace-clone",
        target_dir=clone,
        tool_executor=scanner_fake,
    )

    orchestrator._run_review_evidence(["canary.py"])

    assert [request.program for request in scanner_fake.requests if request.tool == "mypy"] == [
        clone / ".venv" / "bin" / "python"
    ]


def test_a_mypy_scan_with_no_checkout_uses_the_clone_at_repos(
    tmp_path: Path,
    tool_executor_fake: ToolExecutorFake,
    isolate_data_dir: Path,
    git_fake: GitFake,
) -> None:
    """A mypy scan with no checkout given compares the clone `uv.lock` with the clone main
    checkout and selects the clone interpreter (#11838)."""
    _answer_clone_git(git_fake)
    _, clone = _workspace_with_clone(tmp_path)

    outcome = run_mypy_scan([clone / "canary.py"], tree=clone, tool_executor=tool_executor_fake)

    assert (outcome.status, [request.program for request in tool_executor_fake.requests]) == (
        "ran",
        [clone / ".venv" / "bin" / "python"],
    )


def test_mypy_output_parsing() -> None:
    """Verify parsing of standard console mypy output into Finding models."""
    raw_mypy = """
src/service.py:42: error: Incompatible types in assignment (expression has type "int", variable has type "str")  [assignment]
src/service.py:88: note: See https://mypy.readthedocs.io for details
src/models.py:15: error: Function is missing a return type annotation  [no-untyped-def]
"""
    findings = parse_mypy_output(raw_mypy)
    assert len(findings) == 2

    assert (
        findings[0].location,
        findings[0].severity,
        findings[0].title,
        findings[1].location,
        findings[1].title,
    ) == (
        "src/service.py:42",
        "HIGH",
        '[assignment] Incompatible types in assignment (expression has type "int", variable has type "str")',
        "src/models.py:15",
        "[no-untyped-def] Function is missing a return type annotation",
    )


# ── Acceptance Criterion 6: Session JSON keeps complexity_delta ──────────────


def test_session_json_payload_keeps_complexity_delta() -> None:
    """Verify ReviewSessionPayload serializes complexity_delta field correctly."""
    deltas = [
        {
            "file": "src/main.py",
            "function": "run_job",
            "before": 3,
            "after": 12,
            "source": CONST_COMPLEXITY_SOURCE,
        }
    ]

    payload = ReviewSessionPayload(
        generated_at="2026-10-09T00:00:00Z",
        complexity_delta=deltas,
    )

    data = json.loads(payload.model_dump_json())
    assert data["complexity_delta"] == deltas
