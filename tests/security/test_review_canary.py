"""Unit tests for review tool version resolution and expected-output canary gates (#1143)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.review.pipeline import ReviewPipelineOrchestrator
from devops_cli.config.constants import (
    CONST_CANARY_EXPECTED_RESULTS,
    CONST_CANARY_TOOLS,
    CONST_CANARY_WORKDIR_PREFIX,
    CONST_GO_BUILD_CACHE_ENV,
    CONST_GOLANGCI_LINT_CACHE_ENV,
    CONST_REVIEW_SCAN_GOLANGCI_LINT_CONFIG,
    CONST_SEMGREP_JOBS,
)
from devops_cli.review.canary import (
    CanaryCacheKey,
    build_canary_request,
    evaluate_canary_gate,
    get_canary_cache,
    materialize_canary_fixtures,
    parse_canary_output,
    resolve_mypy_python_version,
    resolve_review_kubernetes_version,
    resolve_ruff_target_version,
    run_tool_canary,
)
from devops_cli.security.mypy import MypyScanner, run_mypy_scan
from devops_cli.security.pluto import PlutoScanner, run_pluto_scan
from devops_cli.security.ruff import RuffScanner, run_ruff_scan
from devops_cli.security.semgrep_registry import fetch_registry_ruleset
from devops_cli.security.tool_executor import ToolLimits
from tests.support.fakes.model import ModelFake
from tests.support.fakes.scanners import ScannerFake
from tests.support.fakes.tool_executor import ToolAnswer, ToolExecutorFake
from tests.support.paths import FIXTURES

_RECORDED_FIXTURE_PATH = FIXTURES / "review_canary" / "recorded_outputs.json"


@pytest.fixture
def recorded_outputs() -> dict[str, Any]:
    """Load recorded canary outputs captured from the pinned binaries."""
    payload = json.loads(_RECORDED_FIXTURE_PATH.read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


def _recorded(recorded_outputs: dict[str, Any], key: str) -> ToolAnswer:
    """The answer of a tool whose canary run printed the recorded output `key`."""
    output = recorded_outputs[key]["output"]
    return ToolAnswer(stdout=output if isinstance(output, str) else json.dumps(output))


# ── Criterion 1: Version flags come from the project; missing is a coverage gap ──


def test_project_version_flags_for_ruff_mypy_and_pluto(tmp_path: Path) -> None:
    """Verify ruff, mypy, and Pluto take their version flags from project config."""
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nrequires-python = ">=3.14"\n\n'
        '[tool.mypy]\npython_version = "3.14"\n',
        encoding="utf-8",
    )
    (tmp_path / ".devops").mkdir()
    (tmp_path / ".devops" / "review.toml").write_text(
        'kubernetes_version = "v1.31.0"\n',
        encoding="utf-8",
    )
    py_file = tmp_path / "app.py"
    py_file.write_text("x: int = 1\n", encoding="utf-8")
    manifest = tmp_path / "deploy.yaml"
    manifest.write_text("apiVersion: apps/v1\nkind: Deployment\n", encoding="utf-8")

    ruff_cmd = RuffScanner().build_command(py_file, tree=tmp_path)
    mypy_cmd = MypyScanner().build_command(py_file, tree=tmp_path)
    pluto_cmd = PlutoScanner().build_command(manifest, tree=tmp_path)

    assert (
        resolve_ruff_target_version(tmp_path),
        resolve_mypy_python_version(tmp_path),
        resolve_review_kubernetes_version(tree=tmp_path),
        "--target-version=py314" in ruff_cmd,
        "--python-version=3.14" in mypy_cmd,
        pluto_cmd[-2:],
    ) == (
        "py314",
        "3.14",
        "v1.31.0",
        True,
        True,
        ["--target-versions", "k8s=v1.31.0"],
    )


def test_missing_project_versions_report_coverage_gap(tmp_path: Path) -> None:
    """Verify missing requires-python, mypy python_version, or kubernetes_version is a coverage gap."""
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "no-versions"\n', encoding="utf-8")
    (tmp_path / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    py_file = tmp_path / "app.py"
    py_file.write_text("x = 1\n", encoding="utf-8")
    manifest = tmp_path / "deploy.yaml"
    manifest.write_text(
        "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: demo\n",
        encoding="utf-8",
    )

    ruff_outcome = run_ruff_scan([py_file], tree=tmp_path, require_version=True)
    mypy_outcome = run_mypy_scan([py_file], tree=tmp_path, checkout_root=tmp_path)
    pluto_outcome = run_pluto_scan(manifest, tree=tmp_path, require_version=True)

    assert (
        (ruff_outcome.status, ruff_outcome.reason),
        (mypy_outcome.status, mypy_outcome.reason),
        (pluto_outcome.status, pluto_outcome.reason),
    ) == (
        ("coverage_gap", "missing requires-python in pyproject.toml"),
        ("coverage_gap", "missing mypy python_version in pyproject.toml"),
        ("coverage_gap", "missing review.kubernetes_version in .devops/review.toml"),
    )


# ── Criterion 2: Canary fixtures and expected (rule, line) gate ──────────────


def test_canary_fixtures_contain_pep758_pep695_pep649_manifest_and_dockerfile(
    tmp_path: Path,
) -> None:
    """Verify materialized canary fixtures include PEP 758, 695, and 649 constructs, manifest, and Dockerfile."""
    files = materialize_canary_fixtures(tmp_path)
    py_text = files["python"].read_text(encoding="utf-8")
    probes_text = files["semgrep_probes"].read_text(encoding="utf-8")
    manifest_text = files["manifest"].read_text(encoding="utf-8")
    dockerfile_text = files["dockerfile"].read_text(encoding="utf-8")

    assert (
        "type Items[T] = list[T]" in py_text,
        "def make_forward(value: ForwardTarget) -> ForwardTarget:" in py_text,
        "except ValueError, TypeError:" in py_text,
        "canary-pep758-tuple" in probes_text and "canary-pep758-as-binding" in probes_text,
        "kind: Ingress" in manifest_text and "privileged: true" in manifest_text,
        dockerfile_text.startswith("FROM "),
    ) == (True, True, True, True, True, True)


def test_canary_gate_requires_exact_match_on_expected_rule_and_line_set(
    recorded_outputs: dict[str, Any],
    tmp_path: Path,
) -> None:
    """Verify every pinned tool's recorded output matches its exact (rule, line) set and drift fails."""
    results = {
        tool: evaluate_canary_gate(tool, recorded_outputs[tool]["output"])
        for tool in CONST_CANARY_TOOLS
    }
    wrong_line_ruff = {
        "runs": [
            {
                "results": [
                    {
                        "ruleId": "B006",
                        "locations": [{"physicalLocation": {"region": {"startLine": 99}}}],
                    }
                ]
            }
        ]
    }
    extra_finding_bandit = {
        "results": [
            {"test_id": "B307", "line_number": 26},
            {"test_id": "B101", "line_number": 10},
        ]
    }
    cmds = {tool: build_canary_request(tool, tmp_path) for tool in CONST_CANARY_TOOLS}

    assert (
        all(res.passed and res.status == "passed" for res in results.values()),
        {tool: res.actual for tool, res in results.items()},
        evaluate_canary_gate("ruff", wrong_line_ruff).passed,
        evaluate_canary_gate("bandit", extra_finding_bandit).passed,
        set(cmds),
    ) == (
        True,
        CONST_CANARY_EXPECTED_RESULTS,
        False,
        False,
        set(CONST_CANARY_TOOLS),
    )


