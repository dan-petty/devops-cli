"""Inputs and verdicts of `refine_judge.judge` (#8182)."""

from __future__ import annotations

import json
import logging
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from devops_cli.github.client import CommitRef, PullRequest
from devops_cli.roadmap.refine.refine import (
    AcceptanceCriterion,
    QuestionAnswer,
    RefinementProposal,
)
from devops_cli.roadmap.refine.refine_judge import judge
from devops_cli.roadmap.stage.stage_eval_cases import DefectType, Severity
from devops_cli.roadmap.stage.stage_verify import Finding, Locator, PlanPart, Verification
from devops_cli.roadmap.stores.store import IssueComment, Item, JudgeVerdict
from tests.support.roadmap_job_result import result_fields

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

_REPO = "example/roadmap"
_T0 = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)
    return done.stdout.strip()


def _configure(root: Path) -> None:
    for key, value in (("user.email", "ci@example.com"), ("user.name", "CI")):
        _git(root, "config", key, value)
    _git(root, "config", "commit.gpgsign", "false")


class _Verifier:
    def __init__(self, *findings: Finding) -> None:
        self.findings = list(findings)
        self.prompts: list[str] = []

    def chat_structured(self, system: str, prompt: str, schema: type[Any], **_: Any) -> Any:
        self.prompts.append(prompt)
        return Verification(findings=self.findings)


class _PullReads:
    def __init__(self, pull: PullRequest) -> None:
        self.calls: list[tuple[str, int]] = []
        self._pull = pull

    def get_pull(self, repo: str, number: int) -> PullRequest:
        self.calls.append((repo, number))
        return self._pull


def _item(*, body: str = "Fix refine review.") -> Item:
    return Item(
        number=8182,
        title="fix(roadmap): the refine judge gets no comment, cited file or pull request",
        url="https://example.com/issues/8182",
        body=body,
    )


def _proposal(
    *,
    block_paths: list[str] | None = None,
    key_questions: list[QuestionAnswer] | None = None,
) -> RefinementProposal:
    return RefinementProposal(
        problem_statement="The review reads only part of the inputs.",
        acceptance_criteria=[
            AcceptanceCriterion(
                name="Inputs",
                requirement="The review SHALL read replies, cited files, and named PRs.",
                scenario="Review runs",
                when="a bot item is reviewed",
                then="every input reaches the verifier",
            )
        ],
        existing_tool="No open tool covers the need.",
        block_paths=block_paths or [],
        key_questions=key_questions or [],
    )


def _reply(body: str) -> IssueComment:
    return IssueComment(
        body=body,
        created_at=_T0,
        author_association="OWNER",
        author_login="owner",
    )


@pytest.fixture
def source_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "src" / "roadmap").mkdir(parents=True)
    _git(root, "init", "-q", "-b", "main")
    _configure(root)
    (root / "src" / "roadmap" / "judge.py").write_text("JUDGE_LINE = 1\n", encoding="utf-8")
    (root / "src" / "roadmap" / "helper.py").write_text("HELPER_LINE = 2\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "init")
    return root


@pytest.fixture
def pr_repo(tmp_path: Path) -> tuple[Path, str]:
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "--bare", "-q", "-b", "main", str(origin))
    reader = tmp_path / "reader"
    _git(tmp_path, "clone", "-q", str(origin), str(reader))
    _configure(reader)
    (reader / "src").mkdir()
    (reader / "src" / "a.py").write_text("before\n", encoding="utf-8")
    _git(reader, "add", "-A")
    _git(reader, "commit", "-q", "-m", "init")
    _git(reader, "push", "-q", "origin", "main")
    writer = tmp_path / "writer"
    _git(tmp_path, "clone", "-q", str(origin), str(writer))
    _configure(writer)
    (writer / "src" / "a.py").write_text("before\nafter\n", encoding="utf-8")
    _git(writer, "add", "-A")
    _git(writer, "commit", "-q", "-m", "merge PR")
    _git(writer, "push", "-q", "origin", "main")
    return reader, _git(writer, "rev-parse", "HEAD")


def test_judge_includes_trusted_replies_in_body_when_present(source_repo: Path) -> None:
    """Trusted replies appear in the verification body, and empty replies add no section."""
    verifier_with_reply = _Verifier()
    judge(
        lambda: verifier_with_reply,
        _item(),
        "Issue scope.",
        _proposal(),
        source_repo,
        unchanged=False,
        repo=_REPO,
        replies=[_reply("Owner fact: keep the helper in stage_pull_files.py.")],
    )
    payload_with_reply = json.loads(verifier_with_reply.prompts[0])
    assert "Owner fact: keep the helper in stage_pull_files.py." in payload_with_reply["body"]
    assert "### Trusted reply" in payload_with_reply["body"]

    verifier_plain = _Verifier()
    judge(
        lambda: verifier_plain,
        _item(),
        "Issue scope.",
        _proposal(),
        source_repo,
        unchanged=False,
        repo=_REPO,
        replies=(),
    )
    payload_plain = json.loads(verifier_plain.prompts[0])
    assert "### Trusted reply" not in payload_plain["body"]


