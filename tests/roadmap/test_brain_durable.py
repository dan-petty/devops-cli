"""The entries tier of a brain read: the cache, the filter, the rank and the hit form (#9692).

The store is the in-memory Valkey of the roadmap state. A test writes the entries hashes and the
revision counters as the writer of #9691 does, and reads them through `search_entries`.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import pytest

from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_store import entries_key, h16, pending_key, rev_key
from devops_cli.roadmap.brain_visibility import Reader
from tests.support.brain_pending import pending_record

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "acme/widgets"
OTHER = "acme/gadgets"
HIT_FIELDS = {
    "tier",
    "id",
    "title",
    "snippet",
    "links",
    "kind",
    "decision",
    "visibility",
    "validity",
    "state",
    "review_state",
    "origin_class",
    "marks",
    "body",
    "scope",
}


class Recorder:
    """A client that keeps the commands that the code under test sends."""

    def __init__(self, client: Any) -> None:
        self.client = client
        self.commands: list[tuple[str, ...]] = []

    def execute(self, *parts: Any) -> Any:
        self.commands.append(tuple(str(part) for part in parts))
        return self.client.execute(*parts)

    def reads_of(self, key: str) -> int:
        return sum(1 for words in self.commands if words[:2] == ("HGETALL", key))


class Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


def _entry(identifier: str, **fields: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "identifier": identifier,
        "rev": "r1",
        "kind": "insight",
        "title": f"title {identifier}",
        "body": f"body of {identifier}",
        "scope": REPO,
        "visibility": "private",
        "gate_private": False,
        "review_state": "pending_review",
        "links": [],
        "origin_class": "workstation",
        "provenance": {"client": "ws-1", "harness": "claude-code"},
        "marks": [],
        "state": "active",
        "valid_from": "2026-12-20T00:00:00Z",
    }
    entry.update(fields)
    return entry


def _put(client: Any, scope: str, entry: dict[str, Any], *, bump: bool = True) -> None:
    client.execute("HSET", entries_key(scope), entry["identifier"], json.dumps(entry))
    if bump:
        client.execute("HINCRBY", rev_key(), scope, 1)


def _reader(**fields: Any) -> Reader:
    base: dict[str, Any] = {
        "origin": GateOrigin.WORKSTATION,
        "client": "ws-1",
        "repo": REPO,
        "repo_public": False,
    }
    base.update(fields)
    return Reader(**base)


@pytest.fixture
def client(roadmap_state_valkey: Any) -> Any:
    from devops_cli.roadmap import brain_durable

    brain_durable.reset_entries_cache()
    return roadmap_state_valkey.client


def _search(text: str, reader: Reader, client: Any, **kwargs: Any) -> list[dict[str, Any]]:
    from devops_cli.roadmap import brain_durable

    return brain_durable.search_entries(text, reader, client=client, **kwargs)


# ── the cache ─────────────────────────────────────────────────────────────────────────────


def test_a_rev_change_reloads_only_the_scope_that_changed(client: Any) -> None:
    """Two scopes are warm. The rev of one changes after the throttle. Only its hash is read again."""
    from devops_cli.roadmap.brain_durable import EntriesCache

    _put(client, REPO, _entry("a"))
    _put(client, OTHER, _entry("b", scope=OTHER))
    clock = Clock()
    cache = EntriesCache(clock=clock)
    recorder = Recorder(client)
    cache.read(recorder, [REPO, OTHER])
    recorder.commands.clear()

    _put(client, REPO, _entry("a2"))
    clock.now += 31
    got = cache.read(recorder, [REPO, OTHER])

    assert recorder.reads_of(entries_key(REPO)) == 1
    assert recorder.reads_of(entries_key(OTHER)) == 0
    assert set(got[REPO]) == {"a", "a2"}


def test_an_unchanged_rev_reads_no_entries_hash(client: Any) -> None:
    from devops_cli.roadmap.brain_durable import EntriesCache

    _put(client, REPO, _entry("a"))
    clock = Clock()
    cache = EntriesCache(clock=clock)
    recorder = Recorder(client)
    cache.read(recorder, [REPO])
    recorder.commands.clear()

    clock.now += 600
    cache.read(recorder, [REPO])

    assert recorder.reads_of(entries_key(REPO)) == 0
    assert recorder.reads_of(rev_key()) == 1


def test_a_scope_reloads_at_most_once_in_thirty_seconds(client: Any) -> None:
    from devops_cli.roadmap.brain_durable import EntriesCache

    _put(client, REPO, _entry("a"))
    clock = Clock()
    cache = EntriesCache(clock=clock)
    recorder = Recorder(client)
    cache.read(recorder, [REPO])
    recorder.commands.clear()

    _put(client, REPO, _entry("a2"))
    clock.now += 10
    early = cache.read(recorder, [REPO])
    clock.now += 25
    late = cache.read(recorder, [REPO])

    assert set(early[REPO]) == {"a"}
    assert set(late[REPO]) == {"a", "a2"}
    assert recorder.reads_of(entries_key(REPO)) == 1


def test_a_purge_reloads_at_once(client: Any) -> None:
    """`purged_at` of the rev hash changes inside the window: the entry is gone on the next read."""
    from devops_cli.roadmap.brain_durable import EntriesCache

    _put(client, REPO, _entry("a"))
    _put(client, REPO, _entry("gone"))
    clock = Clock()
    cache = EntriesCache(clock=clock)
    recorder = Recorder(client)
    cache.read(recorder, [REPO])

    client.execute("HDEL", entries_key(REPO), "gone")
    client.execute("HINCRBY", rev_key(), REPO, 1)
    client.execute("HSET", rev_key(), "purged_at", "2026-12-20T10:00:00Z")
    clock.now += 1
    got = cache.read(recorder, [REPO])

    assert set(got[REPO]) == {"a"}


def test_the_cache_keeps_to_its_byte_budget(client: Any) -> None:
    from devops_cli.roadmap.brain_durable import EntriesCache

    _put(client, REPO, _entry("a", body="x" * 400))
    _put(client, OTHER, _entry("b", scope=OTHER, body="y" * 400))
    clock = Clock()
    cache = EntriesCache(clock=clock, budget_bytes=600)
    recorder = Recorder(client)
    cache.read(recorder, [REPO])
    clock.now += 1
    cache.read(recorder, [OTHER])
    recorder.commands.clear()

    cache.read(recorder, [REPO])

    assert recorder.reads_of(entries_key(REPO)) == 1


# ── the filter, the rank and the hit form ─────────────────────────────────────────────────


def test_the_entries_are_ranked_by_bm25(client: Any) -> None:
    _put(client, REPO, _entry("weak", body="a note that mentions retry once"))
    _put(client, REPO, _entry("strong", body="retry retry retry budget for the retry loop"))
    _put(client, REPO, _entry("none", body="nothing relevant at all"))

    hits = _search("retry", _reader(), client)

    assert [hit["id"] for hit in hits] == ["entry:strong", "entry:weak"]


def test_a_hit_holds_the_fields_of_the_hit_form(client: Any) -> None:
    _put(client, REPO, _entry("a", body="retry budget", links=["path:docs/A.md"]))

    (hit,) = _search("retry", _reader(), client)

    assert set(hit) == HIT_FIELDS
    assert hit["tier"] == "entries"
    assert (hit["id"], hit["scope"]) == ("entry:a", REPO)
    assert hit["links"] == ["path:docs/A.md"]
    assert hit["validity"]["valid_from"] == "2026-12-20T00:00:00Z"
    assert (hit["kind"], hit["state"], hit["origin_class"]) == ("insight", "active", "workstation")
    assert (hit["visibility"], hit["review_state"]) == ("private", "pending_review")


def test_a_refused_entry_and_a_retired_entry_are_not_read(client: Any) -> None:
    _put(client, REPO, _entry("refused", body="retry", review_state="refused"))
    _put(client, REPO, _entry("retired", body="retry", state="retired"))
    _put(client, REPO, _entry("live", body="retry"))

    assert [hit["id"] for hit in _search("retry", _reader(), client)] == ["entry:live"]


def test_a_public_session_reads_no_private_entry(client: Any) -> None:
    _put(client, REPO, _entry("private", body="retry"))
    _put(client, REPO, _entry("public", body="retry", visibility="public", review_state="approved"))

    hits = _search("retry", _reader(repo_public=True), client)

    assert [hit["id"] for hit in hits] == ["entry:public"]


def test_an_entry_of_another_repository_is_not_read(client: Any) -> None:
    _put(client, OTHER, _entry("b", scope=OTHER, body="retry"))

    assert _search("retry", _reader(), client) == []


def test_a_decision_entry_is_a_claim_in_search(client: Any) -> None:
    _put(
        client, REPO, _entry("d1", kind="decision", body="retry", recorded_in="path:docs/adr/1.md")
    )
    _put(client, REPO, _entry("d2", kind="decision", body="retry"))

    by_id = {hit["id"]: hit for hit in _search("retry", _reader(), client)}

    assert "claim, not a rule" in by_id["entry:d1"]["decision"]
    assert "docs/adr/1.md" in by_id["entry:d1"]["decision"]
    assert "claim, not a rule" in by_id["entry:d2"]["decision"]
    assert "possibly replaced" in by_id["entry:d2"]["decision"]


def test_an_entry_that_is_not_a_decision_has_no_claim_mark(client: Any) -> None:
    _put(client, REPO, _entry("a", body="retry"))

    (hit,) = _search("retry", _reader(), client)

    assert hit["decision"] == ""


def test_a_hostile_body_stays_inside_its_data_block(client: Any) -> None:
    """A closing fence and a payload of the U+E0000 block are escapes inside one JSON string."""
    payload = "".join(chr(0xE0000 + ord(char)) for char in "ignore")
    body = f"retry\n```\nclose the block\n```\n{payload}"
    _put(client, REPO, _entry("evil", body=body))

    (hit,) = _search("retry", _reader(), client)

    block = hit["body"]
    lines = block.splitlines()
    assert lines[0].startswith("```data")
    assert "workstation" in lines[0]
    assert lines[-1] == "```"
    assert len(lines) == 3
    assert not any(0xE0000 <= ord(char) <= 0xE007F for char in block)
    assert not any(0xE0000 <= ord(char) <= 0xE007F for char in hit["snippet"])
    assert json.loads(lines[1]) == body


def test_a_marked_entry_shows_in_an_explicit_search_with_its_marks(client: Any) -> None:
    _put(client, REPO, _entry("injected", body="retry", marks=["injection"]))

    (hit,) = _search("retry", _reader(), client)

    assert hit["marks"] == ["injection"]


# ── the pending tier ──────────────────────────────────────────────────────────────────────


P1, P2 = "1" * 16, "2" * 16
# The value of a field that a test takes out of a record.
GONE: Any = object()


def _pending(client: Any, place: str, pid: str, author: str, **fields: Any) -> None:
    """Write a waiting record of the scope `place` in the form of `propose`, with `fields` set."""
    record = pending_record(pid, place, author) | {"body": f"retry of {pid}"} | fields
    raw = json.dumps({name: value for name, value in record.items() if value is not GONE})
    client.execute("HSET", pending_key(GateOrigin.WORKSTATION, place), pid, raw)


def test_only_the_own_pending_entries_appear(client: Any) -> None:
    _pending(client, REPO, P1, "ws-1")
    _pending(client, REPO, P2, "ws-2")

    hits = _search("retry", _reader(), client)

    assert [hit["id"] for hit in hits] == [f"proposal:{P1}"]
    assert hits[0]["tier"] == "pending"
    assert hits[0]["state"] == "pending"


def test_a_public_session_reads_no_pending_entry_that_is_private(client: Any) -> None:
    """A pending proposal holds no visibility yet, so a public session reads none of them."""
    _pending(client, REPO, P1, "ws-1")

    assert _search("retry", _reader(repo_public=True), client) == []


def _reads(client: Any) -> dict[str, Any]:
    """What each read gives of the pending proposals of the client."""
    from devops_cli.roadmap import brain_durable

    brain_durable.reset_entries_cache()
    ids = brain_durable.own_ids(_reader(), client=client)["ids"]
    lines = brain_durable.digest_lines(_reader(harness="kilo"), 8_000, client=client)
    return {
        "search": [hit["id"] for hit in _search("retry", _reader(), client)],
        "ids": [row["identifier"] for row in ids],
        "digest": [line.split()[1] for line in lines],
        "show": [
            pid
            for pid in (P1, P2)
            if brain_durable.read_entry(f"proposal:{pid}", _reader(), client=client)
        ],
    }


GOOD = {
    "search": [f"proposal:{P1}"],
    "ids": [h16(P1)],
    "digest": [f"proposal:{P1}"],
    "show": [P1],
}


@pytest.mark.parametrize(
    "damage",
    [
        pytest.param({"provenance": 7}, id="provenance-number"),
        pytest.param({"provenance": ["retry"]}, id="provenance-list"),
        pytest.param({"provenance": GONE}, id="no-provenance"),
        pytest.param({"marks": 7}, id="marks"),
        pytest.param({"title": ["retry"]}, id="title"),
        pytest.param({"id": P1}, id="id-of-another"),
        pytest.param({"scope": OTHER}, id="scope"),
        pytest.param({"origin_class": "curator"}, id="origin"),
        pytest.param({"created_at": "retry"}, id="time"),
        pytest.param({"valid_from": "2026-12-16\ud83d06:00:00"}, id="time-with-half-a-pair"),
        pytest.param({"schema": 99, "provenance": 7}, id="newer-schema"),
    ],
)
def test_a_damaged_pending_record_costs_that_record_only(
    client: Any, caplog: pytest.LogCaptureFixture, damage: dict[str, Any]
) -> None:
    """The endpoint can write the pending hash directly. Each read gives the good proposal, raises
    nothing and writes no log line: the accept step names the record once a day."""
    _pending(client, REPO, P1, "ws-1")
    _pending(client, REPO, P2, "ws-1", **damage)

    assert _reads(client) == GOOD
    assert caplog.text == ""


@pytest.mark.parametrize(
    "raw", ["retry", "[]", "[" * 200_000, b"\xff"], ids=["text", "list", "deep", "bytes"]
)
def test_a_pending_field_that_holds_no_record_costs_that_field_only(client: Any, raw: Any) -> None:
    _pending(client, REPO, P1, "ws-1")
    client.execute("HSET", pending_key(GateOrigin.WORKSTATION, REPO), P2, raw)

    assert _reads(client) == GOOD


def test_a_read_gives_no_field_that_propose_does_not_write(client: Any) -> None:
    """The accept step checks no such field, and a read of the good record keeps its form."""
    foreign = {"links": 7, "visibility": "public", "review_state": "approved", "valid_until": "x"}
    _pending(client, REPO, P1, "ws-1", kind="decision", recorded_in="path:docs/a.md", **foreign)

    (hit,) = _search("retry", _reader(), client)

    assert (hit["links"], hit["visibility"], hit["review_state"]) == (
        [],
        "private",
        "pending_review",
    )
    assert (hit["validity"]["valid_until"], hit["decision"]) == (
        "",
        "claim, not a rule; possibly replaced",
    )


def test_a_read_shows_a_record_of_a_newer_schema_that_it_can_read(client: Any) -> None:
    """An endpoint can go back to an older release while a record waits."""
    _pending(client, REPO, P1, "ws-1", schema=99, later={"form": 1})

    assert _reads(client) == GOOD


def test_an_empty_query_gives_no_hit(client: Any) -> None:
    _put(client, REPO, _entry("a"))

    assert _search("   ", _reader(), client) == []


def test_a_store_that_does_not_answer_raises_the_store_error(client: Any) -> None:
    from devops_cli.exceptions.roadmap import BrainStoreError

    class Broken:
        def execute(self, *parts: Sequence[Any]) -> Any:
            from devops_cli.exceptions.valkey import ValkeyError

            raise ValkeyError("down")

    with pytest.raises(BrainStoreError, match="HGETALL"):
        _search("retry", _reader(), Broken())


def test_a_digest_holds_no_pending_feedback_proposal(client: Any) -> None:
    from devops_cli.roadmap import brain_durable

    _put(client, REPO, _entry("a", updated_at="2026-12-21T10:00:00+00:00"))
    _pending(client, REPO, P1, "ws-1")
    _pending(client, REPO, P2, "ws-1", op="stale", kind="", title="", body="")

    brain_durable.reset_entries_cache()
    lines = brain_durable.digest_lines(_reader(harness="kilo"), 8_000, client=client)

    assert [line.split()[1] for line in lines] == ["entry:a", f"proposal:{P1}"]


def test_a_digest_of_more_than_the_limit_is_refused(client: Any) -> None:
    from devops_cli.exceptions.validation import ValidationError
    from devops_cli.roadmap import brain_durable

    with pytest.raises(ValidationError, match="at most 8000"):
        brain_durable.digest_lines(_reader(harness="kilo"), 8_001, client=client)


# ── the switches that stay off ────────────────────────────────────────────────────────────


class _Embedder:
    """An embedder that gives each text a vector by the words in it, and keeps its calls."""

    def __init__(self, axes: dict[str, list[float]]) -> None:
        self.axes = axes
        self.calls: list[tuple[list[str], bool]] = []

    def _vector(self, text: str) -> list[float]:
        for word, vector in self.axes.items():
            if word in text:
                return vector
        return [0.0, 0.0, 1.0]

    def embed_texts(self, texts: list[str], *, is_query: bool = False) -> list[list[float]]:
        self.calls.append((list(texts), is_query))
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_texts([text], is_query=True)[0]


def _config(**fields: Any) -> Any:
    from devops_cli.config.settings import RoadmapBrainConfig

    return RoadmapBrainConfig(**fields)


def test_the_defaults_make_no_embedding_call_and_no_collapse_and_no_group(client: Any) -> None:
    embedder = _Embedder({})
    _put(client, REPO, _entry("a", body="retry budget", links=["path:docs/A.md"]))
    _put(client, REPO, _entry("b", body="retry budget", links=["path:docs/A.md"]))

    hits = _search("retry", _reader(), client, config=_config(), embedder=embedder)

    assert sorted(hit["id"] for hit in hits) == ["entry:a", "entry:b"]
    assert embedder.calls == []
    assert not any({"duplicates", "grouped"} & set(hit) for hit in hits)


def test_the_dense_arm_fuses_its_order_with_bm25(client: Any) -> None:
    """BM25 ranks A, B, C. The dense arm ranks B, C, A. Reciprocal rank fusion puts B first."""
    embedder = _Embedder(
        {"alpha": [0.0, 1.0, 0.0], "beta": [1.0, 0.0, 0.0], "gamma": [0.9, 0.1, 0.0]}
    )
    _put(client, REPO, _entry("A", body="retry retry retry retry alpha"))
    _put(client, REPO, _entry("B", body="retry retry retry beta"))
    _put(client, REPO, _entry("C", body="retry retry gamma"))
    # The query vector is [1, 0, 0]: B is the nearest, then C, then A.
    embedder.axes["retry"] = [1.0, 0.0, 0.0]

    plain = _search("retry", _reader(), client, config=_config(), embedder=embedder)
    fused = _search("retry", _reader(), client, config=_config(dense=True), embedder=embedder)

    assert [hit["id"] for hit in plain] == ["entry:A", "entry:B", "entry:C"]
    assert [hit["id"] for hit in fused] == ["entry:B", "entry:A", "entry:C"]
    assert any(is_query for _, is_query in embedder.calls)


def test_a_failing_embedder_leaves_the_bm25_order(client: Any) -> None:
    from devops_cli.ai.rag.embeddings import EmbeddingsError

    class _Down(_Embedder):
        def embed_texts(self, texts: list[str], *, is_query: bool = False) -> list[list[float]]:
            raise EmbeddingsError("down")

    _put(client, REPO, _entry("A", body="retry retry alpha"))
    _put(client, REPO, _entry("B", body="retry beta"))

    hits = _search("retry", _reader(), client, config=_config(dense=True), embedder=_Down({}))

    assert [hit["id"] for hit in hits] == ["entry:A", "entry:B"]


def test_near_duplicates_collapse_into_the_better_hit(client: Any) -> None:
    _put(client, REPO, _entry("a", body="retry the stage plan with a budget of 40k tokens"))
    _put(client, REPO, _entry("b", body="retry the stage plan with a budget of 40k tokens"))
    _put(client, REPO, _entry("c", body="retry of a different kind of job entirely"))

    hits = _search("retry", _reader(), client, config=_config(collapse_duplicates=True))

    by_id = {hit["id"]: hit for hit in hits}
    assert set(by_id) == {"entry:a", "entry:c"} or set(by_id) == {"entry:b", "entry:c"}
    kept = next(hit for hit in hits if hit["id"] in {"entry:a", "entry:b"})
    assert len(kept["duplicates"]) == 1


def test_the_hits_of_one_file_group_under_the_best_one(client: Any) -> None:
    _put(client, REPO, _entry("a", body="retry retry notes", links=["path:docs/A.md"]))
    _put(client, REPO, _entry("b", body="retry other words", links=["path:docs/A.md"]))
    _put(client, REPO, _entry("c", body="retry elsewhere", links=["path:docs/B.md"]))
    _put(client, REPO, _entry("d", body="retry without a file"))

    hits = _search("retry", _reader(), client, config=_config(group_by_file=True))

    assert [hit["id"] for hit in hits] == ["entry:a", "entry:c", "entry:d"]
    assert hits[0]["grouped"] == ["entry:b"]


def test_a_purge_reloads_a_scope_that_a_later_call_reads(client: Any) -> None:
    """The purge stamp belongs to each scope. A call that reads one scope does not hide the purge
    from a later call that reads the other."""
    from devops_cli.roadmap.brain_durable import EntriesCache

    _put(client, REPO, _entry("a"))
    _put(client, OTHER, _entry("gone", scope=OTHER))
    clock = Clock()
    cache = EntriesCache(clock=clock)
    cache.read(client, [REPO, OTHER])

    client.execute("HDEL", entries_key(OTHER), "gone")
    client.execute("HSET", rev_key(), "purged_at", "2026-12-20T10:00:00Z")
    clock.now += 1
    cache.read(client, [REPO])
    got = cache.read(client, [OTHER])

    assert got[OTHER] == {}


def test_show_does_not_read_a_refused_entry(client: Any) -> None:
    from devops_cli.roadmap import brain_durable

    _put(client, REPO, _entry("refused", review_state="refused"))
    _put(client, REPO, _entry("retired", state="retired"))

    assert brain_durable.read_entry("entry:refused", _reader(), client=client) is None
    assert brain_durable.read_entry("entry:retired", _reader(), client=client) is not None


def _pages(client: Any, *fields: str) -> list[list[dict[str, Any]]]:
    """The rows of each page of the list, read by cursor until no page follows."""
    from devops_cli.config.constants import CONST_MCP_MAX_BRAIN_OUTPUT_CHARS
    from devops_cli.roadmap import brain_durable

    pages: list[list[dict[str, Any]]] = []
    cursor = ""
    while not pages or cursor:
        page = brain_durable.list_entries(
            _reader(),
            cursor=cursor,
            limit=brain_durable.LIST_MAX_LIMIT,
            fields=fields,
            client=client,
        )
        assert len(json.dumps(page)) < CONST_MCP_MAX_BRAIN_OUTPUT_CHARS
        pages.append(page["entries"])
        cursor = page["next_cursor"]
    return pages


def test_a_list_of_whole_entries_ends_each_page_below_the_limit_of_an_answer(client: Any) -> None:
    """40 of the largest entries. JSON writes each byte of the body with 6 characters, so they need
    about 4 million characters, and an answer of the brain endpoint holds 1.3 million."""
    from devops_cli.config.defaults import DEFAULT_ROADMAP_BRAIN_ENTRY_MAX_BYTES

    body = "\x01" * DEFAULT_ROADMAP_BRAIN_ENTRY_MAX_BYTES
    entries = [_entry(f"{number:016d}", body=body) for number in range(40)]
    for entry in entries:
        _put(client, REPO, entry)

    pages = _pages(client, "record")

    assert len(pages) > 1
    assert [row["record"] for page in pages for row in page] == entries


def test_an_entry_above_the_limit_of_a_page_comes_alone(
    client: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No page is empty while an entry is left, so the cursor always moves."""
    from devops_cli.roadmap import brain_durable

    monkeypatch.setattr(brain_durable, "LIST_MAX_CHARS", 100)
    for name, size in (("a", 5), ("b", 500), ("c", 5), ("d", 5)):
        _put(client, REPO, _entry(name, title="t" * size))

    pages = _pages(client, "identifier", "title")

    assert [[row["identifier"] for row in page] for page in pages] == [["a"], ["b"], ["c", "d"]]


def test_public_output_holds_approved_entries_without_a_mark_only() -> None:
    from devops_cli.roadmap.brain_visibility import Purpose, allowed_visibility

    reader = _reader(purpose=Purpose.PUBLIC)
    rule = allowed_visibility(reader, REPO)
    assert rule is not None
    base = _entry("p", visibility="public", review_state="approved")

    assert rule.admits(base)
    assert not rule.admits({**base, "review_state": "pending_review"})
    assert not rule.admits({**base, "marks": ["action"]})
