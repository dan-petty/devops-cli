"""Tests for the pytest `-m record` fixture recording route and sanitization (#5083)."""

from __future__ import annotations

import ast
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from tests.support.paths import FIXTURES, REPO_ROOT
from tests.support.scanner_recording import (
    deselect_by_marker,
    record_kube_linter_build_counts,
    record_kube_linter_data_folder_run,
    record_scanner_fixtures,
)


class _FakeHook:
    def __init__(self) -> None:
        self.deselected: list[Any] = []

    def pytest_deselected(self, items: list[Any]) -> None:
        self.deselected.extend(items)


class _FakeConfig:
    def __init__(self, markexpr: str) -> None:
        self._markexpr = markexpr
        self.hook = _FakeHook()

    def getoption(self, name: str, default: str = "") -> str:
        return self._markexpr if name == "-m" else default


class _FakeItem:
    def __init__(self, marked: bool) -> None:
        self._marked = marked

    def get_closest_marker(self, name: str) -> object | None:
        return object() if (self._marked and name == "record") else None


def test_record_marker_deselects_record_items_unless_explicitly_selected() -> None:
    """Default pytest runs drop `@pytest.mark.record` items; `-m record` keeps them."""
    record_item = _FakeItem(True)
    normal_item = _FakeItem(False)

    items = [record_item, normal_item]
    default_cfg: Any = _FakeConfig("")
    deselect: Any = deselect_by_marker
    deselect(default_cfg, items, "record")
    assert (items, default_cfg.hook.deselected) == ([normal_item], [record_item])

    selected_items = [record_item, normal_item]
    record_cfg: Any = _FakeConfig("record")
    deselect(record_cfg, selected_items, "record")
    assert (selected_items, record_cfg.hook.deselected) == ([record_item, normal_item], [])


def test_record_module_has_six_marked_tests_and_docstrings_name_pytest_record() -> None:
    """Record tests carry `record` + `live`, and recorders document `uv run pytest -m record`."""
    record_path = REPO_ROOT / "tests" / "security" / "test_scanner_record.py"
    tree = ast.parse(record_path.read_text(encoding="utf-8"))
    funcs = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
    assert len(funcs) == 6
    for func in funcs:
        marks = {
            dec.func.attr if isinstance(dec, ast.Call) else dec.attr
            for dec in func.decorator_list
            if isinstance(dec, (ast.Call, ast.Attribute))
            and (isinstance(dec, ast.Attribute) or isinstance(dec.func, ast.Attribute))
        }
        assert {"record", "live"}.issubset(marks)

    doc_modules = [
        REPO_ROOT / "tests" / "support" / "fakes" / "scanners.py",
        REPO_ROOT / "tests" / "support" / "docker_engine_recording.py",
        REPO_ROOT / "tests" / "support" / "valkey_recording.py",
        REPO_ROOT / "tests" / "support" / "git_recording.py",
        REPO_ROOT / "tests" / "support" / "scanner_recording.py",
        record_path,
    ]
    for path in doc_modules:
        text = path.read_text(encoding="utf-8")
        assert "python -c" not in text, path.name
        if path != record_path:
            assert "uv run pytest -m record" in text, path.name


