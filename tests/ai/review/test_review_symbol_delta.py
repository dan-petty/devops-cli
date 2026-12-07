"""Branch and PR reviews compute their own base-vs-head symbol delta and use only it (#593).

Pre-analysis records each changed Python file's delta from the review's own base, not the newest
cached analysis.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from rich.console import Console

from devops_cli.ai.analyze.symbols import BaseRevision
from devops_cli.ai.client import LLMClient
from devops_cli.ai.review.pipeline import ReviewPipelineOrchestrator, _record_symbol_deltas
from devops_cli.ai.review.runner import (
    ReviewClients,
    _branch_base_revision,
    execute_review_workflow,
    prepare_branch_content,
)
from devops_cli.ai.review_schema import FileReviewPayload
from devops_cli.models.ai import AnalysisMetadata, FileAnalysisMeta, ProjectAnalysisMeta
from devops_cli.models.git import ChangedFile
from tests.support.fakes.process import ProcessAnswer, ProcessFake

_MERGE_BASE = "c0ffee593"
_BASE_MOD = "def legacy_helper():\n    return 0\n\n\ndef keep():\n    return 1\n"
_HEAD_MOD = "def keep():\n    return 1\n"
_MOD_DIFF = (
    "diff --git a/mod.py b/mod.py\n--- a/mod.py\n+++ b/mod.py\n@@ -1,5 +1,2 @@\n"
    "-def legacy_helper():\n-    return 0\n-\n-\n def keep():\n     return 1\n"
)
_MOD_MODIFIED = ChangedFile(change_type="modified", path="mod.py")


class _NoModel:
    """A model client the deterministic checks must never reach."""

    backend_info = "no model"

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def chat(self, **kwargs: Any) -> str:
        self.calls.append(kwargs)
        pytest.fail("the review asked the model")


@pytest.fixture
def review_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A checkout whose `mod.py` dropped `legacy_helper` and whose `other.py` the diff left
    alone, with the analysis cache in an empty directory of its own."""
    monkeypatch.setenv("DEVOPS_CLI_DATA_ANALYSIS_DIR", str(tmp_path / "analysis"))
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "mod.py").write_text(_HEAD_MOD, encoding="utf-8")
    (repo / "other.py").write_text("def stay():\n    return 2\n", encoding="utf-8")
    return repo


def _orchestrator(repo: Path, model: _NoModel) -> ReviewPipelineOrchestrator:
    return ReviewPipelineOrchestrator(
        session_id="session",
        llm_client=model,  # type: ignore[arg-type]
        target_dir=repo,
        session_dir=repo.parent / "session",
        concurrency=1,
        parallel=False,
    )


def _pre_analysis(
    orchestrator: ReviewPipelineOrchestrator, repo: Path, base: BaseRevision | None
) -> dict[str, FileAnalysisMeta]:
    """Pre-analysis of every Python module of the checkout, `other.py` among them."""
    return orchestrator.run_pre_analysis_refresh(
        files=sorted(path.name for path in repo.glob("*.py")),
        target_type="branch",
        target_ref="feature",
        base_revision=base,
    )


def _mod_base() -> BaseRevision:
    return BaseRevision(changes=(_MOD_MODIFIED,), read={"mod.py": _BASE_MOD}.get)


def _delta(meta: FileAnalysisMeta) -> tuple[list[str], list[str], list[str]]:
    return meta.symbols_added, meta.symbols_removed, meta.symbols_retained


@pytest.fixture
def terminal(monkeypatch: pytest.MonkeyPatch) -> Console:
    """The shared console, recording everything the review prints."""
    import devops_cli.output.console as console_module

    recording = Console(record=True, width=400, color_system=None, file=io.StringIO())
    monkeypatch.setattr(console_module, "_CONSOLE", recording)
    return recording


def _report_summary(
    orchestrator: ReviewPipelineOrchestrator, payloads: list[FileReviewPayload], terminal: Console
) -> tuple[dict[str, Any], str]:
    """Generate the session report; return `findings.json` and what the terminal printed."""
    orchestrator.generate_consolidated_report(payloads)
    orchestrator.session.publish()
    findings_json = (orchestrator.session.directory / "findings.json").read_text(encoding="utf-8")
    return json.loads(findings_json), terminal.export_text()


