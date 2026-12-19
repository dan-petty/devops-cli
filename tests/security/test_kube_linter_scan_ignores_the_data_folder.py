"""A kube-linter scan of a folder skips the `.data` folder of that folder (#9856)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devops_cli.security.kubelinter import run_kubelinter_scan
from tests.support.fakes.scanners import ScannerFake, ScannerRun
from tests.support.fakes.tool_executor import ToolAnswer
from tests.support.paths import FIXTURES

pytestmark = pytest.mark.live("git")

# The finding of each report of the recorded run over the fixture: one Deployment of the `app`
# folder, which kube-linter names by its path in this checkout.
_ROOT_APP_FINDING = "tests/fixtures/kubelinter_data_ignore/root/app/deploy.yaml:Deployment/root-app"


def test_the_scan_ignores_the_data_folder_of_its_target(
    scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """A folder target gives kube-linter the `**` pattern of its `.data` folder, and a file target
    gives no pattern, because kube-linter reads a named file alone (#9856)."""
    root = (tmp_path / "root").resolve()
    (root / ".data").mkdir(parents=True)
    (root / "app.yaml").write_text("apiVersion: v1\nkind: ConfigMap\n", encoding="utf-8")
    scanner_fake.script("kube-linter", ToolAnswer(stdout='{"Checks": [], "Reports": []}'))

    run_kubelinter_scan(root)
    run_kubelinter_scan(root / "app.yaml")

    assert [(run.argv, run.cwd) for run in scanner_fake.runs] == [
        (
            [
                "kube-linter",
                "lint",
                str(root),
                "--format",
                "json",
                "--ignore-paths",
                f"{root}/.data/**",
            ],
            str(root),
        ),
        (["kube-linter", "lint", str(root / "app.yaml"), "--format", "json"], str(root)),
    ]


def test_a_scan_of_the_fixture_reports_no_object_under_the_data_folder(
    scanner_fake: ScannerFake,
) -> None:
    """A scan of the fixture reports the object of its `app` folder only, and its command names
    the `**` pattern of the `.data` folder, so the recorded run holds no object under it (#9856)."""
    fixture = FIXTURES / "kubelinter_data_ignore"
    recorded = json.loads(
        (FIXTURES / "scanner_runs" / "kubelinter_data_ignore_run.json").read_text(encoding="utf-8")
    )
    scanner_fake.script(
        "kube-linter",
        ToolAnswer(
            exit_code=recorded["returncode"],
            stdout=recorded["stdout"].replace("{fixture}", str(fixture)),
            stderr=recorded["stderr"].replace("{fixture}", str(fixture)),
            version=recorded["version"],
        ),
    )

    outcome = run_kubelinter_scan(fixture / "root")

    assert (scanner_fake.runs, [finding.location for finding in outcome]) == (
        [
            ScannerRun(
                [
                    "kube-linter",
                    "lint",
                    str(fixture / "root"),
                    "--format",
                    "json",
                    "--ignore-paths",
                    f"{fixture}/root/.data/**",
                ],
                str(fixture / "root"),
            )
        ],
        [_ROOT_APP_FINDING] * 6,
    )


def test_a_scan_builds_no_kustomization_under_the_data_folder(
    scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """The command of a scan of a folder is the recorded command of the run that left no
    `kustomize-*` folder in its private `TMPDIR` and reported no `base-app` object of the `file://`
    remote base of a `.data` kustomization. The control run, the same command without the option,
    left one folder and reported that object, so the record sees the build (#9856)."""
    recorded = json.loads(
        (FIXTURES / "scanner_runs" / "kubelinter_data_ignore_builds.json").read_text(
            encoding="utf-8"
        )
    )
    root = (tmp_path / "root").resolve()
    (root / ".data").mkdir(parents=True)
    scanner_fake.script("kube-linter", ToolAnswer(stdout='{"Checks": [], "Reports": []}'))

    run_kubelinter_scan(root)

    command = [arg.replace(str(tmp_path), "{scratch}") for arg in scanner_fake.runs[0].argv]
    scan = {key: value for key, value in recorded.items() if key != "version"}
    assert {
        name: (run["argv"] == command, run["kustomize_folders"], run["base_app_reports"])
        for name, run in scan.items()
    } == {
        "with_ignore_paths": (True, 0, 0),
        "without_ignore_paths": (False, 1, 6),
    }
    assert recorded["without_ignore_paths"]["argv"] == command[:-2]
