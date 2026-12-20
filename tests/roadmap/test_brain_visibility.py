"""One function decides what each caller of the brain reads (#9692, decision 5 of #9643).

Each test names one row of the caller table and reads a fixed set of entries through
`allowed_visibility`. The function is pure: the caller says whether the session repository is
public, so no test needs a network.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_visibility import Purpose, Reader, allowed_visibility

REPO = "org/a"
OTHER = "org/b"
OWNER = "owner"


def _entry(name: str, **fields: Any) -> dict[str, Any]:
    """An active entry with the fields that the rules read. A field of `fields` replaces a default."""
    entry: dict[str, Any] = {
        "identifier": name,
        "visibility": "private",
        "gate_private": False,
        "review_state": "pending_review",
        "origin_class": "workstation",
        "state": "active",
        "marks": [],
        "provenance": {"client": "ws-1", "harness": "claude-code"},
    }
    entry.update(fields)
    return entry


def _read(reader: Reader, store: dict[str, list[dict[str, Any]]]) -> set[str]:
    """The identifiers that `reader` may read from `store`, a list of entries for each scope."""
    found: set[str] = set()
    for scope, entries in store.items():
        rule = allowed_visibility(reader, scope)
        if rule is not None:
            found |= {e["identifier"] for e in entries if rule.admits(e)}
    return found


def _names(entries: Iterable[dict[str, Any]]) -> set[str]:
    return {e["identifier"] for e in entries}


STORE: dict[str, list[dict[str, Any]]] = {
    REPO: [
        _entry("repo-private"),
        _entry("repo-public", visibility="public", review_state="approved"),
        _entry(
            "repo-job-private",
            origin_class="job",
            review_state="approved",
            provenance={"client": "jobs", "harness": "job"},
        ),
        _entry(
            "repo-curator-private",
            origin_class="curator",
            review_state="approved",
            provenance={"client": "curator", "harness": "curator"},
        ),
        _entry("repo-ws-approved-private", review_state="approved"),
    ],
    OWNER: [
        _entry("owner-private"),
        _entry("owner-public", visibility="public", review_state="approved"),
    ],
    OTHER: [_entry("other-public", visibility="public", review_state="approved")],
}


def test_a_workstation_of_a_private_repository_reads_its_repository_and_the_owner_scope() -> None:
    reader = Reader(GateOrigin.WORKSTATION, "ws-1", REPO, repo_public=False)

    got = _read(reader, STORE)

    assert got == _names(STORE[REPO]) | _names(STORE[OWNER])
    assert "other-public" not in got


def test_a_workstation_of_a_public_repository_reads_public_entries_only_by_default() -> None:
    reader = Reader(GateOrigin.WORKSTATION, "ws-1", REPO, repo_public=True)

    assert _read(reader, STORE) == {"repo-public", "owner-public"}


def test_a_public_session_reads_private_entries_of_a_scope_that_the_call_names() -> None:
    reader = Reader(GateOrigin.WORKSTATION, "ws-1", REPO, repo_public=True, private_scope=REPO)

    got = _read(reader, STORE)

    assert _names(STORE[REPO]) <= got
    assert "owner-private" not in got
    assert "owner-public" in got


def test_a_named_private_scope_of_another_repository_is_read() -> None:
    reader = Reader(GateOrigin.WORKSTATION, "ws-1", REPO, repo_public=True, private_scope=OTHER)

    assert "other-public" in _read(reader, STORE)


def test_a_scope_of_another_repository_is_refused() -> None:
    reader = Reader(GateOrigin.WORKSTATION, "ws-1", REPO, repo_public=False)

    assert allowed_visibility(reader, OTHER) is None


def test_the_scope_names_ignore_case() -> None:
    reader = Reader(GateOrigin.WORKSTATION, "ws-1", "Org/A", repo_public=False)

    assert allowed_visibility(reader, REPO) is not None


def test_a_note_that_only_names_another_repository_can_be_public() -> None:
    """A repository name in the text does not make an entry private: only the gate sets `gate_private`."""
    note = _entry(
        "names-other",
        visibility="public",
        review_state="approved",
        body="The note names org/b and holds no private finding.",
    )
    reader = Reader(GateOrigin.WORKSTATION, "ws-1", REPO, repo_public=True)
    rule = allowed_visibility(reader, REPO)

    assert rule is not None
    assert rule.admits(note)


def _digest(harness: str, *, repo_public: bool = False, client: str = "ws-1") -> Reader:
    return Reader(
        GateOrigin.WORKSTATION,
        client,
        REPO,
        repo_public=repo_public,
        purpose=Purpose.START_DIGEST,
        harness=harness,
    )


def test_a_start_digest_holds_the_entries_of_the_client_from_other_harnesses() -> None:
    store = {REPO: [_entry("from-claude", provenance={"client": "ws-1", "harness": "claude-code"})]}

    assert _read(_digest("kilo"), store) == {"from-claude"}
    assert _read(_digest("antigravity"), store) == {"from-claude"}
    assert _read(_digest("claude-code"), store) == set()


def test_a_start_digest_holds_no_entry_of_another_client() -> None:
    store = {REPO: [_entry("from-ws-2", provenance={"client": "ws-2", "harness": "claude-code"})]}

    assert _read(_digest("kilo"), store) == set()


def test_a_start_digest_holds_no_job_entry_and_no_curator_entry() -> None:
    assert _read(_digest("kilo"), {REPO: STORE[REPO][2:4]}) == set()


def test_a_start_digest_of_a_public_repository_holds_no_private_finding() -> None:
    store = {
        REPO: [
            _entry("clean"),
            _entry("finding", gate_private=True),
        ]
    }

    assert _read(_digest("kilo", repo_public=True), store) == {"clean"}
    assert _read(_digest("kilo", repo_public=False), store) == {"clean", "finding"}


def test_a_marked_entry_stays_out_of_every_digest() -> None:
    store = {
        REPO: [
            _entry("injected", marks=["injection"]),
            _entry("action", marks=["action"]),
            _entry("plain"),
        ]
    }

    assert _read(_digest("kilo"), store) == {"plain"}


def _job(*, repo_public: bool) -> Reader:
    return Reader(GateOrigin.JOB, "jobs", REPO, repo_public=repo_public, purpose=Purpose.JOB_DIGEST)


def test_a_job_digest_of_a_public_repository_holds_approved_public_entries() -> None:
    got = _read(_job(repo_public=True), STORE)

    assert got == {"repo-public", "owner-public"}


def test_a_job_digest_of_a_private_repository_holds_its_own_job_and_curator_entries() -> None:
    got = _read(_job(repo_public=False), STORE)

    assert got == {"repo-public", "repo-job-private", "repo-curator-private", "owner-public"}


def test_a_job_digest_of_a_private_repository_never_holds_a_private_workstation_entry() -> None:
    got = _read(_job(repo_public=False), STORE)

    assert not got & {"repo-private", "repo-ws-approved-private", "owner-private"}


def test_a_job_digest_holds_no_entry_that_waits_for_review() -> None:
    store = {
        REPO: [
            _entry("waits", visibility="public", review_state="pending_review"),
            _entry("refused", visibility="public", review_state="refused"),
        ]
    }

    assert _read(_job(repo_public=True), store) == set()


def test_an_action_mark_keeps_an_entry_out_of_a_job_digest() -> None:
    store = {
        REPO: [_entry("marked", visibility="public", review_state="approved", marks=["action"])]
    }

    assert _read(_job(repo_public=True), store) == set()


def test_public_output_holds_public_entries_only() -> None:
    reader = Reader(GateOrigin.CURATOR, "curator", REPO, repo_public=False, purpose=Purpose.PUBLIC)

    assert _read(reader, STORE) == {"repo-public", "owner-public"}


def test_public_output_holds_no_public_entry_with_a_private_finding() -> None:
    store = {REPO: [_entry("leak", visibility="public", gate_private=True)]}
    reader = Reader(GateOrigin.CURATOR, "curator", REPO, repo_public=False, purpose=Purpose.PUBLIC)

    assert _read(reader, store) == set()
