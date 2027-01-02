"""Tests of the workflow that runs the agent safety check, and of the guide that gives it away."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

_WORKFLOW = Path(".github/workflows/agent-safety-check.yml")
_GUIDE = Path("docs/AGENT_SAFETY_CHECK.md")
_RENOVATE = Path(".github/renovate.json")
_TOKEN = "example-token"  # a value for the stand-in, not a credential

# Records its arguments and the token that `--env GH_TOKEN` gives the container.
_DOCKER = """#!/bin/bash
printf '%s\\n' "$@" > "$RECORD/arguments"
printf '%s' "$GH_TOKEN" > "$RECORD/token"
echo '# Agent access report'
echo 'a pull of the image' >&2
exit {status}
"""


def _step() -> dict[str, Any]:
    job = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))["jobs"]["report"]
    assert len(job["steps"]) == 1
    step = job["steps"][0]
    assert isinstance(step, dict)
    return step


def _run_step(folder: Path, *, status: int) -> subprocess.CompletedProcess[str]:
    """Run the script of the step in the default shell of a GitHub job, with a stand-in `docker`."""
    programs = folder / "bin"
    programs.mkdir()
    docker = programs / "docker"
    docker.write_text(_DOCKER.format(status=status), encoding="utf-8")
    docker.chmod(0o755)
    step = _step()
    return subprocess.run(
        ["bash", "-e", "-c", step["run"]],
        cwd=folder,
        env={
            "PATH": f"{programs}:{os.environ['PATH']}",
            "RECORD": str(folder),
            "GH_TOKEN": _TOKEN,
            "IMAGE": step["env"]["IMAGE"],
            "GITHUB_REPOSITORY": "example/web",
            "GITHUB_STEP_SUMMARY": str(folder / "summary.md"),
        },
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_guide_gives_the_file_that_runs_here() -> None:
    """A reader copies the file from the guide, and only the workflow of this repository runs. So a
    guide that differs gives other repositories a file that nothing tests."""
    blocks = re.findall(r"^```yaml\n(.*?)^```$", _GUIDE.read_text(encoding="utf-8"), re.M | re.S)

    assert blocks == [_WORKFLOW.read_text(encoding="utf-8")]


def test_the_check_can_only_read() -> None:
    """The guide tells a stranger that the check changes nothing and runs none of their files."""
    workflow = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))

    assert workflow["permissions"] == {}
    assert {name: job["permissions"] for name, job in workflow["jobs"].items()} == {
        "report": {"contents": "read"}
    }
    assert "uses" not in _step()
    # YAML 1.1 reads the key `on` as true. `pull_request_target` would give a fork more rights.
    assert set(workflow[True]) == {"workflow_dispatch", "pull_request"}


@pytest.mark.live("bash")
@pytest.mark.parametrize("status", [0, 1])
def test_the_report_goes_to_the_page_of_the_run_and_a_failure_fails_it(
    tmp_path: Path, status: int
) -> None:
    """`devops scan agents` exits 1 when it cannot read the repository, after it prints the reason.
    The page holds that reason, and the step fails."""
    done = _run_step(tmp_path, status=status)

    assert done.returncode == status, done.stderr
    assert (tmp_path / "summary.md").read_text(encoding="utf-8") == "# Agent access report\n"


@pytest.mark.live("bash")
def test_the_container_gets_the_token_by_name_and_nothing_of_the_runner(tmp_path: Path) -> None:
    """A token in the arguments shows in the process list. The container gets no folder, no
    capability and no more rights, and it names the repository that runs the workflow."""
    _run_step(tmp_path, status=0)

    assert (tmp_path / "token").read_text(encoding="utf-8") == _TOKEN
    assert (tmp_path / "arguments").read_text(encoding="utf-8").splitlines() == [
        *("run", "--rm", "--cap-drop", "ALL", "--security-opt", "no-new-privileges"),
        *("--env", "GH_TOKEN", _step()["env"]["IMAGE"], "scan", "agents", "example/web"),
    ]


def test_renovate_moves_the_image_in_the_workflow_and_in_the_guide() -> None:
    """With a pattern that misses one file, Renovate moves only the other one."""
    managers = [
        manager
        for manager in json.loads(_RENOVATE.read_text(encoding="utf-8"))["customManagers"]
        if "devops-cli/runner" in manager["matchStrings"][0]
    ]
    assert len(managers) == 1
    pattern = managers[0]["matchStrings"][0].replace("(?<", "(?P<")
    files = [entry.strip("/") for entry in managers[0]["managerFilePatterns"]]
    image = re.compile(r"(?P<depName>[^:]+):(?P<currentValue>v[^@]+)@(?P<currentDigest>.+)")
    expected = image.fullmatch(_step()["env"]["IMAGE"])
    assert expected is not None

    for path in (_WORKFLOW, _GUIDE):
        assert any(re.search(entry, path.as_posix()) for entry in files), path
        found = [m.groupdict() for m in re.finditer(pattern, path.read_text(encoding="utf-8"))]
        assert found == [expected.groupdict()], path
