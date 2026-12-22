"""The tools that a runner Job needs, and the check of each one on the runner image (#3072).

The runner Job runs the hooks of the repository, and its agent runs the commands that the documents
of the repository name. A tool that the Job lacks gives a different result there than in the
devcontainer or in CI: a check fails for a missing program, or a test that needs the program skips.
`RUNNER_TOOLS` lists every program that a Job needs, where it comes from, and the command that
proves it runs. `NOT_IN_RUNNER` names each program that a step of the Job does not count on, with
the reason: the image does not hold it, or no source of the gate runs it in a Job. So a person sees
that a decision was made.

**The image and the checkout.** The runner image holds the runtime of devops-cli and its `review`
extra, and no dev dependency. The agent of a Job runs the setup commands of its repository (#8040),
and the dev tools (`ToolSource.CHECKOUT`) come from what they build. The stage Job runs in the
runner image too (#6417): it starts only the `git`, `gh` and `openspec` of the image
(`ToolSource.DEVTOOLS`).

**The interpreter** (#7924). The runner image sets no `UV_PYTHON`, which wins over the files of a
checkout. uv picks an interpreter of the devtools image from the `.python-version` and the
`requires-python` of a checkout. The image forbids a Python download, so a command stops when no
interpreter of the image fits.

The smoke test of the runner image in `image.yml` and `release-image.yml` runs
`python -m devops_cli.roadmap.runner_tools` on the built image, which checks the tools of the
image. A test in `tests/roadmap/test_roadmap_runner_tools.py` fails when a program that a
`make` target, a hook of `.pre-commit-config.yaml`, a live-marked test or a required job of
`ci.yml` needs is in neither table. Another test fails when a module of `roadmap/steps` calls
`require_binary` with a program that is not a tool of the image (#8889): a Service step runs in the
runner image with no checkout setup, so the table must hold that program as an image tool.

The module holds no tool version (#5585). The runner image builds FROM the devtools image, which
names the source of each tool, and the `Dockerfile` pins that image by digest (#4361). `uv.lock`
gives the version of each dev dependency. A copy here would be a second pin for each update to
change. Only the project must print a version: the version of its installed distribution, so the
program on PATH is the one of the image venv.
"""

from __future__ import annotations

import importlib.metadata
import shutil
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from devops_cli.core.process import run_subprocess
from devops_cli.lang import MESSAGES
from devops_cli.output import print_error, print_success


class ToolSource(StrEnum):
    """Where a Job gets a tool: the base system, the devtools image, the checkout after its setup,
    or the project in the image venv."""

    BASE = "base"
    DEVTOOLS = "devtools"
    CHECKOUT = "checkout"
    PROJECT = "project"


@dataclass(frozen=True)
class RunnerTool:
    """One program of a Job. `check` is the command that proves it runs; with no `check` the
    program only has to be on PATH. `needed_by` says why the Job needs it: `hook:<id>`, `make:<target>`,
    `gate:<job>`, `test:<marker>` or `job`."""

    name: str
    source: ToolSource
    needed_by: tuple[str, ...]
    check: tuple[str, ...] = ()


def _checkout(name: str, *needed_by: str) -> RunnerTool:
    return RunnerTool(name, ToolSource.CHECKOUT, needed_by, (name, "--version"))


def _devtools(name: str, *needed_by: str, check: tuple[str, ...] = ()) -> RunnerTool:
    return RunnerTool(name, ToolSource.DEVTOOLS, needed_by, check or (name, "--version"))


def _base(name: str, *needed_by: str) -> RunnerTool:
    return RunnerTool(name, ToolSource.BASE, needed_by)


