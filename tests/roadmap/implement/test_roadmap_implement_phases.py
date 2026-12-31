"""The guards of `prepare` and `publish` of the implement job (#3702, #6601, #6670, #8040).

Each phase runs on its own call, as a runner Job runs it in its own container. The agent writes
the run folder that `publish` reads, so `publish` takes it as hostile data. Git runs for real on a
clone with an `origin`; GitHub, `openspec` and `pre-commit` are faked at their edges.
"""

from __future__ import annotations

import json
import time
import traceback
from base64 import b64encode
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from devops_cli.config.constants import (
    CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_PRIVATE_KEY_ENV,
    CONST_ROADMAP_IMPLEMENT_REASON_CHARS,
    CONST_ROADMAP_IMPLEMENT_TRACE_REASON_CHARS,
)
from devops_cli.exceptions import ServiceStoppingError
from devops_cli.exceptions.roadmap import PhaseOutputError
from devops_cli.github.app_installation import configured_app
from devops_cli.github.rate_limiter import identity_rate_limiter
from devops_cli.github.session import reset_github_session
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.implement import implement_phases as phases
from devops_cli.roadmap.implement.implement import ImplementTarget
from devops_cli.roadmap.implement.implement_report import RunReport, StopFacts
from devops_cli.roadmap.phases import agent as agent_phase
from devops_cli.roadmap.phases.conflict_blocks import ConflictResolution, ResolvedBlock
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.stores.store import ImplementRecordKey, ImplementResult, ImplementStep
from tests.support.fakes.github import API, github_json
from tests.support.fakes.model import ModelFake
from tests.support.git_calls import git
from tests.support.model_script import ModelScript, say
from tests.support.roadmap_implement import (
    BRANCH,
    CHANGE_DIR,
    PROPOSAL,
    PULL,
    WINDOW,
    JobWorld,
    run_clone,
)
from tests.support.roadmap_stage import STAGE_NAME, STAGE_REPO, advance_origin

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

SECRET = "ghp_" + "a" * 36


def _prepare(
    world: JobWorld, folders: RunFolders, target: ImplementTarget | None = None
) -> phases.ImplementState:
    if target is None:
        (target,) = world.plan().selected
    state = phases.prepare_implement(world.store, STAGE_REPO, target, folders)
    assert isinstance(state, phases.ImplementState)
    return state


def _clone(folders: RunFolders) -> Path:
    return folders.work / "model-clone"


def _agent(folders: RunFolders, script: ModelScript) -> None:
    phases.agent_implement(folders, phases.AgentTools(script.model(), WINDOW))


def _delivered(world: JobWorld, folders: RunFolders, target: ImplementTarget | None = None) -> None:
    """`prepare` and the agent phase of a run whose agent delivers the change."""
    _prepare(world, folders, target)
    delivery = world.delivery(at=_clone(folders))
    _agent(folders, ModelScript(say("Done."), effects={1: delivery}))


def _publish(world: JobWorld, folders: RunFolders) -> ImplementResult | None:
    return phases.publish_phase(world.store, folders, repo=STAGE_REPO, item=1)


def _rewrite(path: Path, change: Callable[[dict[str, Any]], None]) -> None:
    """Change the JSON file `path`, as an agent that can write the run folder does."""
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def _record(world: JobWorld) -> dict[str, str]:
    item = world.store.item(1)
    assert item is not None
    return {str(k): v for k, v in item.job_record.items() if v is not None}


def _written(world: JobWorld) -> str:
    """Each text that the run wrote: the comments of the item and of the pull request, and the
    record of the item."""
    pulls = world.sent("POST", f"issues/{PULL}/comments")
    return "\n".join([*world.issue_comments(), json.dumps(pulls), json.dumps(_record(world))])


def _tip(world: JobWorld) -> str:
    return world.repo.origin_git("rev-parse", BRANCH)


# ── prepare and the run folder ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "staged_files",
    [
        {
            "pyproject.toml": (
                "[build-system]\nrequires = ['hatchling']\nbuild-backend = 'hatchling.build'\n\n"
                "[tool.hatch.build.hooks.custom]\npath = 'hook.py'\n"
            ),
            "hook.py": "raise SystemExit('the hook ran')\n",
        }
    ],
    ids=["a-build-hook"],
)
def test_prepare_starts_no_program_but_git(job_world: JobWorld, tmp_path: Path) -> None:
    """`prepare` holds the App token and runs no code of the pull request: no `uv`, no hook and
    no build, only git."""
    (target,) = job_world.plan().selected
    before = len(job_world.programs.calls)

    _prepare(job_world, RunFolders(tmp_path / "run"), target)

    calls = job_world.programs.calls[before:]
    assert {Path(call.argv[0]).name for call in calls} == {"git"}
    (log,) = [call for call in calls if "log" in call.argv and "--format=%s" in call.argv]
    assert (log.env or {}).get("HOME", "").startswith(str(tmp_path))


