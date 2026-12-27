"""The read commands of `devops brain` on a workstation that names the brain endpoint (#9694).

The endpoint is the real app behind the web fake. The working folder is a real git checkout, so the
session repository and the checkout hits come from git. `visibility` sets what GitHub and the RAG
index say of each repository, and a repository that it does not name is unknown.
"""

from __future__ import annotations

import json
import subprocess
from typing import TYPE_CHECKING, Any

import pytest
from typer.testing import CliRunner

from devops_cli.config.constants import CONST_EXIT_NO_INPUT, CONST_MCP_MAX_COMMAND_OUTPUT_CHARS
from devops_cli.config.defaults import DEFAULT_ROADMAP_BRAIN_ENTRY_MAX_BYTES
from devops_cli.main import app
from devops_cli.roadmap import brain_durable, brain_service
from tests.support.fakes.brain_endpoint import BRAIN_URL

if TYPE_CHECKING:
    from pathlib import Path

    from click.testing import Result

    from tests.support.fakes.brain_endpoint import BrainEndpointFake

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

REPO = "acme/widgets"
OTHER = "acme/secret"
WORD = "canary"
PRIVATE_HIT = {
    "source": "entries",
    "tier": "entries",
    "id": "entry:p1",
    "title": "private title",
    "snippet": '"private body"',
    "links": ["gh:acme/widgets#1"],
    "kind": "insight",
    "decision": "",
    "visibility": "private",
    "body": "```data origin=workstation\nprivate body\n```",
}
PUBLIC_HIT = {**PRIVATE_HIT, "id": "entry:p2", "title": "public title", "visibility": "public"}
INDEX_HIT = {
    "source": "index",
    "number": 7,
    "verdict": "partly",
    "checked_at": "2026-11-26T05:10:18+00:00",
    "state": "open",
    "tool": {"id": "github.com/acme/tool", "name": "Tool", "url": "https://github.com/acme/tool"},
    "sources": ["https://github.com/acme/tool"],
    "uses": [],
}
DOCS_HIT = {
    "source": "docs",
    "text": "a docs passage",
    "citation": {"path": "docs/a.md"},
    "sources": ["docs/a.md"],
}
DECISION_HIT = {
    "source": "decisions",
    "text": "a decision",
    "citation": {"path": "openspec/changes/archive/2026-01-01-1-example/design.md"},
    "sources": ["https://github.com/acme/widgets/blob/main/design.md"],
    "folder": "2026-01-01-1-example",
    "section": "Decisions > 1. One",
}


