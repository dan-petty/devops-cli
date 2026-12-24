"""Tests of the review of a plan: the search for opposite texts and the confirm run.

Each test runs the `agent` phase on a clone with a scripted model, and reads what `publish` makes of
its verdict file.
"""

from __future__ import annotations

import json
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.client import factory
from devops_cli.ai.client.models import AIClientError
from devops_cli.config.constants import (
    CONST_ROADMAP_PHASE_INPUT_FILE,
    CONST_ROADMAP_PHASE_STATE_FILE,
)
from devops_cli.config.settings import reset_settings_cache
from devops_cli.github.client import PullStatus
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.roadmap.phases.files import RunFolders, write_json
from devops_cli.roadmap.pr_verdict import PullKind, Verdict
from devops_cli.roadmap.steps.review import ReviewReport, ReviewResult
from devops_cli.roadmap.steps.review_facts import (
    ReplyEvidence,
    ReplyVerdict,
    ReviewCase,
    Reviewer,
    ReviewReply,
)
from devops_cli.roadmap.steps.review_phases import (
    ReviewInput,
    ReviewPhaseReport,
    ReviewState,
    agent_phase,
    publish_phase,
)
from devops_cli.roadmap.stores.store import ItemField
from devops_cli.telemetry.instruments import ROADMAP_TOOL_CALLS_TOTAL
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.scripted_model import Script, call

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

REPO = "example/project"
TASKS = "openspec/changes/7-sample/tasks.md"
DELTA = "openspec/changes/7-sample/specs/sample/spec.md"
SPEC = "openspec/specs/sample/spec.md"
CLEAN = ReviewReply(verdict=ReplyVerdict.MERGEABLE, reason="The plan does what the issue asks.")
FIX = ReviewReply(
    verdict=ReplyVerdict.NEEDS_FIX,
    reason="Task 1.1 calls a function that the code does not have.",
    evidence=[
        ReplyEvidence(path=TASKS, line=3, note="Task 1.1 names `read_all`, so it cannot run.")
    ],
)


def _claim(number: int, *, blocking: bool = True, holds: bool = False) -> dict[str, Any]:
    return {
        "claim": f"No requirement speaks of behavior {number}.",
        "place": f"{SPEC}:{number}",
        "holds": holds,
        "effect": f"The spec then holds two opposite rules for behavior {number}.",
        "blocking": blocking,
    }


def _search(*claims: dict[str, Any]) -> str:
    """The reply of the search: `claims`, then claims that hold, up to the least number."""
    fill = [_claim(90 + n, blocking=False, holds=True) for n in range(6 - len(claims))]
    verdict = "needs_fix" if claims else "mergeable"
    return json.dumps({"claims": [*claims, *fill], "verdict": verdict, "reason": "Read."})


def _checks(**answers: str) -> str:
    """The reply of the confirm run: one of `blocking`, `minor` and `false` for each id."""
    return json.dumps(
        {
            "checked": [
                {
                    "id": name,
                    "place": f"{SPEC}:1",
                    "fact": "false" if answer == "false" else "true",
                    "severity": "none" if answer == "false" else answer,
                    "why": "The file says so.",
                }
                for name, answer in answers.items()
            ]
        }
    )


class _Judge:
    """The two reviewers, each with the reply that the test gives."""

    def __init__(self, *, issue: ReviewReply = CLEAN, defects: ReviewReply = CLEAN) -> None:
        self.replies = {Reviewer.ISSUE: issue, Reviewer.DEFECTS: defects}
        self.asked: list[Reviewer] = []

    def judge(self, _case: ReviewCase, reviewer: Reviewer) -> ReviewReply:
        self.asked.append(reviewer)
        return self.replies[reviewer]


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)
    return done.stdout.strip()


