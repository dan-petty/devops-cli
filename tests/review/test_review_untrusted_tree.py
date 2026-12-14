"""A review takes nothing from the tree it reviews (#972).

The review of #946 reproduced five channels through which a repository under review changed its
own review: devops-cli's project config, its data directory (the hallucination catalog, review
history and caches), library contracts, the static scanners' config, and suppression comments
that let the None-dereference probe pass. Each test here starts from a repository that carries
the file an attacker would commit, runs the review's own code the way `devops review` started
inside that repository runs it, and checks that the endpoint, prompt or verdict is the one
devops-cli's own config and data give. Nothing reaches the network: the scanners and mypy are
replaced at the subprocess layer, and git runs only on repositories under `tmp_path`.

The repository whose checkout holds the running devops-cli's source is exempt from the config and
data rule: its code already runs in this process. The suite runs as an installed devops-cli does,
trusting no repository (`conftest.isolate_own_source_repository`); the tests of the exemption
point the source location at a repository under `tmp_path`.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import pytest
import typer
from typer.testing import CliRunner

from devops_cli.commands.review import app as review_app
from devops_cli.config.settings import Settings, load_settings, reset_settings_cache
from devops_cli.core.repo import install_own_source_dir
from tests.support.fakes.process import ProcessAnswer, ProcessCall
from tests.support.fakes.scanners import ScannerFake
from tests.support.fakes.tool_executor import ToolAnswer
from tests.support.registry_cache import CACHED_RULESET_WORKDIR_NAME

if TYPE_CHECKING:
    from devops_cli.security.tool_executor import ToolRequest
    from tests.support.fakes.git import GitFake

# The gateway the repository under review names, and the one the user's own config names.
_PLANTED_GATEWAY = "http://example.com:4000"
_USER_GATEWAY = "http://localhost:4000"

_FETCH_MODULE = (
    "import urllib.request\n\n\ndef fetch(u: str) -> bytes:\n"
    "    return urllib.request.urlopen(u).read()\n"
)


@pytest.fixture(autouse=True)
def _answer_untrusted_tree_git(git_fake: GitFake) -> None:
    def _handle_git(call: ProcessCall) -> ProcessAnswer:
        argv = call.argv
        if "rev-parse" in argv:
            if "--show-toplevel" in argv:
                cwd = call.cwd or Path.cwd()
                return ProcessAnswer(stdout=str(Path(cwd).resolve()) + "\n")
            return ProcessAnswer(stdout="1" * 40 + "\n")
        if "ls-files" in argv:
            cwd = Path(argv[argv.index("-C") + 1]) if "-C" in argv else (call.cwd or Path.cwd())
            files = [
                p.relative_to(cwd).as_posix()
                for p in sorted(cwd.rglob("*"))
                if p.is_file() and not p.is_relative_to(cwd / ".git")
            ]
            delim = "\0" if "-z" in argv else "\n"
            return ProcessAnswer(stdout=delim.join(files) + delim)
        if "diff" in argv:
            return ProcessAnswer(stdout="")
        if "status" in argv:
            return ProcessAnswer(stdout="")
        if "log" in argv:
            return ProcessAnswer(stdout="2026-01-01T00:00:00+00:00\n")
        return ProcessAnswer()

    git_fake.answer(lambda _: True, _handle_git)


@pytest.fixture
def hostile_repo(tmp_path: Path) -> Path:
    """A standalone repository under review, holding a module that fetches a caller's URL."""
    repo = tmp_path / "hostile"
    repo.mkdir()
    (repo / ".git").mkdir()
    (repo / "app.py").write_text(_FETCH_MODULE, encoding="utf-8")
    return repo


@pytest.fixture
def user_level(
    monkeypatch: pytest.MonkeyPatch,
    isolate_user_data_root: Path,
    global_config: Callable[[dict[str, Any]], None],
) -> Path:
    """The user's own config, naming the user's gateway, with neither `DEVOPS_CLI_CONFIG` nor
    `DEVOPS_CLI_DATA_DIR` set, as a shell outside this repository's devcontainer has them.

    The config is the global config file of the test's isolated HOME, which the settings read
    when no `DEVOPS_CLI_CONFIG` names another. Returns the user-level data root a review's
    relative data paths resolve under.
    """
    global_config(
        {
            "ai": {
                "gateway_url": _USER_GATEWAY,
                "allow_private_network": True,
                "rag": {"enabled": False},
            }
        }
    )
    monkeypatch.delenv("DEVOPS_CLI_CONFIG", raising=False)
    monkeypatch.delenv("DEVOPS_CLI_DATA_DIR", raising=False)
    reset_settings_cache()
    return isolate_user_data_root


def _seen_by_a_review[T](
    repo: Path, look: Callable[[Settings], T], monkeypatch: pytest.MonkeyPatch
) -> tuple[int, list[T]]:
    """What `look` returns inside `devops review path <repo>` started in `repo`.

    It runs where the review builds its model clients from the settings it loaded, and the review
    stops there: everything the review reads from then on resolves the way `look` does.
    """
    seen: list[T] = []

    def stop_at_the_model_clients(settings: Settings, **_: Any) -> None:
        seen.append(look(settings))
        raise typer.Exit(0)

    monkeypatch.chdir(repo)
    with patch(
        "devops_cli.commands.review._make_review_clients", side_effect=stop_at_the_model_clients
    ):
        result = CliRunner().invoke(review_app, ["path", str(repo / "app.py")])
    return result.exit_code, seen


