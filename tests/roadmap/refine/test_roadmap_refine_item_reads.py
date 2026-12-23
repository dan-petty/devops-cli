"""A refine item reads each repository file at most once through one `BlobReader` (#10947)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from devops_cli.roadmap.refine.refine import (
    QuestionAnswer,
    RefinementProposal,
    collect_context,
    plan_refine,
)
from devops_cli.roadmap.stores.store import ItemField
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import (
    REFINE_HEAD_SHA,
    REPO,
    ApprovingVerifier,
    MockLLMClient,
)

if TYPE_CHECKING:
    from tests.support.fakes.git import GitFake
    from tests.support.fakes.process import ProcessCall

pytestmark = pytest.mark.usefixtures("keyring_store")

_ADR_TEXT = "# ADR {num}: Decision {num}\n\n## Status\n\nAccepted\n"


def _batch_calls(git_fake: GitFake) -> list[ProcessCall]:
    return [call for call in git_fake.calls if "cat-file" in call.argv and "--batch" in call.argv]


def _bad_git_calls(git_fake: GitFake) -> list[ProcessCall]:
    return [
        call
        for call in git_fake.calls
        if ("cat-file" in call.argv and "-t" in call.argv) or "show" in call.argv
    ]


def _paths_in_call(call: ProcessCall) -> list[str]:
    text = call.stdin.decode("utf-8") if isinstance(call.stdin, bytes) else (call.stdin or "")
    return [line.split(":", 1)[1] for line in text.splitlines() if ":" in line]


def _seed_files(repo: Path) -> tuple[list[str], str, list[str]]:
    adrs = [
        "docs/adr/0101-test.md",
        "docs/adr/0102-cache.md",
        "docs/adr/0103-queue.md",
    ]
    for idx, rel in enumerate(adrs, start=101):
        (repo / rel).write_text(_ADR_TEXT.format(num=idx), encoding="utf-8")
    spec_rel = "openspec/specs/sample/spec.md"
    spec_path = repo / spec_rel
    spec_path.parent.mkdir(parents=True, exist_ok=True)
    spec_path.write_text(
        "# sample Specification\n\n## Requirements\n\n### Requirement: Sample\nRuns.\n",
        encoding="utf-8",
    )
    cited = ["src/sample.py", "src/devops_cli/sample.py"]
    extra = repo / cited[1]
    extra.parent.mkdir(parents=True, exist_ok=True)
    extra.write_text("VALUE = 1\n", encoding="utf-8")
    return adrs, spec_rel, cited


def test_context_reads_the_adr_files_in_one_batch(git_repo: Path, git_fake: GitFake) -> None:
    """`collect_context` prefetches all ADR paths into one `git cat-file --batch` call (#10947)."""
    adrs, _, _ = _seed_files(git_repo)

    collect_context(git_repo, REFINE_HEAD_SHA, "Check src/sample.py.", max_tokens=4000)

    batches = _batch_calls(git_fake)
    adr_batches = [call for call in batches if set(adrs) & set(_paths_in_call(call))]
    assert len(adr_batches) == 1
    assert set(adrs) <= set(_paths_in_call(adr_batches[0]))
    assert _bad_git_calls(git_fake) == []


def test_a_refine_item_reads_each_file_in_at_most_one_batch_process(
    git_repo: Path, git_fake: GitFake
) -> None:
    """One refine item shares one `BlobReader` across context collection, source checks, hook
    stage reads, and judge review so each path is read at most once (#10947)."""
    from tests.support.roadmap_refine import PLACED, record_alternatives_check, require_item

    adrs, spec_rel, cited = _seed_files(git_repo)
    store = InMemoryRoadmapStore(repo=REPO)
    number = store.seed_issue(
        "Sample improvement",
        body=f"Update {cited[0]}:1 and {cited[1]}:1.",
        fields=PLACED,
    )
    person = store.as_actor("alice")
    person.set_field(require_item(person, number), ItemField.STATUS, "New")
    record_alternatives_check(store, number, "none")
    proposal = RefinementProposal(
        problem_statement="The sample files need alignment.",
        existing_tool="No open tool covers the need.",
        key_questions=[
            QuestionAnswer(
                question=f"What does {path} hold?",
                answer="A sample value.",
                kind="fact",
                sources=[f"{path}:1"],
            )
            for path in cited
        ],
    )

    plan_refine(
        store,
        repo=REPO,
        source=git_repo,
        item_number=number,
        model=MockLLMClient(proposal=proposal),
        verifier=ApprovingVerifier(),
    )

    counts: Counter[str] = Counter()
    for call in _batch_calls(git_fake):
        for path in _paths_in_call(call):
            counts[path] += 1

    for path in [*adrs, spec_rel]:
        assert counts[path] <= 1, f"{path} read {counts[path]} times: {counts}"
    for path in cited:
        assert counts[path] == 1, f"{path} read {counts[path]} times: {counts}"
    assert _bad_git_calls(git_fake) == []