# ── Criterion 3: Semgrep 1.178.0 fails and 1.179.0 passes offline ────────────


def test_semgrep_1_178_0_recorded_output_fails_and_1_179_0_passes(
    recorded_outputs: dict[str, Any],
) -> None:
    """Verify Semgrep 1.178.0's PEP 758 misparse fails the canary gate while 1.179.0 passes."""
    res_1178 = evaluate_canary_gate("semgrep", recorded_outputs["semgrep_1_178_0"]["output"])
    res_1179 = evaluate_canary_gate("semgrep", recorded_outputs["semgrep"]["output"])

    assert (
        res_1178.passed,
        res_1178.status,
        res_1178.actual,
        res_1179.passed,
        res_1179.status,
        res_1179.actual,
    ) == (
        False,
        "canary-failed",
        frozenset({("canary-pep758-as-binding", 17)}),
        True,
        "passed",
        frozenset({("canary-pep758-tuple", 17)}),
    )


# ── Criterion 4: Caching per (tool, version, binary_sha, language_version, ruleset_digest) ──


def test_canary_caches_once_per_five_tuple_key(
    recorded_outputs: dict[str, Any], tool_executor_fake: ToolExecutorFake
) -> None:
    """Verify run_tool_canary executes once per (tool, version, binary_sha, language_version, ruleset_digest)."""
    tool_executor_fake.script("ruff", _recorded(recorded_outputs, "ruff"))

    first = run_tool_canary(
        "ruff",
        version="0.16.8",
        binary_sha="sha-a",
        language_version="py314",
        ruleset_digest="digest-1",
        tool_executor=tool_executor_fake,
    )
    second = run_tool_canary(
        "ruff",
        version="0.16.8",
        binary_sha="sha-a",
        language_version="py314",
        ruleset_digest="digest-1",
        tool_executor=tool_executor_fake,
    )
    third = run_tool_canary(
        "ruff",
        version="0.16.8",
        binary_sha="sha-a",
        language_version="py313",
        ruleset_digest="digest-1",
        tool_executor=tool_executor_fake,
    )

    expected_key = CanaryCacheKey("ruff", "0.16.8", "sha-a", "py314", "digest-1")
    assert (
        len(tool_executor_fake.requests),
        first == second,
        first.cache_key,
        third.cache_key.language_version,
        len(get_canary_cache()),
    ) == (2, True, expected_key, "py313", 2)


