"""Each review session writes one `code_review` job result line (#5170).

The line names the repository and the pull request of the target, the result of the session
(`completed`, `partial` or `failed`), the files and the findings, and the counts of the attempt.
The finding precision stays in `devops review stats`.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from devops_cli.ai.client.models import AIClientError
from devops_cli.ai.review.pipeline import ReviewPipelineOrchestrator
from devops_cli.ai.review.runner import ReviewClients, execute_review_workflow
from tests.support.fakes.process import ProcessAnswer, ProcessCall
from tests.support.roadmap_job_result import result_fields

if TYPE_CHECKING:
    from tests.support.fakes.git import GitFake
    from tests.support.fakes.model import ModelFake

pytestmark = pytest.mark.usefixtures("scanner_fake")

_SOURCE = "def run(value):\n    return value + 1\n"
_SHA = "1111111111111111111111111111111111111111\n"


def _git_answer(call: ProcessCall) -> ProcessAnswer:
    """The checkout is at one commit and has no remote."""
    argv = call.argv or []
    if "--show-toplevel" in argv:
        return ProcessAnswer(returncode=0, stdout=f"{call.cwd or ''}\n")
    if "--abbrev-ref" in argv:
        return ProcessAnswer(returncode=0, stdout="main\n")
    if "rev-parse" in argv:
        return ProcessAnswer(returncode=0, stdout=_SHA)
    return ProcessAnswer(returncode=0, stdout="")


@pytest.fixture(autouse=True)
def _answer_git(git_fake: GitFake) -> None:
    git_fake.answer(lambda _: True, _git_answer)


def _checkout(root: Path, files: dict[str, str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / ".git").mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'target'\n", encoding="utf-8")
    for name, text in files.items():
        (root / name).write_text(text, encoding="utf-8")
    return root


def _review(
    target: Path,
    model: ModelFake,
    names: tuple[str, ...],
    *,
    target_type: str = "path",
    target_ref: str | None = None,
    repo: str | None = None,
) -> object:
    return execute_review_workflow(
        [f"### File: {name}\n{_SOURCE}" for name in names],
        "Review",
        False,
        ReviewClients(analysis=model),
        target_type=target_type,  # type: ignore[arg-type]
        target_ref=target_ref or str(target),
        target_dir=target,
        repo=repo,
    )


def test_a_completed_session_writes_one_line_with_its_counts(
    tmp_path: Path, model_fake: ModelFake, caplog: pytest.LogCaptureFixture
) -> None:
    target = _checkout(tmp_path / "target", {"a.py": _SOURCE})

    with caplog.at_level(logging.INFO):
        _review(target, model_fake, ("a.py",))

    (line,) = result_fields(caplog)
    assert {
        key: line[key]
        for key in ("job", "result", "success", "class", "first_pass", "files", "findings", "item")
    } == {
        "job": "code_review",
        "result": "completed",
        "success": "true",
        "class": "none",
        "first_pass": "true",
        "files": "1",
        "findings": "0",
        "item": "none",
    }
    assert {"model_calls", "tokens", "seconds", "cost_usd_micros", "gh_requests"} <= set(line)


def test_a_session_of_two_files_counts_both(
    tmp_path: Path, model_fake: ModelFake, caplog: pytest.LogCaptureFixture
) -> None:
    target = _checkout(tmp_path / "target", {"a.py": _SOURCE, "b.py": _SOURCE})

    with caplog.at_level(logging.INFO):
        _review(target, model_fake, ("a.py", "b.py"))

    assert [line["files"] for line in result_fields(caplog)] == ["2"]


def test_a_pull_request_target_records_its_repository_and_item(
    tmp_path: Path, model_fake: ModelFake, caplog: pytest.LogCaptureFixture
) -> None:
    target = _checkout(tmp_path / "target", {"a.py": _SOURCE})

    with caplog.at_level(logging.INFO):
        _review(
            target, model_fake, ("a.py",), target_type="pr", target_ref="123", repo="owner/repo"
        )

    assert [(line["repo"], line["item"]) for line in result_fields(caplog)] == [
        ("owner/repo", "#123")
    ]


def test_a_file_unit_that_fails_gives_a_partial_session_with_the_class_of_the_error(
    tmp_path: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = _checkout(tmp_path / "target", {"a.py": _SOURCE})

    def fail(*_: object, **__: object) -> None:
        raise AIClientError("The provider answered 503.")

    monkeypatch.setattr(ReviewPipelineOrchestrator, "_build_and_persist_single_payload", fail)

    with caplog.at_level(logging.INFO):
        _review(target, model_fake, ("a.py",))

    (line,) = result_fields(caplog)
    assert (line["result"], line["success"], line["class"], line["first_pass"]) == (
        "partial",
        "false",
        "provider",
        "false",
    )


def test_a_session_that_raises_before_its_report_writes_a_failed_line_and_raises_again(
    tmp_path: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = _checkout(tmp_path / "target", {"a.py": _SOURCE})

    def fail(*_: object, **__: object) -> None:
        raise AIClientError("The provider answered 503.")

    monkeypatch.setattr(ReviewPipelineOrchestrator, "generate_consolidated_report", fail)

    with caplog.at_level(logging.INFO), pytest.raises(AIClientError, match="answered 503"):
        _review(target, model_fake, ("a.py",))

    (line,) = result_fields(caplog)
    assert (line["result"], line["success"], line["class"]) == ("failed", "false", "provider")


def test_a_summary_only_run_is_no_session_and_writes_no_line(
    tmp_path: Path, model_fake: ModelFake, caplog: pytest.LogCaptureFixture
) -> None:
    target = _checkout(tmp_path / "target", {"a.py": _SOURCE})

    with caplog.at_level(logging.INFO):
        execute_review_workflow(
            [f"### File: a.py\n{_SOURCE}"],
            "Review",
            True,
            ReviewClients(analysis=model_fake),
            target_type="path",
            target_ref=str(target),
            target_dir=target,
        )

    assert result_fields(caplog) == []