RUNNER_TOOLS: tuple[RunnerTool, ...] = (
    _devtools(
        "uv",
        "make:build",
        "hook:ast-grep-scan",
        "hook:ast-grep-test",
        "hook:ruff-check",
        "hook:ruff-format",
        "hook:mypy",
        "hook:deptry",
        "hook:uv-lock-check",
        "hook:uv-check",
        "hook:uv-audit",
        "hook:bandit-src",
        "hook:bandit-tests",
        "hook:zizmor",
        "hook:docs-check",
        "hook:devcontainer-validate",
        "hook:kube-linter",
    ),
    _devtools("python", "job"),
    _devtools("python3", "test:live"),
    RunnerTool(
        "devops",
        ToolSource.PROJECT,
        (
            "hook:docs-check",
            "hook:devcontainer-validate",
            "hook:kube-linter",
        ),
        ("devops", "--version"),
    ),
    _devtools("git", "job"),
    _devtools("gh", "job"),
    _devtools("ansible-runner", "job:infra-apply", "job:infra-drift", "job:infra-plan"),
    _devtools("node", "hook:openspec-validate", "hook:openspec-archived"),
    _devtools("openspec", "hook:openspec-validate", "hook:openspec-archived", "make:test-openspec"),
    _devtools("tofu", "gate:static"),
    _checkout("pytest", "make:test", "make:test-bwrap", "make:test-openspec", "make:test-browser"),
    _checkout("ruff", "hook:ruff-check", "hook:ruff-format"),
    _checkout("mypy", "hook:mypy"),
    _checkout("bandit", "hook:bandit-src", "hook:bandit-tests"),
    _checkout("deptry", "hook:deptry"),
    _checkout("ast-grep", "hook:ast-grep-scan"),
    _checkout("zizmor", "hook:zizmor"),
    # The programs of the docs and Pages steps, which run in the image with no checkout setup
    # (#8889).
    _devtools("rumdl", "hook:rumdl-check", "job:docs-audit"),
    _devtools("vale", "job:docs-audit"),
    _devtools("lychee", "job:pages-health"),
    _devtools("pre-commit", "make:lint", "job"),
    _devtools("kilo", "job:stage"),
    _devtools("curl", "test:live"),
    _devtools("jq", "test:live"),
    _devtools("promtool", "gate:test", "test:live"),
    _devtools("pint", "gate:static", "hook:pint", check=("pint", "version")),
    _devtools("sloth", "gate:static", "hook:sloth-render", check=("sloth", "version")),
    _devtools("actionlint", "gate:static", "hook:actionlint"),
    _devtools("shellcheck", "hook:actionlint"),
    _devtools("trivy", "gate:static"),
    _devtools(
        "kubectl",
        "gate:test",
        "test:live",
        "hook:kubeconform",
        check=("kubectl", "version", "--client"),
    ),
    _devtools("kube-linter", "gate:static", "hook:kube-linter", check=("kube-linter", "version")),
    _devtools("kubeconform", "gate:static", "hook:kubeconform", check=("kubeconform", "-v")),
    _devtools("osv-scanner", "gate:static", "hook:osv-scanner"),
    _devtools("npm", "job"),
    _devtools("ps", "test:live"),
    # The scanners of the review, which the direct executor runs in the pod of the Job (#3827).
    # Pluto has no `--version` flag: its `version` command prints the version.
    _devtools("gitleaks", "job", "gate:static", "hook:gitleaks"),
    _devtools("pluto", "job", check=("pluto", "version")),
    _devtools("golangci-lint", "job"),
    _devtools("semgrep", "job"),
    _base("nice", "hook:bandit-src", "hook:bandit-tests"),
    _base(
        "env",
        "hook:ast-grep-scan",
        "hook:ast-grep-test",
        "hook:mypy",
        "hook:deptry",
        "hook:uv-lock-check",
        "hook:uv-check",
        "hook:uv-audit",
        "hook:bandit-src",
        "hook:bandit-tests",
        "hook:docs-check",
        "hook:devcontainer-validate",
        "hook:kube-linter",
    ),
    _base("sh", "test:live", "hook:kubeconform"),
    _base(
        "timeout",
        "hook:branch-current",
        "hook:ruff-check",
        "hook:ruff-format",
        "hook:ast-grep-scan",
        "hook:deptry",
        "hook:uv-lock-check",
        "hook:actionlint",
        "hook:zizmor",
        "hook:argo-lint",
    ),
    _base("bash", "test:live"),
    _base("find", "test:live"),
    _base("sleep", "test:live"),
    # util-linux, an essential package of the Debian base: the stop tests start a grandchild in a
    # session of its own (#8401).
    _base("setsid", "test:live"),
    _base("echo", "test:live"),
    _base("pwd", "test:live"),
    _base("true", "test:live"),
    _base("false", "test:live"),
    _base("test", "test:live"),
    _base("mkdir", "test:live"),
)

# The tools of the image, which the smoke test checks on the built image.
IMAGE_TOOLS: Final[tuple[RunnerTool, ...]] = tuple(
    tool for tool in RUNNER_TOOLS if tool.source is not ToolSource.CHECKOUT
)