def test_scanner_recorder_writes_three_fixture_files_with_stub_semgrep(tmp_path: Path) -> None:
    """`record_scanner_fixtures` runs an injected runner and writes sanitized outputs."""

    def _fake_which(tool: str) -> str | None:
        return f"/fake/bin/{tool}" if tool == "semgrep" else None

    def _fake_run(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if argv[1:] == ["--version"]:
            return subprocess.CompletedProcess(argv, 0, "1.99.0\n", "")
        cwd = str(kwargs.get("cwd", ""))
        return subprocess.CompletedProcess(
            argv,
            0,
            json.dumps({"version": "1.99.0", "results": [], "path": cwd}),
            "",
        )

    out_dir = tmp_path / "fixtures"
    written = record_scanner_fixtures(
        out_dir,
        tools=("semgrep",),
        tree_base=FIXTURES / "scanner_runs" / "trees",
        run_fn=_fake_run,
        which_fn=_fake_which,
    )

    clean_path = out_dir / "scanner_runs" / "recorded_runs.json"
    findings_path = out_dir / "scanner_runs" / "runs_with_findings.json"
    canary_path = out_dir / "review_canary" / "recorded_outputs.json"
    assert (clean_path.is_file(), findings_path.is_file(), canary_path.is_file()) == (
        True,
        True,
        True,
    )
    assert set(written) == {"clean", "findings", "canary"}

    clean = json.loads(clean_path.read_text(encoding="utf-8"))
    assert clean["semgrep"]["version"] == "1.99.0"
    assert "semgrep" in clean["semgrep"]["argv"][0]
    assert str(tmp_path) not in clean_path.read_text(encoding="utf-8")


def test_recorded_fixtures_sanitize_host_paths_and_hold_pluto_tree() -> None:
    """Committed `recorded_runs.json` uses `{tree}/` and `trees/pluto/k8s/deploy.yaml` exists."""
    clean_text = (FIXTURES / "scanner_runs" / "recorded_runs.json").read_text(encoding="utf-8")
    assert "scanner-recording" not in clean_text
    clean = json.loads(clean_text)
    bandit_out = json.loads(clean["bandit"]["stdout"])
    metric_keys = [k for k in bandit_out["metrics"] if k != "_totals"]
    assert metric_keys == ["{tree}/app.py"]

    findings = json.loads(
        (FIXTURES / "scanner_runs" / "runs_with_findings.json").read_text(encoding="utf-8")
    )
    assert findings["pluto"]["cwd"] == "{tree}/k8s"
    assert (FIXTURES / "scanner_runs" / "trees" / "pluto" / "k8s" / "deploy.yaml").is_file()


def test_kube_linter_data_folder_recorder_writes_the_transcript_of_a_stub_tool(
    tmp_path: Path,
) -> None:
    """`record_kube_linter_data_folder_run` runs an injected runner in the fixture folder, replaces
    that folder with `{fixture}` and writes the run with the ignore pattern of the folder (#9856)."""
    calls: list[tuple[list[str], str]] = []

    def _fake_which(tool: str, **kwargs: Any) -> str | None:
        return f"/fake/bin/{tool}"

    def _fake_run(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if argv[1:] == ["version"]:
            return subprocess.CompletedProcess(argv, 0, "0.8.3\n", "")
        calls.append((argv, str(kwargs.get("cwd", ""))))
        return subprocess.CompletedProcess(argv, 1, '{"Checks": [], "Reports": []}\n', "")

    out_dir = tmp_path / "fixtures"
    written = record_kube_linter_data_folder_run(out_dir, which_fn=_fake_which, run_fn=_fake_run)

    fixture = (out_dir / "kubelinter_data_ignore").resolve()
    pattern = f"{fixture}/root/.data/**"
    record = json.loads(written.read_text(encoding="utf-8"))
    assert (written, record["argv"], record["cwd"], record["version"]) == (
        out_dir / "scanner_runs" / "kubelinter_data_ignore_run.json",
        [
            "kube-linter",
            "lint",
            "{fixture}/root",
            "--format",
            "json",
            "--ignore-paths",
            "{fixture}/root/.data/**",
        ],
        "{fixture}/root",
        "0.8.3",
    )
    assert (calls, str(tmp_path) not in written.read_text(encoding="utf-8")) == (
        [
            (
                [
                    "/fake/bin/kube-linter",
                    "lint",
                    f"{fixture}/root",
                    "--format",
                    "json",
                    "--ignore-paths",
                    pattern,
                ],
                f"{fixture}/root",
            )
        ],
        True,
    )


def test_kube_linter_build_recorder_counts_the_kustomize_folders_of_a_stub_tool(
    tmp_path: Path,
) -> None:
    """`record_kube_linter_build_counts` runs an injected runner twice in a scratch tree, counts
    the `kustomize-*` folders that each run leaves in its private `TMPDIR`, and counts the reports
    of `base-app` (#9856)."""

    def _fake_which(tool: str, **kwargs: Any) -> str | None:
        return f"/fake/bin/{tool}"

    def _fake_run(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if argv[1:] == ["version"] or argv[0].endswith("git"):
            return subprocess.CompletedProcess(argv, 0, "0.8.3\n", "")
        built = "--ignore-paths" not in argv
        if built:
            (Path(kwargs["env"]["TMPDIR"]) / "kustomize-1").mkdir()
        names = ["root-app", "base-app"] if built else ["root-app"]
        reports = [{"Object": {"K8sObject": {"Name": name}}} for name in names]
        return subprocess.CompletedProcess(argv, 1, json.dumps({"Reports": reports}), "")

    out_dir = tmp_path / "fixtures"
    shutil.copytree(FIXTURES / "kubelinter_data_ignore", out_dir / "kubelinter_data_ignore")
    written = record_kube_linter_build_counts(out_dir, which_fn=_fake_which, run_fn=_fake_run)

    record = json.loads(written.read_text(encoding="utf-8"))
    assert {
        name: (run["kustomize_folders"], run["reports"], run["base_app_reports"])
        for name, run in record.items()
        if name != "version"
    } == {"with_ignore_paths": (0, 1, 0), "without_ignore_paths": (1, 2, 1)}