@pytest.fixture(autouse=True)
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A checkout of `REPO` with one tracked document, as the working folder."""
    root = tmp_path / "checkout"
    (root / "docs").mkdir(parents=True)
    (root / "docs" / "guide.md").write_text(f"The {WORD} line\n", encoding="utf-8")
    for args in (
        ("init", "-q"),
        ("config", "user.email", "ci@example.com"),
        ("config", "user.name", "CI"),
        ("remote", "add", "origin", f"https://github.com/{REPO}.git"),
        ("add", "."),
        ("commit", "-q", "-m", "init"),
    ):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
    monkeypatch.chdir(root)
    brain_service.reset_local_searches()
    return root


@pytest.fixture
def visibility(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """What the RAG index says of a repository. GitHub answers nothing, so a repository that the
    test does not name has an unknown visibility."""
    from devops_cli.ai.rag import ingest, scope

    known: dict[str, str] = {}
    monkeypatch.setattr(scope, "repository_visibility", known.get)
    monkeypatch.setattr(ingest, "github_visibility", lambda repo, runner: None)
    return known


def _run(*args: str) -> Result:
    return CliRunner().invoke(app, ["brain", *args])


def _payload(result: Result) -> dict[str, Any]:
    assert result.exit_code == 0, result.output
    return dict(json.loads(result.stdout))


def _sources(payload: dict[str, Any]) -> list[str]:
    return [record["source"] for record in payload["records"]]


# ── search ────────────────────────────────────────────────────────────────────────────────


def test_search_merges_the_answer_of_the_endpoint_with_the_checkout(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str]
) -> None:
    """With the URL set, the search asks the endpoint once. It keeps each record as the server gave
    it, and adds the `git grep` hits of the checkout after them."""
    visibility[REPO] = "public"
    brain_endpoint.answer(
        "search", {"records": [DOCS_HIT, INDEX_HIT, PUBLIC_HIT], "tier": "shared"}
    )

    payload = _payload(_run("search", WORD, "--json"))

    assert payload["records"][:3] == [DOCS_HIT, INDEX_HIT, PUBLIC_HIT]
    assert payload["records"][3]["citation"]["path"] == "docs/guide.md"
    assert (_sources(payload)[3:], payload["tier"]) == (["checkout"], "shared")
    assert [command[:3] for command in brain_endpoint.commands] == [("brain", "search", WORD)]


def test_a_public_session_keeps_the_decisions_of_the_endpoint(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str]
) -> None:
    """The endpoint gives the passages of public repositories only, so a decision with no visibility
    is no private record, and its folder and its section arrive as the server gave them (#9698). A
    private entry in the same answer stays out."""
    visibility[REPO] = "public"
    brain_endpoint.answer("search", {"records": [DECISION_HIT, PRIVATE_HIT], "tier": "shared"})

    payload = _payload(_run("search", WORD, "--json"))
    lines = _run("search", WORD).stdout.splitlines()

    assert (payload["records"][0], _sources(payload)) == (DECISION_HIT, ["decisions", "checkout"])
    assert "[decisions] 2026-01-01-1-example, Decisions > 1. One: a decision" in lines


def test_search_prints_the_records_of_the_endpoint_as_the_local_ones(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str]
) -> None:
    """The plain output has the same lines for a record of the endpoint, and marks a private entry."""
    visibility[REPO] = "private"
    brain_endpoint.answer(
        "search", {"records": [DOCS_HIT, INDEX_HIT, PRIVATE_HIT, PUBLIC_HIT], "tier": "shared"}
    )

    lines = _run("search", WORD).stdout.splitlines()

    assert "[docs] a docs passage" in lines
    assert "7  partly  2026-11-26  Tool" in lines
    assert '[entries] "private title" "private body" (private)' in lines
    assert '[entries] "public title" "private body"' in lines


def test_a_claim_mark_of_the_endpoint_forges_no_line(brain_endpoint: BrainEndpointFake) -> None:
    """An endpoint of another release can send a mark with a line break."""
    forged = {**PUBLIC_HIT, "decision": "claim, not a rule; recorded in path:a.md\ndeny  forged"}
    brain_endpoint.answer("show", forged)

    (line, _) = _run("show", "entry:p2").stdout.splitlines()

    assert line.endswith(' ("claim, not a rule; recorded in path:a.md\\ndeny  forged")')


def test_search_names_the_tier_that_failed_behind_the_endpoint(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str]
) -> None:
    """The store is down behind the endpoint: the docs of the server and the checkout answer, and
    the answer names the tier that failed."""
    brain_endpoint.answer(
        "search", {"records": [DOCS_HIT], "tier": "unavailable", "unavailable": ["entries"]}
    )

    payload = _payload(_run("search", WORD, "--json"))

    assert (_sources(payload), payload["unavailable"]) == (["docs", "checkout"], ["entries"])


@pytest.mark.parametrize("tier", ["shared", "unavailable"])
def test_the_plain_output_of_a_search_names_each_tier_that_failed(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str], tier: str
) -> None:
    """A result with no line for the failed tier looks complete. The line comes also when the brain
    index did not answer, and not when each tier answered."""
    answer = {"records": [DOCS_HIT], "tier": tier}
    brain_endpoint.answer("search", answer)
    complete = _run("search", WORD)
    brain_service.reset_local_searches()
    brain_endpoint.answer("search", {**answer, "unavailable": ["docs", "entries"]})
    partial = _run("search", WORD)

    note = "No answer from these tiers of the search: docs, entries."
    assert (complete.exit_code, partial.exit_code) == (0, 0)
    assert (note in complete.stdout, partial.stdout.count(note)) == (False, 1)
    assert partial.stdout.count("[docs] a docs passage") == 1


@pytest.mark.parametrize("outage", ["time_out", "http_502"])
def test_search_answers_from_the_checkout_while_the_endpoint_is_down(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str], outage: str
) -> None:
    """A timeout and a 5xx give the checkout hits and the tier `unavailable`. The next search sends
    no request."""
    if outage == "time_out":
        brain_endpoint.time_out()
    else:
        brain_endpoint.fail_with(502)

    first = _payload(_run("search", WORD, "--json"))
    second = _payload(_run("search", WORD, "--json"))

    assert [(_sources(p), p["tier"]) for p in (first, second)] == [
        (["checkout"], "unavailable")
    ] * 2
    assert len(brain_endpoint.requests) == 1


def test_search_gives_the_last_answer_of_the_process_while_the_endpoint_is_down(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str]
) -> None:
    """The local tier keeps the last answer of the endpoint, and an outage gives it marked
    `local`."""
    brain_endpoint.answer("search", {"records": [PUBLIC_HIT], "tier": "shared"})
    _run("search", WORD, "--json")
    brain_endpoint.time_out()

    payload = _payload(_run("search", WORD, "--json"))

    assert (_sources(payload), payload["tier"]) == (["entries", "checkout"], "local")


def test_the_local_tier_gives_no_private_entry_to_a_session_that_turned_public(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str]
) -> None:
    """The rule of the session applies again when the local tier answers."""
    visibility[REPO] = "private"
    brain_endpoint.answer("search", {"records": [PRIVATE_HIT], "tier": "shared"})
    before = _payload(_run("search", WORD, "--json"))
    visibility[REPO] = "public"
    brain_endpoint.time_out()

    after = _payload(_run("search", WORD, "--json"))

    assert (_sources(before), _sources(after)) == (["entries", "checkout"], ["checkout"])


def test_a_refused_credential_ends_each_read_with_both_settings(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str]
) -> None:
    """A 401 is a fault that a person repairs, so no read hides it behind the checkout hits."""
    brain_endpoint.fail_with(401)

    results = [
        _run("search", WORD),
        _run("show", "entry:p1"),
        _run("list"),
        _run("digest", "--harness", "kilo"),
    ]

    assert [result.exit_code for result in results] == [1] * 4
    assert all("roadmap.brain.token" in result.output for result in results)
    assert all("cloudflare.access.bypass_ips" in result.output for result in results)
    assert len(brain_endpoint.requests) == 4


# ── no URL ────────────────────────────────────────────────────────────────────────────────


@pytest.fixture
def nothing_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    """A process with no `roadmap.brain.url` and no store."""
    from devops_cli.valkey.cache import install_roadmap_state_tier

    monkeypatch.delenv("DEVOPS_CLI_ROADMAP_BRAIN_URL", raising=False)
    install_roadmap_state_tier(None)


@pytest.mark.usefixtures("nothing_configured", "visibility")
def test_search_with_no_url_answers_from_the_checkout_and_says_not_configured() -> None:
    """With no URL and no store the shared tier is `not configured`, which is no outage."""
    payload = _payload(_run("search", WORD, "--json"))
    plain = _run("search", WORD)

    assert (_sources(payload), payload["tier"]) == (["checkout"], "not configured")
    assert ("not configured" in plain.stdout, "roadmap.brain.url" in plain.stdout) == (True, True)


@pytest.mark.usefixtures("nothing_configured", "visibility")
@pytest.mark.parametrize(
    "args",
    [
        ("show", "entry:p1"),
        ("list",),
        ("digest", "--harness", "kilo"),
        ("add", "--title", "t", "--body", "b"),
        ("update", "entry:p1", "--body", "b"),
        ("feedback", "entry:p1", "--op", "stale"),
    ],
)
def test_each_other_command_with_no_url_says_not_configured(
    args: tuple[str, ...], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A read of one entry, a page, a digest and each write stop with `not configured`."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))
    result = _run(*args)

    assert (result.exit_code, "not configured" in result.output) == (1, True)


# ── the caller table of decision 5 ────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("session", "expected"),
    [("private", ["entry:p1", "entry:p2"]), ("public", ["entry:p2"]), (None, ["entry:p2"])],
)
def test_search_gives_a_private_entry_to_a_private_session_only(
    brain_endpoint: BrainEndpointFake,
    visibility: dict[str, str],
    session: str | None,
    expected: list[str],
) -> None:
    """The client drops each private entry that the server sends to a session of a public
    repository, and of a repository whose visibility nothing tells."""
    if session is not None:
        visibility[REPO] = session
    brain_endpoint.answer("search", {"records": [PRIVATE_HIT, PUBLIC_HIT], "tier": "shared"})

    result = _run("search", WORD, "--json")

    ids = [r["id"] for r in _payload(result)["records"] if r["source"] == "entries"]
    assert ids == expected
    assert ("private title" in result.output) == (session == "private")


def test_a_record_with_no_known_visibility_counts_as_private(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str]
) -> None:
    """An entry with no mark, a source that this client does not know and a docs passage that is
    marked private stay out of a public session."""
    visibility[REPO] = "public"
    unmarked = {name: value for name, value in PRIVATE_HIT.items() if name != "visibility"}
    unknown = {"source": "glossary", "text": "private text"}
    marked = {**DOCS_HIT, "visibility": "private"}
    brain_endpoint.answer("search", {"records": [unmarked, unknown, marked], "tier": "shared"})

    assert _sources(_payload(_run("search", WORD, "--json"))) == ["checkout"]


@pytest.mark.parametrize(
    ("session", "found"), [("private", True), ("public", False), (None, False)]
)
def test_show_gives_one_not_found_for_a_private_entry_and_an_unknown_id(
    brain_endpoint: BrainEndpointFake,
    visibility: dict[str, str],
    session: str | None,
    found: bool,
) -> None:
    """A public session cannot tell a private entry from an id that does not exist."""
    if session is not None:
        visibility[REPO] = session
    brain_endpoint.answer("show", PRIVATE_HIT)
    private = _run("show", "entry:p1")
    brain_endpoint.refuse_command("show", f"✗ The brain of {REPO} holds no entry entry:p1.")

    unknown = _run("show", "entry:p1")

    assert (private.exit_code, "private title" in private.output) == (
        0 if found else CONST_EXIT_NO_INPUT,
        found,
    )
    assert unknown.exit_code == CONST_EXIT_NO_INPUT
    # The log of the fake server goes to standard error, so only standard output is compared.
    assert found or (private.stdout, private.exit_code) == (unknown.stdout, unknown.exit_code)


ROWS = [
    {"identifier": "p1", "title": "private title", "visibility": "private"},
    {"identifier": "p2", "title": "public title", "visibility": "public"},
]


@pytest.mark.parametrize(
    ("session", "expected"), [("private", ["p1", "p2"]), ("public", ["p2"]), (None, ["p2"])]
)
def test_list_gives_a_private_row_to_a_private_session_only(
    brain_endpoint: BrainEndpointFake,
    visibility: dict[str, str],
    session: str | None,
    expected: list[str],
) -> None:
    """The client asks for the visibility and the scope of each row, drops the private ones and gives
    only the fields that the caller named."""
    if session is not None:
        visibility[REPO] = session
    brain_endpoint.answer("list", {"entries": ROWS, "next_cursor": "c1"})

    payload = _payload(_run("list", "--fields", "identifier", "--cursor", "c0", "--json"))

    assert payload == {
        "entries": [{"identifier": identifier} for identifier in expected],
        "next_cursor": "c1",
    }
    sent = brain_endpoint.commands[0]
    assert sent[sent.index("--fields") + 1] == "identifier,visibility,scope"
    assert sent[sent.index("--cursor") + 1] == "c0"


@pytest.mark.parametrize("session", ["public", None])
@pytest.mark.parametrize("target", ["private", None])
@pytest.mark.parametrize(
    "args", [("search", WORD), ("show", "entry:p1"), ("list",), ("digest", "--harness", "kilo")]
)
def test_a_public_session_reads_no_repository_that_is_not_public(
    brain_endpoint: BrainEndpointFake,
    visibility: dict[str, str],
    session: str | None,
    target: str | None,
    args: tuple[str, ...],
) -> None:
    """The server takes the repository of the call as the session, so `--repo` of a private
    repository would open its private entries. The client sends no such call."""
    visibility.update({k: v for k, v in ((REPO, session), (OTHER, target)) if v is not None})

    result = _run(*args, "--repo", OTHER)

    assert (result.exit_code, brain_endpoint.requests) == (1, [])
    assert OTHER in result.output


@pytest.mark.parametrize(("session", "target"), [("private", "private"), ("public", "public")])
def test_a_read_of_another_repository_that_the_session_may_see_goes_out(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str], session: str, target: str
) -> None:
    """A private session reads each repository, and a public session reads a public one."""
    visibility.update({REPO: session, OTHER: target})
    brain_endpoint.answer("search", {"records": [PUBLIC_HIT], "tier": "shared"})

    assert _sources(_payload(_run("search", WORD, "--json", "--repo", OTHER))) == ["entries"]


def test_a_folder_that_is_no_checkout_counts_as_a_public_session(
    brain_endpoint: BrainEndpointFake,
    visibility: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no session repository, the client keeps each private entry back, also for a repository
    that is public."""
    monkeypatch.chdir(tmp_path)
    visibility[OTHER] = "public"
    brain_endpoint.answer("search", {"records": [PRIVATE_HIT, PUBLIC_HIT], "tier": "shared"})

    payload = _payload(_run("search", WORD, "--json", "--repo", OTHER))

    assert [record["id"] for record in payload["records"]] == ["entry:p2"]


def test_github_tells_the_visibility_when_the_rag_index_does_not(
    brain_endpoint: BrainEndpointFake,
    visibility: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A workstation with no RAG index asks GitHub, so a private session still reads its entries."""
    from devops_cli.ai.rag import ingest

    monkeypatch.setattr(ingest, "github_visibility", lambda repo, runner: "private")
    brain_endpoint.answer("search", {"records": [PRIVATE_HIT], "tier": "shared"})

    assert _sources(_payload(_run("search", WORD, "--json"))) == ["entries", "checkout"]


def test_github_decides_when_the_rag_index_still_says_private(
    brain_endpoint: BrainEndpointFake,
    visibility: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The index keeps the visibility of the last ingest. A repository that turned public after it
    gets no private entry."""
    from devops_cli.ai.rag import ingest

    visibility[REPO] = "private"
    monkeypatch.setattr(ingest, "github_visibility", lambda repo, runner: "public")
    brain_endpoint.answer("search", {"records": [PRIVATE_HIT], "tier": "shared"})

    assert _sources(_payload(_run("search", WORD, "--json"))) == ["checkout"]


def test_a_failed_visibility_lookup_keeps_private_entries_back(
    brain_endpoint: BrainEndpointFake,
    visibility: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A GitHub login that fails, or a rate limit, tells nothing. The session then counts as public,
    and the read goes on."""
    from devops_cli.ai.rag import ingest
    from devops_cli.exceptions.git import GitHubOperationError

    def fail(repo: str, runner: object) -> str:
        raise GitHubOperationError("no login")

    monkeypatch.setattr(ingest, "github_visibility", fail)
    brain_endpoint.answer("search", {"records": [PRIVATE_HIT, PUBLIC_HIT], "tier": "shared"})

    records = _payload(_run("search", WORD, "--json"))["records"]

    assert [record.get("id") for record in records] == ["entry:p2", None]


def test_a_public_answer_asks_nothing_for_the_visibility(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A search whose records are all public sends no request to GitHub or to the RAG index."""
    from devops_cli.ai.rag import ingest, scope

    asked: list[str] = []
    monkeypatch.setattr(ingest, "github_visibility", lambda repo, runner: asked.append(repo))
    monkeypatch.setattr(scope, "repository_visibility", asked.append)
    brain_endpoint.answer("search", {"records": [PUBLIC_HIT], "tier": "shared"})

    _run("search", WORD, "--json")

    assert asked == []


# ── digest ────────────────────────────────────────────────────────────────────────────────

DIGEST = {
    "harness": "kilo",
    "lines": ["- entry:p2 [insight] ..."],
    "text": "- entry:p2 [insight] ...",
}


def _digest(*extra: str) -> Result:
    return _run("digest", "--harness", "kilo", *extra)


@pytest.mark.parametrize("cause", ["outage", "store_down"])
def test_a_digest_gives_the_last_one_marked_stale_while_the_brain_is_down(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str], cause: str
) -> None:
    """The last digest stays in the state folder of the user. An outage of the endpoint and of its
    store give it, marked `stale` with the time of the read."""
    brain_endpoint.answer("digest", DIGEST)
    fresh = _payload(_digest("--json"))
    if cause == "outage":
        brain_endpoint.time_out()
    else:
        brain_endpoint.refuse_command("digest", "The brain store failed HGETALL: ValkeyError")

    stale = _payload(_digest("--json"))
    plain = _digest()

    assert fresh == DIGEST
    assert {name: stale[name] for name in DIGEST} == DIGEST
    assert (stale["stale"], bool(stale["read_at"])) == (True, True)
    assert (plain.stdout, stale["read_at"] in plain.stderr) == (DIGEST["text"] + "\n", True)


def test_a_digest_with_no_earlier_one_reports_the_outage(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str]
) -> None:
    """The digest of another harness or of another size is no answer for this call."""
    brain_endpoint.answer("digest", DIGEST)
    _digest()
    brain_endpoint.time_out()

    other = _run("digest", "--harness", "claude-code")
    smaller = _digest("--max-chars", "10")

    assert (other.exit_code, smaller.exit_code) == (1, 1)
    assert "unavailable" in other.output


@pytest.mark.parametrize("then", ["public", None])
def test_a_digest_of_a_private_time_does_not_come_back_in_a_public_session(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str], then: str | None
) -> None:
    """The lines of a digest carry no visibility. So a digest that was read while the repository was
    not known as public is not given once the repository is public or unknown."""
    visibility[REPO] = "private"
    brain_endpoint.answer("digest", DIGEST)
    _digest()
    brain_endpoint.time_out()
    while_private = _digest()
    visibility.clear()
    visibility.update({} if then is None else {REPO: then})

    later = _digest()

    assert (while_private.exit_code, later.exit_code) == (0, 1)
    assert "entry:p2" not in later.output