# ── Criterion 5 & Refinement: Failed canary withholds findings and marks coverage ──


def test_failed_canary_withholds_findings_and_records_rejection_and_coverage_state(
    recorded_outputs: dict[str, Any],
    tmp_path: Path,
    scanner_fake: ScannerFake,
    model_fake: ModelFake,
    web: Any,
) -> None:
    """Admit a finding from a failed-canary tool and assert rejection count and coverage state."""
    src_dir = tmp_path / "src"
    src_dir.mkdir(parents=True)
    target_py = src_dir / "main.py"
    target_py.write_text("import subprocess\n", encoding="utf-8")

    # The canary of Semgrep prints the 1.178.0 output, which fails it; Bandit's canary passes.
    scanner_fake.canaries.script("semgrep", _recorded(recorded_outputs, "semgrep_1_178_0"))
    scanner_fake.canaries.script("bandit", _recorded(recorded_outputs, "bandit"))
    # The scan of Semgrep finds a call, which the failed canary withholds.
    semgrep_report = {
        "results": [
            {
                "check_id": "python.lang.security.audit.exec",
                "path": "src/main.py",
                "start": {"line": 1},
                "end": {"line": 1},
                "extra": {"message": "Dangerous exec", "severity": "ERROR"},
            }
        ],
        "errors": [],
    }
    scanner_fake.script("semgrep", ToolAnswer(stdout=json.dumps(semgrep_report)))
    # A scan of Semgrep reads the rules of the registry from its cache.
    web.content(
        "https://semgrep.dev/c/p/default",
        b"rules:\n- id: example.lang.security.first.first\n  pattern: first(...)\n",
    )
    fetch_registry_ruleset("p/default")

    orchestrator = ReviewPipelineOrchestrator(
        session_id="test-canary-fail",
        session_dir=tmp_path / "session",
        target_dir=tmp_path,
        llm_client=model_fake,
        tool_executor=scanner_fake,
    )
    by_file = orchestrator._run_static_scanners(["src/main.py"])

    assert (
        by_file,
        orchestrator.admitted_scanner_findings,
        orchestrator.rejection_counts.get("canary-failed"),
        orchestrator.static_analyzers.get("Semgrep"),
        orchestrator.static_analyzer_reasons.get("Semgrep"),
        orchestrator.coverage["Semgrep"]["src/main.py"],
        orchestrator.coverage["Bandit"]["src/main.py"],
    ) == (
        {},
        [],
        1,
        "failed",
        "canary failed",
        "canary failed",
        "scanned",
    )


