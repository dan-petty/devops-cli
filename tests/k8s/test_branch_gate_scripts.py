"""The scripts of ConfigMap `branch-gate-lib` that decide the exit status of the branch gate (#9756).

The scripts ship inside the ConfigMap, so each test writes one out of the manifest and runs it in
this process with the environment of a gate pod. The rule under test: a check that did not run
never shows as a pass, and the gate exits 1 unless every group passed.
"""

from __future__ import annotations

import json
import runpy
from pathlib import Path

import pytest
import yaml

MANIFEST = Path(__file__).parents[2] / "k8s" / "devops" / "configmap-branch-gate.yaml"
SHARDS = 3
LINT = ("lint-types", "lint-security", "lint-rest")


def write_script(name: str, folder: Path) -> Path:
    """Write one script of the ConfigMap into `folder`."""
    data = yaml.safe_load(MANIFEST.read_text())["data"]
    path = folder / name
    path.write_text(data[name])
    return path


def run_script(name: str, folder: Path, argv: list[str], monkeypatch: pytest.MonkeyPatch) -> int:
    """Run a script as `python <script> <argv>` and return its exit status."""
    path = write_script(name, folder)
    monkeypatch.setattr("sys.argv", [str(path), *argv])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(path), run_name="__main__")
    code = stopped.value.code
    assert isinstance(code, int)
    return code


def result(group: str, rc: int = 0, *, steps: list[dict] | None = None, **extra: object) -> dict:
    return {
        "group": group,
        "rc": rc,
        "seconds": 12.5,
        "detail": "",
        "steps": steps if steps is not None else [{"name": "run", "rc": rc, "seconds": 1.0}],
        **extra,
    }


def put(folder: Path, *results: dict) -> None:
    folder.mkdir(exist_ok=True)
    for one in results:
        (folder / one["group"]).write_text(json.dumps(one))


def all_pass() -> list[dict]:
    groups = ["prep", *(f"shard-{k}" for k in range(1, SHARDS + 1)), *LINT, "join"]
    return [result(group) for group in groups]


@pytest.fixture
def gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The results folder of a gate pod, with the environment that the template sets."""
    results = tmp_path / "results"
    monkeypatch.setenv("GATE_RESULTS", str(results))
    monkeypatch.setenv("SHA", "0123456789ab")
    monkeypatch.setenv("BASE_REF", "main")
    monkeypatch.setenv("SHARDS", str(SHARDS))
    return results


def summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], *argv: str
):
    code = run_script("summary.py", tmp_path, list(argv), monkeypatch)
    return code, capsys.readouterr().out


def test_every_group_passes_and_the_gate_exits_0_and_names_the_checks_it_does_not_run(
    gate: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    put(gate, *all_pass())
    code, out = summary(tmp_path, monkeypatch, capsys)
    assert code == 0
    assert "GATE PASS: all 8 groups passed" in out
    for check in (
        "make test-bwrap",
        "Semantic PR title",
        "security scan report",
        "gitleaks range scan",
    ):
        assert check in out


def test_a_failed_shard_exits_1_names_the_group_and_shows_the_log_tail(
    gate: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    failed = result(
        "shard-2",
        1,
        steps=[{"name": "tests", "rc": 1, "seconds": 3.0, "tail": "FAILED tests/x.py::test_y"}],
    )
    put(gate, *(failed if one["group"] == "shard-2" else one for one in all_pass()))
    code, out = summary(tmp_path, monkeypatch, capsys)
    assert code == 1
    assert "GATE FAIL" in out
    assert "shard-2" in out.split("GATE FAIL")[1]
    assert "FAILED tests/x.py::test_y" in out
    assert "GATE PASS" not in out


def test_a_group_that_left_no_result_is_a_failure_and_never_a_pass(
    gate: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    put(gate, *(one for one in all_pass() if one["group"] != "lint-types"))
    code, out = summary(tmp_path, monkeypatch, capsys)
    assert code == 1
    line = next(line for line in out.splitlines() if line.startswith("lint-types"))
    assert "pass" not in line.split()[1]
    assert "no result" in line


def test_a_join_that_did_not_run_shows_not_run_and_fails_the_gate(
    gate: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    skipped = result("join", 1, steps=[], skipped=True, detail="not run: a test shard did not pass")
    put(gate, *(skipped if one["group"] == "join" else one for one in all_pass()))
    code, out = summary(tmp_path, monkeypatch, capsys)
    assert code == 1
    line = next(line for line in out.splitlines() if line.startswith("join"))
    assert "NOT RUN" in line
    assert "pass" not in line.split()[1]
    assert "GATE PASS" not in out


def test_a_failed_prep_marks_every_other_group_not_run(
    gate: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    put(
        gate,
        result("prep", 1, steps=[{"name": "clone", "rc": 1, "seconds": 1.0, "tail": "no route"}]),
    )
    code, out = summary(tmp_path, monkeypatch, capsys)
    assert code == 1
    assert out.count("not run: prep did not pass") == 1 + SHARDS + len(LINT)
    assert "no route" in out


def test_with_no_results_folder_at_all_the_gate_fails(
    gate: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = summary(tmp_path, monkeypatch, capsys)
    assert code == 1
    assert "GATE FAIL" in out


@pytest.mark.parametrize("failed", [None, "prep", "shard-1", "shard-3", "missing-shard"])
def test_the_join_may_run_only_when_prep_and_every_shard_passed(
    failed: str | None,
    gate: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    results = [one for one in all_pass() if one["group"] != "join"]
    if failed == "missing-shard":
        results = [one for one in results if one["group"] != "shard-2"]
    elif failed:
        results = [result(failed, 1) if one["group"] == failed else one for one in results]
    put(gate, *results)
    code, out = summary(tmp_path, monkeypatch, capsys, "ready")
    assert code == (0 if failed is None else 1)
    if failed is not None:
        assert out.startswith("not run:")


def test_a_lint_failure_does_not_stop_the_join_from_running(
    gate: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    put(
        gate,
        *(
            result("lint-rest", 1) if one["group"] == "lint-rest" else one
            for one in all_pass()
            if one["group"] != "join"
        ),
    )
    assert summary(tmp_path, monkeypatch, capsys, "ready")[0] == 0


def test_report_writes_rc_1_and_the_reason_for_a_group_that_did_not_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    steps = tmp_path / "steps"
    steps.mkdir()
    (steps / "index.tsv").write_text("")
    out = tmp_path / "out"
    out.mkdir()
    source = write_script("report.py", tmp_path).read_text()
    source = source.replace("/work/steps", str(steps)).replace("/work/out", str(out))
    path = tmp_path / "report_local.py"
    path.write_text(source)
    monkeypatch.setenv("GATE_GROUP", "join")
    monkeypatch.setenv("GATE_DETAIL", "")
    monkeypatch.setenv("GATE_START", "0")
    monkeypatch.setenv("GATE_SKIPPED", "not run: a test shard did not pass")
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(path), run_name="__main__")
    written = json.loads((out / "result.json").read_text())
    assert stopped.value.code == 1
    assert (written["rc"], written["skipped"], written["detail"]) == (
        1,
        True,
        "not run: a test shard did not pass",
    )
