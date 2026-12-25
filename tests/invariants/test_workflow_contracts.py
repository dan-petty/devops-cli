"""Workflow contract tests verifying structural integrity, security guards, and expressions.

These tests enforce invariant rules for GitHub Actions workflows, ensuring permissions
remain minimal, triggers are guarded against unauthorized invocation, and shell injection
risks from inline expressions inside run blocks are eliminated.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

from devops_cli.config.constants import (
    CONST_OPENSPEC_CHANGE_FOLDER_RE,
)
from devops_cli.core.command_resolver import ArgvPlaceholder, ArgvToken, resolve_devops_argv
from tests.support.git_calls import git
from tests.support.markdown_examples import CodeSnippet, devops_commands

WORKFLOWS_DIR = Path(".github/workflows")
PUBLISH_PATH = WORKFLOWS_DIR / "publish.yml"
RELEASE_IMAGE_PATH = WORKFLOWS_DIR / "release-image.yml"


def _load_workflow(path: Path) -> dict[str, Any]:
    """Load and parse a GitHub Actions workflow YAML file."""
    assert path.is_file(), f"Workflow file not found: {path}"
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(content, dict), f"Workflow {path} does not parse as a mapping"
    return {"on" if k is True else str(k): v for k, v in content.items()}


def test_every_job_has_a_limit_and_each_step_limit_is_under_it() -> None:
    """With no `timeout-minutes`, a job runs for 360 minutes. A step limit that is not under the
    limit of its job never fires, because the job limit cancels the job first (#4677)."""
    problems = []
    for path in sorted(WORKFLOWS_DIR.glob("*.yml")):
        for job_id, job in _load_workflow(path)["jobs"].items():
            if "uses" in job:
                continue
            limit = job.get("timeout-minutes")
            if not isinstance(limit, int):
                problems.append(f"{path.name}:{job_id} has no timeout-minutes")
                continue
            problems.extend(
                f"{path.name}:{job_id}:{step.get('name')} step limit {step['timeout-minutes']}"
                f" is not under the job limit {limit}"
                for step in job.get("steps", [])
                if "timeout-minutes" in step and not step["timeout-minutes"] < limit
            )

    assert problems == []


def _extract_steps_with_action(
    workflow: dict[str, Any], action: str
) -> list[tuple[str, dict[str, Any]]]:
    """Extract (job_id, step) pairs where the step uses exactly this action, at any pin."""
    steps_found: list[tuple[str, dict[str, Any]]] = []
    for job_id, job in workflow.get("jobs", {}).items():
        if isinstance(job, dict):
            for step in job.get("steps", []):
                if isinstance(step, dict) and str(step.get("uses", "")).partition("@")[0] == action:
                    steps_found.append((str(job_id), step))
    return steps_found


def test_each_job_in_the_devtools_image_runs_the_pin_of_the_dev_container() -> None:
    """A branch that adds such a job keeps its old pin with no merge conflict when `main` moves the
    other pins, and its tools then differ from the tools of the dev container (#9839)."""
    pin = re.compile(r"ghcr\.io/dan-petty/devtools:\S+")
    expected = pin.findall(Path(".devcontainer/Dockerfile").read_text(encoding="utf-8"))
    pins = {
        path.name: found
        for path in sorted(WORKFLOWS_DIR.glob("*.yml"))
        if (found := set(pin.findall(path.read_text(encoding="utf-8"))))
    }

    assert len(expected) == 1
    assert "pr-checks.yml" in pins
    assert pins == {name: set(expected) for name in pins}


# Git ends a transfer that stays below 1000 bytes a second for 30 seconds. The longest usual checkout
# step took 20 s, and the hung ones took 110 s and more (#11615).
_STALLED_FETCH_ENV = {"GIT_HTTP_LOW_SPEED_LIMIT": "1000", "GIT_HTTP_LOW_SPEED_TIME": "30"}


def test_git_ends_a_stalled_checkout_in_each_pull_request_workflow() -> None:
    """`actions/checkout` tries a failed fetch again, and a fetch that hangs does not fail. Without
    the two variables, it hangs until GitHub cancels the job at its limit (#11615)."""
    checked = {
        path.name: workflow.get("env") or {}
        for path in sorted(WORKFLOWS_DIR.glob("*.yml"))
        if "pull_request" in (workflow := _load_workflow(path))["on"]
        and _extract_steps_with_action(workflow, "actions/checkout")
    }

    assert "ci.yml" in checked
    assert [
        name for name, env in checked.items() if not _STALLED_FETCH_ENV.items() <= env.items()
    ] == []


def test_no_step_of_a_pull_request_workflow_fetches_with_no_second_try() -> None:
    """The two variables end a slow `git fetch` of a step too, and only `actions/checkout` tries
    again. Its `fetch-depth: 0` gets each branch, so a step needs no fetch of its own (#11615)."""
    assert [
        f"{path.name}:{job_id}:{step.get('name')}"
        for path in sorted(WORKFLOWS_DIR.glob("*.yml"))
        if "pull_request" in (workflow := _load_workflow(path))["on"]
        for job_id, job in workflow["jobs"].items()
        for step in job.get("steps", [])
        if "git fetch" in step.get("run", "")
    ] == []


def _assert_attest_build_provenance_contract(workflow: dict[str, Any]) -> None:
    """Assert that each actions/attest step with a subject-digest specifies subject-name."""
    attest_steps = _extract_steps_with_action(workflow, "actions/attest")
    assert attest_steps, "Expected at least one actions/attest step in workflow"
    for job_id, step in attest_steps:
        with_args = step.get("with", {})
        assert isinstance(with_args, dict), f"Step 'with' must be a dict in job '{job_id}'"
        has_digest = "subject-digest" in with_args
        has_name = bool(with_args.get("subject-name"))
        assert not has_digest or has_name, (
            f"actions/attest in job '{job_id}' has subject-digest without subject-name"
        )


def test_release_workflow_attest_build_provenance_contract() -> None:
    """Validate that the release workflows specify subject-name for each attestation of a digest."""
    workflows = (_load_workflow(PUBLISH_PATH), _load_workflow(RELEASE_IMAGE_PATH))
    for workflow in workflows:
        _assert_attest_build_provenance_contract(workflow)


def test_release_workflow_attest_build_provenance_mutation() -> None:
    """Validate that omitting subject-name from actions/attest raises an AssertionError."""
    import copy

    workflow = _load_workflow(PUBLISH_PATH)
    mutated = copy.deepcopy(workflow)
    for _job_id, step in _extract_steps_with_action(mutated, "actions/attest"):
        step.get("with", {}).pop("subject-name", None)

    with pytest.raises(AssertionError, match="has subject-digest without subject-name"):
        _assert_attest_build_provenance_contract(mutated)


_PUBLISH_GUARD_TERMS = (
    "!cancelled()",
    "needs.guard.result == 'success'",
    "needs.guard.outputs.published != 'true'",
)


def _needs_list(job: dict[str, Any]) -> list[str]:
    needs = job.get("needs")
    if isinstance(needs, str):
        return [needs]
    if isinstance(needs, list):
        return [str(item) for item in needs]
    return []


def test_every_publish_image_and_assets_job_needs_guard() -> None:
    """Every job of `publish.yml` that builds or pushes an image, and `assets`, must need `guard`
    and carry the full guard condition so a run for a published version skips every build (#7933).
    """
    jobs = _load_workflow(PUBLISH_PATH)["jobs"]
    assert "guard" in jobs
    guarded_jobs = {
        job_id: job
        for job_id, job in jobs.items()
        if job_id != "guard"
        and (job_id == "assets" or job.get("permissions", {}).get("packages") == "write")
    }
    assert {"assets", "devcontainer-image", "devcontainer", "image"}.issubset(guarded_jobs)
    for job_id, job in guarded_jobs.items():
        assert "guard" in _needs_list(job), f"publish.yml:{job_id} must need guard"
        condition = " ".join(str(job.get("if", "")).split())
        match = re.fullmatch(r"\$\{\{\s*(.+?)\s*\}\}", condition)
        assert match is not None, f"publish.yml:{job_id} has non-expression condition: {condition}"
        terms = [part.strip() for part in match.group(1).split("&&")]
        missing = [term for term in _PUBLISH_GUARD_TERMS if term not in terms]
        assert missing == [], f"publish.yml:{job_id} missing guard condition terms: {missing}"


def _condition_terms(job: dict[str, Any]) -> list[str]:
    condition = " ".join(str(job.get("if", "")).split())
    match = re.fullmatch(r"\$\{\{\s*(.+?)\s*\}\}", condition)
    assert match is not None, f"non-expression condition: {condition}"
    return [part.strip() for part in match.group(1).split("&&")]


def _step_index(job: dict[str, Any], needle: str) -> int:
    """The index of the one step of `job` whose `run` script holds `needle`."""
    found = [i for i, step in enumerate(job["steps"]) if needle in str(step.get("run", ""))]
    assert len(found) == 1, f"expected one step that runs {needle!r}, found {len(found)}"
    return found[0]


def test_publication_waits_for_no_image_result() -> None:
    """The job `release` publishes the release after each image job ends, also after a failed
    one: a failed image job leaves no draft behind (#10831, #10857)."""
    jobs = _load_workflow(PUBLISH_PATH)["jobs"]
    assert _needs_list(jobs["assets"]) == ["guard"]
    assert jobs["assets"]["with"]["publish"] is False
    release = jobs["release"]
    assert set(_needs_list(release)) == {"guard", "assets", "image"}
    terms = _condition_terms(release)
    assert "needs.assets.result == 'success'" in terms
    assert not any("needs.image" in term for term in terms)


def test_one_job_moves_every_image_tag_and_then_publishes_the_release() -> None:
    """Renovate reads the release and each image tag on its own, so one job moves the image tags
    and then publishes the release, a few seconds apart (#10857)."""
    jobs = _load_workflow(PUBLISH_PATH)["jobs"]
    release = jobs["release"]
    tag = _step_index(release, 'imagetools create "${TAG_ARGS[@]}"')
    publish = _step_index(release, "--draft=false")
    assert tag < publish
    image_runs = list(_run_blocks(_load_workflow(RELEASE_IMAGE_PATH)))
    assert not any('imagetools create "${TAG_ARGS[@]}"' in run for run in image_runs)
    other_publish = [
        job_id
        for job_id, job in jobs.items()
        if job_id != "release" and any("--draft=false" in run for run in _run_blocks(job))
    ]
    assert other_publish == []


def test_the_digest_artifacts_keep_one_layout_for_any_count() -> None:
    """download-artifact puts a single matching artifact straight into `path`, and more than one
    into `path/<artifact name>/`. Each artifact holds an `<image>/` folder and the job merges them,
    so the tag step finds `<image>/digest` also when only one image passed (#10857)."""
    release = _load_workflow(PUBLISH_PATH)["jobs"]["release"]
    downloads = [s for s in release["steps"] if "actions/download-artifact" in str(s.get("uses"))]
    assert len(downloads) == 1
    assert downloads[0]["with"]["merge-multiple"] is True
    image_jobs = _load_workflow(RELEASE_IMAGE_PATH)["jobs"]
    uploads = [
        step
        for job in image_jobs.values()
        for step in job.get("steps", [])
        if "actions/upload-artifact" in str(step.get("uses"))
    ]
    assert len(uploads) == 1
    assert uploads[0]["with"]["overwrite"] is True
    _step_index(image_jobs["publish"], '"$RUNNER_TEMP/release-image/${IMAGE_NAME}"')


def test_review_link_waits_for_the_published_release() -> None:
    """`review-link` reads publishedAt, so it needs the job that publishes the release (#10857)."""
    review = _load_workflow(PUBLISH_PATH)["jobs"]["review-link"]
    assert _needs_list(review) == ["release"]
    assert "needs.release.result == 'success'" in _condition_terms(review)


def test_publish_deletes_no_release() -> None:
    """With no draft left behind, `publish.yml` needs no code that deletes a release (#10831)."""
    jobs = _load_workflow(PUBLISH_PATH)["jobs"]
    assert not any("-X DELETE" in run for run in _run_blocks(jobs))
    assert jobs["guard"]["permissions"] == {"contents": "read"}


# ── Every `devops` command the automation runs (#861) ─────────────────────────

GITHUB_DIR = Path(".github")
PRE_COMMIT_PATH = Path(".pre-commit-config.yaml")


def _automation_files() -> list[Path]:
    """Every workflow and composite action."""
    return sorted([*WORKFLOWS_DIR.glob("*.y*ml"), *(GITHUB_DIR / "actions").glob("*/action.y*ml")])


def _run_blocks(node: Any) -> Iterator[str]:
    """Every `run:` script under `node`: workflow job steps and composite action steps alike."""
    if isinstance(node, dict):
        if isinstance(node.get("run"), str):
            yield node["run"]
        for value in node.values():
            yield from _run_blocks(value)
    elif isinstance(node, list):
        for value in node:
            yield from _run_blocks(value)


def _extract_devops_commands(document: Any) -> list[list[ArgvToken]]:
    """The words after `devops` in each command the document's `run:` scripts run, read as a
    shell reads them: a variable or command substitution is a placeholder."""
    return [
        tokens
        for script in _run_blocks(document)
        for _, tokens in devops_commands(CodeSnippet(1, script, fenced=True))
    ]


def _pre_commit_commands() -> list[list[ArgvToken]]:
    """Each pre-commit hook's `devops` command: its entry, its `args`, then the staged files
    pre-commit passes unless `pass_filenames` is false."""
    config = yaml.safe_load(PRE_COMMIT_PATH.read_text(encoding="utf-8"))
    hooks = [hook for repo in config["repos"] for hook in repo.get("hooks", [])]
    return [
        [
            *tokens,
            *hook.get("args", []),
            *(
                [ArgvPlaceholder(expression="staged files")]
                if hook.get("pass_filenames", True)
                else []
            ),
        ]
        for hook in hooks
        for _, tokens in devops_commands(CodeSnippet(1, str(hook.get("entry", "")), fenced=True))
    ]


def test_every_devops_command_the_workflows_actions_and_hooks_run_resolves() -> None:
    """A renamed or removed command or option breaks the workflow that runs it only when that
    workflow next runs; this finds it against the command tree first."""
    workflow_commands = [
        tokens
        for path in _automation_files()
        for tokens in _extract_devops_commands(_load_workflow(path))
    ]
    hook_commands = _pre_commit_commands()
    unresolved = [
        (" ".join(map(str, tokens)), finding.describe())
        for tokens in [*workflow_commands, *hook_commands]
        if (finding := resolve_devops_argv(tokens)) is not None
    ]
    assert (bool(workflow_commands), bool(hook_commands), unresolved) == (True, True, [])


def _pre_push_hooks() -> list[dict[str, Any]]:
    """The hooks of the `pre-push` stage of `.pre-commit-config.yaml`, in file order."""
    config = yaml.safe_load(PRE_COMMIT_PATH.read_text(encoding="utf-8"))
    default_stages = config.get("default_stages", ["pre-commit"])
    return [
        hook
        for repo in config["repos"]
        for hook in repo.get("hooks", [])
        if "pre-push" in hook.get("stages", default_stages)
    ]


def _argv(hook: dict[str, Any]) -> list[str]:
    return [*shlex.split(str(hook.get("entry", ""))), *map(str, hook.get("args", []))]


# The default limit of the shell tool of an agent, which runs `git push` and so the pre-push
# hooks, and the time that a push takes outside the hook limits: the start of pre-commit, the
# transfer to GitHub, and the stop of the hooks after their limits, each
# at most SIGINT, SIGTERM and the reap with 3 s each. An inner limit ends before the limit around
# it (#4775).
AGENT_SHELL_LIMIT_SECONDS = 120
PUSH_OUTSIDE_HOOKS_SECONDS = 25
TIMEOUT_LIMIT = re.compile(r"\btimeout (\d+) ")


def _pre_push_overrun(hooks: list[dict[str, Any]]) -> list[str]:
    """The id of each hook that runs with no coreutils `timeout` limit, and the total time when
    the limits and the rest of the push do not end before the agent shell limit."""
    limits = {
        hook["id"]: [int(seconds) for seconds in TIMEOUT_LIMIT.findall(shlex.join(_argv(hook)))]
        for hook in hooks
    }
    total = sum(map(sum, limits.values())) + PUSH_OUTSIDE_HOOKS_SECONDS
    unbounded = [hook_id for hook_id, found in limits.items() if not found]
    return unbounded + ([f"{total} s"] if total >= AGENT_SHELL_LIMIT_SECONDS else [])


def test_the_pre_push_hooks_end_before_the_agent_shell_limit() -> None:
    """Each pre-push hook runs under coreutils `timeout`, and the limits and the rest of the push
    add up to less than the 120 s default limit of the agent shell. So a hook at its limit fails
    with its name, and pre-commit stops its hooks, before the shell ends the push (#4775)."""
    assert _pre_push_overrun(_pre_push_hooks()) == []


def test_a_pre_push_sum_past_the_shell_limit_or_a_hook_with_no_limit_is_refused() -> None:
    """The negative control: a total of 121 s and a hook with no limit are refused, and a total
    of 119 s passes."""

    def hooks(*entries: str) -> list[dict[str, Any]]:
        return [{"id": f"h{index}", "entry": entry} for index, entry in enumerate(entries)]

    hook_seconds = 121 - PUSH_OUTSIDE_HOOKS_SECONDS
    assert (
        _pre_push_overrun(hooks(f"timeout {hook_seconds - 6} sh -c true", "timeout 6 true")),
        _pre_push_overrun(hooks(f"timeout {hook_seconds - 2} true")),
        _pre_push_overrun(hooks("timeout 20 true", "uv run pre-commit run --all-files")),
    ) == (["121 s"], [], ["h1"])


def test_a_misspelled_command_in_a_workflow_is_reported() -> None:
    """The negative control: extraction and resolution together report a command that does not
    exist, inside a command substitution and a compound line."""
    workflow = {
        "jobs": {
            "job": {
                "steps": [
                    {"run": 'OUT=$(uv run devops gh milestones clsoe "$NAME") || true'},
                    {"run": 'uv run devops gh milestones status \\\n  "$NAME"'},
                ]
            }
        }
    }
    found = [resolve_devops_argv(tokens) for tokens in _extract_devops_commands(workflow)]
    assert [None if f is None else f.token for f in found] == ["clsoe", None]


def test_no_run_block_interpolates_an_actions_expression() -> None:
    """Actions pastes a `${{ }}` expression into the script before the shell parses it, so a
    value holding `$(...)` runs; each value reaches `run:` through the step's `env:` (#861)."""
    interpolating = [
        str(path)
        for path in _automation_files()
        for script in _run_blocks(_load_workflow(path))
        if "${{" in script
    ]
    assert interpolating == []


def _uses(node: Any) -> Iterator[str]:
    """Every `uses:` reference under `node`: steps, composite action steps and reusable workflows."""
    if isinstance(node, dict):
        if isinstance(node.get("uses"), str):
            yield node["uses"]
        for value in node.values():
            yield from _uses(value)
    elif isinstance(node, list):
        for value in node:
            yield from _uses(value)


_LOCAL_WORKFLOW_PREFIXES = ("./", "$/")


def test_every_remote_action_is_pinned_to_a_commit_sha() -> None:
    """A tag or branch can be moved to other code; a 40-character commit SHA cannot. Local
    `./` actions and self-repository `$/` reusable workflows are this repository's own.
    `docker://` images are pinned by digest (#1119, #9930)."""
    unpinned = [
        f"{path}: {ref}"
        for path in _automation_files()
        for ref in _uses(_load_workflow(path))
        if not ref.startswith(_LOCAL_WORKFLOW_PREFIXES)
        and not re.fullmatch(r"[^@\s]+@[0-9a-f]{40}", ref)
        and not (ref.startswith("docker://") and re.search(r"@sha256:[0-9a-f]{64}", ref))
    ]
    assert unpinned == []


def test_every_checkout_states_its_credentials_and_only_a_pushing_job_keeps_them() -> None:
    """actions/checkout leaves the job's token in `.git/config` unless told not to, where any later
    step, or an uploaded artifact, can read it (zizmor's artipacked). Only a job that runs
    `git push` keeps it."""
    checkouts = []
    for path in sorted(WORKFLOWS_DIR.glob("*.y*ml")):
        for job_id, job in _load_workflow(path).get("jobs", {}).items():
            steps = job.get("steps", [])
            pushes = any(re.search(r"\bgit\s+push\b", str(s.get("run", ""))) for s in steps)
            checkouts += [
                (f"{path.name}:{job_id}", step.get("with", {}).get("persist-credentials"), pushes)
                for step in steps
                if str(step.get("uses", "")).startswith("actions/checkout@")
            ]
    assert [(where, kept) for where, kept, pushes in checkouts if kept is not pushes] == []


def _required_check_skip_problems(
    ci_workflow: dict[str, Any], pr_checks_workflow: dict[str, Any]
) -> list[str]:
    """Return problems when any required check job can skip on a `pull_request` event."""
    required = {
        "Static Analysis": ci_workflow,
        "OpenSpec": ci_workflow,
        "Tests & Coverage": ci_workflow,
        "Semantic PR title": pr_checks_workflow,
    }
    safe_conditions = {
        None,
        "${{ !cancelled() }}",
    }
    problems: list[str] = []
    for check_name, workflow in required.items():
        on_pr = workflow.get("on", {}).get("pull_request")
        branches = on_pr.get("branches", []) if isinstance(on_pr, dict) else []
        if "main" not in branches:
            problems.append(f"{check_name} does not trigger on pull_request for main")
            continue
        matching = [
            (job_id, job)
            for job_id, job in workflow.get("jobs", {}).items()
            if isinstance(job, dict) and job.get("name") == check_name
        ]
        if not matching:
            problems.append(f"{check_name} job is missing")
            continue
        for job_id, job in matching:
            cond = job.get("if")
            if cond not in safe_conditions:
                problems.append(f"{check_name} ({job_id}) has pull_request skip risk: {cond!r}")
    return problems


def test_required_pull_request_checks_never_skip() -> None:
    """`Static Analysis`, `OpenSpec`, `Tests & Coverage`, and `Semantic PR title` never skip on pull_request."""
    ci_wf = _load_workflow(WORKFLOWS_DIR / "ci.yml")
    pr_wf = _load_workflow(WORKFLOWS_DIR / "pr-checks.yml")
    assert _required_check_skip_problems(ci_wf, pr_wf) == []

    import copy

    mutated = copy.deepcopy(ci_wf)
    mutated["jobs"]["test"]["if"] = "!startsWith(github.head_ref, 'release-please--')"
    assert _required_check_skip_problems(mutated, pr_wf) == [
        "Tests & Coverage (test) has pull_request skip risk: "
        "\"!startsWith(github.head_ref, 'release-please--')\""
    ]


# ── The UI bundle check of a required check (#11039) ──────────────────────────

BUNDLE_INSTALL = "npm ci --ignore-scripts"
BUNDLE_CHECK = "make web-ui-check"


def _bundle_check_problems(pr_checks_workflow: dict[str, Any]) -> list[str]:
    """Return problems when the job of the required check `Semantic PR title` does not check the
    packaged UI bundle on each pull request with the packages of the lock file."""
    problems: list[str] = []
    on_pr = pr_checks_workflow["on"]["pull_request"]
    problems.extend(
        f"the trigger has a `{key}` filter, so the check can be absent"
        for key in ("paths", "paths-ignore")
        if key in on_pr
    )
    job = pr_checks_workflow["jobs"]["semantic-title"]
    if job.get("name") != "Semantic PR title":
        problems.append("the job `semantic-title` does not make the check `Semantic PR title`")
    runs = [str(step.get("run", "")) for step in job["steps"]]
    installs = [i for i, run in enumerate(runs) if run.strip() == BUNDLE_INSTALL]
    checks = [i for i, run in enumerate(runs) if run.strip() == BUNDLE_CHECK]
    if len(checks) != 1:
        return [*problems, f"expected one step that runs `{BUNDLE_CHECK}`, found {len(checks)}"]
    if not installs or installs[0] > checks[0]:
        problems.append(f"no step runs `{BUNDLE_INSTALL}` before `{BUNDLE_CHECK}`")
    step = job["steps"][checks[0]]
    problems.extend(
        f"the bundle step has `{key}`, so a stale bundle can pass"
        for key in ("if", "continue-on-error")
        if key in step
    )
    return problems


def test_the_required_title_job_checks_the_ui_bundle_on_each_pull_request() -> None:
    """Renovate merges when the required checks pass, so the bundle check is a step of a required
    check, after the install of the lock file packages, with no condition. No second workflow
    holds the rule (#11039)."""
    workflow = _load_workflow(WORKFLOWS_DIR / "pr-checks.yml")
    assert _bundle_check_problems(workflow) == []
    assert not (WORKFLOWS_DIR / "web-ui-bundle.yml").exists()


@pytest.mark.parametrize(
    ("mutation", "problem"),
    [
        ("no_install", f"no step runs `{BUNDLE_INSTALL}` before `{BUNDLE_CHECK}`"),
        ("no_check", f"expected one step that runs `{BUNDLE_CHECK}`, found 0"),
        ("swallowed", f"expected one step that runs `{BUNDLE_CHECK}`, found 0"),
        ("condition", "the bundle step has `if`, so a stale bundle can pass"),
        ("soft_fail", "the bundle step has `continue-on-error`, so a stale bundle can pass"),
        ("paths", "the trigger has a `paths` filter, so the check can be absent"),
    ],
)
def test_a_bundle_step_that_can_pass_a_stale_bundle_is_reported(
    mutation: str, problem: str
) -> None:
    """Each way to lose the rule gives its problem: no install of the lock file packages, no check,
    a shell form that hides the exit code, a condition, a soft failure or a path filter."""
    workflow = _load_workflow(WORKFLOWS_DIR / "pr-checks.yml")
    steps = workflow["jobs"]["semantic-title"]["steps"]
    check = next(step for step in steps if step.get("run") == BUNDLE_CHECK)
    if mutation == "no_install":
        steps[:] = [step for step in steps if str(step.get("run", "")).strip() != BUNDLE_INSTALL]
    elif mutation == "no_check":
        steps.remove(check)
    elif mutation == "swallowed":
        check["run"] = f"{BUNDLE_CHECK} || true"
    elif mutation == "condition":
        check["if"] = "hashFiles('web/**') != ''"
    elif mutation == "soft_fail":
        check["continue-on-error"] = True
    else:
        workflow["on"]["pull_request"]["paths"] = ["web/**"]
    assert _bundle_check_problems(workflow) == [problem]


# ── The file check of the release pull request (#11144) ───────────────────────


@pytest.mark.live("bash")
@pytest.mark.parametrize("gh_exit", [0, 1])
def test_the_release_file_step_gives_the_compare_files_to_the_check_or_fails(
    tmp_path: Path, gh_exit: int
) -> None:
    """The step of `Tests on Main` runs in the default shell of a GitHub job, with programs in
    place of `gh` and `uv` that record their arguments. It gives the output of `gh api` to
    `release_files`. When `gh api` fails, the step fails and does not start the check, also when
    `gh` wrote a list before it failed (#11144)."""
    job = _load_workflow(WORKFLOWS_DIR / "ci.yml")["jobs"]["main-tests"]
    step = job["steps"][_step_index(job, "devops_cli.release.release_files")]
    programs = tmp_path / "bin"
    programs.mkdir()
    for name, last_line in (("gh", f"echo '[]'; exit {gh_exit}"), ("uv", "exit 0")):
        program = programs / name
        program.write_text(
            f'#!/bin/bash\nprintf "%s\\n" "$@" > "$RUNNER_TEMP/{name}-arguments"\n{last_line}\n',
            encoding="utf-8",
        )
        program.chmod(0o755)
    event = {
        "GH_TOKEN": "example",
        "REPOSITORY": "example/project",
        "PULL": "41",
        "BASE_REF": "main",
        "HEAD_SHA": "a" * 40,
    }
    assert set(step["env"]) == set(event)

    done = subprocess.run(
        ["bash", "-e", "-c", step["run"]],
        cwd=tmp_path,
        env={"PATH": f"{programs}:{os.environ['PATH']}", "RUNNER_TEMP": str(tmp_path), **event},
        capture_output=True,
        text=True,
        check=False,
    )

    assert (done.returncode == 0) is (gh_exit == 0), done.stdout + done.stderr
    assert (tmp_path / "gh-arguments").read_text(encoding="utf-8").splitlines() == [
        "api",
        f"repos/example/project/compare/main...{'a' * 40}",
        "--jq",
        ".files",
    ]
    check = tmp_path / "uv-arguments"
    assert check.exists() is (gh_exit == 0)
    if gh_exit == 0:
        arguments = check.read_text(encoding="utf-8").splitlines()
        listed = Path(arguments[arguments.index("--files") + 1])
        assert listed.read_text(encoding="utf-8") == "[]\n"
        assert arguments[arguments.index("--pull") + 1] == "41"


# ── The check of the committed design token outputs (#11036) ──────────────────

_TOKEN_OUTPUT_FOLDERS = ("docs/assets/css", "src/devops_cli/design")


@pytest.mark.live("git", "sh")
@pytest.mark.parametrize("folder", _TOKEN_OUTPUT_FOLDERS)
@pytest.mark.parametrize(
    ("build", "exit_code"), [("equal", 0), ("changed", 1), ("new", 1), ("removed", 1)]
)
def test_the_token_output_step_fails_on_each_difference_from_the_build(
    tmp_path: Path, folder: str, build: str, exit_code: int
) -> None:
    """The step of `design-tokens.yml` runs in a repository whose index holds one output in each
    folder. It passes only when the build leaves each output as git holds it, and it names the
    file that the build changes, adds or removes (#11036)."""
    steps = _load_workflow(WORKFLOWS_DIR / "design-tokens.yml")["jobs"]["design-tokens"]["steps"]
    step = next(s for s in steps if s.get("name") == "Check the Committed Token Outputs")
    for held in _TOKEN_OUTPUT_FOLDERS:
        (tmp_path / held).mkdir(parents=True)
        (tmp_path / held / "tokens-base.css").write_text(":root {}\n", encoding="utf-8")
    git(tmp_path, "init", "--quiet")
    git(tmp_path, "add", "--all")

    output = tmp_path / folder / ("tokens-new.css" if build == "new" else "tokens-base.css")
    if build == "removed":
        output.unlink()
    elif build != "equal":
        output.write_text(":root { --a: 1; }\n", encoding="utf-8")

    done = subprocess.run(
        ["sh", "-e", "-c", step["run"]],
        cwd=tmp_path,
        env={**os.environ, "GITHUB_WORKSPACE": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
    )

    assert done.returncode == exit_code, done.stdout + done.stderr
    assert (f"{folder}/{output.name}" in done.stdout) is (build != "equal")


@pytest.mark.live("sh")
def test_the_token_build_first_deletes_each_output_and_no_other_file(tmp_path: Path) -> None:
    """The first line of the target `design-tokens` runs over an empty copy of each file of the
    two folders. One more output has no source. The line deletes that output and each file that
    a config or a `cat` line writes. It keeps each hand-written file (#11055)."""
    recipe = Path("Makefile").read_text(encoding="utf-8").split("\ndesign-tokens:\n")[1]
    lines = recipe.split("\n\n")[0].splitlines()
    configs = [json.loads(p.read_text(encoding="utf-8")) for p in Path("design/sd").rglob("*.json")]
    outputs = {line.split(" > ")[1] for line in lines if " > " in line} | {
        platform["buildPath"] + file["destination"]
        for config in configs
        for platform in config["platforms"].values()
        for file in platform["files"]
    }
    stale = "src/devops_cli/design/tokens-stale.css"
    held = {str(p) for f in _TOKEN_OUTPUT_FOLDERS for p in Path(f).rglob("*") if p.is_file()}
    tree = tmp_path / "tree"
    for name in held | {stale}:
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        (tree / name).touch()

    subprocess.run(["sh", "-e", "-c", lines[0]], cwd=tree, check=True)

    kept = {str(p.relative_to(tree)) for p in tree.rglob("*") if p.is_file()}
    assert kept == held - outputs


# ── The OpenSpec gate's workflows (#1844) ─────────────────────────────────────


# ── The design tokens job (#5184) ─────────────────────────────────────────────


# ── The plan-only pull request (#2860) ────────────────────────────────────────


@pytest.mark.parametrize(
    ("path", "is_plan_file"),
    [
        ("openspec/changes/2860-plan-only/proposal.md", True),
        ("openspec/changes/2860-plan-only/specs/ci/spec.md", True),
        ("openspec/changes/2860-plan-only/.openspec.yaml", True),
        ("openspec/changes/2860-plan-only/a/b/c.md", True),
        ("openspec/changes/2026-10-31-plan-only/proposal.md", True),
        ("openspec/changes/archive/2026-10-31-2860-plan-only/proposal.md", False),
        ("openspec/changes/archive/notes.md", False),
        ("openspec/changes/README.md", False),
        ("openspec/changes/.gitkeep", False),
        ("openspec/changes/2860-plan-only", False),
        ("openspec/changes/2860/proposal.md", False),
        ("openspec/changes/plan-only/proposal.md", False),
        ("openspec/specs/ci-job-time/spec.md", False),
        ("openspec/config.yaml", False),
        (".github/workflows/ci.yml", False),
        ("src/devops_cli/commands/ci.py", False),
        ("tests/invariants/test_change_folders.py", False),
        ("docs/SDLC.md", False),
        ("README.md", False),
        ("pyproject.toml", False),
    ],
)
def test_only_a_file_of_an_active_change_folder_counts_as_plan_only(
    path: str, is_plan_file: bool
) -> None:
    """`CONST_OPENSPEC_CHANGE_FOLDER_RE` matches a file only when it lies in an active change
    folder, `openspec/changes/<issue>-<slug>/<file>`. The archive, the living specs, the OpenSpec
    config, the workflows, `docs/`, the README, source and tests do not match (#2860)."""
    assert (re.fullmatch(CONST_OPENSPEC_CHANGE_FOLDER_RE, path) is not None) == is_plan_file


def test_renovate_config_enables_automerge_without_approval_gates() -> None:
    """`.github/renovate.json` extends the shared `github-workflows` preset and holds no rule that
    disables automerge or gates updates on Dependency Dashboard approval."""
    config = json.loads((GITHUB_DIR / "renovate.json").read_text(encoding="utf-8"))
    assert "github>dan-petty/github-workflows//renovate/base" in config.get("extends", [])
    rules = config.get("packageRules", [])
    assert all(rule.get("automerge") is not False for rule in rules)
    assert all(rule.get("dependencyDashboardApproval") is not True for rule in rules)
    assert all(rule.get("platformAutomerge") is not False for rule in rules)


def test_renovate_opens_the_updates_of_the_base_images_first() -> None:
    """Renovate opens 2 pull requests in a run and sorts by `prPriority`, then patch before minor.
    Without a priority, the update of a base image waits behind each patch update (#11586)."""
    rules = json.loads((GITHUB_DIR / "renovate.json").read_text(encoding="utf-8"))["packageRules"]
    froms = re.findall(
        r"^FROM ([^\s:@]+)[:@]", Path("Dockerfile").read_text(encoding="utf-8"), re.MULTILINE
    )
    base_image_rules = [
        rule
        for rule in rules
        if rule.get("matchFileNames") == ["Dockerfile"]
        or set(froms) & set(rule.get("matchPackageNames", []))
    ]

    grouped = {name for rule in base_image_rules for name in rule.get("matchPackageNames", [])}
    assert set(froms) <= grouped, "a base image has no rule of its own"
    assert [rule for rule in base_image_rules if rule.get("prPriority", 0) <= 0] == []
    assert [rule for rule in rules if "prPriority" in rule and rule not in base_image_rules] == []


# ── The title of a Renovate update of the UI bundle (#11050) ──────────────────

RUNTIME_PREFIX = "fix(deps):"
# The packages of `package.json` that change no byte of the bundle and of its Chart.js copy, each
# with its reason. Each other package is a package of the bundle.
NOT_IN_BUNDLE = {
    "@fission-ai/openspec": "checks and archives the changes of openspec/",
}


def _bundle_title_problems(
    packages: set[str], rules: list[dict[str, Any]], web_sources: str
) -> list[str]:
    """Return problems when a package of the UI bundle has no rule that gives it the prefix of a
    release, or when the web sources import a package that `NOT_IN_BUNDLE` leaves out."""
    prefixes: dict[str, set[str]] = {}
    for rule in rules:
        matchers = {key for key in rule if key.startswith("match")} - {"matchPackageNames"}
        each_npm_update = not matchers or (
            matchers == {"matchManagers"} and rule["matchManagers"] == ["npm"]
        )
        if each_npm_update and "commitMessagePrefix" in rule:
            for name in rule.get("matchPackageNames", []):
                prefixes.setdefault(name, set()).add(rule["commitMessagePrefix"])
    problems = [
        f"{name} has no rule with the prefix `{RUNTIME_PREFIX}`"
        for name in sorted(packages - NOT_IN_BUNDLE.keys())
        if prefixes.get(name) != {RUNTIME_PREFIX}
    ]
    imports = set(
        re.findall(r"""(?:\bfrom|\bimport|@import|@plugin)[ (]*["']([^"']+)""", web_sources)
    )
    return problems + [
        f"{name} is in `NOT_IN_BUNDLE`, but web/ imports it"
        for name in sorted(NOT_IN_BUNDLE)
        if any(target == name or target.startswith(f"{name}/") for target in imports)
    ]


def test_renovate_gives_each_package_of_the_ui_bundle_the_prefix_of_a_release() -> None:
    """GitHub stores the squash title when Renovate turns on auto-merge, so the first title of an
    update of the bundle must have a released type. A new package of `package.json` fails here until
    it gets the rule or a reason in `NOT_IN_BUNDLE` (#11050)."""
    package = json.loads(Path("package.json").read_text(encoding="utf-8"))
    packages = {*package.get("dependencies", {}), *package["devDependencies"]}
    rules = json.loads((GITHUB_DIR / "renovate.json").read_text(encoding="utf-8"))["packageRules"]
    sources = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted(Path("web").rglob("*"))
        if path.suffix in {".css", ".mjs", ".ts", ".vue"}
    )

    assert _bundle_title_problems(packages, rules, sources) == []
    assert packages >= NOT_IN_BUNDLE.keys()


@pytest.mark.parametrize(
    ("package", "rule", "source", "problem"),
    [
        ("pinia", {}, "", "pinia has no rule with the prefix `fix(deps):`"),
        (
            "pinia",
            {"matchPackageNames": ["pinia"], "commitMessagePrefix": "chore(deps):"},
            "",
            "pinia has no rule with the prefix `fix(deps):`",
        ),
        (
            "pinia",
            {
                "matchManagers": ["pep621"],
                "matchPackageNames": ["pinia"],
                "commitMessagePrefix": "fix(deps):",
            },
            "",
            "pinia has no rule with the prefix `fix(deps):`",
        ),
        (
            "pinia",
            {
                "matchUpdateTypes": ["major"],
                "matchPackageNames": ["pinia"],
                "commitMessagePrefix": "fix(deps):",
            },
            "",
            "pinia has no rule with the prefix `fix(deps):`",
        ),
        (
            "@fission-ai/openspec",
            {},
            'import spec from "@fission-ai/openspec";',
            "@fission-ai/openspec is in `NOT_IN_BUNDLE`, but web/ imports it",
        ),
    ],
)
def test_a_bundle_package_with_no_release_title_is_reported(
    package: str, rule: dict[str, Any], source: str, problem: str
) -> None:
    """A new package with no rule, a hidden prefix, a rule of another manager or of one update type,
    and an import of a package that the list leaves out each give their problem."""
    assert _bundle_title_problems({package}, [rule], source) == [problem]