def test_the_kept_digest_is_readable_by_the_user_only(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str]
) -> None:
    """The file can hold private entries, so no other user of the host reads it."""
    from devops_cli.roadmap.brain_client import state_file

    brain_endpoint.answer("digest", DIGEST)
    _digest()

    [path] = state_file("digest", "x").parent.glob("digest-*.json")
    assert path.stat().st_mode & 0o077 == 0


# ── errors, dry run and the stdio server ──────────────────────────────────────────────────


@pytest.mark.parametrize("args", [("show", "entry:p2"), ("list",)])
def test_a_read_with_no_local_copy_reports_the_outage(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str], args: tuple[str, ...]
) -> None:
    """One entry and a page have no local tier, so they stop with `unavailable`."""
    brain_endpoint.time_out()

    result = _run(*args)

    assert (result.exit_code, "unavailable" in result.output) == (1, True)


def test_a_repository_that_is_no_owner_and_name_sends_no_request(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str]
) -> None:
    """A path in `--repo` never becomes a path of the GitHub API or an argument of the server."""
    result = _run("search", WORD, "--repo", "acme/../../user")

    assert (result.exit_code, brain_endpoint.requests) == (1, [])


@pytest.mark.parametrize(
    "args",
    [
        ("search", WORD),
        ("show", "entry:p1"),
        ("list",),
        ("digest", "--harness", "kilo"),
        ("add", "--title", "t", "--body", "b"),
        ("update", "entry:p1", "--body", "b"),
        ("feedback", "entry:p1", "--op", "stale"),
    ],
)
def test_a_dry_run_sends_no_request(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str], args: tuple[str, ...]
) -> None:
    """Each command prints its plan. The plan of a read names the request to the endpoint."""
    result = _run(*args, "--dry-run")

    assert (result.exit_code, brain_endpoint.requests) == (0, [])
    if args[0] in {"search", "show", "list", "digest"}:
        assert BRAIN_URL in "".join(result.output.split())