def test_the_agent_phase_writes_into_no_output_folder_that_exists(
    job_world: JobWorld, tmp_path: Path
) -> None:
    """The pre-made output folder can be a link of the agent to a file of another phase."""
    folders = RunFolders(tmp_path / "run")
    _prepare(job_world, folders)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    folders.out.symlink_to(elsewhere, target_is_directory=True)

    with pytest.raises(PhaseOutputError, match="output folder"):
        _agent(folders, ModelScript(say("Done.")))

    assert list(elsewhere.iterdir()) == []


# ── the local clone of the agent ──────────────────────────────────────────────────────────


def _local_tools(script: ModelScript, local: Path) -> phases.AgentTools:
    return phases.AgentTools(script.model(), WINDOW, local=local)


def test_the_agent_works_in_a_local_clone_and_publish_finds_its_commits(
    job_world: JobWorld, tmp_path: Path
) -> None:
    """gVisor asks the node at each file access of a volume claim, so the agent works in a copy of
    the clone on a volume that the sandbox holds (#12070). `publish` reads the clone on the claim."""
    folders, local = RunFolders(tmp_path / "run"), tmp_path / "local"
    _prepare(job_world, folders)
    before = git(_clone(folders), "rev-parse", "HEAD")
    held: list[str] = []
    deliver = job_world.delivery(at=local)

    def effect() -> None:
        deliver()
        held.append(git(_clone(folders), "rev-parse", "HEAD"))

    phases.agent_implement(
        folders, _local_tools(ModelScript(say("Done."), effects={1: effect}), local)
    )

    assert held == [before]
    assert git(_clone(folders), "rev-parse", BRANCH) == git(local, "rev-parse", "HEAD") != before
    assert git(_clone(folders), "status", "--porcelain") == ""
    assert _publish(job_world, folders) is ImplementResult.DRAFTED


