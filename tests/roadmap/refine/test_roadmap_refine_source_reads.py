"""The source check of one refine item reads each cited file at its commit once (#9476).

The item reads the cited files of its questions and of its resolved answers through one `git
cat-file --batch` process, and keeps each result by path. A path that the commit lacks, or that is
not a blob, maps to no content, so the source check rejects it. The batch output is bytes, sliced by
the size of each header, so a CRLF file or a blob that is not UTF-8 cannot shift a later entry.

The checkout is the fake of the `git_repo` fixture, which answers each git command and keeps it with
its standard input.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from devops_cli.roadmap.git_blob import BlobReader
from devops_cli.roadmap.refine.refine import (
    QuestionAnswer,
    RefinementProposal,
    validate_proposal,
)
from tests.support.fakes.process import ProcessAnswer
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import REFINE_HEAD_SHA, REPO

if TYPE_CHECKING:
    from tests.support.fakes.git import GitFake
    from tests.support.fakes.process import ProcessCall, ProcessFake

pytestmark = pytest.mark.usefixtures("keyring_store")

SHA = REFINE_HEAD_SHA


def _proposal(*sources: list[str]) -> RefinementProposal:
    """A proposal with one `fact` question for each entry of `sources`."""
    return RefinementProposal(
        problem_statement="The item needs a design.",
        existing_tool="No open tool covers the need.",
        key_questions=[
            QuestionAnswer(
                question=f"Which fact {index}?",
                answer="The file holds it.",
                kind="fact",
                sources=entry,
            )
            for index, entry in enumerate(sources, start=1)
        ],
    )


def _batch_calls(git_fake: GitFake) -> list[ProcessCall]:
    return [call for call in git_fake.calls if "cat-file" in call.argv]


def _specs(git_fake: GitFake) -> list[str]:
    """The spec of each file that a batch process of the run read."""
    return [
        spec for call in _batch_calls(git_fake) for spec in (call.stdin or "").splitlines() if spec
    ]


def _validated(
    git_repo: Path, proposal: RefinementProposal
) -> tuple[RefinementProposal, list[str]]:
    return validate_proposal(proposal, "", set(), git_repo, SHA, InMemoryRoadmapStore(repo=REPO))


def test_the_source_check_reads_each_cited_file_once(git_repo: Path, git_fake: GitFake) -> None:
    """Three cited sources in two files at one commit cost one `git cat-file --batch` process,
    which holds one spec for each of the two files and no `cat-file -t` or `show` call (#9476)."""
    proposal = _proposal(["src/sample.py:1"], ["src/sample.py:2"], ["CONTEXT.md:1"])

    validated, open_questions = _validated(git_repo, proposal)

    assert (
        [qa.sources for qa in validated.key_questions],
        open_questions,
        len(_batch_calls(git_fake)),
        sorted(_specs(git_fake)),
        [call.argv for call in git_fake.calls if "-t" in call.argv or "show" in call.argv],
    ) == (
        [["src/sample.py:1"], ["src/sample.py:2"], ["CONTEXT.md:1"]],
        [],
        1,
        sorted([f"{SHA}:src/sample.py", f"{SHA}:CONTEXT.md"]),
        [],
    )


def test_a_cited_path_that_the_sha_lacks_is_rejected_with_no_second_read(
    git_repo: Path, git_fake: GitFake
) -> None:
    """A cited path that the commit lacks is rejected and the cited file that it holds is
    accepted, and a second source of the missing path starts no new process (#9476)."""
    proposal = _proposal(["src/nope.py:1"], ["src/sample.py:1"], ["src/nope.py:2"])

    validated, open_questions = _validated(git_repo, proposal)

    assert (
        [qa.sources for qa in validated.key_questions],
        open_questions,
        _specs(git_fake).count(f"{SHA}:src/nope.py"),
    ) == (
        [["src/sample.py:1"]],
        ["Which fact 1? (missing verified source)", "Which fact 3? (missing verified source)"],
        1,
    )


def test_a_cited_path_that_is_a_directory_is_rejected(git_repo: Path) -> None:
    """The cited path `src` is a tree at the commit, so the source check rejects it."""
    proposal = _proposal(["src"])

    validated, open_questions = _validated(git_repo, proposal)

    assert (validated.key_questions, open_questions) == (
        [],
        ["Which fact 1? (missing verified source)"],
    )


def _batch_bytes(*contents: bytes) -> bytes:
    """The output of `git cat-file --batch` for one blob for each entry of `contents`."""
    return b"".join(
        f"{SHA} blob {len(content)}\n".encode() + content + b"\n" for content in contents
    )


def test_a_batch_read_keeps_the_entry_after_a_crlf_file_and_a_binary_blob(
    process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A CRLF file and a blob that is not UTF-8 before a valid file cannot shift its entry: the
    read slices the output by the byte size of each header (#9476)."""
    raw = _batch_bytes(b"a\r\nb\r\n", b"\xff\xfe\xfd binary\n", b"second file\n")
    process_fake.answer(
        "git",
        ProcessAnswer(side_effect=lambda _call: subprocess.CompletedProcess(["git"], 0, raw, b"")),
    )

    reader = BlobReader(tmp_path, SHA)
    reader.prefetch(["a.md", "b.bin", "c.md"])

    assert [reader.read(path) for path in ("a.md", "b.bin", "c.md")] == [
        "a\r\nb\r\n",
        "\ufffd\ufffd\ufffd binary\n",
        "second file\n",
    ]


def test_the_batch_process_reads_bytes(process_fake: ProcessFake, tmp_path: Path) -> None:
    """The batch read starts git in bytes mode and gives it the specs on standard input, so the
    size of each header counts bytes (#9476)."""
    process_fake.answer(
        "git",
        ProcessAnswer(side_effect=lambda _call: subprocess.CompletedProcess(["git"], 0, b"", b"")),
    )

    BlobReader(tmp_path, SHA).prefetch(["a.md", "b.md"])

    (call,) = process_fake.calls
    assert (call.argv[3:], call.text, call.stdin) == (
        ("cat-file", "--batch"),
        False,
        f"{SHA}:a.md\n{SHA}:b.md\n",
    )