def test_a_review_runs_each_canary_once_through_its_executor_and_records_no_canary_run(
    tmp_path: Path,
    scanner_fake: ScannerFake,
    model_fake: ModelFake,
) -> None:
    """A review runs the canary of each tool it starts once, on the executor it was given, as it
    starts the tool. A canary checks the tool on a fixture of its own and scans nothing of the
    review, so the review keeps no record of a canary run among its tool runs."""
    src_dir = tmp_path / "src"
    src_dir.mkdir(parents=True)
    (src_dir / "main.py").write_text("x = 1\n", encoding="utf-8")

    orchestrator = ReviewPipelineOrchestrator(
        session_id="test-auto-canary",
        session_dir=tmp_path / "session",
        target_dir=tmp_path,
        llm_client=model_fake,
        tool_executor=scanner_fake,
    )
    orchestrator._run_static_scanners(["src/main.py"])
    orchestrator._run_static_scanners(["src/main.py"])

    canaried = [
        (request.tool, request.workdir.name.startswith(CONST_CANARY_WORKDIR_PREFIX))
        for request in scanner_fake.canaries.requests
    ]
    tools = [tool for tool, _ in canaried]
    assert (
        sorted(tools),
        all(is_canary for _, is_canary in canaried),
        orchestrator.canary_results["bandit"],
        orchestrator.canary_results["semgrep"],
        [
            run
            for run in scanner_fake.runs
            if CONST_CANARY_WORKDIR_PREFIX in str(run.cwd)
            or any(CONST_CANARY_WORKDIR_PREFIX in part for part in run.argv)
        ],
    ) == (["bandit", "semgrep"], True, True, True, [])


def test_the_mypy_canary_starts_the_interpreter_of_devops_cli_through_the_executor(
    recorded_outputs: dict[str, Any], tool_executor_fake: ToolExecutorFake
) -> None:
    """The canary of mypy runs `python -I -m mypy` with the interpreter that runs devops-cli, which
    the PATH of the host does not name. The request names that interpreter as its program, and
    the canary reads what mypy printed to both of its output streams. The sandbox binds the
    scratch directory of the canary read-only, so mypy gets a cache directory in it through
    `MYPY_CACHE_DIR`, and the request names that directory as writable (#2096)."""
    output = recorded_outputs["mypy"]["output"]
    tool_executor_fake.script("mypy", ToolAnswer(exit_code=1, stdout="", stderr=output))

    result = run_tool_canary("mypy", language_version="3.14", tool_executor=tool_executor_fake)

    [request] = tool_executor_fake.requests
    cache = request.workdir / "mypy_cache"
    assert (
        result.passed,
        request.tool,
        request.program,
        request.arguments,
        request.targets,
        request.env,
        request.writable_dirs,
    ) == (
        True,
        "mypy",
        Path(sys.executable),
        ("-I", "-m", "mypy", "--python-version=3.14", "--no-error-summary", "canary.py"),
        (request.workdir / "canary.py",),
        {"MYPY_CACHE_DIR": str(cache)},
        (cache,),
    )


def test_the_semgrep_canary_sends_no_metrics_and_checks_no_version(tmp_path: Path) -> None:
    """The canary runs Semgrep as every other scan does, on its probe rules alone (#1144), with
    the jobs and the address space of a scan (#2096)."""
    request = build_canary_request("semgrep", tmp_path)

    assert ([request.tool, *request.arguments], request.limits) == (
        [
            "semgrep",
            "scan",
            "--json",
            "--metrics",
            "off",
            "--disable-version-check",
            "--jobs",
            str(CONST_SEMGREP_JOBS),
            "--config",
            "semgrep_probes.yaml",
            "--disable-nosem",
            "--quiet",
            "canary.py",
        ],
        ToolLimits.for_tool("semgrep"),
    )


def test_the_ruff_canary_keeps_no_cache(tmp_path: Path) -> None:
    """Ruff keys its cache entries by the package of each file, and the canary file is in a new
    scratch directory in each run, so a cache entry of the canary would never be read again: three
    runs left three entries on 2026-10-24 (#2096). The scans of a tree keep a cache."""
    request = build_canary_request("ruff", tmp_path, language_version="py314")

    assert "--no-cache" in request.arguments