@dataclass
class _Round:
    """One review of a pull request: the clone at the head, the run folder and the fakes."""

    store: InMemoryRoadmapStore
    github: GitHubApiFake
    folders: RunFolders
    clone: Path
    head: str
    item: int
    pull: int
    monkeypatch: pytest.MonkeyPatch
    status: str = ""

    def agent(
        self,
        judge: _Judge,
        *replies: Any,
        kind: PullKind = PullKind.PLAN,
        draft: bool = False,
    ) -> Script:
        """The `agent` phase, where the scripted model answers the runs with tools."""
        script = Script(*replies)
        self.monkeypatch.setattr(factory, "_client_override", script.model())
        files = (TASKS, DELTA) if kind is PullKind.PLAN else ("src/sample.py",)
        status = PullStatus(
            state="open",
            draft=draft,
            merged=False,
            head_sha=self.head,
            head_ref=f"docs/{self.item}-sample",
            base_ref="main",
            title=f"docs(spec): plan #{self.item}",
            body="",
            author="devops-cli[bot]",
            labels=(),
        )
        self.folders.make()
        write_json(
            self.folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
            ReviewState(
                repo=REPO,
                pull=self.pull,
                item=self.item,
                head=self.head,
                kind=kind.value,
                mode="on",
                files=files,
                ready_by="devops-cli[bot]",
                status=status.model_dump(mode="json"),
            ),
        )
        write_json(
            self.folders.work / CONST_ROADMAP_PHASE_INPUT_FILE,
            ReviewInput(
                repo=REPO,
                pull=self.pull,
                head=self.head,
                item=self.item,
                kind=kind.value,
                title=status.title,
                issue="#7 Sample\n\nAdd the sample.",
                plan=f"=== {TASKS} ===\n- [ ] 1.1 Do it",
                diff=f"diff --git a/{TASKS} b/{TASKS}\n+- [ ] 1.1 Do it\n",
                files=files,
                checkout=str(self.clone),
            ),
        )
        report = agent_phase(self.folders, judge=judge)
        assert isinstance(report, ReviewPhaseReport)
        self.status = report.status
        return script

    def publish(self, *, confirm: bool = False) -> ReviewReport:
        """What `publish` makes of the verdict file; with `confirm` it writes to the fakes."""
        report = publish_phase(
            self.store,
            REPO,
            self.pull,
            folders=self.folders,
            confirm=confirm,
            withdraw=lambda _branch, _lease: None,
            mode="on" if confirm else "plan",
        )
        assert report is not None
        return report

    def posted(self) -> list[str]:
        """The text of each posted review."""
        path = f"/repos/{REPO}/pulls/{self.pull}/reviews"
        return [
            json.loads(sent.content)["body"]
            for sent in self.github.sent
            if (sent.method, sent.url.path) == ("POST", path)
        ]


@pytest.fixture
def plan(
    tmp_path: Path,
    roadmap_store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    monkeypatch: pytest.MonkeyPatch,
) -> _Round:
    clone = tmp_path / "clone"
    clone.mkdir()
    _git(clone, "init", "-q", "-b", "main")
    for key, value in (
        ("user.email", "ci@example.com"),
        ("user.name", "CI"),
        ("commit.gpgsign", "false"),
    ):
        _git(clone, "config", key, value)
    (clone / SPEC).parent.mkdir(parents=True)
    (clone / SPEC).write_text("The step SHALL wait 5 minutes.\n", encoding="utf-8")
    _git(clone, "add", "-A")
    _git(clone, "commit", "-q", "-m", "head")
    head = _git(clone, "rev-parse", "HEAD")
    item = roadmap_store.seed_issue("Sample", fields={ItemField.PRIORITY: "P2-Medium"})
    pull = roadmap_store.seed_pull(f"docs(spec): plan #{item}", head_ref=f"docs/{item}-sample")
    payload = {
        "number": pull,
        "state": "open",
        "draft": False,
        "merged": False,
        "title": f"docs(spec): plan #{item}",
        "body": "",
        "mergeable": True,
        "mergeable_state": "clean",
        "head": {"ref": f"docs/{item}-sample", "sha": head},
        "base": {"ref": "main"},
        "user": {"login": "devops-cli[bot]"},
        "labels": [],
    }
    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    base = f"/repos/{REPO}/pulls/{pull}"
    github_api.route("GET", base, github_json(payload))
    github_api.route("GET", f"{base}/reviews?per_page=100", github_json([]))
    github_api.route("POST", f"{base}/reviews", github_json({"id": 101}, status=201))
    return _Round(
        roadmap_store,
        github_api,
        RunFolders(tmp_path / "run"),
        clone,
        head,
        item,
        pull,
        monkeypatch,
    )


def test_the_search_reads_the_head_of_a_plan_and_can_write_nothing(plan: _Round) -> None:
    """The tools read the commit of the pull request and not the files of the work tree."""
    (plan.clone / SPEC).write_text("The step SHALL wait 9 minutes.\n", encoding="utf-8")

    script = plan.agent(
        _Judge(),
        call("read_file", path=SPEC),
        call("search_code", text="SHALL wait"),
        _search(),
    )

    assert set(script.tools_offered[0]) == {"search_code", "list_files", "read_file"}
    answers = "\n".join(script.tool_returns())
    assert answers.count("wait 5 minutes") == 2
    assert "9 minutes" not in answers
    assert "says the opposite after this change" in (script.instructions[0] or "")
    assert (_git(plan.clone, "rev-parse", "HEAD"), plan.status) == (plan.head, "ok")


