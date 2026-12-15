"""The `openspec` reader of the project review catalog (#4692): the deltas of the changes that the
window archived, from `openspec show`, and the requirement totals at the base and at the head,
over the recorded git scenario `review_openspec`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devops_cli.openspec.tool import OpenSpecTool
from devops_cli.roadmap.project_review.openspec_read import (
    ArchivedChange,
    _converter_module,
    _shown,
    _shown_batch,
    read_openspec,
    show_args,
)
from devops_cli.roadmap.project_review.readers import Reads
from tests.support.fakes.git import GitFake
from tests.support.fakes.openspec import OpenSpecFake
from tests.support.fakes.process import ProcessAnswer, ProcessFake

CHANGE = "2026-10-03-add-two"


@pytest.fixture
def checkout(git_fake: GitFake, tmp_path: Path) -> Path:
    """The repository of the scenario `review_openspec`, as git answered for it."""
    git_fake.replay("review_openspec")
    return tmp_path / "specs"


def _files(root: Path) -> set[Path]:
    return {path for path in root.rglob("*")}


def test_one_archived_change_gives_its_deltas_and_the_totals_at_both_ends(
    checkout: Path, openspec_fake: OpenSpecFake
) -> None:
    deltas = [
        {"spec": "cap", "operation": "ADDED", "requirement": {"name": "Two"}},
        {"spec": "cap", "operation": "MODIFIED", "requirement": {"name": "One"}},
    ]
    seen: list[str] = []
    openspec_fake.script(
        show_args(CHANGE),
        0,
        json.dumps({"id": CHANGE, "deltas": deltas}),
        effect=lambda cwd: seen.extend(
            (cwd / "openspec/changes" / CHANGE / name).read_text(encoding="utf-8")
            for name in ("design.md", "specs/cap/spec.md")
        ),
    )
    before = _files(checkout)
    reads = Reads()

    answer = read_openspec(checkout, "v1.0.0", "v1.1.0", reads)

    assert answer == {
        "changes": [
            {
                "id": CHANGE,
                "deltas": [
                    {"spec": "cap", "operation": "ADDED", "requirement": "Two"},
                    {"spec": "cap", "operation": "MODIFIED", "requirement": "One"},
                ],
            }
        ],
        "unread": [],
        "requirements": {"base": 1, "head": 2},
    }
    shown = [call for call in openspec_fake.calls if call.argv[:1] == ("show",)]
    assert [call.argv for call in shown] == [show_args(CHANGE)]
    # A text read turns CRLF and a lone CR into one line end, and a byte that is not UTF-8 into
    # U+FFFD; the file after it keeps its own text.
    assert seen[0] == "# Design\n\nA caf\ufffd line.\nLast\n"
    assert seen[1].startswith("## ADDED Requirements")
    assert (_files(checkout), reads.counts["openspec"]) == (before, 1)


def test_a_review_runs_the_pinned_openspec_and_no_openspec_that_the_clone_commits(
    checkout: Path, openspec_fake: OpenSpecFake
) -> None:
    """The reviewed repository commits `node_modules/.bin/openspec`. A program of the clone could
    read the credentials of the review from the environment of its parent, so the review runs
    the `openspec` on PATH, the one that the image pins (#9966)."""
    planted = checkout / "node_modules" / ".bin" / "openspec"
    planted.parent.mkdir(parents=True)
    planted.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    planted.chmod(0o755)
    openspec_fake.script(show_args(CHANGE), 0, json.dumps({"id": CHANGE, "deltas": []}))

    read_openspec(checkout, "v1.0.0", "v1.1.0", Reads())

    assert {call.program for call in openspec_fake.calls} == {"openspec"}


def test_a_change_that_openspec_cannot_show_is_listed_and_the_read_goes_on(
    checkout: Path, openspec_fake: OpenSpecFake
) -> None:
    """An archived proposal with no Why section fails `openspec show` (OpenSpec 2.1.0). The
    reader lists the change with the message of the tool, and the totals stay."""
    status = {
        "severity": "error",
        "code": "show_error",
        "message": "Change must have a Why section",
    }
    openspec_fake.script(show_args(CHANGE), 1, json.dumps({"status": [status]}))

    answer = read_openspec(checkout, "v1.0.0", "v1.1.0", Reads())

    assert answer == {
        "changes": [],
        "unread": [{"id": CHANGE, "reason": "Change must have a Why section"}],
        "requirements": {"base": 1, "head": 2},
    }


def _install_converter_module(openspec_fake: OpenSpecFake) -> Path:
    """Place a fake `@fission-ai/openspec` converter module beside the faked PATH binary."""
    converter = openspec_fake.bin_dir.parent / "dist" / "core" / "converters" / "json-converter.js"
    converter.parent.mkdir(parents=True, exist_ok=True)
    converter.write_text("export class JsonConverter {}\n", encoding="utf-8")
    return converter


def test_batch_node_reader_parses_archived_change_in_one_process(
    checkout: Path,
    git_fake: GitFake,
    openspec_fake: OpenSpecFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When the PATH openspec resolves to a package with `json-converter.js` and `node` is on PATH,
    all archived changes are parsed in one `node` process without per-change `openspec show` calls
    (#10006)."""
    converter = _install_converter_module(openspec_fake)
    real_which = openspec_fake._real_which
    monkeypatch.setattr(
        "devops_cli.roadmap.project_review.openspec_read.shutil.which",
        lambda name: (
            "/usr/local/bin/node"
            if name == "node"
            else (
                str(openspec_fake.bin_dir / "openspec") if name == "openspec" else real_which(name)
            )
        ),
    )
    payload = {
        "shown": [
            {
                "id": CHANGE,
                "deltas": [
                    {"spec": "cap", "operation": "ADDED", "requirement": "Two"},
                    {"spec": "cap", "operation": "MODIFIED", "requirement": "One"},
                ],
            }
        ],
        "unread": [],
    }
    git_fake.answer("node", ProcessAnswer(returncode=0, stdout=json.dumps(payload)))

    answer = read_openspec(checkout, "v1.0.0", "v1.1.0", Reads())

    assert answer == {
        "changes": payload["shown"],
        "unread": [],
        "requirements": {"base": 1, "head": 2},
    }
    node_calls = [call for call in git_fake.calls if call.argv[:1] == ("node",)]
    assert len(node_calls) == 1
    assert str(converter) in node_calls[0].argv
    assert node_calls[0].stdin == json.dumps([CHANGE])
    assert node_calls[0].env is not None
    assert node_calls[0].env["OPENSPEC_TELEMETRY"] == "0"
    assert [call for call in openspec_fake.calls if call.argv[:1] == ("show",)] == []


def test_batch_node_reader_handles_multiple_changes_and_unread_entries(
    process_fake: ProcessFake,
    openspec_fake: OpenSpecFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Multiple changes pass through one `node` call; valid deltas and unread errors stay split."""
    _install_converter_module(openspec_fake)
    monkeypatch.setattr(
        "devops_cli.roadmap.project_review.openspec_read.shutil.which",
        lambda name: (
            "/usr/local/bin/node"
            if name == "node"
            else (str(openspec_fake.bin_dir / "openspec") if name == "openspec" else None)
        ),
    )
    changes = [
        ArchivedChange("2026-11-10-good", {"proposal.md": "## Why\nok\n", "specs/a/spec.md": ""}),
        ArchivedChange("2026-11-10-bad", {"proposal.md": "# No why\n", "specs/b/spec.md": ""}),
    ]
    batch_out = {
        "shown": [
            {
                "id": "2026-11-10-good",
                "deltas": [{"spec": "a", "operation": "ADDED", "requirement": "One"}],
            }
        ],
        "unread": [{"id": "2026-11-10-bad", "reason": "Change must have a Why section"}],
    }
    process_fake.answer("node", ProcessAnswer(returncode=0, stdout=json.dumps(batch_out)))

    shown, unread = _shown(changes)

    assert shown == batch_out["shown"]
    assert unread == batch_out["unread"]
    node_calls = [call for call in process_fake.calls if call.argv[:1] == ("node",)]
    assert len(node_calls) == 1
    assert node_calls[0].stdin == json.dumps(["2026-11-10-good", "2026-11-10-bad"])


def test_batch_node_reader_falls_back_to_openspec_show_when_node_fails(
    checkout: Path,
    git_fake: GitFake,
    openspec_fake: OpenSpecFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failing batch `node` run falls back to per-change `openspec show` calls (#10006)."""
    _install_converter_module(openspec_fake)
    monkeypatch.setattr(
        "devops_cli.roadmap.project_review.openspec_read.shutil.which",
        lambda name: (
            "/usr/local/bin/node"
            if name == "node"
            else (str(openspec_fake.bin_dir / "openspec") if name == "openspec" else None)
        ),
    )
    git_fake.answer("node", ProcessAnswer(returncode=1, stderr="Cannot find module"))
    deltas = [{"spec": "cap", "operation": "ADDED", "requirement": {"name": "Two"}}]
    openspec_fake.script(show_args(CHANGE), 0, json.dumps({"id": CHANGE, "deltas": deltas}))

    answer = read_openspec(checkout, "v1.0.0", "v1.1.0", Reads())

    assert answer["changes"] == [
        {"id": CHANGE, "deltas": [{"spec": "cap", "operation": "ADDED", "requirement": "Two"}]}
    ]
    assert [call.argv for call in openspec_fake.calls if call.argv[:1] == ("show",)] == [
        show_args(CHANGE)
    ]


@pytest.mark.parametrize(
    ("program", "which_map"),
    [
        (
            "/checkout/node_modules/.bin/openspec",
            {"node": "/usr/bin/node", "openspec": "/usr/bin/openspec"},
        ),
        ("openspec", {"node": None, "openspec": "/usr/bin/openspec"}),
        ("openspec", {"node": "/usr/bin/node", "openspec": None}),
    ],
)
def test_converter_module_returns_none_when_prereqs_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    program: str,
    which_map: dict[str, str | None],
) -> None:
    """Batch mode stays disabled without PATH `node`, PATH `openspec`, or PATH-only resolution."""
    monkeypatch.setattr(
        "devops_cli.roadmap.project_review.openspec_read.shutil.which",
        which_map.get,
    )
    tool = OpenSpecTool(config_home=tmp_path, program=program)
    assert _converter_module(tool) is None


@pytest.mark.parametrize("bad_stdout", ["not json", "[]", '{"shown": "bad", "unread": []}'])
def test_shown_batch_returns_none_on_malformed_node_output(
    tmp_path: Path,
    process_fake: ProcessFake,
    openspec_fake: OpenSpecFake,
    monkeypatch: pytest.MonkeyPatch,
    bad_stdout: str,
) -> None:
    """Malformed JSON or unexpected schema from `node` triggers CLI fallback."""
    _install_converter_module(openspec_fake)
    monkeypatch.setattr(
        "devops_cli.roadmap.project_review.openspec_read.shutil.which",
        lambda name: (
            "/usr/local/bin/node"
            if name == "node"
            else (str(openspec_fake.bin_dir / "openspec") if name == "openspec" else None)
        ),
    )
    process_fake.answer("node", ProcessAnswer(returncode=0, stdout=bad_stdout))
    tool = OpenSpecTool(config_home=tmp_path)
    change = ArchivedChange("2026-11-10-one", {"proposal.md": "## Why\nok\n"})
    assert _shown_batch(tool, [change], tmp_path) is None