def test_the_stdio_brain_search_tool_reads_the_endpoint(
    brain_endpoint: BrainEndpointFake,
    visibility: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The stdio tool starts `devops brain search`, and that command gives the answer of the
    endpoint after one tool call."""
    import asyncio

    from devops_cli.ai.mcp import server
    from tests.support.mcp_client import call_tool

    started: list[list[str]] = []

    def keep(cmd: list[str], **_: Any) -> str:
        started.append(cmd)
        return "{}"

    with monkeypatch.context() as patch:
        # The tools of the fake endpoint start their commands with the same function.
        patch.setattr(server, "_run_mcp_cmd", keep)
        asyncio.run(call_tool("brain_search", {"text": WORD, "repo": REPO}))
    [command] = started
    brain_endpoint.answer("search", {"records": [PUBLIC_HIT], "tier": "shared"})

    payload = _payload(_run(*command[command.index("brain") + 1 :]))

    assert _sources(payload) == ["entries", "checkout"]
    assert len(brain_endpoint.commands) == 1


# ── long answers (#11720) ─────────────────────────────────────────────────────────────────

# JSON writes this character with 6 characters, and a JSON string in a JSON string with 7. No other
# byte of a text becomes longer.
_LONGEST = "\x01"


def _largest_record(number: int) -> dict[str, Any]:
    """The record of a search for the largest entry that the brain takes."""
    body = json.dumps(_LONGEST * DEFAULT_ROADMAP_BRAIN_ENTRY_MAX_BYTES)
    return {
        **PUBLIC_HIT,
        "id": f"entry:{number:016d}",
        "title": _LONGEST * 200,
        "snippet": json.dumps(_LONGEST * 240),
        "links": [f"url:https://example.com/{link}/{'a' * 170}" for link in range(20)],
        "body": f"```data origin=workstation\n{body}\n```",
    }


def _long_answer(command: str) -> tuple[tuple[str, ...], dict[str, Any]]:
    """The arguments of a read command, and the longest answer that the server has for them."""
    if command == "search":
        hits = brain_service._MAX_HITS_PER_LIST
        return ("nowhere",), {
            "records": [_largest_record(n) for n in range(hits)],
            "tier": "shared",
        }
    if command == "show":
        return ("entry:1",), _largest_record(1)
    if command == "list":
        row = {**dict.fromkeys(brain_durable.LIST_FIELDS, "a" * 40), "title": _LONGEST * 200}
        row["visibility"] = "public"
        rows = [{**row, "identifier": f"{n:016d}"} for n in range(brain_durable.LIST_MAX_LIMIT)]
        fields = ("--limit", "200", "--fields", ",".join(brain_durable.LIST_FIELDS))
        return fields, {"entries": rows, "next_cursor": f"{REPO}|{rows[-1]['identifier']}"}
    lines = [json.dumps(_LONGEST * 16)] * 81
    text = "\n".join(lines).ljust(brain_durable.DIGEST_MAX_CHARS, "a")
    return ("--harness", "codex"), {"harness": "codex", "lines": text.split("\n"), "text": text}


@pytest.mark.parametrize("command", ["search", "show", "list", "digest"])
def test_the_longest_answer_of_the_endpoint_arrives_whole(
    brain_endpoint: BrainEndpointFake, visibility: dict[str, str], command: str
) -> None:
    """10 records with a body of 16 KiB, one such entry, 200 rows and a digest of 8,000 characters:
    the client gets each of them as the command of the server gave it."""
    visibility[REPO] = "public"
    arguments, value = _long_answer(command)
    brain_endpoint.answer(command, value)

    assert _payload(_run(command, *arguments, "--json")) == value


@pytest.mark.parametrize("command", ["search", "show", "list", "digest"])
def test_a_cut_answer_is_an_error_and_not_a_shorter_answer(
    brain_endpoint: BrainEndpointFake,
    visibility: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    command: str,
) -> None:
    """An endpoint of a release before #11720 cuts each answer at 4,000 characters. It drops records
    of a list, and an object that is too long after that becomes a text that is no JSON."""
    from devops_cli.ai.mcp import brain_endpoint as server

    monkeypatch.setattr(
        server, "CONST_MCP_MAX_BRAIN_OUTPUT_CHARS", CONST_MCP_MAX_COMMAND_OUTPUT_CHARS
    )
    visibility[REPO] = "public"
    arguments, value = _long_answer(command)
    brain_endpoint.answer(command, value)

    result = _run(command, *arguments, "--json")

    assert (result.exit_code, result.stdout) == (1, "")
    assert "is not complete" in " ".join(result.output.split())