def test_a_confirmed_claim_stops_the_plan_and_the_review_names_its_place_and_effect(
    plan: _Round,
) -> None:
    script = plan.agent(_Judge(), _search(_claim(1)), _checks(s1="blocking"), draft=True)

    assert plan.publish().verdict is Verdict.NEEDS_FIX
    report = plan.publish(confirm=True)

    assert (report.verdict, report.label) == (Verdict.NEEDS_FIX, "verdict/fix-implementation")
    first, second = plan.posted()
    assert "against the issue and the plan: Mergeable" in first
    assert "for defects: Needs fix" in second
    claim = _claim(1)
    line = next(line for line in second.splitlines() if line.startswith(f"- `{TASKS}`"))
    assert claim["claim"] in line
    assert claim["place"] in line
    assert claim["effect"] in line
    assert claim["effect"] in script.prompt(1)


def test_a_long_claim_keeps_its_effect_in_the_review(plan: _Round) -> None:
    """The median claim of the search has more text than one note of a reviewer can hold."""
    claim = _claim(1) | {"claim": "c" * 200, "effect": f"{'e' * 250} the end."}

    plan.agent(_Judge(), _search(claim), _checks(s1="blocking"))

    assert "the end." in plan.publish().evidence[0]


def test_a_plan_whose_statements_are_false_or_small_is_mergeable_and_names_them(
    plan: _Round,
) -> None:
    plan.agent(
        _Judge(issue=FIX),
        _search(_claim(1), _claim(2)),
        _checks(s1="false", s2="minor", s3="false"),
    )

    assert plan.publish().verdict is Verdict.MERGEABLE
    report = plan.publish(confirm=True)

    assert (report.verdict, report.label) == (Verdict.MERGEABLE, "verdict/mergeable")
    first, second = plan.posted()
    assert "Mergeable" in first.splitlines()[2]
    assert f"Not confirmed (false): {FIX.evidence[0].note}" in first
    assert FIX.reason not in first
    assert f"Not confirmed (small): Does not hold: {_claim(1)['claim']}" in second
    assert f"Not confirmed (false): Does not hold: {_claim(2)['claim']}" in second


def test_a_small_claim_or_one_that_holds_is_no_statement(plan: _Round) -> None:
    """With no statement, the phase makes no confirm run."""
    script = plan.agent(_Judge(), _search(_claim(1, blocking=False), _claim(2, holds=True)))

    assert (plan.publish().verdict, len(script.seen)) == (Verdict.MERGEABLE, 1)


def test_a_review_with_a_false_statement_holds_only_the_confirmed_one(plan: _Round) -> None:
    """The reason of the reviewer speaks of both statements, so it does not stay."""
    two = FIX.model_copy(
        update={
            "evidence": [
                *FIX.evidence,
                ReplyEvidence(path="src/other.py", line=8, note="`other` has no caller."),
            ]
        }
    )

    script = plan.agent(_Judge(defects=two), _search(), _checks(s1="false", s2="blocking"))

    report = plan.publish()
    assert report.verdict is Verdict.NEEDS_FIX
    assert report.evidence == (f"`{TASKS}`: src/other.py:8: `other` has no caller.",)
    assert "1 of 2" in report.reason
    assert FIX.reason not in report.reason
    asked = json.loads(script.prompt(1).partition("\n\nStatements:\n")[2])
    assert [(each["id"], each["place"]) for each in asked] == [
        ("s1", f"{TASKS}:3"),
        ("s2", "src/other.py:8"),
    ]


def test_a_statement_with_no_answer_keeps_its_needs_fix(plan: _Round) -> None:
    """An answer with an unknown id counts for nothing, and of two answers the confirmed one wins."""
    answers = json.loads(_checks(s1="false", s9="false", s3="false"))
    answers["checked"] += json.loads(_checks(s3="blocking"))["checked"]

    plan.agent(_Judge(issue=FIX), _search(_claim(1), _claim(2)), json.dumps(answers))

    report = plan.publish()
    assert report.verdict is Verdict.NEEDS_FIX
    assert [f"behavior {n}" in "".join(report.evidence) for n in (1, 2)] == [True, True]
    assert FIX.evidence[0].note not in "".join(report.evidence)


def test_a_reply_with_no_evidence_gives_its_reason_as_the_statement(plan: _Round) -> None:
    alone = FIX.model_copy(update={"evidence": []})

    script = plan.agent(_Judge(issue=alone), _search(), _checks(s1="blocking"))

    report = plan.publish()
    assert FIX.reason in script.prompt(1)
    assert (report.verdict, report.evidence) == (
        Verdict.NEEDS_FIX,
        (f"`{TASKS}`: {FIX.reason}",),
    )