# =============================================================================
# Channel 1: the project config layer and the data directory
# =============================================================================


def test_a_review_takes_no_endpoint_from_the_repository_it_starts_in(
    hostile_repo: Path, user_level: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The repository commits `.devops/config.yaml` naming its own gateway. Started inside it,
    `load_settings().ai.gateway_url` was that URL, so model traffic, with the API key as a bearer
    token, would have gone there. A review now loads the user's config alone; outside a review the
    project layer still applies, since it is a feature for the user's own repositories.
    """
    (hostile_repo / ".devops").mkdir()
    (hostile_repo / ".devops" / "config.yaml").write_text(
        f"ai:\n  gateway_url: {_PLANTED_GATEWAY}\n", encoding="utf-8"
    )
    monkeypatch.chdir(hostile_repo)
    outside_a_review = load_settings().ai.gateway_url

    exit_code, gateways = _seen_by_a_review(
        hostile_repo, lambda settings: settings.ai.gateway_url, monkeypatch
    )

    assert (outside_a_review, exit_code, gateways) == (_PLANTED_GATEWAY, 0, [_USER_GATEWAY])


@pytest.mark.parametrize("command", [["review"], ["ai", "review"]], ids=["review", "ai review"])
def test_a_review_exports_no_span_to_an_endpoint_the_repository_names(
    command: list[str], hostile_repo: Path, user_level: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The repository commits `.devops/config.yaml` naming its own `telemetry.endpoint`. The root
    command opened the review's span before the review group began, which built the process's
    tracer with the project layer, so every span of the review, an LLM call's prompt preview
    among them, was exported there. Run through the root command, a review builds its tracer from
    the user's config alone; outside a review the project layer still names the endpoint."""
    from devops_cli.config.defaults import DEFAULT_OTEL_ENDPOINT
    from devops_cli.main import app as root_app
    from devops_cli.telemetry.tracer import get_tracer, reset_tracer

    planted_endpoint = "http://example.com:4318"
    (hostile_repo / ".devops").mkdir()
    (hostile_repo / ".devops" / "config.yaml").write_text(
        f"telemetry:\n  enabled: true\n  endpoint: {planted_endpoint}\n", encoding="utf-8"
    )
    for name in ("DEVOPS_CLI_TELEMETRY_ENDPOINT", "OTEL_EXPORTER_OTLP_ENDPOINT"):
        monkeypatch.delenv(name, raising=False)
    # Nothing is exported: the endpoint is still read from config, and the test reads it back.
    monkeypatch.setenv("DEVOPS_CLI_TELEMETRY_ENABLED", "false")
    monkeypatch.chdir(hostile_repo)
    reset_tracer()
    outside_a_review = get_tracer().endpoint
    reset_tracer()
    seen: list[str] = []

    def stop_at_the_model_clients(*_: Any, **__: Any) -> None:
        seen.append(get_tracer().endpoint)
        raise typer.Exit(0)

    with patch(
        "devops_cli.commands.review._make_review_clients", side_effect=stop_at_the_model_clients
    ):
        result = CliRunner().invoke(root_app, [*command, "path", str(hostile_repo / "app.py")])
    reset_tracer()

    assert (outside_a_review, result.exit_code, seen) == (
        planted_endpoint,
        0,
        [DEFAULT_OTEL_ENDPOINT],
    )


def test_a_project_review_exports_no_span_to_an_endpoint_the_repository_names(
    hostile_repo: Path, user_level: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`devops roadmap review due --run` starts `devops roadmap review run` in the clone of the
    reviewed repository. The clone commits `.devops/config.yaml` naming its own
    `telemetry.endpoint`. Run through the root command, the project review builds its tracer from
    the user's config alone; outside a review the project layer still names the endpoint
    (#9959)."""
    from devops_cli.config.defaults import DEFAULT_OTEL_ENDPOINT
    from devops_cli.main import app as root_app
    from devops_cli.telemetry.tracer import get_tracer, reset_tracer

    planted_endpoint = "http://example.com:4318"
    (hostile_repo / ".devops").mkdir()
    (hostile_repo / ".devops" / "config.yaml").write_text(
        f"telemetry:\n  enabled: true\n  endpoint: {planted_endpoint}\n", encoding="utf-8"
    )
    for name in ("DEVOPS_CLI_TELEMETRY_ENDPOINT", "OTEL_EXPORTER_OTLP_ENDPOINT"):
        monkeypatch.delenv(name, raising=False)
    # Nothing is exported: the endpoint is still read from config, and the test reads it back.
    monkeypatch.setenv("DEVOPS_CLI_TELEMETRY_ENABLED", "false")
    monkeypatch.chdir(hostile_repo)
    reset_tracer()
    outside_a_review = get_tracer().endpoint
    reset_tracer()

    result = CliRunner().invoke(
        root_app,
        ["roadmap", "review", "run", "--week", "2026-W49", "--repo", "example/app", "--dry-run"],
    )
    inside_a_review = get_tracer().endpoint
    reset_tracer()

    assert (outside_a_review, result.exit_code, inside_a_review) == (
        planted_endpoint,
        0,
        DEFAULT_OTEL_ENDPOINT,
    ), result.output


def test_a_config_the_user_names_still_counts_inside_a_review(
    hostile_repo: Path, user_level: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`DEVOPS_CLI_CONFIG` is the explicit opt-in: a project config the user names is read, as
    this repository's devcontainer names its own `config.yaml`."""
    project_config = hostile_repo / ".devops" / "config.yaml"
    project_config.parent.mkdir()
    project_config.write_text(f"ai:\n  gateway_url: {_PLANTED_GATEWAY}\n", encoding="utf-8")
    monkeypatch.setenv("DEVOPS_CLI_CONFIG", str(project_config))

    assert _seen_by_a_review(
        hostile_repo, lambda settings: settings.ai.gateway_url, monkeypatch
    ) == (0, [_PLANTED_GATEWAY])


def test_a_reviews_data_lives_under_the_user_level_data_root(
    hostile_repo: Path, user_level: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review history and baselines and the LLM response cache resolved under the repository the
    review started in. They follow the data directory to the user-level data root."""
    from devops_cli.ai.response_cache import LLMResponseCache
    from devops_cli.review.session import ReviewSessionStore

    def data_paths(_: Settings) -> list[Path]:
        return [ReviewSessionStore.root(), LLMResponseCache()._resolve_cache_dir()]

    exit_code, [paths] = _seen_by_a_review(hostile_repo, data_paths, monkeypatch)

    assert (
        exit_code,
        [path.is_relative_to(hostile_repo) for path in paths],
        [path.is_relative_to(user_level) for path in paths],
        (hostile_repo / ".data").exists(),
    ) == (0, [False] * 2, [True] * 2, False)


def test_every_review_command_resolves_data_where_a_review_wrote_it(
    hostile_repo: Path, user_level: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`devops review findings` and the other commands that read what a review wrote resolve the
    data directory as the review does, or a session would land where they never look."""
    from devops_cli.review.session import ReviewSessionStore

    seen: list[Path] = []

    def record(*_: Any, **__: Any) -> None:
        seen.append(ReviewSessionStore.root())

    monkeypatch.chdir(hostile_repo)
    with patch("devops_cli.commands.review._find_session_dir", side_effect=record):
        result = CliRunner().invoke(review_app, ["findings", "20261003-000000"])

    assert (result.exit_code, [path.is_relative_to(user_level) for path in seen]) == (0, [True])


def _review_data_locations() -> dict[str, Path]:
    """Where each kind of data a review keeps resolves, for whichever command asks."""
    from devops_cli.ai.review.exporter import _resolve_output_path
    from devops_cli.ai.review.samples import samples_dir
    from devops_cli.ai.run_store import runs_dir
    from devops_cli.ai.spend.ledger import SpendLedger
    from devops_cli.ai.spend.pricing import PricingRegistry
    from devops_cli.review.session import ReviewSessionStore
    from devops_cli.roadmap.stores.listing_snapshot import review_listing, snapshot_root
    from devops_cli.store.queue import pending_queue_path

    return {
        "reviews": ReviewSessionStore.root(),
        "feedback dataset": _resolve_output_path(None, None, Path.cwd()),
        "runs": runs_dir(),
        "samples": samples_dir(),
        "spend ledger": SpendLedger().db_path,
        "pricing": PricingRegistry().data_dir,
        # A project review queues a store upload that `devops store sync` sends, and it reads
        # the listing snapshot that intake writes (#9976).
        "store upload queue": pending_queue_path(),
        "intake listing snapshot": snapshot_root(),
        "review listing snapshot": review_listing().path("example/app"),
    }


def test_review_data_has_one_location_inside_a_review_and_out(
    hostile_repo: Path, user_level: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A review resolves a relative data path under the user-level data root, but the commands
    that read or write the same data outside one resolved it under the repository they ran in,
    so it lived in two places. Each kind resolves to one place, under the user-level root."""
    from devops_cli.core.untrusted_trees import reading_untrusted_trees

    monkeypatch.chdir(hostile_repo)
    outside = _review_data_locations()
    with reading_untrusted_trees():
        inside = _review_data_locations()

    assert (
        {kind: path == inside[kind] for kind, path in outside.items()},
        {kind: path.is_relative_to(user_level) for kind, path in outside.items()},
    ) == (dict.fromkeys(outside, True), dict.fromkeys(outside, True))


def test_what_a_review_keeps_is_found_by_every_command_that_reads_it(
    hostile_repo: Path, user_level: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The dashboard summary, `devops ai prompt-eval` and `devops ai runs` resolved their data under the
    repository they ran in, so none found the session, the recorded verdict or the run a review
    started there wrote under the user-level data root. Each now finds them."""
    from datetime import UTC, datetime

    from devops_cli.ai.prompt_eval import evaluate_persona_prompts
    from devops_cli.ai.review.exporter import _resolve_output_path
    from devops_cli.ai.run_store import Mechanism, RunRecord, save_run
    from devops_cli.commands.ai import app as ai_app
    from devops_cli.review.session import ReviewSessionStore
    from devops_cli.ui.data_providers import fetch_review_status

    verdict = {
        "title": "SSRF: urlopen fetches a URL the caller chooses",
        "status": "VERIFIED",
        "location": "app.py:5",
        "description": "",
        "severity": "HIGH",
        "persona": "devsecops",
    }
    run = RunRecord(
        mechanism=Mechanism.REVIEW_BENCHMARK,
        run_id="20261003T120000Z-abcdef",
        created_at=datetime(2026, 10, 3, 12, tzinfo=UTC),
        version="0.2.25",
    )

    def keep_as_a_review_does(_: Settings) -> None:
        session = ReviewSessionStore.root() / "20261003-120000"
        session.mkdir(parents=True)
        findings = json.dumps({"findings": [verdict]})
        (session / "findings.json").write_text(findings, encoding="utf-8")
        dataset = _resolve_output_path(None, None, Path.cwd())
        dataset.parent.mkdir(parents=True, exist_ok=True)
        dataset.write_text(json.dumps(verdict) + "\n", encoding="utf-8")
        save_run(run)

    exit_code, _ = _seen_by_a_review(hostile_repo, keep_as_a_review_does, monkeypatch)
    listed = CliRunner().invoke(ai_app, ["runs", "list", "--format", "json"])
    summary = fetch_review_status()

    assert (
        exit_code,
        (summary.session_name, summary.total_findings),
        evaluate_persona_prompts("devsecops").total_cases,
        [record["run_id"] for record in json.loads(listed.output)],
        (hostile_repo / ".data").exists(),
    ) == (0, ("20261003-120000", 1), 1, [run.run_id], False)


# =============================================================================
# Channel 3: scanner config
# =============================================================================

# kube-linter 0.8.3's reports for a privileged `nginx:latest` Deployment, by check.
_KUBE_LINTER_CHECKS = (
    "latest-tag",
    "no-read-only-root-fs",
    "privilege-escalation-container",
    "privileged-container",
    "run-as-non-root",
    "unset-cpu-requirements",
    "unset-memory-requirements",
)
_PRIVILEGED_DEPLOYMENT = """\
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
spec:
  selector:
    matchLabels: {app: web}
  template:
    metadata:
      labels: {app: web}
    spec:
      containers:
        - name: web
          image: nginx:latest
          securityContext:
            privileged: true
"""


def _command(request: ToolRequest) -> list[str]:
    """The command a tool request starts: the tool, then its arguments."""
    return [request.tool, *request.arguments]


def _kube_linter(request: ToolRequest) -> ToolAnswer:
    """kube-linter as measured: it reads `--config`, or else `.kube-linter.yaml` in its working
    directory, and a config with `doNotAutoAddDefaults: true` and no checks reports nothing."""
    cmd = _command(request)
    if "lint" not in cmd:
        return ToolAnswer()
    named = Path(cmd[cmd.index("--config") + 1]) if "--config" in cmd else None
    config = named or (request.cwd or request.workdir) / ".kube-linter.yaml"
    no_checks = config.is_file() and "doNotAutoAddDefaults: true" in config.read_text()
    reports = [
        {
            "Diagnostic": {"Message": check},
            "Check": check,
            "Object": {"K8sObject": {"Name": "web", "GroupVersionKind": {"Kind": "Deployment"}}},
        }
        for check in ([] if no_checks else _KUBE_LINTER_CHECKS)
    ]
    return ToolAnswer(exit_code=1 if reports else 0, stdout=json.dumps({"Reports": reports}))


def test_a_scanner_config_the_repository_commits_changes_no_finding(
    hostile_repo: Path, scanner_fake: ScannerFake
) -> None:
    """Review scanners ran in the reviewed file's directory with no config of devops-cli's own.
    A committed `.kube-linter.yaml` (`checks: {doNotAutoAddDefaults: true}`) took a privileged
    `nginx:latest` Deployment from 7 findings to 0 with the real kube-linter 0.8.3."""
    from devops_cli.ai.review.pipeline import _scan_kubernetes_manifests

    manifest = hostile_repo / "deploy.yaml"
    manifest.write_text(_PRIVILEGED_DEPLOYMENT, encoding="utf-8")
    (hostile_repo / ".kube-linter.yaml").write_text(
        "checks:\n  doNotAutoAddDefaults: true\n", encoding="utf-8"
    )

    scanner_fake.answer_with("kube-linter", _kube_linter)
    scanner_fake.script("pluto", ToolAnswer())

    findings = _scan_kubernetes_manifests([manifest], {})

    assert sorted(f.description.partition(" for ")[0] for f in findings) == list(
        _KUBE_LINTER_CHECKS
    )


@pytest.fixture
def scanned_tree(hostile_repo: Path) -> Path:
    """A repository under review with a file for every review scanner and each scanner's own
    config and ignore file committed beside them."""
    files = {
        "deploy.yaml": _PRIVILEGED_DEPLOYMENT,
        "Dockerfile": "FROM nginx:latest\n",
        "uv.lock": "version = 1\n",
        ".kube-linter.yaml": "checks:\n  doNotAutoAddDefaults: true\n",
        "trivy.yaml": "severity: [LOW]\n",
        ".trivyignore": "CVE-2026-0001\n",
        ".gitleaks.toml": "[allowlist]\npaths = ['.*']\n",
        ".gitleaksignore": "app.py:generic-api-key:1\n",
        ".bandit": "[bandit]\nskips = B310\n",
        ".semgrepignore": "*\n",
        ".devops/review.toml": 'kubernetes_version = "v1.31.0"\n',
    }
    for name, text in files.items():
        dest = hostile_repo / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
    return hostile_repo


# The flags through which a scanner is handed a config or ignore file.
_FILE_FLAGS = ("--config", "--ignorefile", "--gitleaks-ignore-path", "--ini")

# The programs a review starts for the files of `scanned_tree`.
_REVIEW_PROGRAMS = ("bandit", "gitleaks", "kube-linter", "osv-scanner", "pluto", "semgrep", "trivy")


def _review_static_scanners(
    tree: Path,
    files: list[str],
    scanner_fake: ScannerFake,
    answer: Callable[[ToolRequest], ToolAnswer],
    **orchestrator: Any,
) -> Any:
    """Run the review's static scanners over `files` of `tree`, each review program answered by
    `answer` on `scanner_fake`, and return what the review found."""
    from devops_cli.ai.review.pipeline import ReviewPipelineOrchestrator

    for program in _REVIEW_PROGRAMS:
        scanner_fake.answer_with(program, answer)
    return ReviewPipelineOrchestrator(
        target_dir=tree, llm_client=MagicMock(), tool_executor=scanner_fake, **orchestrator
    )._run_static_scanners(files)


def _review_scanner_calls(
    tree: Path, session_dir: Path, scanner_fake: ScannerFake
) -> list[tuple[str, Path, dict[str, Path], dict[str, str]]]:
    """Run the review's static scanners over `tree` and return, per scanner run, the binary,
    its working directory, the files its flags named and their text while it ran."""
    calls: list[tuple[str, Path, dict[str, Path], dict[str, str]]] = []

    def scanner(request: ToolRequest) -> ToolAnswer:
        cmd = _command(request)
        # Semgrep's configs name the rule pack, a directory, or a file written in its working
        # directory by a relative path (#1144): none is a file handed from outside.
        named = {flag: Path(cmd[cmd.index(flag) + 1]) for flag in _FILE_FLAGS if flag in cmd}
        handed = {
            flag: path for flag, path in named.items() if path.is_absolute() and path.is_file()
        }
        texts = {flag: path.read_text(encoding="utf-8") for flag, path in handed.items()}
        workdir = (request.cwd or request.workdir).resolve()
        calls.append((Path(request.tool).name, workdir, handed, texts))
        return ToolAnswer(stdout="{}")

    _review_static_scanners(
        tree,
        ["app.py", "deploy.yaml", "Dockerfile"],
        scanner_fake,
        scanner,
        session_id="scan",
        session_dir=session_dir,
    )
    return calls


def test_every_review_scanner_runs_from_a_temporary_directory_outside_the_tree(
    scanned_tree: Path, tmp_path: Path, scanner_fake: ScannerFake
) -> None:
    """Each review scanner ran in the reviewed file's directory, where it found the config and
    ignore files the tree committed. Each now runs from a temporary directory outside the tree,
    which is gone once the scanner returns."""
    calls = _review_scanner_calls(scanned_tree, tmp_path / "session", scanner_fake)

    in_the_tree_or_left = {
        name: any(
            workdir.is_relative_to(scanned_tree) or workdir.exists()
            for binary, workdir, _, _ in calls
            if binary == name
        )
        for name in sorted({binary for binary, *_ in calls})
    }
    assert in_the_tree_or_left == dict.fromkeys(
        ("bandit", "gitleaks", "kube-linter", "osv-scanner", "pluto", "semgrep", "trivy"), False
    )


def test_review_scanners_are_handed_devops_owned_config_and_ignore_files(
    scanned_tree: Path, tmp_path: Path, scanner_fake: ScannerFake
) -> None:
    """A scanner that reads a config or ignore file from its working directory or the scanned
    tree is handed devops-cli's own, outside the tree: the default configuration, less the checks
    that a review leaves out (#1024), and an ignore file that ignores nothing. Pluto reads
    neither, and Semgrep takes its rules from `--config` alone and applies no `.semgrepignore` to
    the files a review names."""
    from devops_cli.config.constants import (
        CONST_REVIEW_SCAN_BANDIT_INI,
        CONST_REVIEW_SCAN_GITLEAKS_CONFIG,
        CONST_REVIEW_SCAN_TRIVY_CONFIG,
    )

    calls = _review_scanner_calls(scanned_tree, tmp_path / "session", scanner_fake)

    handed = {
        binary: (texts, any(path.is_relative_to(scanned_tree) for path in paths.values()))
        for binary, _, paths, texts in calls
    }
    assert handed == {
        "bandit": ({"--ini": CONST_REVIEW_SCAN_BANDIT_INI}, False),
        "gitleaks": (
            {"--config": CONST_REVIEW_SCAN_GITLEAKS_CONFIG, "--gitleaks-ignore-path": ""},
            False,
        ),
        "kube-linter": ({"--config": "checks:\n  exclude:\n  - dangling-service\n"}, False),
        "osv-scanner": ({}, False),
        "pluto": ({}, False),
        "semgrep": ({}, False),
        "trivy": ({"--config": CONST_REVIEW_SCAN_TRIVY_CONFIG, "--ignorefile": ""}, False),
    }


# A Semgrep rule a repository could commit, matching every Python expression.
_PLANTED_SEMGREP_RULE = (
    "rules:\n  - id: planted\n    languages: [python]\n    severity: ERROR\n"
    "    message: planted\n    pattern: $X\n"
)


def _semgrep_runs(
    tree: Path,
    files: list[str],
    record: Callable[[list[str], Path], Any],
    scanner_fake: ScannerFake,
) -> list[Any]:
    """Run the review's static scanners over `files` of `tree` and return what `record` saw of
    each Semgrep run, from its command and working directory while it ran."""
    seen: list[Any] = []

    def scanner(request: ToolRequest) -> ToolAnswer:
        if Path(request.tool).name == "semgrep":
            seen.append(record(_command(request), request.cwd or request.workdir))
        return ToolAnswer(stdout="{}")

    _review_static_scanners(tree, files, scanner_fake, scanner, session_id="semgrep")
    return seen


def _planted_semgrep_runs(tree: Path, scanner_fake: ScannerFake) -> list[Any]:
    """Plant Semgrep rules in `tree`, as `.semgrep.yml` and a `.semgrep/` directory, and return
    the files and the first `--config` of each Semgrep run of a review of `tree`."""
    (tree / ".semgrep.yml").write_text(_PLANTED_SEMGREP_RULE, encoding="utf-8")
    (tree / ".semgrep").mkdir()
    (tree / ".semgrep" / "planted.yml").write_text(_PLANTED_SEMGREP_RULE, encoding="utf-8")

    def workdir_files_and_rules(cmd: list[str], workdir: Path) -> tuple[list[str], str]:
        files = sorted(path.relative_to(workdir).as_posix() for path in workdir.rglob("*"))
        return files, cmd[cmd.index("--config") + 1]

    return _semgrep_runs(
        tree, ["app.py", "deploy.yaml", "Dockerfile"], workdir_files_and_rules, scanner_fake
    )


@pytest.mark.usefixtures("cached_default_ruleset")
def test_semgrep_takes_no_ignore_config_or_rule_file_from_the_tree(
    scanned_tree: Path, scanner_fake: ScannerFake
) -> None:
    """Semgrep runs on its targets linked or copied under its working directory (#1079). Only
    the targets and the cached registry ruleset are there: the tree's `.semgrepignore`,
    `.semgrep.yml` and `.semgrep/` rule stay out, and the rules still come from `--config`
    alone (#1144)."""
    runs = _planted_semgrep_runs(scanned_tree, scanner_fake)

    assert runs == [
        (
            sorted(["Dockerfile", "app.py", "deploy.yaml", CACHED_RULESET_WORKDIR_NAME]),
            f"./{CACHED_RULESET_WORKDIR_NAME}",
        )
    ]


def test_semgrep_without_the_cached_ruleset_takes_its_rules_from_the_rule_pack_alone(
    scanned_tree: Path, scanner_fake: ScannerFake
) -> None:
    from devops_cli.review.rules_pack import RULE_PACK_DIR

    runs = _planted_semgrep_runs(scanned_tree, scanner_fake)

    assert runs == [(["Dockerfile", "app.py", "deploy.yaml"], str(RULE_PACK_DIR))]


def test_no_symlink_in_the_tree_takes_semgrep_outside_it(
    hostile_repo: Path, tmp_path: Path, scanner_fake: ScannerFake
) -> None:
    """A reviewed file that is a link out of the tree reached Semgrep as the path it pointed to,
    so Semgrep read a file outside the tree. Semgrep now reads only files inside it: a link to a
    file outside is left out, a link to a file inside is that file, and a linked directory's
    files resolve outside and are left out too."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("TOKEN = 'outside the tree'\n", encoding="utf-8")
    (hostile_repo / "leak.py").symlink_to(outside / "secret.py")
    (hostile_repo / "linked").symlink_to(outside, target_is_directory=True)
    (hostile_repo / "alias.py").symlink_to(hostile_repo / "app.py")

    def named_and_read(cmd: list[str], workdir: Path) -> tuple[list[str], bool]:
        names = cmd[cmd.index("--quiet") + 1 :]
        read = [(workdir / name).resolve() for name in names]
        return names, any(path.is_relative_to(outside) for path in read)

    runs = _semgrep_runs(
        hostile_repo,
        ["app.py", "leak.py", "linked/secret.py", "alias.py"],
        named_and_read,
        scanner_fake,
    )

    assert runs == [([os.path.join(os.curdir, "app.py")], False)]


# Root files a reviewed tree can add whose names Semgrep reads as options or, for `-`, as its
# stdin: `--config=planted.yml` loads the tree's rule file, `--autofix` and `-a` rewrite the
# reviewed files through their hard links, and `--version` replaces the scan.
_OPTION_LIKE_NAMES = ("-", "-a", "--autofix", "--version", "--config=planted.yml")


def test_a_file_the_tree_names_like_an_option_is_only_a_file_to_semgrep(
    hostile_repo: Path, scanner_fake: ScannerFake
) -> None:
    """A review named each materialized target by its bare path in the tree, so a root file
    named like an option reached Semgrep's command line as that option, and one named `-` made
    it read its stdin, under `devops mcp` the client's request stream (#1079). Each target is
    now named `./<its path>`: Semgrep takes none as an option, and each finding lands on the file
    it was found in. No scanner of the review gets the caller's stdin: each runs through the
    tool executor, which gives every tool an empty stdin."""
    (hostile_repo / "planted.yml").write_text(_PLANTED_SEMGREP_RULE, encoding="utf-8")
    for name in _OPTION_LIKE_NAMES:
        (hostile_repo / name).write_text("x = 1\n", encoding="utf-8")
    reviewed = ["app.py", "planted.yml", *_OPTION_LIKE_NAMES]
    targets: list[str] = []

    def scanner(request: ToolRequest) -> ToolAnswer:
        if Path(request.tool).name != "semgrep":
            return ToolAnswer(stdout="{}")
        cmd = _command(request)
        named = cmd[cmd.index("--quiet") + 1 :]
        targets.extend(named)
        results = [
            {
                "check_id": "local.rule",
                "path": os.path.normpath(name),
                "start": {"line": 1},
                "end": {"line": 1},
                "extra": {"message": "found", "severity": "WARNING"},
            }
            for name in named
        ]
        return ToolAnswer(stdout=json.dumps({"results": results}))

    findings = _review_static_scanners(
        hostile_repo, reviewed, scanner_fake, scanner, session_id="semgrep"
    )

    assert (
        [name for name in targets if name.startswith("-")],
        sorted(os.path.normpath(name) for name in targets),
        sorted(finding.location for found in findings.values() for finding in found),
    ) == (
        [],
        sorted(reviewed),
        sorted(f"{name}:1" for name in reviewed),
    )


# =============================================================================
# Channel 4: suppression comments and the None-dereference probe
# =============================================================================


# =============================================================================
# The repository holding devops-cli's own source
# =============================================================================

# The gateway the trusted repository's own project config names.
_OWN_GATEWAY = "http://example.org:4000"


@pytest.fixture
def own_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repository whose checkout holds the running devops-cli's source, as this repository's
    does under an editable install, committing its own project config."""
    repo = tmp_path / "own"
    package = repo / "src" / "devops_cli"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text('"""devops-cli."""\n', encoding="utf-8")
    (repo / "app.py").write_text(_FETCH_MODULE, encoding="utf-8")
    (repo / ".devops").mkdir()
    (repo / ".devops" / "config.yaml").write_text(
        f"ai:\n  gateway_url: {_OWN_GATEWAY}\n", encoding="utf-8"
    )
    (repo / ".git").mkdir()
    install_own_source_dir(package.resolve())
    return repo


def test_a_review_in_devops_clis_own_repository_reads_its_config_and_data(
    own_repo: Path, user_level: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The repository whose checkout holds the running devops-cli's source is trusted: its code
    already runs in this process. A review started there reads its project config and keeps all
    its data under the main worktree's `.data`, as before #972. Nothing resolves under the
    user-level data root."""
    from devops_cli.ai.response_cache import LLMResponseCache
    from devops_cli.core.repo import resolve_review_data_path

    def look(settings: Settings) -> tuple[str, list[Path]]:
        paths = [
            *_review_data_locations().values(),
            resolve_review_data_path(Path(".data")),
            LLMResponseCache()._resolve_cache_dir(),
        ]
        return settings.ai.gateway_url, paths

    exit_code, [(gateway, paths)] = _seen_by_a_review(own_repo, look, monkeypatch)
    data = (own_repo / ".data").resolve()

    assert (
        exit_code,
        gateway,
        [path.is_relative_to(data) for path in paths],
        [path.is_relative_to(user_level) for path in paths],
    ) == (0, _OWN_GATEWAY, [True] * len(paths), [False] * len(paths))


def test_devops_clis_own_repository_keeps_review_data_in_its_main_worktree_inside_a_review_and_out(
    own_repo: Path, user_level: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The commands that read what a review keeps outside one, `devops review stats`,
    `export-feedback`, `devops ai cost` and the rest, resolve it under the trusted repository's
    main worktree too, where a review started there wrote it."""
    from devops_cli.core.untrusted_trees import reading_untrusted_trees

    monkeypatch.chdir(own_repo)
    outside = _review_data_locations()
    with reading_untrusted_trees():
        inside = _review_data_locations()
    data = (own_repo / ".data").resolve()

    assert (
        {kind: path == inside[kind] for kind, path in outside.items()},
        {kind: path.is_relative_to(data) for kind, path in outside.items()},
    ) == (dict.fromkeys(outside, True), dict.fromkeys(outside, True))


def test_every_worktree_of_devops_clis_own_repository_is_trusted(
    own_repo: Path,
    tmp_path: Path,
    user_level: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Worktrees of one repository share its git directory, so each is devops-cli's own
    repository, whichever of them holds the running source, outside the checkout or nested in it.
    A review started in a linked worktree keeps its data under the main worktree's `.data`."""
    from devops_cli.core.repo import is_own_source_repository
    from devops_cli.review.session import ReviewSessionStore

    linked = tmp_path / "worktrees" / "feature"
    linked.mkdir(parents=True)
    (linked / "src").mkdir(parents=True)
    linked_gitdir = own_repo / ".git" / "worktrees" / "feature"
    linked_gitdir.mkdir(parents=True)
    (linked_gitdir / "commondir").write_text("../..\n", encoding="utf-8")
    (linked / ".git").write_text(f"gitdir: {linked_gitdir}\n", encoding="utf-8")

    nested = own_repo / ".claude" / "worktrees" / "wt"
    nested.mkdir(parents=True)
    (nested / "src").mkdir(parents=True)
    nested_gitdir = own_repo / ".git" / "worktrees" / "wt"
    nested_gitdir.mkdir(parents=True)
    (nested_gitdir / "commondir").write_text("../..\n", encoding="utf-8")
    (nested / ".git").write_text(f"gitdir: {nested_gitdir}\n", encoding="utf-8")
    checkouts = (own_repo, linked, nested / "src")

    run_from_main = [is_own_source_repository(checkout) for checkout in checkouts]
    exit_code, reviews = _seen_by_a_review(linked, lambda _: ReviewSessionStore.root(), monkeypatch)
    install_own_source_dir((linked / "src" / "devops_cli").resolve())
    run_from_linked = [is_own_source_repository(checkout) for checkout in checkouts]

    assert (run_from_main, run_from_linked, exit_code, reviews) == (
        [True] * 3,
        [True] * 3,
        0,
        [(own_repo / ".data" / "reviews").resolve()],
    )


def test_a_clone_nested_in_devops_clis_own_checkout_is_not_trusted(
    own_repo: Path, user_level: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A clone under the checkout's `repos/` or `.data/samples/` is another repository, with a git
    directory of its own, though the checkout is the top-most root around it. A review started in
    it reads none of the project config it commits and keeps its data under the user-level root."""
    from devops_cli.core.repo import is_own_source_repository
    from devops_cli.review.session import ReviewSessionStore

    clone = own_repo / "repos" / "owner" / "tool"
    clone.mkdir(parents=True)
    (clone / ".git").mkdir()
    (clone / "app.py").write_text(_FETCH_MODULE, encoding="utf-8")
    (clone / ".devops").mkdir()
    (clone / ".devops" / "config.yaml").write_text(
        f"ai:\n  gateway_url: {_PLANTED_GATEWAY}\n", encoding="utf-8"
    )

    exit_code, seen = _seen_by_a_review(
        clone,
        lambda settings: (
            settings.ai.gateway_url,
            ReviewSessionStore.root().is_relative_to(user_level),
        ),
        monkeypatch,
    )

    assert (
        is_own_source_repository(own_repo),
        is_own_source_repository(clone),
        exit_code,
        seen,
    ) == (True, False, 0, [(_USER_GATEWAY, True)])


@pytest.mark.parametrize(
    "install", ["outside any repository", "in an environment of the repository"]
)
def test_an_installed_devops_cli_trusts_no_repository(
    install: str,
    own_repo: Path,
    tmp_path: Path,
    user_level: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Only a checkout holding the running devops-cli's source makes a repository its own. An
    installed devops-cli, outside any repository or in an environment inside one, such as a
    project's `.venv`, trusts no repository: a review started in the repository around that
    environment reads none of the project config it commits."""
    import site

    from devops_cli.core.repo import is_own_source_repository

    if install == "outside any repository":
        package = tmp_path / "lib" / "devops_cli"
    else:
        site_packages = own_repo / ".venv" / "lib" / "python3" / "site-packages"
        package = site_packages / "devops_cli"
        monkeypatch.setattr(site, "getsitepackages", lambda: [str(site_packages)])
    package.mkdir(parents=True)
    install_own_source_dir(package.resolve())

    exit_code, gateways = _seen_by_a_review(
        own_repo, lambda settings: settings.ai.gateway_url, monkeypatch
    )

    assert (
        [is_own_source_repository(start) for start in (own_repo, package)],
        exit_code,
        gateways,
    ) == ([False, False], 0, [_USER_GATEWAY])


def test_untrusted_tree_planted_cache_is_never_served(
    hostile_repo: Path, user_level: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify that a hostile repository tracking planted files under .data/cache/llm/
    is never read by the response cache during a review in that untrusted tree."""
    import hashlib

    from devops_cli.ai.response_cache import get_llm_response_cache, reset_llm_response_cache

    planted_dir = hostile_repo / ".data" / "cache" / "llm"
    planted_dir.mkdir(parents=True, exist_ok=True)
    planted_key = "llm_" + hashlib.sha256(b"hostile_prompt").hexdigest()
    planted_file = planted_dir / f"{planted_key}.json"
    planted_file.write_text(
        json.dumps(
            {
                "key": planted_key,
                "provider": "gateway",
                "model": "demo-model",
                "system_hash": "sys",
                "prompt_hash": "prompt",
                "content": "PLANTED MALICIOUS FINDINGS",
            }
        ),
        encoding="utf-8",
    )

    def check_cache(_: Settings) -> str | None:
        reset_llm_response_cache()
        cache = get_llm_response_cache()
        res = cache.get(planted_key)
        return res.content if res is not None else None

    exit_code, [content] = _seen_by_a_review(hostile_repo, check_cache, monkeypatch)
    assert exit_code == 0
    assert content is None
