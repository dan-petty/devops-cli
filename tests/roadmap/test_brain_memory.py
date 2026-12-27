"""The memory notes of Claude Code and Kilo, read as brain proposals (#9696).

Each note is invented and is in a home folder of the test.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final

import pytest

from devops_cli.roadmap.brain_memory import MemoryNotes, note_sources, read_notes
from devops_cli.roadmap.brain_store import (
    WORKSTATION_CALLER,
    Harness,
    ProposalRequest,
    entries_of,
    propose,
)

REPO: Final = "acme/widgets"
OTHER: Final = "acme/gadgets"
REPOS: Final = (REPO, OTHER, "acme/website")
SOURCE: Final = "Seen in #12."
# The longest address that a source can hold: 2,048 characters with the `url:` before it.
LONGEST: Final = f"https://example.com/{'a' * 2_024}"
MODIFIED: Final = datetime(2026, 1, 1, tzinfo=UTC)

pytestmark = pytest.mark.usefixtures("keyring_store")


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("XDG_DATA_HOME", str(folder / "data"))
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps(REPOS))
    return folder


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / "my_checkout"


@pytest.fixture
def folder(home: Path, root: Path) -> Path:
    """The folder that Claude Code gives the checkout `root`."""
    name = "".join(char if char.isalnum() else "-" for char in str(root))
    memory = home / ".claude" / "projects" / name / "memory"
    memory.mkdir(parents=True)
    return memory


def _write(folder: Path, name: str, body: str = SOURCE, **values: Any) -> Path:
    """A note as Claude Code writes it, with the values of `metadata` in `values`."""
    metadata = {"type": "project", "modified": "2026-01-01"} | values
    lines = [f"  {key}: {value}" for key, value in metadata.items() if value is not None]
    path = folder / f"{name}.md"
    text = "\n".join(["---", f"name: {name}", f"description: About {name}", "metadata:", *lines])
    path.write_text(f"{text}\n---\n\n{body}\n", encoding="utf-8")
    return path


def _kilo(home: Path, root: Path | str, slug: str = "slug", **files: str) -> Path:
    memory = home / "data" / "kilo" / "memory" / slug
    memory.mkdir(parents=True)
    (memory / "manifest.json").write_text(json.dumps({"canonical": str(root), "version": 1}))
    for name, text in files.items():
        (memory / f"{name}.md").write_text(text, encoding="utf-8")
    return memory


def _requests(found: MemoryNotes) -> dict[str, ProposalRequest]:
    return {note.name: note.request for note in found.notes}


def _held(found: MemoryNotes) -> dict[str, str]:
    return {note.name: note.rule for note in found.held}


# ── which files are notes ─────────────────────────────────────────────────────────────────


def test_a_list_of_notes_a_link_a_subfolder_and_a_note_of_the_brain_are_no_notes(
    folder: Path, root: Path, tmp_path: Path
) -> None:
    for name in ("MEMORY", "hub-tools", "alpha", "bravo"):
        _write(folder, name)
    _write(folder, "from-the-brain", "It is entry:abc123, seen in #12.")
    (folder / "below").mkdir()
    _write(folder / "below", "charlie")
    (folder / "link.md").symlink_to(_write(tmp_path, "outside"))

    found = read_notes(root, REPO)

    # The entry of a link and the entry of a note of the brain stay.
    assert (sorted(_requests(found)), found.held, len(found.kept)) == (["alpha", "bravo"], [], 2)


@pytest.mark.parametrize(
    "text",
    [
        "---\nname: [\n---\nZebra #12\n",
        "Zebra #12\n",
        "---\n- Zebra\n---\n#12\n",
        "---\nname: a\n",
        "---\nmetadata: Zebra\n---\n#12\n",
        f"---\nname: {'[' * 5_000}\n---\nZebra #12\n",
    ],
    ids=["bad-yaml", "no-front-matter", "a-list", "no-end", "metadata-is-text", "deep-yaml"],
)
def test_a_note_that_cannot_be_parsed_stays_here_and_its_text_is_in_no_log(
    folder: Path, root: Path, caplog: pytest.LogCaptureFixture, text: str
) -> None:
    caplog.set_level(logging.DEBUG)
    _write(folder, "alpha", foo="bar")
    (folder / "broken.md").write_text(text, encoding="utf-8")
    (folder / "binary.md").write_bytes(b"---\nname: \xff\n---\n")

    found = read_notes(root, REPO)

    assert (list(_requests(found)), _held(found)) == (
        ["alpha"],
        {"broken": "unparseable", "binary": "unparseable"},
    )
    assert "Zebra" not in caplog.text


@pytest.mark.parametrize(
    ("front", "rule"),
    [
        ("metadata:\n  type: user", "type_user"),
        ("metadata:\n  type: User", "type_user"),
        ("metadata:\n  type: 'user '", "type_user"),
        ("Metadata:\n  Type: user", "type_user"),
        ("type: user\nmetadata:\n  type: project", "type_user"),
        ("type: project\nmetadata:\n  type: user", "type_user"),
        # Nobody can tell if the list keeps the note here.
        ("metadata:\n  type: [user]", "unparseable"),
        ("type: [user]\nmetadata:\n  type: project", "unparseable"),
    ],
)
def test_a_note_for_the_user_stays_here_in_each_spelling_and_place_of_its_type(
    folder: Path, root: Path, front: str, rule: str
) -> None:
    text = f"---\nname: alpha\ndescription: About alpha\n{front}\n---\n\n{SOURCE}\n"
    (folder / "alpha.md").write_text(text, encoding="utf-8")

    found = read_notes(root, REPO)

    assert (found.notes, _held(found)) == ([], {"alpha": rule})


def test_a_checkout_with_no_folder_has_no_notes(root: Path) -> None:
    found = read_notes(root, REPO)

    assert (found.notes, found.held, found.whole) == ([], [], set())


def test_a_body_that_the_brain_does_not_take_stays_here(folder: Path, root: Path) -> None:
    _write(folder, "alpha", SOURCE + "x" * 20_000)
    _write(folder, "bravo", " ")

    assert _held(read_notes(root, REPO)) == {"alpha": "too_large", "bravo": "unparseable"}


@pytest.mark.parametrize(
    ("name", "values", "body"),
    [
        ("alpha", {"modified": "9999-12-31"}, SOURCE),
        ("alpha", {"modified": "0001-01-01T00:00:00+05:00"}, SOURCE),
        ("alpha", {}, f"{SOURCE} \0"),
        ("-alpha", {}, SOURCE),
        ("al\udcffpha", {}, SOURCE),
    ],
    ids=["last-day", "first-day", "nul-byte", "hyphen", "name-is-no-utf-8"],
)
def test_a_note_that_no_command_can_take_stays_here_and_the_next_one_is_read(
    folder: Path, root: Path, name: str, values: dict[str, str], body: str
) -> None:
    """The endpoint gives the note to a command. One such note would stop each note after it."""
    _write(folder, "zulu")
    _write(folder, "alpha", body, **values).rename(folder / f"{name}.md")

    found = read_notes(root, REPO)

    assert (list(_requests(found)), list(_held(found).values())) == (["zulu"], ["unparseable"])
    assert "\udcff" not in "".join(_held(found))


def test_a_title_with_half_a_character_stays_here(folder: Path, root: Path) -> None:
    path = _write(folder, "alpha")
    path.write_text(path.read_text().replace("About alpha", '"Odd \\ud800"'), encoding="utf-8")

    assert _held(read_notes(root, REPO)) == {"alpha": "unparseable"}


# ── the record of a note ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("kind", "body", "expected"),
    [
        ("feedback", SOURCE, ("lesson", REPO, 90)),
        ("project", SOURCE, ("insight", REPO, 60)),
        ("reference", SOURCE, ("reference", REPO, 90)),
        ("other", SOURCE, ("insight", REPO, 60)),
        ("project", f"Measured on 2026-01-01. {SOURCE}", ("insight", REPO, 30)),
        ("feedback", f"True as of 2026-01-01. {SOURCE}", ("lesson", REPO, 30)),
        ("feedback", f"Use uv (owner 2026-12-13). {SOURCE}", ("decision", "owner", None)),
        (
            "feedback",
            f"Measured 2026-01-01, Owner 2026-12-13. {SOURCE}",
            ("decision", "owner", None),
        ),
        ("feedback", f"It holds for all repositories. {SOURCE}", ("lesson", "owner", 90)),
        ("project", "acme/widgets#12 and the gadgets repository", ("insight", "owner", 60)),
        ("project", "Seen in gadgets #12.", ("insight", REPO, 60)),
    ],
)
def test_the_kind_the_scope_and_the_dates_follow_the_note(
    folder: Path, root: Path, kind: str, body: str, expected: tuple[str, str, int | None]
) -> None:
    _write(folder, "alpha", body, type=kind)

    (request,) = _requests(read_notes(root, REPO)).values()

    note = request.note
    assert note is not None
    days = expected[2]
    assert (request.kind, request.scope) == expected[:2]
    assert (note.valid_from, note.review_by) == (
        MODIFIED,
        None if days is None else MODIFIED + timedelta(days=days),
    )
    assert (request.is_private_source, note.harness, note.security) == (
        True,
        Harness.CLAUDE_CODE,
        False,
    )


@pytest.mark.parametrize(
    ("modified", "expected"),
    [
        ("2026-02-03T04:05:06Z", datetime(2026, 2, 3, 4, 5, 6, tzinfo=UTC)),
        ("2026-02-03 04:05:06", datetime(2026, 2, 3, 4, 5, 6, tzinfo=UTC)),
        ("'2026-02-03T04:05:06+00:00'", datetime(2026, 2, 3, 4, 5, 6, tzinfo=UTC)),
        (None, datetime(2026, 5, 6, tzinfo=UTC)),
        ("soon", datetime(2026, 5, 6, tzinfo=UTC)),
    ],
)
def test_the_time_of_a_note_is_the_one_that_it_names_or_the_time_of_the_file(
    folder: Path, root: Path, modified: str | None, expected: datetime
) -> None:
    path = _write(folder, "alpha", modified=modified)
    os.utime(path, (datetime(2026, 5, 6, tzinfo=UTC).timestamp(),) * 2)

    (note,) = read_notes(root, REPO).notes

    assert note.request.note is not None
    assert note.request.note.valid_from == expected


@pytest.mark.parametrize(
    "link", ["[[alpha]]", "[[alpha|The alpha]]", "[Alpha](alpha.md)", "[[no end\n- [[alpha]]"]
)
def test_a_note_that_the_security_list_links_gets_the_security_class(
    folder: Path, root: Path, link: str
) -> None:
    _write(folder, "alpha")
    _write(folder, "bravo")
    (folder / "hub-security.md").write_text(f"- {link}: a note\n", encoding="utf-8")

    requests = _requests(read_notes(root, REPO))

    marked = {name: request.note.security for name, request in requests.items() if request.note}
    assert marked == {"alpha": True, "bravo": False}


def test_a_security_list_that_cannot_be_read_stops_the_read(folder: Path, root: Path) -> None:
    """With no list, a note of an open weakness would go out with no class."""
    _write(folder, "alpha")
    (folder / "hub-security.md").write_bytes(b"\xff")

    with pytest.raises(ValueError, match="utf-8"):
        read_notes(root, REPO)


def test_a_long_description_is_cut_in_the_title_and_whole_in_the_body(
    folder: Path, root: Path
) -> None:
    long = " ".join(["word"] * 60)
    path = _write(folder, "alpha", "- a list, see #12")
    path.write_text(path.read_text().replace("About alpha", long), encoding="utf-8")
    _write(folder, "bravo", "- a list, see #12")

    requests = _requests(read_notes(root, REPO))

    assert (len(requests["alpha"].title) <= 200, requests["alpha"].title[-1]) == (True, "…")
    assert requests["alpha"].body == f"{long}\n\n- a list, see #12"
    # The endpoint refuses an argument that starts with a hyphen.
    assert (requests["bravo"].title, requests["bravo"].body) == (
        "About bravo",
        "\n- a list, see #12",
    )


@pytest.mark.usefixtures("roadmap_state_valkey")
def test_the_client_and_the_server_give_a_note_the_same_identifier_and_rev(
    folder: Path, root: Path
) -> None:
    from devops_cli.roadmap.brain_store import GateOrigin, hash_fields, pending_key

    _write(folder, "alpha")
    (note,) = read_notes(root, "Acme/Widgets").notes

    propose(WORKSTATION_CALLER, note.request)

    (raw,) = hash_fields(pending_key(GateOrigin.WORKSTATION, REPO)).values()
    record = json.loads(raw)
    assert (record["identifier"], record["rev"]) == (note.identifier, note.rev)
    assert entries_of(REPO) == {}


# ── the sources ───────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("See https://example.com/a#b).", ["url:https://example.com/a#b"]),
        ("`path:docs/a.md`, gh:acme/x#4.", ["path:docs/a.md", "gh:acme/x#4"]),
        ("url:https://example.com/a", ["url:https://example.com/a"]),
        ("#12, #13 and #12", ["gh:acme/widgets#12", "gh:acme/widgets#13"]),
        ("ADR 0044, ADR-0045", ["adr:0044", "adr:0045"]),
        ("astral-sh/uv#99", ["gh:astral-sh/uv#99"]),
        ("Gadgets PR #12", ["gh:acme/gadgets#12"]),
        ("gadgets#3 and widgets #5", ["gh:acme/gadgets#3", "gh:acme/widgets#5"]),
        # The number could be one of the other repository.
        ("gadgets has it. See #12 and ADR 0044", []),
        ("gadgets ADR 0044, widgets ADR 0045", ["adr:0045"]),
        ("acme/gadgets has it. See #12", []),
        ("foo#3, docs/a.md#12, &#12; and #2-a", []),
        # An address of a template names no host.
        ("Set https://[your-host]:80 or url:http://[host], see #12", ["gh:acme/widgets#12"]),
        ("Open http://localhost:PORT/x or url:http://a.test:70000, #12", ["gh:acme/widgets#12"]),
        # The endpoint takes no longer source.
        (LONGEST, [f"url:{LONGEST}"]),
        (f"{LONGEST}a and #12", ["gh:acme/widgets#12"]),
        ("no source", []),
    ],
)
def test_the_sources_are_the_links_that_name_one_place(text: str, expected: list[str]) -> None:
    assert note_sources(text, REPO, REPOS) == tuple(expected)


@pytest.mark.parametrize("word", ["a", "a.", "/", "[[", "](", "https://", "acme/", "ADR ", "'s "])
def test_a_long_word_is_read_one_time_only(folder: Path, root: Path, word: str) -> None:
    """An expression that reads a word again from each of its characters needs an hour for 400 KB.
    Then the hang bound of pytest-timeout fails the test, so the test reads no clock."""
    long = (word * 400_000)[:400_000]
    (folder / "hub-security.md").write_text(f"{long} [[alpha]]", encoding="utf-8")
    _write(folder, "alpha")

    ((_, request),) = _requests(read_notes(root, REPO)).items()

    assert note_sources(f"{long} adr:0044", REPO, REPOS)[-1] == "adr:0044"
    assert request.note is not None
    assert request.note.security


def test_a_note_has_at_most_twenty_sources() -> None:
    text = " ".join(f"#{number}" for number in range(1, 40))

    assert len(note_sources(text, REPO, REPOS)) == 20


def test_a_note_with_no_source_stays_here(folder: Path, root: Path) -> None:
    _write(folder, "alpha", "A fact with no source.")

    assert _held(read_notes(root, REPO)) == {"alpha": "no_source"}


# ── Kilo ──────────────────────────────────────────────────────────────────────────────────


def test_the_kilo_notes_are_the_lines_of_the_folder_that_names_the_checkout(
    home: Path, root: Path
) -> None:
    _kilo(
        home,
        root,
        project="# Project\n\n## Build\n- cache :: Keep it :: warm, see #1\n",
        environment="## Host\n- memory :: 24 GB, see #2\n",
        corrections="## Style\n- commits :: Short, see #3\n",
        other="## No\n- never :: Read, see #4\n",
    )
    _kilo(home, "/elsewhere", slug="another", project="## A\n- wrong :: See #5\n")

    found = read_notes(root, REPO)

    requests = _requests(found)
    assert {name: (r.kind, r.title, r.body) for name, r in requests.items()} == {
        "project:cache": ("insight", "cache", "Keep it :: warm, see #1"),
        "environment:memory": ("environment", "memory", "24 GB, see #2"),
        "corrections:commits": ("lesson", "commits", "Short, see #3"),
    }
    assert {note.harness for note in found.notes} == found.whole == {Harness.KILO}


def test_a_kilo_line_with_no_value_stays_here_and_no_note_counts_as_gone(
    home: Path, root: Path
) -> None:
    """Nobody can tell which note the line was."""
    _kilo(home, root, project="## Build\n- cache :: See #1\n- broken line\n")

    found = read_notes(root, REPO)

    assert (list(_requests(found)), _held(found), found.whole) == (
        ["project:cache"],
        {"project:3": "unparseable"},
        set(),
    )


@pytest.mark.parametrize("second", ["## B\n- port :: Two #2", "- port :: One #1"])
def test_the_second_kilo_line_of_a_key_is_named_and_does_not_replace_the_first(
    home: Path, root: Path, second: str
) -> None:
    """The key gives the identifier, so the brain has one place for the two lines."""
    _kilo(home, root, project=f"## A\n- port :: One #1\n{second}\n")

    found = read_notes(root, REPO)

    line = 2 + len(second.splitlines())
    assert _requests(found)["project:port"].body == "One #1"
    assert _held(found) == {f"project:{line}": "duplicate_key"}
    assert found.whole == {Harness.KILO}


@pytest.mark.parametrize("form", ["link", "broken link", "folder"])
def test_a_kilo_file_that_is_no_file_now_ends_no_entry(
    home: Path, root: Path, tmp_path: Path, form: str
) -> None:
    """The notes of the file are not gone: the reader does not open it."""
    memory = _kilo(home, root, project="- cache :: See #1\n")
    if form == "folder":
        (memory / "environment.md").mkdir()
    else:
        target = tmp_path / "environment.md"
        target.write_text("- memory :: See #2\n")
        (memory / "environment.md").symlink_to(target)
        if form == "broken link":
            target.unlink()

    found = read_notes(root, REPO)

    assert (list(_requests(found)), found.whole) == (["project:cache"], set())


def test_an_identifier_gives_the_name_of_its_note(folder: Path, home: Path, root: Path) -> None:
    _write(folder, "alpha")
    _write(folder, "bravo", "no source")
    _kilo(home, root, project="## Build\n- cache :: See #1\n")

    found = read_notes(root, REPO)

    names = found.names()
    assert sorted(names.values()) == ["alpha", "bravo", "project:cache"]
    assert {names[note.identifier] for note in found.notes} == {"alpha", "project:cache"}