# Why a step of the Job does not count on a program. The key is the program. The devtools image
# holds most of these programs, but no source of the gate runs them in a Job. A test fails when a
# program that a source of the gate names is in neither table.
_NO_CLUSTER = (
    "No check, hook, test or job of the gate runs it. The Job has no cluster token, and its pod "
    "cannot run a container engine: it has no capability and a read-only root."
)
_SCANNER = (
    "A scanner of `devops scan report`. The Static Analysis job of `ci.yml` installs none of "
    "them, so the gate reports it as not run, and no step of a Job counts on it."
)
_NO_GATE_STEP = "No step of a required job of `ci.yml` runs it."
NOT_IN_RUNNER: dict[str, str] = {
    "copier": (
        "Only the live template onboard test runs it; no step of a required job of `ci.yml` runs it."
    ),
    "kustomize": _NO_CLUSTER,
    "helm": _NO_CLUSTER,
    "argo": _NO_CLUSTER,
    "argocd": _NO_CLUSTER,
    "cloudflared": _NO_CLUSTER,
    "kubectl-argo-rollouts": _NO_CLUSTER,
    "k9s": _NO_CLUSTER,
    "minikube": _NO_CLUSTER,
    "docker": (
        "The image holds no Docker engine and no `docker` program. A Job cannot run a container "
        "engine: its pod has no capability and a read-only root."
    ),
    "polaris": _SCANNER,
    "tflint": _SCANNER,
    "ansible-core": (
        "No gate row, hook or job starts Ansible. Only `devops infra` starts it, on a workstation."
    ),
    "gh-dash": _NO_GATE_STEP,
    "tuicr": _NO_GATE_STEP,
    "devcontainers-cli": _NO_GATE_STEP,
    "style-dictionary": (
        "Only the Design Tokens job runs it, to build the tokens of `design/`. A Job runs no "
        "design token build, so the pull request checks it."
    ),
    "bwrap": (
        "Only the `bwrap` row runs the tests marked `bwrap`, and it skips with the cause on a host "
        "that cannot make the sandbox."
    ),
    "google-chrome": (
        "Only the opt-in `browser` suite (`make test-browser`) runs it on a stock GitHub-hosted "
        "runner with Chrome: `tests/roadmap/project_review/test_review_page_browser.py`, "
        "`tests/design/test_report_layout.py`, `tests/design/test_hosted.py`, "
        "`tests/design/test_phosphor.py`, `tests/design/test_web_theme.py` and "
        "`tests/docs/test_vue_site_layout.py`. The devcontainer and runner Job pod have no "
        "browser, so the tests skip there (#8639, #7616)."
    ),
}


def tool_names() -> tuple[str, ...]:
    """The program of each tool of the table, in order."""
    return tuple(tool.name for tool in RUNNER_TOOLS)


def expected_text(tool: RunnerTool) -> str:
    """The version of the installed distribution that the output of the check of `tool` must hold:
    for the project. The empty string for every other tool, because the devtools image or
    `uv.lock` gives its version."""
    if tool.source is ToolSource.PROJECT:
        return importlib.metadata.version("devops-cli")
    return ""


def tool_failure(tool: RunnerTool) -> str | None:
    """Why `tool` fails its check, or None when it is on PATH, its version command exits 0, and the
    project prints its installed version."""
    texts = MESSAGES.roadmap
    if not tool.check:
        if shutil.which(tool.name) is None:
            return texts.runner_tool_missing.format(tool=tool.name)
        return None
    done = run_subprocess(list(tool.check))
    output = (done.stdout + done.stderr).strip()
    if done.returncode != 0:
        return texts.runner_tool_failed.format(
            tool=tool.name, command=" ".join(tool.check), status=done.returncode
        )
    wanted = expected_text(tool)
    if wanted and wanted not in output:
        return texts.runner_tool_other_version.format(tool=tool.name, wanted=wanted, output=output)
    return None


def failures(tools: Sequence[RunnerTool]) -> list[str]:
    """The failure of each tool of `tools` that fails its check, in the order of the table."""
    return [text for tool in tools if (text := tool_failure(tool)) is not None]


def main() -> int:
    """Check every tool of the image. Print each failure. Exit status 1 when any tool fails."""
    problems = failures(IMAGE_TOOLS)
    for problem in problems:
        print_error(problem, prefix=False)
    if problems:
        return 1
    ready = MESSAGES.roadmap.runner_tools_ready.format(count=len(IMAGE_TOOLS))
    print_success(ready, prefix=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