def _write_cached_analysis(path: Path, removed: dict[str, list[str]], repo: Path) -> Path:
    """An analysis another run saved, its files reusable by pre-analysis while unchanged."""
    files = [
        FileAnalysisMeta(
            path=name,
            size_bytes=(repo / name).stat().st_size,
            pseudocode=["cached outline"],
            last_analyzed="2999-01-01T00:00:00+00:00",
            symbols_removed=symbols,
        )
        for name, symbols in removed.items()
    ]
    project = ProjectAnalysisMeta(
        title="cached",
        target_type="branch",
        target_reference="elsewhere",
        timestamp="2026-10-01T00:00:00+00:00",
        total_files=len(files),
        total_lines=0,
        total_chars=0,
        languages=["python"],
        primary_purpose="cached",
        key_symbols=[],
        dependencies=[],
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(AnalysisMetadata(project=project, files=files).model_dump_json(), "utf-8")
    return path


def _branch_review_metadata(
    repo: Path,
    targets: tuple[str, str, bool],
    changes: list[ChangedFile],
    texts: dict[tuple[str, str], str],
    process_fake: ProcessFake,
) -> tuple[dict[str, list[tuple[Any, ...]]], dict[str, FileAnalysisMeta]]:
    """Prepare a branch review through fake git helpers, whose files have `texts` by (revision,
    path), and run its pre-analysis; every git question the review asks is logged."""
    asked: dict[str, list[tuple[Any, ...]]] = {"merge_base": [], "changes": [], "reads": []}

    def merge_base(repo_dir: Path, base: str, head: str = "HEAD") -> str:
        asked["merge_base"].append((base, head))
        return _MERGE_BASE

    def list_changes(repo_dir: Path, base: str, head: str | None = None) -> list[ChangedFile]:
        asked["changes"].append((base, head))
        return changes

    def read(repo_dir: Path, revision: str, rel_path: str) -> str | None:
        asked["reads"].append((revision, rel_path))
        return texts.get((revision, rel_path))

    process_fake.answer(
        "git",
        ProcessAnswer(returncode=1, stdout="", stderr=""),
    )
    process_fake.answer(
        "git diff",
        ProcessAnswer(returncode=0, stdout=_MOD_DIFF),
    )

    with (
        patch("devops_cli.ai.review.runner._resolve_branch_targets", return_value=targets),
        patch("devops_cli.ai.review.runner._is_allowed_review_boundary", return_value=True),
        patch("devops_cli.git.operations.resolve_merge_base", side_effect=merge_base),
        patch("devops_cli.git.operations.list_changed_files", side_effect=list_changes),
        patch("devops_cli.git.operations.read_file_at_revision", side_effect=read),
    ):
        *_, base_revision = prepare_branch_content(targets[0], "main", repo, working_directory=repo)
        metadata = _pre_analysis(_orchestrator(repo, _NoModel()), repo, base_revision)
    return asked, metadata


def test_a_branch_review_reads_each_changed_file_at_the_merge_base(
    review_repo: Path, process_fake: ProcessFake
) -> None:
    """Verify a branch review's pre-analysis gets the delta with no earlier `devops ai analyze
    branch` run: `mod.py` is read at the merge base, not the base branch's name, a renamed file
    at its old path, and an added file never, all of its symbols being added. Each head is read
    at the reviewed branch."""
    new_name = "def moved():\n    return 2\n\n\ndef fresh():\n    pass\n"
    fresh = "class Brand:\n    def new(self):\n        pass\n"
    (review_repo / "new_name.py").write_text(new_name, encoding="utf-8")
    (review_repo / "fresh.py").write_text(fresh, encoding="utf-8")
    changes = [
        _MOD_MODIFIED,
        ChangedFile(change_type="renamed", path="new_name.py", old_path="old_name.py"),
        ChangedFile(change_type="added", path="fresh.py"),
    ]
    texts = {
        (_MERGE_BASE, "mod.py"): _BASE_MOD,
        (_MERGE_BASE, "old_name.py"): "def moved():\n    return 2\n\n\ndef dropped():\n    pass\n",
        ("feature", "mod.py"): _HEAD_MOD,
        ("feature", "new_name.py"): new_name,
        ("feature", "fresh.py"): fresh,
    }

    asked, metadata = _branch_review_metadata(
        review_repo, ("feature", "main", False), changes, texts, process_fake
    )

    assert (
        asked["merge_base"],
        asked["changes"],
        sorted(asked["reads"]),
        {path: _delta(meta) for path, meta in metadata.items()},
    ) == (
        [("main", "feature")],
        [(_MERGE_BASE, "feature")],
        [
            (_MERGE_BASE, ".devops/review.toml"),
            (_MERGE_BASE, "mod.py"),
            (_MERGE_BASE, "old_name.py"),
            ("feature", "fresh.py"),
            ("feature", "mod.py"),
            ("feature", "new_name.py"),
        ],
        {
            "mod.py": ([], ["legacy_helper"], ["keep"]),
            "new_name.py": (["fresh"], ["dropped"], ["moved"]),
            "fresh.py": (["Brand", "Brand.new", "new"], [], []),
            "other.py": ([], [], []),
        },
    )


def test_a_branch_review_takes_its_head_from_the_branch_not_the_checkout(
    review_repo: Path,
) -> None:
    """Verify a branch reviewed while `main` is checked out compares the merge base with the
    branch: `legacy_helper`, which `main` dropped after the branch point and `feature` kept, is
    not listed as removed though the file on disk lacks it. A checkout of the branch with an
    uncommitted deletion, which the diff leaves out, reads the same way."""
    feature_mod = "def legacy_helper():\n    return 0\n\n\ndef keep():\n    return 2\n"
    texts = {(_MERGE_BASE, "mod.py"): _BASE_MOD, ("feature", "mod.py"): feature_mod}
    reads: list[tuple[str, str]] = []

    def read(repo_dir: Path, revision: str, rel_path: str) -> str | None:
        reads.append((revision, rel_path))
        return texts.get((revision, rel_path))

    with (
        patch("devops_cli.git.operations.resolve_merge_base", return_value=_MERGE_BASE),
        patch("devops_cli.git.operations.list_changed_files", return_value=[_MOD_MODIFIED]),
        patch("devops_cli.git.operations.read_file_at_revision", side_effect=read),
    ):
        base = _branch_base_revision(review_repo, "main", "feature", is_working_tree=False)
        [meta] = _record_symbol_deltas([FileAnalysisMeta(path="mod.py")], review_repo, base)

    assert (
        (review_repo / "mod.py").read_text(encoding="utf-8"),
        sorted(reads),
        _delta(meta),
    ) == (
        _HEAD_MOD,
        [(_MERGE_BASE, "mod.py"), ("feature", "mod.py")],
        ([], [], ["keep", "legacy_helper"]),
    )


def test_a_working_tree_review_reads_head(review_repo: Path, process_fake: ProcessFake) -> None:
    """Verify a review of uncommitted changes compares the files on disk with `HEAD`, with no
    merge base."""
    asked, metadata = _branch_review_metadata(
        review_repo,
        ("main", "HEAD", True),
        [_MOD_MODIFIED],
        {("HEAD", "mod.py"): _BASE_MOD},
        process_fake,
    )

    assert (asked, _delta(metadata["mod.py"])) == (
        {
            "merge_base": [],
            "changes": [("HEAD", None)],
            "reads": [("HEAD", ".devops/review.toml"), ("HEAD", "mod.py")],
        },
        ([], ["legacy_helper"], ["keep"]),
    )


# Review pre-analysis reads base revision tracking.
@pytest.mark.mutation_skip
def test_a_review_hands_its_base_to_pre_analysis_and_its_diff_to_persona_review(
    tmp_path: Path,
) -> None:
    """Verify the review workflow gives pre-analysis the base revision it was handed, and
    persona review the diff map of the pages. Without the base a real review would compute no
    delta."""
    base = _mod_base()
    metadata = {"mod.py": FileAnalysisMeta(path="mod.py", symbols_removed=["legacy_helper"])}
    orchestrator = MagicMock(session_id="wiring", session_dir=tmp_path, errored_files={})
    orchestrator.run_pre_analysis_refresh.return_value = metadata
    orchestrator.init_per_file_payloads.return_value = []
    orchestrator.generate_consolidated_report.return_value = ({}, "report")
    # The orchestrated path runs for an LLMClient; this one is never set up or called.
    client = LLMClient.__new__(LLMClient)

    with patch(
        "devops_cli.ai.review.pipeline.ReviewPipelineOrchestrator", return_value=orchestrator
    ):
        execute_review_workflow(
            [_MOD_DIFF],
            "Branch `feature` vs `main`",
            summary_only=False,
            clients=ReviewClients(analysis=client),
            target_type="branch",
            target_ref="feature",
            target_dir=tmp_path,
            base_revision=base,
        )

    init_payloads = orchestrator.init_per_file_payloads.call_args.kwargs
    assert (
        orchestrator.run_pre_analysis_refresh.call_args.kwargs["base_revision"] is base,
        init_payloads["diff_text_by_file"],
    ) == (True, {"mod.py": _MOD_DIFF})


@pytest.mark.parametrize(
    "base",
    [
        BaseRevision(changes=(_MOD_MODIFIED,), read=lambda path: None),
        BaseRevision(
            changes=(_MOD_MODIFIED,), read={"mod.py": _BASE_MOD}.get, read_head=lambda path: None
        ),
    ],
    ids=["base", "head"],
)
def test_a_failed_read_leaves_the_delta_empty(review_repo: Path, base: BaseRevision) -> None:
    """Verify a modified file whose base or head cannot be read records no delta, replacing any
    it had: comparing with nothing would list every head symbol as added (#787's wrong number),
    or every base symbol as removed, widening the exemption."""
    stale = FileAnalysisMeta(path="mod.py", symbols_added=["keep"], symbols_removed=["gone"])

    [meta] = _record_symbol_deltas([stale], review_repo, base)

    assert _delta(meta) == ([], [], [])


def test_a_review_with_no_delta_shows_no_symbol_delta_row(
    review_repo: Path, tmp_path: Path, terminal: Console
) -> None:
    """Verify a review whose files have no delta reports a zero delta and no Symbol Delta row,
    though a cached analysis on disk lists a removal."""
    _write_cached_analysis(
        tmp_path / "analysis" / "branch-x-metadata.json", {"mod.py": ["gone"]}, review_repo
    )
    orchestrator = _orchestrator(review_repo, _NoModel())

    findings_json, printed = _report_summary(
        orchestrator, [FileReviewPayload(file_path="mod.py")], terminal
    )

    assert (
        findings_json["symbol_delta_summary"],
        "Symbol Delta" in printed,
        "Symbol Delta"
        in (orchestrator.session.directory / "review.md").read_text(encoding="utf-8"),
        "Session ID" in printed,
    ) == ({"added": 0, "removed": 0, "retained": 0}, False, False, True)