def test_a_run_that_an_exception_ends_in_a_local_clone_keeps_its_commits_for_the_retry(
    job_world: JobWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An exception ends the phase with no outcome, and a retry starts in a new pod with an empty
    local folder. The commits of the first try are in its clone (#12070)."""
    folders = RunFolders(tmp_path / "run")
    _prepare(job_world, folders)
    seen: list[str] = []

    def stopped(_model: Any, request: agent_phase.AgentRequest, **_: Any) -> Any:
        seen.append(git(request.checkout, "log", "-1", "--format=%s"))
        (request.checkout / "kept.txt").write_text("kept", encoding="utf-8")
        git(request.checkout, "add", "-A")
        git(request.checkout, "commit", "-q", "--allow-empty", "-m", "fix(roadmap): the first try")
        raise ServiceStoppingError("The Job stops.")

    monkeypatch.setattr(phases, "run_agent", stopped)
    for name in ("one", "two"):
        with pytest.raises(ServiceStoppingError, match="The Job stops"):
            phases.agent_implement(
                folders, _local_tools(ModelScript(say("Done.")), tmp_path / name)
            )

    assert seen[1] == "fix(roadmap): the first try"
    assert (_clone(folders) / "kept.txt").read_text(encoding="utf-8") == "kept"


def test_a_run_whose_branch_is_gone_stops_the_item_and_keeps_its_report(
    job_world: JobWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The agent can rename the issue branch in its copy. The run then has no commits to publish,
    and `publish` still gets the stop with the last message of the agent (#12070)."""
    folders = RunFolders(tmp_path / "run")
    _prepare(job_world, folders)

    def renames(_model: Any, request: agent_phase.AgentRequest, **_: Any) -> Any:
        git(request.checkout, "branch", "-m", "another")
        return agent_phase.AgentReport(last_message="I renamed it.")

    monkeypatch.setattr(phases, "run_agent", renames)
    phases.agent_implement(folders, _local_tools(ModelScript(say("Done.")), tmp_path / "local"))

    outcome = phases.read_implement_outcome(folders)
    assert (outcome.kind, outcome.report.last_message) == (
        phases.OutcomeKind.STOPPED,
        "I renamed it.",
    )
    assert outcome.stop is not None
    assert "git fetch failed" in outcome.stop.reason


# ── publish reads the run folder as data ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("key", "value", "refusal"),
    [
        ("branch", "fix/1-another-branch", "another branch"),
        ("item", 2, "another item"),
        ("repo", "example/other", "another item"),
    ],
)
def test_publish_refuses_a_state_that_names_another_branch_or_item(
    job_world: JobWorld, tmp_path: Path, key: str, value: object, refusal: str
) -> None:
    """A separate `publish` takes the state file as data: it must name the item of the command,
    and the branch that `prepare` recorded on the item."""
    folders = RunFolders(tmp_path / "run")
    tip = _tip(job_world)
    _delivered(job_world, folders)
    _rewrite(folders.state / "state.json", lambda state: state.update({key: value}))

    with pytest.raises(PhaseOutputError, match=refusal):
        _publish(job_world, folders)

    assert (_tip(job_world), job_world.issue_comments()) == (tip, [])


def test_publish_masks_each_text_of_the_outcome(job_world: JobWorld, tmp_path: Path) -> None:
    """The agent can write `outcome.json`, so `publish` masks a secret in any of its texts before
    a comment or the record takes it."""
    folders = RunFolders(tmp_path / "run")
    _prepare(job_world, folders)
    _agent(folders, ModelScript(say("Stuck.")))

    def plant(outcome: dict[str, Any]) -> None:
        outcome["kind"] = "stopped"
        outcome["stop"] = {
            "step": "agent",
            "error": f"Error {SECRET}",
            "reason": f"The token is {SECRET}.",
            "last_message": f"I read {SECRET}.",
            "check": f"pre-commit {SECRET}",
            "check_log": f"The hook read {SECRET}.",
        }
        outcome["report"] |= {
            "warnings": [f"There is no file {SECRET}."],
            "tools": {"calls": 1, "errors": 1, "top": SECRET, "error_class": SECRET},
        }

    _rewrite(folders.out / "outcome.json", plant)

    assert _publish(job_world, folders) is ImplementResult.STOPPED
    written = _written(job_world)
    assert "The token is" in written
    assert "There is no file" in written
    assert SECRET not in written


def test_a_crash_after_a_model_call_records_the_spend(
    job_world: JobWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unexpected error after a model call still records the spend of that call (#11674)."""
    folders = RunFolders(tmp_path / "run")
    _prepare(job_world, folders)

    def crash(_checkout: Path) -> str:
        raise RuntimeError("boom")

    monkeypatch.setattr(agent_phase, "_uncommitted", crash)
    _agent(folders, ModelScript(say("Done.")))

    assert _publish(job_world, folders) is ImplementResult.STOPPED
    record = _record(job_world)
    spend = json.loads(record["implement.spend"])
    assert (record["implement.result"], record["implement.failure"]) == ("stopped", "ci_infra")
    assert record["implement.stop_error"] == "RuntimeError"
    assert spend["input_tokens"] > 0
    assert spend["output_tokens"] > 0


def test_publish_refuses_an_unknown_key_of_the_outcome_and_shows_no_secret_of_it(
    job_world: JobWorld, tmp_path: Path
) -> None:
    folders = RunFolders(tmp_path / "run")
    _prepare(job_world, folders)
    _agent(folders, ModelScript(say("Stuck.")))
    _rewrite(
        folders.out / "outcome.json",
        lambda outcome: outcome["report"].update({SECRET: 1}),
    )

    with pytest.raises(PhaseOutputError) as refused:
        _publish(job_world, folders)

    assert SECRET not in "".join(traceback.format_exception(refused.value))


def _outside_code(comment: str) -> list[str]:
    """The lines of a comment that GitHub renders as Markdown: not in a fenced block, and not an
    indented block."""
    lines: list[str] = []
    fence = ""
    for line in comment.splitlines():
        marks = line[: len(line) - len(line.lstrip("`"))]
        if fence:
            fence = "" if marks == fence and line == fence else fence
        elif len(marks) >= 3:
            fence = marks
        elif not line.startswith("    "):
            lines.append(line)
    return lines


def test_the_stop_comment_fences_and_escapes_the_text_of_the_agent(
    job_world: JobWorld, tmp_path: Path
) -> None:
    """The text of the agent adds no heading, mention or link of its own to a comment, a fence of
    the output of a check does not end its block, and a long reason is cut."""
    folders = RunFolders(tmp_path / "run")
    _prepare(job_world, folders)
    _agent(folders, ModelScript(say("Stuck.")))

    def plant(outcome: dict[str, Any]) -> None:
        outcome["kind"] = "stopped"
        outcome["stop"] = {
            "step": "agent",
            "error": "Error\n# Injected [error](https://example.com)",
            "reason": "A reason.\n# Injected reason\n"
            + "E" * 2 * CONST_ROADMAP_IMPLEMENT_REASON_CHARS,
            "last_message": "Ask @someone.\n# Injected message",
            "check": "pre-commit\n# Injected check",
            "check_log": "```\n# Injected log\n@someone",
        }
        outcome["report"] |= {"warnings": ["A warning.\n# Injected warning @someone"]}

    _rewrite(folders.out / "outcome.json", plant)

    assert _publish(job_world, folders) is ImplementResult.STOPPED

    (stop,) = job_world.issue_comments()
    pull = [body["body"] for body in job_world.sent("POST", f"issues/{PULL}/comments")]
    shown = [line for comment in (stop, *pull) for line in _outside_code(comment)]
    assert [line for line in shown if line.startswith("# Injected")] == []
    assert [line for line in shown if "@someone" in line.replace("`@someone`", "")] == []
    assert stop.count("E") < 2 * CONST_ROADMAP_IMPLEMENT_REASON_CHARS
    assert "\n" not in _record(job_world)["implement.stop_error"]


def test_publish_refuses_a_step_of_the_outcome_that_is_no_step_key(
    job_world: JobWorld, tmp_path: Path
) -> None:
    """The step of a stop is a key of `ImplementStep`, so the agent phase cannot put text in the
    comment and the result line through it (#9275)."""
    folders = RunFolders(tmp_path / "run")
    _prepare(job_world, folders)
    _agent(folders, ModelScript(say("Stuck.")))

    def plant(outcome: dict[str, Any]) -> None:
        outcome["kind"] = "stopped"
        outcome["stop"] = {"step": "agent\n# Injected", "reason": "A reason."}

    _rewrite(folders.out / "outcome.json", plant)

    with pytest.raises(PhaseOutputError, match="is not of its model"):
        _publish(job_world, folders)

    assert job_world.issue_comments() == []


# ── publish writes ────────────────────────────────────────────────────────────────────────


def test_a_second_publish_of_the_same_run_pushes_and_comments_nothing(
    job_world: JobWorld, tmp_path: Path
) -> None:
    folders = RunFolders(tmp_path / "run")
    _delivered(job_world, folders)
    assert _publish(job_world, folders) is ImplementResult.DRAFTED
    tip, written, sent = _tip(job_world), _written(job_world), len(job_world.api.sent)

    again = _publish(job_world, folders)

    assert again is ImplementResult.DRAFTED
    assert (_tip(job_world), _written(job_world)) == (tip, written)
    assert [r for r in job_world.api.sent[sent:] if r.method != "GET"] == []


def test_publish_writes_nothing_to_an_open_pull_request_of_a_person(
    planned_world: JobWorld, tmp_path: Path
) -> None:
    """A person opened a pull request on the new branch before `publish` opened its draft: the
    item stops, and the job writes nothing to that pull request and opens none (#6693)."""
    folders = RunFolders(tmp_path / "run")
    _delivered(planned_world, folders)
    owner = STAGE_REPO.split("/")[0]
    person = {
        "number": 7,
        "state": "open",
        "draft": True,
        "title": "A person's work",
        "user": {"login": "a-person"},
        "head": {"ref": BRANCH, "sha": "a" * 40},
        "base": {"ref": "main", "sha": "b" * 40},
    }
    planned_world.api.route(
        "GET",
        f"/repos/{STAGE_REPO}/pulls?head={owner}:{BRANCH}&state=open",
        github_json([person]),
    )

    assert _publish(planned_world, folders) is ImplementResult.STOPPED

    assert [
        r.url.path for r in planned_world.api.sent if "/7" in r.url.path and r.method != "GET"
    ] == []
    assert planned_world.sent("POST", "pulls") == []
    assert "a-person" in planned_world.issue_comments()[-1]


@pytest.mark.parametrize(
    "plan_subject",
    [
        "docs(spec): plan #1 Fixes #4 in the job",
        "docs(openspec): plan #1 Fixes #4 in the job",
    ],
)
def test_a_title_with_a_closing_keyword_gives_way_to_the_title_of_the_issue(
    job_world: JobWorld,
) -> None:
    """A squash merge takes the title as the subject, so a closing keyword there would close
    another issue (#6670)."""
    job_world.run(job_world.delivers())

    (patched,) = job_world.sent("PATCH", f"pulls/{PULL}")
    assert patched["title"] == "fix(roadmap): the job drops a comment"


@pytest.mark.parametrize("plan_subject", ["docs(spec): plan #1 Fixes #4 in the job"])
def test_an_issue_title_with_a_closing_keyword_stops_the_item_before_the_push(
    job_world: JobWorld,
) -> None:
    """The title of the plan holds a closing keyword, so the title of the issue is the fallback.
    A keyword there too stops the item (#6670)."""
    tip = _tip(job_world)
    job_world.store.rename_by_hand(1, "fix(roadmap): the stage job closes #2336 too early")

    applied = job_world.run(job_world.delivers())

    assert (applied.stopped, _tip(job_world)) == ((1,), tip)
    assert job_world.sent("PATCH", f"pulls/{PULL}") == []


def _delivers_with_why(world: JobWorld, why: str) -> ModelScript:
    """A model whose shell delivers the change with `why` in the `## Why` of its proposal."""
    deliver = world.delivery()

    def effect() -> None:
        deliver()
        (proposal,) = run_clone().glob("openspec/changes/archive/*/proposal.md")
        text = PROPOSAL.replace(
            "The job drops the last comment of a thread (#1). It must keep it.", why
        )
        proposal.write_text(text, encoding="utf-8")
        git(run_clone(), "commit", "-q", "-am", "docs: change the why")

    return ModelScript(say("Done."), effects={1: effect})


def test_a_why_with_a_closing_keyword_gives_way_to_the_title_of_the_issue(
    job_world: JobWorld,
) -> None:
    job_world.run(_delivers_with_why(job_world, "This work closes #9 when it merges."))

    (patched,) = job_world.sent("PATCH", f"pulls/{PULL}")
    assert "#9" not in patched["body"]


def test_a_body_that_would_close_another_issue_stops_the_item_before_the_job_writes_it(
    job_world: JobWorld,
) -> None:
    """The why holds a closing keyword, and the title of the issue holds one too."""
    job_world.store.rename_by_hand(1, "fix(roadmap): the job closes #9")

    applied = job_world.run(_delivers_with_why(job_world, "This work closes #9."))

    assert (applied.stopped, _record(job_world)[ImplementRecordKey.FAILURE]) == (
        (1,),
        FailureClass.REFUSED_REPLY.value,
    )
    assert job_world.sent("PATCH", f"pulls/{PULL}") == []


# ── The token of each phase ───────────────────────────────────────────────────────────────

_MINT = "/app/installations/42/access_tokens"


def _act_as_the_app(
    world: JobWorld, config: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The settings and the key of a GitHub App, which mints each token of the run."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    config(
        roadmap={"implement": {"in_runner": True}},
        service={
            "github_app": {
                "app_id": 1001,
                "installation_ids": {STAGE_REPO.partition("/")[0]: 42},
                "slug": STAGE_NAME.removesuffix("[bot]"),
                "token_repository": STAGE_REPO,
            }
        },
    )
    monkeypatch.setenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, pem)
    from fakeredis import FakeServer

    import devops_cli.roadmap.shared_state as shared_state_mod
    from devops_cli.roadmap.shared_state import SharedState
    from devops_cli.valkey.cache import ValkeyCacheTier
    from tests.support.fakes.valkey import valkey_client_on

    server = FakeServer(server_type="valkey")
    client = valkey_client_on(server)
    SharedState(client, "42").write_sentinel()
    monkeypatch.setattr(shared_state_mod, "roadmap_state_tier", lambda: ValkeyCacheTier(client))
    reset_github_session()
    limiter = identity_rate_limiter(configured_app().ledger_key)
    for resource in ("core", "graphql"):
        limiter.update_quota(resource, remaining=5000, limit=5000, reset_epoch=time.time() + 600.0)
    expires = (datetime.now(UTC) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    tokens = [
        github_json({"token": f"ghs_{n}", "expires_at": expires}, status=201) for n in range(6)
    ]
    world.api.route("POST", _MINT, *tokens)


def _plan_on_main(world: JobWorld, tasks: str) -> None:
    """The merged plan of item 1 as GitHub gives it: a change folder with `tasks`."""
    folder = f"/repos/{STAGE_REPO}/contents/{CHANGE_DIR}"
    world.api.route(
        "GET",
        f"/repos/{STAGE_REPO}/contents/openspec/changes?ref=main",
        github_json([{"name": Path(CHANGE_DIR).name, "type": "dir"}]),
    )
    content = b64encode(tasks.encode()).decode()
    world.api.route(
        "GET",
        f"{folder}/tasks.md?ref=main",
        github_json({"type": "file", "encoding": "base64", "content": content}),
    )


@pytest.mark.parametrize(
    ("tasks", "workflows"),
    [
        ("- [ ] 1.1 Update the code\n", []),
        ("- [ ] 1.1 Update `.github/workflows/ci.yml`\n", ["write"]),
    ],
    ids=["plain", "names-a-workflow"],
)
def test_each_phase_mints_a_token_with_the_permissions_that_it_needs(
    job_world: JobWorld,
    tmp_path: Path,
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    tasks: str,
    workflows: list[str],
) -> None:
    """`prepare` reads, with no `workflows`. `publish` writes, and asks `workflows: write` only
    when the merged plan names a workflow file (#6780)."""
    (target,) = job_world.plan().selected
    _act_as_the_app(job_world, config, monkeypatch)
    _plan_on_main(job_world, tasks)
    folders = RunFolders(tmp_path / "run")
    _delivered(job_world, folders, target)

    assert _publish(job_world, folders) is ImplementResult.DRAFTED

    asked = [
        json.loads(request.content)["permissions"]
        for request in job_world.api.sent
        if str(request.url) == f"{API}{_MINT}"
    ]
    first, *publish = asked
    assert first == CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS
    assert (publish[0]["contents"], publish[0]["pull_requests"]) == ("write", "write")
    assert "workflows" not in publish[0]
    assert [p["workflows"] for p in publish if "workflows" in p] == workflows


WORKFLOW = ".github/workflows/example.yml"


def _delivers_a_workflow(world: JobWorld, folders: RunFolders, target: ImplementTarget) -> None:
    """`prepare` and the agent phase of a run whose agent delivers the change and also changes
    `WORKFLOW`."""
    _prepare(world, folders, target)
    delivery = world.delivery(at=_clone(folders))

    def effect() -> None:
        workflow = _clone(folders) / WORKFLOW
        workflow.parent.mkdir(parents=True, exist_ok=True)
        workflow.write_text("name: example\n", encoding="utf-8")
        delivery()

    _agent(folders, ModelScript(say("Done."), effects={1: effect}))


def test_publish_writes_the_workflow_file_that_the_merged_plan_names(
    job_world: JobWorld,
    tmp_path: Path,
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """After the plan merges, `publish` reads its workflow files on the default branch, asks for
    `workflows: write` and pushes the change of the file (#9265)."""
    (target,) = job_world.plan().selected
    _act_as_the_app(job_world, config, monkeypatch)
    _plan_on_main(job_world, f"- [ ] 1.1 Run the tests in `{WORKFLOW}`\n")
    folders = RunFolders(tmp_path / "run")
    _delivers_a_workflow(job_world, folders, target)

    result = _publish(job_world, folders)

    asked = [
        json.loads(request.content)["permissions"].get("workflows")
        for request in job_world.api.sent
        if str(request.url) == f"{API}{_MINT}"
    ]
    pushed = job_world.repo.origin_git("show", "--name-only", "--format=", BRANCH).split()
    assert (result, "write" in asked, WORKFLOW in pushed) == (ImplementResult.DRAFTED, True, True)


def test_a_refused_workflow_file_stops_at_push_with_its_error_and_class(
    job_world: JobWorld, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A plan that is only on its branch names no workflow file for `publish`, so `publish` refuses
    the change of one. The stop line of the Job names the step and the error (#9275), and the
    class is `plan_defect` (#9265)."""
    (target,) = job_world.plan().selected
    folders = RunFolders(tmp_path / "run")
    _delivers_a_workflow(job_world, folders, target)
    capsys.readouterr()

    result = _publish(job_world, folders)

    (line,) = [line for line in capsys.readouterr().out.splitlines() if "Failure class" in line]
    assert (result, _record(job_world)["implement.failure"]) == (
        ImplementResult.STOPPED,
        FailureClass.PLAN_DEFECT.value,
    )
    assert ("Step: push." in line, "Error: PublishRefusedError." in line) == (True, True)


def test_the_stop_line_names_the_step_the_check_and_the_cut_masked_reason(
    job_world: JobWorld, capsys: pytest.CaptureFixture[str]
) -> None:
    """The Job log gives the cause of each stop, so a query of Loki groups the stops (#9275)."""
    (target,) = job_world.plan().selected
    first = f"The hook read {SECRET}. " + "E" * 400
    report = RunReport(job_world.store, STAGE_REPO, target, PULL)

    report.stop(
        StopFacts(step=ImplementStep.PUSH, check="pre-commit", reason=f"{first}\nThe second line.")
    )

    out = capsys.readouterr().out
    (line,) = [line for line in out.splitlines() if "Failure class" in line]
    reason = line.partition("Reason: ")[2]
    assert ("Step: push." in line, "Check: pre-commit." in line) == (True, True)
    assert (reason.startswith("The hook read <masked-"), reason.endswith("E..."), len(reason)) == (
        True,
        True,
        CONST_ROADMAP_IMPLEMENT_TRACE_REASON_CHARS,
    )
    assert (SECRET in out, "second line" in out) == (False, False)


def test_implement_agent_settles_source_conflict_and_stops_on_unsettled(
    job_world: JobWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`implement` uses the shared model conflict step during rebase and stops with `conflict` when
    unsettled (#6640)."""
    monkeypatch.delenv("GIT_EDITOR", raising=False)
    (target,) = job_world.plan().selected
    repo = job_world.repo
    repo.git("switch", "-q", BRANCH)
    (repo.clone / "src").mkdir(parents=True, exist_ok=True)
    (repo.clone / "src/conflict.py").write_text("VALUE = 2\n", encoding="utf-8")
    repo.git("add", "src/conflict.py")
    repo.git(
        "-c",
        f"user.name={STAGE_NAME}",
        "commit",
        "-q",
        "-m",
        "feat: branch conflict file",
    )
    repo.git("push", "-q", "origin", BRANCH)
    repo.git("switch", "-q", "main")
    adv_dir = tmp_path / "adv"
    adv_dir.mkdir()
    advance_origin(repo, adv_dir, {"src/conflict.py": "VALUE = 1\n"})

    monkeypatch.setattr(
        phases,
        "run_agent",
        lambda *_a, **_k: phases.AgentReport(added=True),
    )

    folders_ok = RunFolders(tmp_path / "run-ok")
    _prepare(job_world, folders_ok, target)
    resolving = ModelFake()
    resolving.answer(
        ConflictResolution(
            resolved=True,
            blocks=(
                ResolvedBlock(path="src/conflict.py", block=1, take="text", text="VALUE = 3\n"),
            ),
        )
    )
    phases.agent_implement(folders_ok, phases.AgentTools(resolving, WINDOW, install_hooks=False))
    outcome_ok = phases.read_implement_outcome(folders_ok)
    assert outcome_ok.kind is phases.OutcomeKind.DONE
    checkout_ok = Path(
        phases.AgentInput.model_validate_json(
            (folders_ok.work / "input.json").read_text(encoding="utf-8")
        ).checkout
    )
    assert (checkout_ok / "src/conflict.py").read_text(encoding="utf-8") == "VALUE = 3\n"

    folders_stop = RunFolders(tmp_path / "run-stop")
    _prepare(job_world, folders_stop, target)
    unsettled = ModelFake()
    unsettled.answer(ConflictResolution(resolved=False, reason="unsettled"))
    phases.agent_implement(folders_stop, phases.AgentTools(unsettled, WINDOW, install_hooks=False))
    outcome_stop = phases.read_implement_outcome(folders_stop)
    assert outcome_stop.kind is phases.OutcomeKind.STOPPED
    assert outcome_stop.stop is not None
    assert outcome_stop.stop.failure_class is FailureClass.CONFLICT


def test_prepare_and_stop_do_not_write_implement_pr_for_open_stage_plan_pull(
    job_world: JobWorld, tmp_path: Path
) -> None:
    """`prepare_implement`, `RunReport.stop`, and `RunReport.end_drafted` keep `implement.pr`
    empty on a pull request carrying a plan title (#8570)."""
    from devops_cli.roadmap.stores.store import StageRecordKey
    from tests.support.roadmap_implement import PULL, route_pull_status

    item = job_world.store.item(1)
    assert item is not None
    job_world.store.set_marks(item, {StageRecordKey.PR: str(PULL), ImplementRecordKey.PR: "99"})
    route_pull_status(
        job_world.api,
        {
            "state": "open",
            "draft": True,
            "merged": False,
            "title": "docs(spec): plan #1 add the plan",
            "head": {"ref": BRANCH, "sha": ""},
            "base": {"ref": "main", "sha": ""},
            "labels": [],
        },
        pull=PULL,
    )
    target = ImplementTarget(item=job_world.store.item(1) or item, branch=BRANCH, pull=PULL)

    folders = RunFolders(tmp_path / "run-plan-pr")
    _prepare(job_world, folders, target)
    assert _record(job_world).get("implement.pr") is None

    report = RunReport(job_world.store, STAGE_REPO, target, PULL)
    report.stop(StopFacts(step=ImplementStep.PUSH, reason="blocked by unmerged plan workflows"))
    assert _record(job_world).get("implement.pr") is None

    report.end_drafted(PULL, "abc123")
    assert _record(job_world).get("implement.pr") is None


def test_prepare_implement_writes_data_gitignore_in_clone_scratch(
    job_world: JobWorld, tmp_path: Path
) -> None:
    """`prepare_implement` writes `.data/.gitignore` before creating `.data/agent/scratch` (#8966)."""
    folders = RunFolders(tmp_path / "run-gitignore")
    _prepare(job_world, folders)

    gitignore = _clone(folders) / ".data" / ".gitignore"
    assert gitignore.read_text(encoding="utf-8") == "# Automatically created by devops-cli.\n*\n"


def test_task_includes_revise_line_only_when_plan_older(tmp_path: Path) -> None:
    """`_task` prepends the plan-revision instruction only when `plan_older` is true (#8959)."""
    change = tmp_path / "openspec" / "changes" / "1-sample"
    change.mkdir(parents=True)
    common = {
        "repo": STAGE_REPO,
        "checkout": str(tmp_path),
        "base": "0" * 40,
        "onto": "0" * 40,
        "default": "main",
        "item": 1,
        "title": "fix(roadmap): sample",
        "body": "Body",
    }
    unmarked = phases.AgentInput.model_validate(common)
    marked = phases.AgentInput.model_validate({**common, "plan_older": True})

    unmarked_task = phases._task(unmarked, ())
    marked_task = phases._task(marked, ())

    assert getattr(marked, "plan_older", False) is True
    assert "item text changed after the plan" in marked_task.lower()
    assert "update the change folder" in marked_task.lower()
    assert "item text changed after the plan" not in unmarked_task.lower()


def test_marked_run_title_uses_what_changes_ahead_of_recorded_plan_summary(
    planned_world: JobWorld,
) -> None:
    """For a marked run whose revised proposal has `## What Changes` and no `## Summary`,
    the PR title uses `## What Changes` instead of the stale `implement.plan_summary` (#8959)."""
    from devops_cli.roadmap.stores.store import StageRecordKey

    item = planned_world.store.item(1)
    assert item is not None
    planned_world.store.set_marks(
        item,
        {
            StageRecordKey.TEXT_HASH: "stale-hash",
            ImplementRecordKey.PLAN_SUMMARY: "keep rejected design summary",
        },
    )

    def deliver_revised_without_summary() -> None:
        planned_world.delivery()()
        (proposal,) = run_clone().glob("openspec/changes/archive/*/proposal.md")
        proposal.write_text(
            "# Proposal: #1\n\n## Why\n\nKeep it clean.\n\n"
            "## What Changes\n\n- use the revised change summary\n",
            encoding="utf-8",
        )
        git(run_clone(), "commit", "-q", "-am", "docs: revise proposal")

    applied = planned_world.run(
        ModelScript(say("Done."), effects={1: deliver_revised_without_summary})
    )

    assert applied.drafted == (1,)
    opened = planned_world.sent("POST", "pulls")
    assert len(opened) == 1
    assert opened[0]["title"] == "fix(roadmap): use the revised change summary"


def test_marked_run_publish_records_stage_text_hash_for_review(
    job_world: JobWorld,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Publishing a marked run records `stage.text_hash` of the text it read so `review_facts`
    sees `text_changed=False` for that body and `text_changed=True` after another edit (#8959)."""
    from devops_cli.github.check_verdict import CheckVerdictSummary
    from devops_cli.github.client import PullStatus
    from devops_cli.roadmap.body_hash import body_hashes
    from devops_cli.roadmap.steps import review_facts
    from devops_cli.roadmap.stores.store import StageRecordKey

    item = job_world.store.item(1)
    assert item is not None
    expected_hash = body_hashes(item.body)[0]
    job_world.store.set_marks(item, {StageRecordKey.TEXT_HASH: "stale-hash"})

    applied = job_world.run(job_world.delivers())
    assert applied.drafted == (1,)
    refreshed = job_world.store.item(1)
    assert refreshed is not None
    assert refreshed.job_record.get(StageRecordKey.TEXT_HASH) == expected_hash

    monkeypatch.setattr(review_facts, "read_check_runs", lambda *_a, **_k: CheckVerdictSummary())
    monkeypatch.setattr(
        review_facts,
        "_read_graph",
        lambda *_a, **_k: review_facts._Graph((), False, (), None),
    )
    job_world.api.route(
        "GET",
        f"/repos/{STAGE_REPO}/compare/main...headsha?per_page=1",
        github_json({"merge_base_commit": {"sha": "basesha"}, "files": []}),
    )
    pull_status = PullStatus(
        number=PULL,
        state="open",
        is_draft=True,
        merged=False,
        title="fix(roadmap): the job drops a comment",
        base_ref="main",
        head_ref=BRANCH,
        head_sha="headsha",
    )

    same_facts = review_facts.read_facts(job_world.store, STAGE_REPO, PULL, pull_status, refreshed)
    assert same_facts.text_changed is False

    job_world.store.as_actor("alice").write_issue_body(1, refreshed.body + "\nEdited again.")
    edited = job_world.store.item(1)
    assert edited is not None
    edited_facts = review_facts.read_facts(job_world.store, STAGE_REPO, PULL, pull_status, edited)
    assert edited_facts.text_changed is True


# ── A re-read of an issue that is no item (#8949) ────────────────────────────────────────


def test_a_re_read_of_an_onboarding_issue_names_the_onboarding_reason(
    job_world: JobWorld,
) -> None:
    """The run re-reads the item before a write, and an onboarding issue is no item, so the
    re-read raises the onboarding reason (#8469, #8949)."""
    from devops_cli.config.constants import CONST_ROADMAP_ONBOARD_ISSUE_MARKER
    from devops_cli.exceptions import RoadmapImplementError
    from devops_cli.lang import MESSAGES
    from devops_cli.roadmap.stores.store import ItemField, item_of

    number = job_world.store.seed_issue(
        "chore(repo): onboard repository dependencies",
        body=f"{CONST_ROADMAP_ONBOARD_ISSUE_MARKER}\n\nMissing: `openspec/config.yaml`.\n",
        fields={ItemField.PRIORITY: "P2-Medium"},
        author_association="OWNER",
    )
    issue = job_world.store.issue(number)
    assert issue is not None
    target = ImplementTarget(item=item_of(issue), branch=BRANCH, pull=PULL)

    with pytest.raises(RoadmapImplementError) as reported:
        RunReport(job_world.store, STAGE_REPO, target, PULL).fresh()
    with pytest.raises(RoadmapImplementError) as phased:
        phases._fresh(job_world.store, number)

    expected = MESSAGES.roadmap.item_left_onboarding
    assert (reported.value.message, phased.value.message) == (expected, expected)
