"""Invariants for the shared `.github/actions/image-smoke` composite action (#1858)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

import yaml

from tests.support.paths import REPO_ROOT

IMAGE_SMOKE_ACTION: Final = ".github/actions/image-smoke"
ACTION_PATH: Final = REPO_ROOT / IMAGE_SMOKE_ACTION / "action.yml"
CI_WORKFLOW_PATH: Final = REPO_ROOT / ".github" / "workflows" / "ci.yml"
RELEASE_IMAGE_WORKFLOW_PATH: Final = REPO_ROOT / ".github" / "workflows" / "release-image.yml"
DOC_PATHS: Final[tuple[Path, ...]] = (
    REPO_ROOT / "RELEASE_CYCLE.md",
    REPO_ROOT / "docs" / "CLUSTER.md",
)
REQUIRED_TARGETS: Final[tuple[str, ...]] = ("service", "runner", "mcp-server", "uv-seed")


def _load_yaml(path: Path) -> dict[str, Any]:
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict), f"{path}: expected YAML mapping"
    return {str(key): value for key, value in loaded.items()}


def _job_uses(job: Mapping[str, Any], action_prefix: str) -> list[dict[str, Any]]:
    steps = job.get("steps", [])
    if not isinstance(steps, list):
        return []
    return [
        step
        for step in steps
        if isinstance(step, dict) and action_prefix in str(step.get("uses", ""))
    ]


def _inline_smoke_steps(job: Mapping[str, Any]) -> list[str]:
    steps = job.get("steps", [])
    if not isinstance(steps, list):
        return []
    return [
        str(step.get("name", "<unnamed>"))
        for step in steps
        if isinstance(step, dict) and "smoke.Dockerfile" in str(step.get("run", ""))
    ]


def _action_problems(action_doc: Mapping[str, Any] | None) -> list[str]:
    if not action_doc:
        return [f"missing composite action {IMAGE_SMOKE_ACTION}/action.yml"]
    runs = action_doc.get("runs", {})
    if not isinstance(runs, dict) or runs.get("using") != "composite":
        return [f"{IMAGE_SMOKE_ACTION}/action.yml must use composite runner"]
    run_text = "\n".join(
        str(step.get("run", "")) for step in runs.get("steps", []) if isinstance(step, dict)
    )
    return [
        f"{IMAGE_SMOKE_ACTION}/action.yml lacks case for target `{target}`"
        for target in REQUIRED_TARGETS
        if f"{target})" not in run_text
    ]


def _ci_caller_problems(ci_doc: Mapping[str, Any]) -> list[str]:
    problems: list[str] = []
    ci_jobs = ci_doc.get("jobs", {})
    for job_name, expected_targets in (
        ("service-image", ("service",)),
        ("mcp-server-image", ("mcp-server", "runner", "uv-seed")),
    ):
        job = ci_jobs.get(job_name, {})
        called_targets = {
            str(s.get("with", {}).get("target", "")) for s in _job_uses(job, IMAGE_SMOKE_ACTION)
        }
        missing = [t for t in expected_targets if t not in called_targets]
        if missing:
            problems.append(f"ci.yml:{job_name} does not call {IMAGE_SMOKE_ACTION} for {missing}")
        if inline := _inline_smoke_steps(job):
            problems.append(f"ci.yml:{job_name} still runs inline smoke.Dockerfile: {inline}")
        watched = {
            line.strip()
            for s in job.get("steps", [])
            if isinstance(s, dict)
            for line in str((s.get("env") or {}).get("IMAGE_CONTENT_PATHS", "")).splitlines()
            if line.strip()
        }
        if IMAGE_SMOKE_ACTION not in watched:
            problems.append(f"ci.yml:{job_name} IMAGE_CONTENT_PATHS omits {IMAGE_SMOKE_ACTION}")
    return problems


def _release_caller_problems(release_image_doc: Mapping[str, Any]) -> list[str]:
    problems: list[str] = []
    verify = release_image_doc.get("jobs", {}).get("verify", {})
    verify_steps = _job_uses(verify, IMAGE_SMOKE_ACTION)
    if not verify_steps:
        problems.append(f"release-image.yml:verify does not call {IMAGE_SMOKE_ACTION}")
    elif "needs.build.outputs.digest" not in str(
        verify_steps[0].get("with", {}).get("image-ref", "")
    ):
        problems.append(
            "release-image.yml:verify image-smoke step must pass pulled build digest reference"
        )
    if inline := _inline_smoke_steps(verify):
        problems.append(f"release-image.yml:verify still runs inline smoke.Dockerfile: {inline}")
    return problems


def _doc_problems(docs_texts: Sequence[tuple[str, str]]) -> list[str]:
    return [
        f"{doc_name} does not reference {IMAGE_SMOKE_ACTION}"
        for doc_name, text in docs_texts
        if IMAGE_SMOKE_ACTION not in text
    ]


def image_smoke_contract_problems(
    action_doc: Mapping[str, Any] | None,
    ci_doc: Mapping[str, Any],
    release_image_doc: Mapping[str, Any],
    docs_texts: Sequence[tuple[str, str]],
) -> list[str]:
    """Return contract violations across `image-smoke`, `ci.yml`, `release-image.yml`, and docs."""
    return [
        *_action_problems(action_doc),
        *_ci_caller_problems(ci_doc),
        *_release_caller_problems(release_image_doc),
        *_doc_problems(docs_texts),
    ]


def check_shared_image_smoke_action() -> None:
    """`ci.yml` and `release-image.yml` share `.github/actions/image-smoke` (#1858)."""
    action_doc = _load_yaml(ACTION_PATH) if ACTION_PATH.is_file() else None
    ci_doc = _load_yaml(CI_WORKFLOW_PATH)
    release_doc = _load_yaml(RELEASE_IMAGE_WORKFLOW_PATH)
    docs_texts = [
        (path.relative_to(REPO_ROOT).as_posix(), path.read_text(encoding="utf-8"))
        for path in DOC_PATHS
    ]
    problems = image_smoke_contract_problems(action_doc, ci_doc, release_doc, docs_texts)
    assert problems == [], "\n".join(problems)
