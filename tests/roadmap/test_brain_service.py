"""The brain service: the ranked search, the read of one entry and the local tier (#4671).

The search reads the entries of one repository from the brain index of `valkey-roadmap`, ranks an
entry that names the tool of the text first, then one that names a reference URL, then its
verdict, and gives each entry with its sources. While the store does not answer, the last result
of the same search of the process answers, marked `local`; with no such result the brain index is
`unavailable`. A read of an id such as `item:7` gives one entry whole, and an entry of another
repository stays out of a search. The store is the in-memory Valkey, which the real `BrainIndex`
writes.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import pytest
from fakeredis import FakeServer

from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.brain_entries import BrainEntry
from devops_cli.roadmap.brain_index import BrainIndex, Related
from devops_cli.roadmap.stores.store import GitHubState, Verdict

if TYPE_CHECKING:
    from pathlib import Path

    from devops_cli.valkey.cache import ValkeyCacheTier

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "acme/widgets"
PRIVATE = "private/repo"
CHECKED_AT = datetime(2026, 11, 26, 5, 10, 18, tzinfo=UTC)
TOOL_ID = "github.com/acme/token-budget"
TOOL_URL = "https://github.com/acme/token-budget"
TOOL_NAME = "Token Budget"
FRAMES = "https://github.com/acme/frames"


def _service() -> Any:
    """The brain service module. The import is here, so that a test of the base fails in its body
    and not at collection, and the test that the change adds fails there."""
    from devops_cli.roadmap import brain_service

    return brain_service


def _entry(
    number: int,
    *,
    verdict: Verdict = Verdict.PARTLY,
    tool_id: str = TOOL_ID,
    tool_name: str = TOOL_NAME,
    tool_url: str = TOOL_URL,
    refs: tuple[str, ...] = (),
    uses: tuple[str, ...] = (),
) -> BrainEntry:
    """The entry of the check of item `number`, of the tool `tool_id` unless it is empty."""
    return BrainEntry(
        number=number,
        state=GitHubState.OPEN,
        verdict=verdict,
        checked_at=CHECKED_AT,
        body_hash="b" * 64,
        adr_hash="a" * 64,
        tool_id=tool_id,
        tool_url=tool_url if tool_id else "",
        tool_name=tool_name if tool_id else "",
        refs=refs,
        uses=uses,
    )


@pytest.fixture
def brain(roadmap_state_valkey: ValkeyCacheTier) -> BrainIndex:
    """The brain index of `REPO` over the tier of the roadmap state that the fake installs."""
    return BrainIndex(roadmap_state_valkey, RepoRef(REPO))


def test_search_brain_ranks_the_tool_entry_before_the_reference_entry(brain: BrainIndex) -> None:
    """The brain holds an entry whose tool names `token budget` and an entry whose reference
    repository names it. The search gives the tool entry first, each entry with its tool and its
    source link, from the shared tier."""
    brain.write(_entry(7), Related())
    brain.write(_entry(9, tool_id="", refs=(TOOL_URL,)), Related())

    found = _service().search_brain("token budget", REPO)

    assert (found.tier, [record.number for record in found.records]) == ("shared", [7, 9])
    assert [(record.tool_name, record.refs) for record in found.records] == [
        (TOOL_NAME, ()),
        ("", (TOOL_URL,)),
    ]


def test_search_brain_ranks_a_verdict_match_after_a_tool_match(brain: BrainIndex) -> None:
    """An entry whose verdict the text names comes after an entry whose tool names it."""
    brain.write(_entry(9, tool_id=""), Related())
    brain.write(
        _entry(
            11,
            tool_id="github.com/acme/partly",
            tool_name="Partly",
            tool_url="https://github.com/acme/partly",
        ),
        Related(),
    )

    found = _service().search_brain("partly", REPO)

    assert [record.number for record in found.records] == [11, 9]


def test_search_brain_gives_the_cached_result_marked_local_when_the_store_does_not_answer(
    brain: BrainIndex, valkey_server: FakeServer
) -> None:
    """A search of the store gives one entry. The store then answers no command: the same search
    gives that result from the local tier and marks it `local`."""
    service = _service()
    brain.write(_entry(7, uses=("item:3",)), Related())
    shared = service.search_brain("token budget", REPO)
    valkey_server.connected = False

    found = service.search_brain("token budget", REPO)
    valkey_server.connected = True

    assert (shared.tier, [record.number for record in shared.records]) == ("shared", [7])
    assert (found.tier, found.records) == ("local", shared.records)


def test_search_brain_marks_the_brain_unavailable_with_no_tier_and_no_cached_result() -> None:
    """The settings name no `roadmap.state.url`, as on a workstation, and the local tier holds no
    result: the search gives no entry and marks the brain index unavailable."""
    found = _service().search_brain("token budget", REPO)

    assert (found.records, found.tier) == ((), "unavailable")


def test_search_brain_gives_no_entry_for_a_text_that_no_entry_names(brain: BrainIndex) -> None:
    """The brain holds one entry, and the text names neither its tool, nor its references, nor its
    verdict: the search gives no entry, from the shared tier."""
    brain.write(_entry(7), Related())

    found = _service().search_brain("grid layout", REPO)

    assert (found.records, found.tier) == ((), "shared")


def test_read_brain_entry_gives_the_entry_of_an_id(brain: BrainIndex) -> None:
    """The brain holds the entry of item 7 with one reference. A read of `item:7` gives the entry
    whole, and an item that the index does not hold, and an id of another kind, give None."""
    service = _service()
    brain.write(_entry(7, refs=(FRAMES,), uses=("item:3",)), Related())

    assert (
        service.read_brain_entry("item:7", REPO),
        service.read_brain_entry("item:8", REPO),
        service.read_brain_entry("tool:0123456789abcdef", REPO),
    ) == (
        service.BrainRecord(
            number=7,
            verdict=Verdict.PARTLY,
            checked_at=CHECKED_AT,
            state=GitHubState.OPEN,
            tool_id=TOOL_ID,
            tool_name=TOOL_NAME,
            tool_url=TOOL_URL,
            refs=(FRAMES,),
            uses=("item:3",),
        ),
        None,
        None,
    )


def test_search_brain_keeps_the_entry_of_another_repository_out(
    roadmap_state_valkey: ValkeyCacheTier,
) -> None:
    """The store holds an entry under the key of `private/repo` and one under the key of
    `acme/widgets`. The search of `acme/widgets` gives its own entry only."""
    BrainIndex(roadmap_state_valkey, RepoRef(PRIVATE)).write(_entry(7), Related())
    BrainIndex(roadmap_state_valkey, RepoRef(REPO)).write(_entry(3), Related())

    found = _service().search_brain("token budget", REPO)

    assert [record.number for record in found.records] == [3]


def test_brain_index_for_gives_nothing_without_the_tier() -> None:
    """The settings name no `roadmap.state.url`, as on a workstation: the process has no index."""
    assert _service().brain_index_for(REPO) is None


class _FakeDocsRetriever:
    """Deterministic `SemanticRetriever.search` stub for `#8888` tests."""

    def __init__(self, results: list[Any]) -> None:
        self._results = results
        self.calls: list[dict[str, Any]] = []

    def search(self, query: str, **kwargs: Any) -> list[Any]:
        self.calls.append({"query": query, **kwargs})
        return list(self._results)


def _doc_result(
    path: str,
    *,
    doc_class: str,
    start: int = 10,
    end: int = 20,
    commit: str = "a" * 40,
    text: str = "Docs passage mentioning roadmap.state.url",
    default_excluded: bool = False,
) -> Any:
    from devops_cli.ai.rag.models import CodeChunk, SearchResult

    return SearchResult(
        chunk=CodeChunk(
            id=f"{path}:{start}",
            file_path=path,
            start_line=start,
            end_line=end,
            content=text,
            language="markdown",
            doc_type="doc",
            category="docs",
            project_name="dan-petty/devops-cli",
            commit=commit,
            doc_class=doc_class,
            default_excluded=default_excluded,
            content_hash="f" * 64,
        ),
        score=0.9,
    )


def test_search_brain_puts_digest_fact_before_docs_passage() -> None:
    """`roadmap.state.url` returns its digest fact before docs passages, with the digest commit (#8888)."""
    from pathlib import Path

    from devops_cli.ai.project_digest import head_commit

    sha = head_commit(Path.cwd())
    retriever = _FakeDocsRetriever(
        [_doc_result("docs/CLUSTER.md", doc_class="hand-written", commit="b" * 40)]
    )

    found = _service().search_brain(
        "roadmap.state.url", "dan-petty/devops-cli", retriever=retriever
    )

    assert [record.source for record in found.records[:2]] == ["digest", "docs"]
    assert found.records[0].citation["commit"] == sha
    assert "roadmap.state.url" in found.records[0].text


def test_search_brain_returns_docs_passages_with_citations_and_filters_prompt() -> None:
    """Fake retriever returns allowed docs citations (`generated`, `hand-written`) and drops `prompt` (#8888)."""
    retriever = _FakeDocsRetriever(
        [
            _doc_result("docs/CONFIGURATION.md", doc_class="generated", start=5, end=12),
            _doc_result("docs/adr/0025-doc.md", doc_class="record", start=1, end=9),
            _doc_result("src/devops_cli/ai/tasks/style.md", doc_class="prompt", start=1, end=5),
        ]
    )

    found = _service().search_brain("completely_unmatched_digest_phrase", REPO, retriever=retriever)

    docs = [record for record in found.records if record.source == "docs"]
    assert len(docs) == 2
    for record in docs:
        cit = record.citation
        assert cit is not None
        assert {"path", "lines", "commit", "doc_class"} <= set(cit)
        assert cit["doc_class"] in {"generated", "record"}


def test_search_brain_returns_unavailable_with_no_checkout_and_stores_down(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a matching git checkout and with stores down, records stay empty and tier is `unavailable` (#8888)."""
    monkeypatch.chdir(tmp_path)

    found = _service().search_brain("roadmap.state.url", REPO)

    assert (found.records, found.tier) == ((), "unavailable")


def test_search_brain_digest_matches_command_pin_and_adr_and_falls_back_on_retriever_error() -> (
    None
):
    """Digest matches commands, pins, and ADRs; a raising retriever falls back to `checkout` (#8888)."""
    from devops_cli.ai.rag.embeddings import EmbeddingsError

    cmd_hits = [
        r
        for r in _service().search_brain("brain search", "dan-petty/devops-cli").records
        if r.source == "digest"
    ]
    pin_hits = [
        r
        for r in _service().search_brain("zensical", "dan-petty/devops-cli").records
        if r.source == "digest"
    ]
    adr_hits = [
        r
        for r in _service().search_brain("0025", "dan-petty/devops-cli").records
        if r.source == "digest"
    ]
    assert cmd_hits
    assert pin_hits
    assert adr_hits

    class _RaisingRetriever:
        def search(self, _query: str, **_kwargs: Any) -> list[Any]:
            raise EmbeddingsError("embedder down")

    fallback = _service().search_brain(
        "Project brain", "dan-petty/devops-cli", retriever=_RaisingRetriever()
    )
    assert any(record.source == "checkout" for record in fallback.records)
