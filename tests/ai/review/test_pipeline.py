"""`[severity_caps]` in `.devops/review.toml` caps a scanner finding at admission (#1301).

The caps are read from the review.toml the review reads its path classes and suppressions from,
and a secret scanner's finding keeps its severity wherever it is: a secret pasted into a document
is still a secret. Any other scanner's finding is capped, even one whose words name a password or
a credential.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from devops_cli.ai.review.pipeline import (
    ReviewPipelineOrchestrator,
    admit_scanner_findings,
    wrap_static_findings,
)
from devops_cli.ai.review_schema import Finding, SavedFinding
from devops_cli.security.gitleaks import parse_gitleaks_json
from devops_cli.security.semgrep_registry import fetch_registry_ruleset
from devops_cli.security.trivy import parse_trivy_json
from tests.support.fakes.tool_executor import ToolAnswer

if TYPE_CHECKING:
    from tests.support.fakes.http import WebFake
    from tests.support.fakes.model import ModelFake
    from tests.support.fakes.scanners import ScannerFake

_REVIEW_TOML = """\
[paths]
test = ["tests/**"]
docs = ["docs/**"]

[severity_caps]
test = "LOW"
docs = "INFO"
"""

_FILES = {
    "tests/test_app.py": (
        "import subprocess\nsubprocess.call('ls', shell=True)\n"
        "password = 'hunter2'\nlogger.info('token %s', password)\n"
    ),
    "docs/notes.md": "token = 'not-a-real-token'\n",
    "docs/conf.py": "if x == x:\n    pass\n",
}


def _repository(root: Path) -> Path:
    """A project holding the review.toml above and the files the candidates cite; outside git,
    so the files are listed without running it."""
    (root / "pyproject.toml").write_text("[project]\nname = 'app'\n", encoding="utf-8")
    (root / ".devops").mkdir()
    (root / ".devops" / "review.toml").write_text(_REVIEW_TOML, encoding="utf-8")
    for name, text in _FILES.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def _candidates() -> list[SavedFinding]:
    """Bandit and Semgrep findings in a test, two of them about credentials, and Gitleaks and
    Trivy secrets and a Semgrep finding in documentation."""
    bandit = Finding(
        title="[B602] subprocess call with shell=True identified",
        location="tests/test_app.py:2",
        severity="HIGH",
    )
    hardcoded_password = Finding(
        title="[B105] Possible hardcoded password: 'hunter2'",
        location="tests/test_app.py:3",
        severity="MEDIUM",
    )
    credential_logged = Finding(
        title=(
            "[python.lang.security.audit.logging.logger-credential-leak."
            "python-logger-credential-disclosure] Detected a python logger call with a potential "
            "hardcoded secret being logged"
        ),
        location="tests/test_app.py:4",
        severity="HIGH",
    )
    gitleaks = parse_gitleaks_json(
        [
            {
                "RuleID": "slack-webhook-url",
                "Description": "Slack Webhook",
                "File": "docs/notes.md",
                "StartLine": 1,
            }
        ]
    )
    trivy = parse_trivy_json(
        {
            "Results": [
                {
                    "Target": "docs/notes.md",
                    "Secrets": [
                        {"RuleID": "github-pat", "Title": "GitHub PAT", "Severity": "CRITICAL"}
                    ],
                }
            ]
        }
    )
    semgrep = Finding(
        title="[python.lang.correctness.useless-eqeq.useless-eqeq] Useless comparison",
        location="docs/conf.py:1",
        severity="HIGH",
    )
    return [
        *wrap_static_findings([bandit, hardcoded_password], tool="bandit"),
        *wrap_static_findings([credential_logged], tool="semgrep"),
        *wrap_static_findings(gitleaks, tool="gitleaks"),
        *wrap_static_findings(trivy, tool="trivy"),
        *wrap_static_findings([semgrep], tool="semgrep"),
    ]


def test_review_toml_severity_caps_apply_at_admission_and_spare_secret_findings(
    tmp_path: Path,
) -> None:
    """A Bandit HIGH in `tests/` is admitted LOW and a Semgrep HIGH in `docs/` INFO, while a
    Gitleaks and a Trivy secret in `docs/` keep the severity their scanner gave. Bandit's B105
    and Semgrep's credential-disclosure rule in `tests/` are capped: their words make them
    `secret_exposure` findings, but no secret scanner reported them."""
    root = _repository(tmp_path)
    orchestrator = ReviewPipelineOrchestrator(session_id="s1301-caps", target_dir=root)
    candidates = _candidates()

    admitted, reported = admit_scanner_findings(
        candidates,
        session_id="s1301-caps",
        worktree_root=root,
        file_paths=sorted(_FILES),
        secret_scan_files=[],
        resolve_file_path=lambda p: root / p,
        coverage_gaps={},
        path_classes=orchestrator.path_classes,
        severity_caps=orchestrator.severity_caps,
    )

    assert (
        orchestrator.severity_caps,
        [f.category for f in candidates[1:3]],
        [(f.tool, f.path, f.severity) for f in admitted],
        [f.severity for f in reported],
    ) == (
        {"test": "LOW", "docs": "INFO"},
        ["secret_exposure", "secret_exposure"],
        [
            ("bandit", "tests/test_app.py", "LOW"),
            ("bandit", "tests/test_app.py", "LOW"),
            ("semgrep", "tests/test_app.py", "LOW"),
            ("gitleaks", "docs/notes.md", "HIGH"),
            ("trivy", "docs/notes.md", "CRITICAL"),
            ("semgrep", "docs/conf.py", "INFO"),
        ],
        ["LOW", "LOW", "LOW", "HIGH", "CRITICAL", "INFO"],
    )


def test_a_review_caps_the_scanner_findings_it_reports(
    tmp_path: Path, scanner_fake: ScannerFake
) -> None:
    """The orchestrator's scanner stage passes the caps it read to admission: Bandit's HIGH in a
    test is reported LOW."""
    root = _repository(tmp_path)
    bandit_report = {
        "results": [
            {
                "filename": str(root / "tests" / "test_app.py"),
                "line_number": 2,
                "test_id": "B602",
                "test_name": "subprocess_popen_with_shell_equals_true",
                "issue_text": "subprocess call with shell=True identified",
                "issue_severity": "HIGH",
                "issue_confidence": "HIGH",
            }
        ],
        "errors": [],
    }
    scanner_fake.script("bandit", ToolAnswer(stdout=json.dumps(bandit_report)))
    orchestrator = ReviewPipelineOrchestrator(
        session_id="s1301-stage", target_dir=root, tool_executor=scanner_fake
    )

    reported = orchestrator._run_static_scanners(["tests/test_app.py"])

    bandit = [f for f in reported["tests/test_app.py"] if f.title.startswith("[B602]")]
    assert [f.severity for f in bandit] == ["LOW"]


def test_fake_scanner_results_with_absolute_paths_come_out_repository_relative(
    tmp_path: Path,
    model_fake: ModelFake,
    scanner_fake: ScannerFake,
    web: WebFake,
) -> None:
    """Fake Semgrep and Bandit results with absolute paths come out as src/app.py:12 in
    findings.json and review.md, with no absolute path in the description. The report's group
    analysis asks the model edge's fake, not a model server."""
    from devops_cli.ai.review_schema import FileReviewPayload

    repo = tmp_path / "repo"
    src_dir = repo / "src"
    src_dir.mkdir(parents=True)
    app_file = src_dir / "app.py"
    app_lines = [f"# line {i}" for i in range(1, 12)] + [
        "subprocess.call('ls', shell=True)",
        "# line 13",
        "# line 14",
    ]
    app_file.write_text("\n".join(app_lines) + "\n", encoding="utf-8")
    (repo / "pyproject.toml").write_text("[project]\nname = 'demo'\n", encoding="utf-8")

    abs_app = str(app_file.resolve())
    scanner_fake.script(
        "bandit",
        ToolAnswer(
            stdout=json.dumps(
                {
                    "results": [
                        {
                            "filename": abs_app,
                            "line_number": 12,
                            "test_id": "B602",
                            "test_name": "subprocess_popen_with_shell_equals_true",
                            "issue_text": "subprocess call with shell=True identified",
                            "issue_severity": "HIGH",
                            "issue_confidence": "HIGH",
                        }
                    ],
                    "errors": [],
                }
            )
        ),
    )
    scanner_fake.script(
        "semgrep",
        ToolAnswer(
            stdout=json.dumps(
                {
                    "results": [
                        {
                            "check_id": "python.lang.subprocess",
                            "path": abs_app,
                            "start": {"line": 12},
                            "end": {"line": 12},
                            "extra": {"message": "Subprocess call", "severity": "ERROR"},
                        }
                    ],
                    "errors": [],
                }
            )
        ),
    )
    web.content(
        "https://semgrep.dev/c/p/default",
        b"rules:\n- id: example.lang.security.first.first\n  pattern: first(...)\n",
    )
    fetch_registry_ruleset("p/default")

    orchestrator = ReviewPipelineOrchestrator(
        session_id="s788", target_dir=repo, tool_executor=scanner_fake
    )
    reported = orchestrator._run_static_scanners(["src/app.py"])

    findings_for_file = reported.get("src/app.py", [])
    locations = [f.location for f in findings_for_file]
    descriptions = [f.description for f in findings_for_file]

    payloads = [
        FileReviewPayload(
            file_path="src/app.py",
            findings=findings_for_file,
            language="python",
            coverage=None,
        )
    ]
    orchestrator.generate_consolidated_report(payloads)
    orchestrator.session.publish()

    findings_json = (orchestrator.session.directory / "findings.json").read_text(encoding="utf-8")
    review_md = (orchestrator.session.directory / "review.md").read_text(encoding="utf-8")

    assert (
        locations,
        all(abs_app not in d for d in descriptions),
        "src/app.py:12" in findings_json,
        abs_app in findings_json,
        "src/app.py:12" in review_md,
        abs_app in review_md,
    ) == (
        ["src/app.py:12", "src/app.py:12"],
        True,
        True,
        False,
        True,
        False,
    )


