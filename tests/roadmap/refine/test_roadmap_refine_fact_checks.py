"""Fact, path, and verdict review checks before refine writes (#8934)."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo

from devops_cli.config.constants import CONST_ROADMAP_REFINE_START_MARKER
from devops_cli.docs.path_collector import tracked_tree_from_files
from devops_cli.roadmap.refine.refine import (
    AcceptanceCriterion,
    CannotBuild,
    JobCheck,
    RefinementProposal,
    apply_refine,
    form_check_details,
    form_checks,
    plan_refine,
)
from devops_cli.roadmap.refine.refine_judge import judge
from devops_cli.roadmap.stage.stage_eval_cases import DefectType, Severity
from devops_cli.roadmap.stage.stage_verify import (
    Finding,
    Locator,
    PlanPart,
    Verification,
    VerificationInput,
    verify,
)
from devops_cli.roadmap.stores.store import ItemField, JudgeVerdict, RefineRecordKey
from tests.support.fakes.model import ModelFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import CRITERION, NO_OPEN_TOOL, REPO, require_item, seed_item
from tests.support.scripted_model import Script

pytestmark = pytest.mark.live("git")


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def _setup_repo(tmp_path: Path, files: dict[str, str]) -> Path:
    repo = tmp_path / "repo"
    for rel, content in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.email", "ci@example.com"), ("user.name", "CI")):
        _git(repo, "config", key, value)
    _git(repo, "config", "commit.gpgsign", "false")
    _git(repo, "remote", "add", "origin", f"https://example.com/{REPO}.git")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    return repo


def _proposal_with_scenario(
    *, when: str, then: str, block_paths: list[str] | None = None
) -> RefinementProposal:
    criterion = AcceptanceCriterion(
        name="Scenario path check",
        requirement="The command SHALL search existing files.",
        scenario="Search existing code",
        when=when,
        then=then,
    )
    return RefinementProposal(
        existing_tool=NO_OPEN_TOOL,
        problem_statement="Refine needs checked paths.",
        acceptance_criteria=[criterion],
        block_paths=block_paths or [],
    )


def test_unknown_path_fails_proposal_criterion_when_and_passes_target_or_real_path() -> None:
    tree = tracked_tree_from_files(["src/sample.py", "src/devops_cli/lang/en/help.py"])
    bad = _proposal_with_scenario(
        when="running `git grep -n 'async worker pool' src/devops_cli/commands/help.py`",
        then="the grep finds no line",
    )
    checks = form_checks(bad, tracked_paths=tree.files)
    details = form_check_details(bad, tracked_paths=tree.files)

    assert JobCheck.UNKNOWN_PATH in checks
    joined = " ".join(details)
    assert "acceptance_criteria[0]" in joined
    assert "src/devops_cli/commands/help.py" in joined

    good_real = _proposal_with_scenario(
        when="running `git grep -n 'async worker pool' src/devops_cli/lang/en/help.py`",
        then="the grep prints matches in `src/sample.py`",
    )
    good_marked = _proposal_with_scenario(
        when="creating `src/new_file.py` *(target)* for the handler",
        then="no reference points to `src/example_only.py` *(example)*",
    )
    assert form_checks(good_real, tracked_paths=tree.files) == []
    assert form_check_details(good_real, tracked_paths=tree.files) == ()
    assert form_checks(good_marked, tracked_paths=tree.files) == []


def test_unknown_path_round_records_retry_and_feeds_judge_findings(
    store: InMemoryRoadmapStore, tmp_path: Path, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)
    repo = _setup_repo(tmp_path, {"src/sample.py": "def hi():\n    return 'hi'\n"})
    number = seed_item(store, "New", "P1-High")

    bad = _proposal_with_scenario(
        when="reading src/devops_cli/commands/help.py",
        then="no match prints",
    )
    good = _proposal_with_scenario(when="reading `src/sample.py`", then="returns hi")
    model_fake.route(lambda p: "unknown" in p or ("judge_findings" in p and "help.py" in p), good)
    model_fake.answer(bad)

    first_plan = plan_refine(store, repo=REPO, source=repo)
    apply_refine(store, first_plan)
    after_first = require_item(store, number)

    assert after_first.job_record.get(RefineRecordKey.FAILED_CHECK) == "unknown_path"
    assert after_first.job_record.get(RefineRecordKey.NEXT_STEP) == "retry"
    assert store.comments_on(number) == []
    assert CONST_ROADMAP_REFINE_START_MARKER not in after_first.body

    model_fake.reset() if hasattr(model_fake, "reset") else None
    model_fake.route(lambda p: "findings" in p and "plan" in p, Verification(findings=[]))
    model_fake.answer(good)
    second_plan = plan_refine(store, repo=REPO, source=repo)
    apply_refine(store, second_plan)

    proposal_calls = [c for c in model_fake.sent if "judge_findings" in c.prompt]
    assert proposal_calls
    findings_sent = json.loads(proposal_calls[0].prompt)["judge_findings"]
    assert any("src/devops_cli/commands/help.py" in entry for entry in findings_sent)


def test_the_unknown_path_failure_tells_the_model_how_to_clear_it(
    store: InMemoryRoadmapStore, tmp_path: Path, model_fake: ModelFake
) -> None:
    """A file that the change creates needs `*(target)*` right after it. The failure text, which
    the next request gives to the model as a finding, says so and says to correct a path that
    exists elsewhere (#9579)."""
    store.seed_visibility(is_private=True)
    repo = _setup_repo(
        tmp_path,
        {"src/sample.py": "def hi():\n    return 'hi'\n", ".github/workflows/ci.yml": "name: ci\n"},
    )
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(
        _proposal_with_scenario(
            when="the workflow `.github/workflows/labels.yml` runs", then="the run exits 0"
        )
    )

    apply_refine(store, plan_refine(store, repo=REPO, source=repo))

    failure = require_item(store, number).job_record.get(RefineRecordKey.FAILURE) or ""
    assert ".github/workflows/labels.yml" in failure
    assert "*(target)*" in failure
    assert "correct" in failure


def test_cannot_build_evidence_unknown_path_fails_without_calling_review(
    store: InMemoryRoadmapStore, tmp_path: Path, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)
    repo = _setup_repo(tmp_path, {"src/sample.py": "x = 1\n"})
    number = seed_item(store, "New", "P1-High")

    bad_cb = json.dumps(
        {
            "cannot_build": {
                "reason": "The target module does not exist.",
                "evidence": "Missing `src/devops_cli/commands/help.py` at HEAD.",
            }
        }
    )
    model_fake.answer(bad_cb)

    plan = plan_refine(store, repo=REPO, source=repo)
    apply_refine(store, plan)
    item = require_item(store, number)

    assert item.job_record.get(RefineRecordKey.FAILED_CHECK) == "unknown_path"
    assert item.job_record.get(RefineRecordKey.NEXT_STEP) == "retry"
    assert item.job_record.get(RefineRecordKey.CANNOT_BUILD) is None
    assert store.comments_on(number) == []
    assert [
        c for c in model_fake.sent if "refine_review" in c.system_prompt or '"plan"' in c.prompt
    ] == []
    assert len(model_fake.sent) == 1


def test_cannot_build_refused_by_review_skips_comment_and_feeds_judge_findings(
    store: InMemoryRoadmapStore, tmp_path: Path, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)
    repo = _setup_repo(tmp_path, {"src/sample.py": "def helper():\n    return 1\n"})
    number = seed_item(store, "New", "P1-High")

    cb_reply = json.dumps(
        {
            "cannot_build": {
                "reason": "The helper is absent from the repository.",
                "evidence": "Checked `src/sample.py` and found no helper.",
            }
        }
    )
    refusal = Verification(
        findings=[
            Finding(
                type=DefectType.FALSE_PREMISE,
                severity=Severity.MAJOR,
                where=Locator(part=PlanPart.PROPOSAL, section="evidence"),
                problem="The file holds `helper`.",
                quote="Checked `src/sample.py` and found no helper.",
            )
        ]
    )
    model_fake.route(
        lambda p: '"cannot_build"' in p or ('"evidence"' in p and '"plan"' in p), refusal
    )
    model_fake.answer(cb_reply)

    plan = plan_refine(store, repo=REPO, source=repo)
    apply_refine(store, plan)
    item = require_item(store, number)

    assert store.comments_on(number) == []
    assert item.job_record.get(RefineRecordKey.CANNOT_BUILD) is None
    assert item.job_record.get(RefineRecordKey.FAILED_CHECK) == "judge_refused"
    assert item.job_record.get(RefineRecordKey.JUDGE) == "refused"
    assert "Checked `src/sample.py` and found no helper." in (
        item.job_record.get(RefineRecordKey.JUDGE_FINDINGS) or ""
    )

    model_fake.route(lambda p: '"plan"' in p, Verification(findings=[]))
    model_fake.answer(
        RefinementProposal(
            existing_tool=NO_OPEN_TOOL,
            problem_statement="Build with existing helper.",
            acceptance_criteria=[CRITERION],
        )
    )
    next_plan = plan_refine(store, repo=REPO, source=repo)
    apply_refine(store, next_plan)

    next_req = json.loads([c.prompt for c in model_fake.sent if "judge_findings" in c.prompt][-1])
    assert any(
        "Checked `src/sample.py` and found no helper." in f for f in next_req["judge_findings"]
    )


def test_cannot_build_approved_by_review_writes_comment_and_records_cannot_build(
    store: InMemoryRoadmapStore, tmp_path: Path, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)
    repo = _setup_repo(tmp_path, {"src/sample.py": "x = 1\n"})
    number = seed_item(store, "New", "P1-High")

    cb_reply = json.dumps(
        {
            "cannot_build": {
                "reason": "The upstream API was removed.",
                "evidence": "Verified against `src/sample.py`.",
            }
        }
    )
    model_fake.route(lambda p: '"plan"' in p and '"evidence"' in p, Verification(findings=[]))
    model_fake.answer(cb_reply)

    plan = plan_refine(store, repo=REPO, source=repo)
    apply_refine(store, plan)
    item = require_item(store, number)

    assert len(store.comments_on(number)) == 1
    assert item.job_record.get(RefineRecordKey.CANNOT_BUILD) == "true"
    assert item.job_record.get(RefineRecordKey.NEXT_STEP) == "person"
    assert item.job_record.get(RefineRecordKey.JUDGE) == "approved"


def test_person_item_ready_proposal_and_cannot_build_both_invoke_review(
    store: InMemoryRoadmapStore, tmp_path: Path, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)
    repo = _setup_repo(tmp_path, {"src/sample.py": "x = 1\n"})
    n_ready = store.as_actor("owner-person").seed_issue(
        "feat(roadmap): ready person item",
        body="Build cleanly.",
        fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"},
        author_association="OWNER",
    )
    model_fake.route(lambda p: '"plan"' in p, Verification(findings=[]))
    model_fake.answer(
        RefinementProposal(
            existing_tool=NO_OPEN_TOOL,
            problem_statement="Ready proposal.",
            acceptance_criteria=[CRITERION],
        )
    )
    apply_refine(store, plan_refine(store, repo=REPO, source=repo, item_number=n_ready))
    review_calls_ready = [c for c in model_fake.sent if '"plan"' in c.prompt]
    assert len(review_calls_ready) == 1
    assert require_item(store, n_ready).job_record.get(RefineRecordKey.JUDGE) == "approved"


class _Responder(Script):
    """A scripted model that answers each request from a function of the messages and the
    request information, streamed or not, as the investigation asks for it (#9194)."""

    def __init__(self, answer: Callable[[list[ModelMessage], AgentInfo], ModelResponse]) -> None:
        super().__init__()
        self._answer = answer

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return self._answer(messages, info)


def test_refine_judge_receives_adr_index_and_read_tools_while_stage_verify_keeps_none(
    tmp_path: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    adr_text = (
        "---\n"
        "status: accepted\n"
        "date: 2026-10-01\n"
        "---\n"
        "# Use Run UID\n\n"
        "Runs MUST use `metadata.uid`.\n"
    )
    big_changelog = "\n".join(f"line {i}" for i in range(1, 200)) + "\n## [0.249.0]\n"
    repo = _setup_repo(
        tmp_path,
        {
            "docs/adr/0029-use-run-uid.md": adr_text,
            "CHANGELOG.md": big_changelog,
        },
    )
    item = store.item(seed_item(store, "New", "P1-High"))
    assert item is not None
    cb = CannotBuild(reason="Missing v0.249.0", evidence="CHANGELOG.md has no v0.249.0.")
    seen_tools: list[str] = []
    seen_prompts: list[str] = []

    def _responder(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen_tools.extend(tool.name for tool in info.function_tools)
        for msg in messages:
            for part in getattr(msg, "parts", ()):
                content = getattr(part, "content", None)
                if isinstance(content, str):
                    seen_prompts.append(content)
        if not any(
            getattr(part, "tool_name", None) == "read_file"
            for msg in messages
            for part in getattr(msg, "parts", ())
        ):
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="read_file",
                        args={"path": "CHANGELOG.md", "start_line": 195, "end_line": 205},
                    )
                ]
            )
        refusal = Verification(
            findings=[
                Finding(
                    type=DefectType.FALSE_PREMISE,
                    severity=Severity.MAJOR,
                    where=Locator(part=PlanPart.PROPOSAL, section="evidence"),
                    problem="CHANGELOG.md holds 0.249.0.",
                    quote="## [0.249.0]",
                )
            ]
        )
        if info.output_tools:
            return ModelResponse(
                parts=[ToolCallPart(tool_name=info.output_tools[0].name, args=refusal.model_dump())]
            )
        return ModelResponse(parts=[TextPart(content=refusal.model_dump_json())])

    verdict, findings = judge(
        lambda: _Responder(_responder).model(),
        item,
        "Body.",
        None,
        repo,
        unchanged=False,
        repo=REPO,
        cannot_build=cb,
    )
    assert "ADR 0029: Use Run UID" in "\n".join(seen_prompts)
    assert {"search_code", "read_file"} <= set(seen_tools)
    assert verdict is JudgeVerdict.REFUSED
    assert any("## [0.249.0]" in line for line in findings)

    model_fake.answer(Verification(findings=[]))
    given = VerificationInput.of(
        number=item.number,
        title=item.title,
        body="Body.",
        plan={"problem_statement": "x"},
        source=repo,
    )
    verify(model_fake, given)
    stage_call = model_fake.sent[-1]
    assert len(stage_call.messages) == 1
    assert "ADRs in force" not in stage_call.prompt