def test_judge_reads_proposal_block_paths_and_line_cited_sources(source_repo: Path) -> None:
    """`files` holds texts named in `block_paths` and `key_questions` sources (bare and `:line`)."""
    proposal = _proposal(
        block_paths=["src/roadmap/judge.py"],
        key_questions=[
            QuestionAnswer(
                question="Where is the helper?",
                answer="In helper.py.",
                sources=[
                    "src/roadmap/helper.py:1",
                    "src/roadmap/helper.py:1-1",
                    "https://example.com/docs",
                ],
                kind="fact",
            )
        ],
    )
    verifier = _Verifier()

    judge(
        lambda: verifier,
        _item(),
        "Issue scope.",
        proposal,
        source_repo,
        unchanged=False,
        repo=_REPO,
    )

    files = json.loads(verifier.prompts[0])["files"]
    assert "JUDGE_LINE = 1" in files["src/roadmap/judge.py"]
    assert "HELPER_LINE = 2" in files["src/roadmap/helper.py"]
    assert list(files) == ["src/roadmap/judge.py", "src/roadmap/helper.py"]


def test_judge_reads_named_pull_request_and_skips_client_when_none_named(
    pr_repo: tuple[Path, str],
) -> None:
    """`PR #123` populates `pull_requests['123']`; unnamed PRs leave it absent with no calls."""
    reader, sha = pr_repo
    pull = PullRequest(
        title="pr",
        head=CommitRef(sha=sha, ref="main"),
        base=CommitRef(sha="", ref="main"),
        merged=True,
        merge_commit_sha=sha,
    )
    reads = _PullReads(pull)
    verifier_pr = _Verifier()

    judge(
        lambda: verifier_pr,
        _item(body="See PR #123 for the prior change."),
        "See PR #123 for the prior change.",
        _proposal(),
        reader,
        unchanged=False,
        repo=_REPO,
        pull_reads=lambda: reads,
    )

    payload_pr = json.loads(verifier_pr.prompts[0])
    assert reads.calls == [(_REPO, 123)]
    assert payload_pr["pull_requests"] == {
        "123": {"commit": sha, "files": {"src/a.py": "before\nafter"}}
    }

    reads_none = _PullReads(pull)
    verifier_none = _Verifier()
    judge(
        lambda: verifier_none,
        _item(body="See issue #123 with no PR phrase."),
        "See issue #123 with no PR phrase.",
        _proposal(),
        reader,
        unchanged=False,
        repo=_REPO,
        pull_reads=lambda: reads_none,
    )
    payload_none = json.loads(verifier_none.prompts[0])
    assert reads_none.calls == []
    assert "pull_requests" not in payload_none


def test_judge_result_body_hash_changes_when_files_or_pull_requests_change(
    pr_repo: tuple[Path, str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`refine_judge` `body_hash` changes when `files` or `pull_requests` changes."""
    reader, sha = pr_repo
    pull = PullRequest(
        title="pr",
        head=CommitRef(sha=sha, ref="main"),
        base=CommitRef(sha="", ref="main"),
        merged=True,
        merge_commit_sha=sha,
    )
    base_body = "Scope without PR."

    with caplog.at_level(logging.INFO):
        judge(
            lambda: _Verifier(),
            _item(body=base_body),
            base_body,
            _proposal(),
            reader,
            unchanged=False,
            repo=_REPO,
            pull_reads=lambda: _PullReads(pull),
        )
        judge(
            lambda: _Verifier(),
            _item(body=base_body),
            base_body,
            _proposal(block_paths=["src/a.py"]),
            reader,
            unchanged=False,
            repo=_REPO,
            pull_reads=lambda: _PullReads(pull),
        )
        judge(
            lambda: _Verifier(),
            _item(body="See PR #123."),
            "See PR #123.",
            _proposal(),
            reader,
            unchanged=False,
            repo=_REPO,
            pull_reads=lambda: _PullReads(pull),
        )

    hashes = [row["body_hash"] for row in result_fields(caplog) if row["job"] == "refine_judge"]
    assert len(hashes) == 3
    assert len(set(hashes)) == 3


@pytest.mark.parametrize("kind", [DefectType.MISSING_PATH, DefectType.TASK_ORDER])
def test_judge_treats_missing_path_and_task_order_as_advice(
    source_repo: Path, kind: DefectType
) -> None:
    """`missing_path` and `task_order` refuse no refine proposal."""
    finding = Finding(
        type=kind,
        severity=Severity.MAJOR,
        where=Locator(part=PlanPart.PROPOSAL, section="problem_statement"),
        problem="No group creates src/roadmap/judge.py.",
        quote="The review reads only part of the inputs.",
    )

    verdict, lines = judge(
        lambda: _Verifier(finding),
        _item(),
        "Issue scope.",
        _proposal(),
        source_repo,
        unchanged=False,
        repo=_REPO,
    )

    assert (verdict, lines) == (JudgeVerdict.APPROVED, ())


def test_judge_refuses_false_premise_quoting_input(source_repo: Path) -> None:
    """A major `false_premise` finding quoting the input refuses the item."""
    finding = Finding(
        type=DefectType.FALSE_PREMISE,
        severity=Severity.MAJOR,
        where=Locator(part=PlanPart.PROPOSAL, section="problem_statement"),
        problem="Issue scope contradicts the claim.",
        quote="The review reads only part of the inputs.",
    )

    verdict, lines = judge(
        lambda: _Verifier(finding),
        _item(),
        "Issue scope.",
        _proposal(),
        source_repo,
        unchanged=False,
        repo=_REPO,
    )

    assert verdict is JudgeVerdict.REFUSED
    assert len(lines) == 1