def test_scanner_finding_citing_absent_kubernetes_object_is_rejected(tmp_path: Path) -> None:
    """A scanner finding citing a Kubernetes object not in manifests is rejected (#1352)."""
    manifest_dir = tmp_path / "k8s"
    manifest_dir.mkdir(parents=True)
    manifest_file = manifest_dir / "deploy.yaml"
    manifest_file.write_text(
        "apiVersion: apps/v1\n"
        "kind: Deployment\n"
        "metadata:\n"
        "  name: web-app\n"
        "  namespace: prod\n"
        "spec:\n"
        "  replicas: 1\n",
        encoding="utf-8",
    )

    finding_valid = Finding(
        title="[Kube-linter] Container has no resource limits",
        location="k8s/deploy.yaml:Deployment/prod/web-app",
        severity="MEDIUM",
    )
    finding_ghost = Finding(
        title="[Kube-linter] Container has no resource limits",
        location="k8s/deploy.yaml:Deployment/prod/ghost-app",
        severity="MEDIUM",
    )
    finding_empty_path_valid = Finding(
        title="[Pluto] Deprecated API",
        location=":Deployment/prod/web-app",
        severity="HIGH",
    )
    finding_empty_path_ghost = Finding(
        title="[Pluto] Deprecated API",
        location=":Deployment/prod/ghost-app",
        severity="HIGH",
    )

    candidates = [
        *wrap_static_findings([finding_valid, finding_ghost], tool="kube-linter"),
        *wrap_static_findings([finding_empty_path_valid, finding_empty_path_ghost], tool="pluto"),
    ]

    rejection_counts: dict[str, int] = {}
    admitted, reported = admit_scanner_findings(
        candidates,
        session_id="s1352-manifests",
        worktree_root=tmp_path,
        file_paths=["k8s/deploy.yaml"],
        secret_scan_files=[],
        resolve_file_path=lambda p: tmp_path / p,
        coverage_gaps={},
        rejection_counts=rejection_counts,
    )

    assert (
        [(f.path, f.logical_location) for f in admitted],
        [f.location for f in reported],
        rejection_counts.get("object-not-in-commit"),
    ) == (
        [("k8s/deploy.yaml", "Deployment/prod/web-app"), ("", "Deployment/prod/web-app")],
        ["k8s/deploy.yaml", ""],
        2,
    )


def test_admission_accepts_a_scanner_finding_at_a_path_with_a_space(tmp_path: Path) -> None:
    """A scanner finding at a path with a space is admitted, not rejected as absent (#8530)."""
    (tmp_path / "sub dir").mkdir()
    (tmp_path / "sub dir" / "b.py").write_text(
        "".join(f"# line {i}\n" for i in range(1, 22)), encoding="utf-8"
    )
    candidate = Finding(severity="LOW", location="sub dir/b.py:21", title="[B101] assert used")

    rejection_counts: dict[str, int] = {}
    admitted, _ = admit_scanner_findings(
        wrap_static_findings([candidate], tool="bandit"),
        session_id="s8530-space",
        worktree_root=tmp_path,
        file_paths=["sub dir/b.py"],
        secret_scan_files=[],
        resolve_file_path=lambda p: tmp_path / p,
        coverage_gaps={},
        rejection_counts=rejection_counts,
    )

    assert (
        rejection_counts.get("path-not-in-commit"),
        [(f.path, f.line) for f in admitted],
    ) == (None, [("sub dir/b.py", 21)])