def test_the_sarif_canary_reads_the_results_of_every_run() -> None:
    """The SARIF canary of Ruff and golangci-lint reads each run of the document, as every reader
    of SARIF does, and not only the first run."""

    def run(rule: str, line: int) -> dict[str, Any]:
        location = {"physicalLocation": {"artifactLocation": {"uri": "canary.py"}}}
        location["physicalLocation"]["region"] = {"startLine": line}
        return {
            "tool": {"driver": {"name": "ruff"}},
            "results": [{"ruleId": rule, "locations": [location]}],
        }

    document = {"version": "2.1.0", "runs": [run("B006", 21), run("F401", 3)]}

    assert parse_canary_output("ruff", json.dumps(document)) == frozenset(
        {("B006", 21), ("F401", 3)}
    )


@pytest.mark.parametrize(
    "output", ["", "[]", "{}", "not json"], ids=["empty", "list", "object", "text"]
)
def test_a_sarif_canary_output_that_is_not_sarif_gives_no_result(output: str) -> None:
    """An output that is not a SARIF 2.1.0 document gives the canary no result, so the canary
    fails."""
    assert parse_canary_output("golangci-lint", output) == frozenset()


def test_golangci_lint_canary_fixture_request_and_drift(
    recorded_outputs: dict[str, Any], tmp_path: Path
) -> None:
    """golangci-lint canary materializes Go fixtures, builds an offline v2 request, passes on
    recorded 2.15.0 SARIF, and fails on flag/config/version drift (#7091)."""
    files = materialize_canary_fixtures(tmp_path)
    request = build_canary_request("golangci-lint", tmp_path)
    recorded_entry = recorded_outputs["golangci-lint"]
    passed_res = evaluate_canary_gate("golangci-lint", recorded_entry["output"])

    wrong_rule = {
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "golangci-lint"}},
                "results": [
                    {
                        "ruleId": "errcheck",
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": "canary.go"},
                                    "region": {"startLine": 6},
                                }
                            }
                        ],
                    }
                ],
            }
        ],
    }
    wrong_line = {
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "golangci-lint"}},
                "results": [
                    {
                        "ruleId": "govet",
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": "canary.go"},
                                    "region": {"startLine": 99},
                                }
                            }
                        ],
                    }
                ],
            }
        ],
    }
    empty_results = {
        "version": "2.1.0",
        "runs": [{"tool": {"driver": {"name": "golangci-lint"}}, "results": []}],
    }

    go_cache = tmp_path / "go-build"
    lint_cache = tmp_path / "golangci-lint-cache"
    assert (
        "golangci-lint" in CONST_CANARY_TOOLS,
        files["go_mod"].is_file(),
        files["go"].is_file(),
        files["golangci_config"].read_text(encoding="utf-8")
        == CONST_REVIEW_SCAN_GOLANGCI_LINT_CONFIG,
        request.tool,
        request.arguments,
        request.targets,
        request.config_files,
        request.writable_dirs,
        request.env,
        recorded_entry["version"],
        passed_res.passed,
        passed_res.status,
        passed_res.actual,
        evaluate_canary_gate("golangci-lint", wrong_rule).passed,
        evaluate_canary_gate("golangci-lint", wrong_line).passed,
        evaluate_canary_gate("golangci-lint", empty_results).passed,
    ) == (
        True,
        True,
        True,
        True,
        "golangci-lint",
        (
            "run",
            "--output.sarif.path=stdout",
            "--show-stats=false",
            "--config",
            ".golangci.yml",
            "--default=none",
            "--enable",
            "govet",
            "canary.go",
        ),
        (tmp_path / "canary.go",),
        (tmp_path / ".golangci.yml",),
        (go_cache, lint_cache),
        {
            CONST_GO_BUILD_CACHE_ENV: str(go_cache),
            CONST_GOLANGCI_LINT_CACHE_ENV: str(lint_cache),
            "GOPROXY": "off",
            "GOTOOLCHAIN": "local",
        },
        "2.15.0",
        True,
        "passed",
        frozenset({("govet", 6)}),
        False,
        False,
        False,
    )