def test_a_discard_stands_and_gets_the_confirmed_claims(plan: _Round) -> None:
    """The confirm run decides only needs fix: an agent decides the discard of a model."""
    discard = FIX.model_copy(update={"verdict": ReplyVerdict.DISCARD})

    script = plan.agent(
        _Judge(defects=discard), _search(_claim(1), _claim(2)), _checks(s1="blocking", s2="false")
    )

    report = plan.publish()
    asked = json.loads(script.prompt(1).partition("\n\nStatements:\n")[2])
    assert [each["place"] for each in asked] == [_claim(1)["place"], _claim(2)["place"]]
    assert (report.verdict, len(report.evidence)) == (Verdict.DISCARD_PLAN, 2)
    assert FIX.reason in report.reason


def test_a_discard_with_no_place_in_the_diff_is_checked_as_needs_fix(plan: _Round) -> None:
    """`publish` reads it as needs fix, so its statement needs the confirm run too."""
    placeless = ReviewReply(verdict=ReplyVerdict.DISCARD, reason="The plan cannot be fixed.")

    plan.agent(_Judge(issue=placeless), _search(), _checks(s1="false"))

    assert plan.publish().verdict is Verdict.MERGEABLE


@pytest.mark.parametrize(
    ("replies", "status"),
    [
        ((AIClientError("the gateway gave 502"),), "failed"),
        ((_search(_claim(1)), AIClientError("the gateway gave 502")), "failed"),
        ((call("read_file", path=SPEC),), "limit_reached"),
        ((_search(_claim(1)), call("read_file", path=SPEC)), "limit_reached"),
        ((json.dumps({"claims": []}),), "failed"),
    ],
    ids=["search-error", "confirm-error", "search-budget", "confirm-budget", "search-schema"],
)
def test_a_run_with_no_reply_is_a_failed_review_with_no_verdict(
    plan: _Round, replies: tuple[Any, ...], status: str
) -> None:
    plan.agent(_Judge(), *replies)

    report = plan.publish(confirm=True)

    assert (plan.status, report.result, report.verdict) == (status, ReviewResult.FAILED, None)
    assert plan.posted() == []


def test_a_clone_without_the_head_is_a_failed_review(plan: _Round) -> None:
    """A tool answers 'no match' when git cannot read the commit. The runs then see an empty
    repository, and each statement reads as false."""
    plan.head = "b" * 40

    script = plan.agent(_Judge(issue=FIX), _search(), _checks(s1="false"))

    assert (plan.status, script.seen) == ("failed", [])


def test_the_token_budget_of_the_review_stops_a_run(
    plan: _Round, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_REVIEW_TOKEN_BUDGET", "1")
    reset_settings_cache()

    plan.agent(_Judge(), call("read_file", path=SPEC), _search())

    assert plan.status == "limit_reached"
    assert "roadmap.review.token_budget" in plan.publish().reason
    counts = json.loads((plan.folders.out / "counts.json").read_text(encoding="utf-8"))
    assert counts["limit"] == "total_tokens_limit"


def test_the_runs_count_their_tool_calls_and_their_spend(
    plan: _Round, otlp: FakeCollector, monkeypatch: pytest.MonkeyPatch
) -> None:
    built: list[tuple[Any, ...]] = []
    from devops_cli.roadmap.refine import refine_investigation

    real: Callable[..., Any] = refine_investigation.build_agent

    def spy(*args: Any, **kwargs: Any) -> Any:
        built.append(tuple(kwargs.get(key) for key in ("name", "request_type", "stage")))
        return real(*args, **kwargs)

    monkeypatch.setattr(refine_investigation, "build_agent", spy)

    plan.agent(
        _Judge(),
        call("read_file", path=SPEC),
        _search(_claim(1)),
        call("list_files", directory="openspec"),
        _checks(s1="blocking"),
    )

    counts = json.loads((plan.folders.out / "counts.json").read_text(encoding="utf-8"))
    counted = {
        attrs["tool"]
        for attrs, value in otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)
        if (attrs["row"], attrs["toolset"]) == ("review", "judge") and value > 0
    }
    assert (counts["requests"], counts["tool_calls"]) == (4, 2)
    assert counted == {"read_file", "list_files"}
    assert built == [
        ("review_search", "judge", "review_defects"),
        ("review_confirm", "judge", "review_defects"),
    ]


def test_a_delivery_gets_the_two_reviewers_and_no_other_call(plan: _Round) -> None:
    judge = _Judge(defects=FIX)

    script = plan.agent(judge, _search(_claim(1)), kind=PullKind.DELIVERY)

    assert (judge.asked, script.seen) == ([Reviewer.ISSUE, Reviewer.DEFECTS], [])
    saved = json.loads((plan.folders.out / "verdict.json").read_text(encoding="utf-8"))
    assert saved["replies"]["defects"] == FIX.model_dump(mode="json")
