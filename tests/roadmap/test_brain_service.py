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

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx2
import pytest
from fakeredis import FakeServer

from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.brain_entries import BrainEntry
from devops_cli.roadmap.brain_index import BrainIndex, Related
from devops_cli.roadmap.stores.store import GitHubState, Verdict
from tests.support.embedding_replies import serve
from tests.support.fakes.process import ProcessAnswer
from tests.support.fakes.qdrant import serving_qdrant
from tests.support.gh_process import answer_origin
from tests.support.git_repo import GIT_REPO_COMMIT, answer_head

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from devops_cli.valkey.cache import ValkeyCacheTier
    from tests.support.fakes.clock import ClockFake
    from tests.support.fakes.git import GitFake
    from tests.support.fakes.http import WebFake

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "acme/widgets"
PRIVATE = "private/repo"
CHECKED_AT = datetime(2026, 11, 26, 5, 10, 18, tzinfo=UTC)
TOOL_ID = "github.com/acme/token-budget"
TOOL_URL = "https://github.com/acme/token-budget"
TOOL_NAME = "Token Budget"
FRAMES = "https://github.com/acme/frames"


@pytest.fixture(autouse=True)
def _checkout_of_the_project(git_fake: GitFake) -> None:
    """The working directory is a checkout of the project at `GIT_REPO_COMMIT`."""
    answer_origin(git_fake, "dan-petty/devops-cli")
    answer_head(git_fake)
    git_fake.answer(lambda call: "status" in call.argv, ProcessAnswer())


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
def brain(roadmap_state_valkey: ValkeyCacheTier) -> Any:
    """The brain index of `REPO` over the tier of the roadmap state that the fake installs."""
    from devops_cli.telemetry.repo_context import repo_scope

    with repo_scope(REPO):
        yield BrainIndex(roadmap_state_valkey, RepoRef(REPO))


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


def test_search_brain_gives_the_local_result_when_the_store_stops_inside_the_read(
    brain: BrainIndex, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The store gives the list of the entries and the first entry, and then does not answer. The
    search gives the last whole result, marked `local`, and no part of the new one (#11802)."""
    service = _service()
    brain.write(_entry(7), Related())
    brain.write(_entry(9), Related())
    whole = service.search_brain("token budget", REPO)
    read = BrainIndex.held_entry

    def stops(self: BrainIndex, number: int) -> Any:
        if number == 9:
            raise BrainStoreError("The brain store did not answer")
        return read(self, number)

    monkeypatch.setattr(BrainIndex, "held_entry", stops)

    found = service.search_brain("token budget", REPO)

    assert (found.tier, found.records) == ("local", whole.records)


def test_search_brain_marks_the_brain_not_configured_with_no_tier() -> None:
    """The settings name no `roadmap.state.url`: the search gives no entry and marks the brain index
    `not configured`, which is no outage (#9694)."""
    found = _service().search_brain("token budget", REPO)

    assert (found.records, found.tier) == ((), "not configured")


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
    from devops_cli.telemetry.repo_context import repo_scope

    BrainIndex(roadmap_state_valkey, RepoRef(PRIVATE)).write(_entry(7), Related())
    BrainIndex(roadmap_state_valkey, RepoRef(REPO)).write(_entry(3), Related())

    with repo_scope(REPO):
        found = _service().search_brain("token budget", REPO)

    assert [record.number for record in found.records] == [3]


def test_brain_index_for_gives_nothing_without_the_tier() -> None:
    """The settings name no `roadmap.state.url`, as on a workstation: the process has no index."""
    assert _service().brain_index_for(REPO) is None


_QUERY_VECTOR = [1.0, 0.0]


class _FakeDocsRetriever:
    """Deterministic `SemanticRetriever.search` stub for `#8888` tests. A search for the class
    `decision` gives `decisions`, and each other one gives `results`. It has no rerank route unless
    a test gives it a reranker."""

    def __init__(
        self, results: list[Any], *, decisions: Iterable[Any] = (), reranker: Any | None = None
    ) -> None:
        self._results = results
        self._decisions = list(decisions)
        self.calls: list[dict[str, Any]] = []
        self.embedded: list[str] = []
        self.reranker = reranker

    def without_reranker(self) -> _FakeDocsRetriever:
        return self

    def embed(self, query: str) -> list[float]:
        self.embedded.append(query)
        return _QUERY_VECTOR

    def search(self, query: str, **kwargs: Any) -> list[Any]:
        self.calls.append({"query": query, **kwargs})
        return list(self._decisions if _asks_for_decisions(kwargs) else self._results)


def _asks_for_decisions(search: dict[str, Any]) -> bool:
    return search["doc_classes"] == ["decision"]


def _doc_result(
    path: str,
    *,
    doc_class: str,
    start: int = 10,
    end: int = 20,
    commit: str = "a" * 40,
    text: str = "Docs passage mentioning roadmap.state.url",
    default_excluded: bool = False,
    section_path: Iterable[str] = (),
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
            section_path=list(section_path),
        ),
        score=0.9,
    )


def test_search_brain_puts_digest_fact_before_docs_passage() -> None:
    """`roadmap.state.url` returns its digest fact before docs passages, with the digest commit (#8888)."""
    retriever = _FakeDocsRetriever(
        [_doc_result("docs/CLUSTER.md", doc_class="hand-written", commit="b" * 40)]
    )

    found = _service().search_brain(
        "roadmap.state.url", "dan-petty/devops-cli", retriever=retriever
    )

    assert [record.source for record in found.records[:2]] == ["digest", "docs"]
    assert found.records[0].citation["commit"] == GIT_REPO_COMMIT
    assert "roadmap.state.url" in found.records[0].text


def test_search_brain_asks_the_store_for_the_allowed_doc_classes_of_the_repository() -> None:
    """The docs search names the repository as its project, the docs category and the allowed
    document classes, so Qdrant filters by class and the search drops no hit afterwards. It names
    no task repository, because the `repo` argument comes from a caller that a model can drive
    (#9636)."""
    retriever = _FakeDocsRetriever(
        [
            _doc_result("docs/CONFIGURATION.md", doc_class="generated", start=5, end=12),
            _doc_result("docs/adr/0025-doc.md", doc_class="record", start=1, end=9),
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
    assert [call for call in retriever.calls if not _asks_for_decisions(call)] == [
        {
            "query": "completely_unmatched_digest_phrase",
            "query_vector": _QUERY_VECTOR,
            "project": REPO,
            "category": "docs",
            "doc_classes": ["generated", "hand-written", "record"],
            "top_k": 25,
        }
    ]


def test_search_brain_skips_a_passage_under_an_excluded_path() -> None:
    """A hit under a prefix that the index leaves out stays out, also when its point predates the
    `default_excluded` flag."""
    retriever = _FakeDocsRetriever(
        [
            _doc_result("tests/fixtures/guide.md", doc_class="hand-written"),
            _doc_result("docs/CLUSTER.md", doc_class="hand-written"),
        ]
    )

    found = _service().search_brain("completely_unmatched_digest_phrase", REPO, retriever=retriever)

    assert [r.citation["path"] for r in found.records if r.source == "docs"] == ["docs/CLUSTER.md"]


def _hold_doc(
    qdrant: Any, embedder: Any, text: str, path: str, doc_class: str, **payload: Any
) -> None:
    """Hold one docs chunk in the real RAG collection, as the indexer stores it."""
    from devops_cli.ai.rag.indexer import rag_collection_name
    from tests.support.fakes.qdrant import seed_chunk

    seed_chunk(
        qdrant,
        embedder,
        text,
        collection=rag_collection_name(),
        file_path=path,
        point_id=path,
        language="markdown",
        category="docs",
        doc_class=doc_class,
        **{
            "project_name": REPO,
            "commit": "a" * 40,
            "content_hash": "f" * 64,
            **payload,
        },
    )


def test_search_brain_finds_an_allowed_doc_that_better_scoring_tool_docs_would_crowd_out(
    qdrant: Any, embedder: Any
) -> None:
    """Six `tool-owned` docs match the text exactly and a `hand-written` doc matches less. The
    search keeps five hits, so a filter after the search kept none (#9636). Qdrant filters by
    class before it ranks, so the allowed doc comes back and no other class does."""
    from devops_cli.ai.rag.indexer import rag_collection_name
    from devops_cli.ai.rag.retriever import SemanticRetriever

    text = "how the retry budget works"
    for number in range(6):
        _hold_doc(qdrant, embedder, text, f"docs/tool-{number}.md", "tool-owned")
    _hold_doc(qdrant, embedder, "retry notes", "docs/CLUSTER.md", "hand-written")
    retriever = SemanticRetriever(qdrant, embedder, collection=rag_collection_name())

    found = _service().search_brain(text, REPO, retriever=retriever)

    docs = [record for record in found.records if record.source == "docs"]
    assert [(r.citation["path"], r.citation["doc_class"]) for r in docs] == [
        ("docs/CLUSTER.md", "hand-written")
    ]


def _search_docs_paths(qdrant: Any, embedder: Any, text: str, repo: str) -> list[str]:
    """The paths of the docs that a brain search for `repo` finds in the real RAG collection."""
    from devops_cli.ai.rag.indexer import rag_collection_name
    from devops_cli.ai.rag.retriever import SemanticRetriever

    retriever = SemanticRetriever(qdrant, embedder, collection=rag_collection_name())
    found = _service().search_brain(text, repo, retriever=retriever)
    return [r.citation["path"] for r in found.records if r.source == "docs"]


def test_search_brain_reads_the_private_docs_of_the_repository_of_the_run_only(
    qdrant: Any, embedder: Any
) -> None:
    """The repository of the run is the task repository, so its private chunks show. The private
    chunks of another repository stay hidden."""
    from devops_cli.telemetry.repo_context import repo_scope

    text = "private runbook"
    _hold_doc(qdrant, embedder, text, "docs/own.md", "hand-written", visibility="private")
    _hold_doc(
        qdrant,
        embedder,
        text,
        "docs/other.md",
        "hand-written",
        visibility="private",
        project_name=PRIVATE,
    )

    with repo_scope(REPO):
        own = _search_docs_paths(qdrant, embedder, text, REPO)
        other = _search_docs_paths(qdrant, embedder, text, PRIVATE)

    assert (own, other) == (["docs/own.md"], [])


def test_search_brain_takes_no_task_repository_from_its_repo_argument(
    qdrant: Any, embedder: Any
) -> None:
    """A model chooses `repo` through the `brain_search` tool and the `--repo` option, and the
    git origin that fills it by default is a file that the agent writes. A search with no run
    repository, or with another one, reads the public chunks of `repo` and no private chunk."""
    from devops_cli.telemetry.repo_context import repo_scope

    text = "private runbook"
    _hold_doc(qdrant, embedder, text, "docs/own.md", "hand-written", visibility="private")
    _hold_doc(qdrant, embedder, text, "docs/open.md", "hand-written", visibility="public")

    with_no_run = _search_docs_paths(qdrant, embedder, text, REPO)
    with repo_scope(PRIVATE):
        with_another_run = _search_docs_paths(qdrant, embedder, text, REPO)

    assert (with_no_run, with_another_run) == (["docs/open.md"], ["docs/open.md"])


def test_search_brain_reports_a_missing_index_as_unanswered(qdrant: Any, embedder: Any) -> None:
    """A store with no RAG collection is not an empty answer: the docs source did not answer, so
    the search falls back to the checkout (#9636)."""
    from devops_cli.ai.rag.indexer import rag_collection_name
    from devops_cli.ai.rag.retriever import SemanticRetriever

    service = _service()
    retriever = SemanticRetriever(qdrant, embedder, collection=rag_collection_name())
    shared = service._share_query("retry budget", retriever)

    assert service._docs_records("retry budget", REPO, shared) == ((), False)


def test_search_brain_reports_the_docs_source_as_unanswered_when_rag_is_off(
    qdrant: Any, embedder: Any, config: Callable[..., Any]
) -> None:
    """With `ai.rag.enabled` false, the docs source asks the store nothing and does not answer, so
    the search falls back to the checkout (#9636)."""
    config(ai={"rag": {"enabled": False}}, qdrant={"url": "http://192.0.2.10:6333"})

    service = _service()
    shared = service._share_query("retry budget", None)
    records, answered = service._docs_records("retry budget", REPO, shared)

    assert (shared.retriever, records, answered) == (None, (), False)
    assert (qdrant.calls, embedder.calls) == ([], [])


def test_search_brain_reports_the_docs_source_as_unanswered_when_the_store_is_down(
    qdrant: Any, embedder: Any, config: Callable[..., Any]
) -> None:
    """A store that does not answer gives no retriever: the docs source did not answer, and the
    search sends no embedding request."""
    config(ai={"rag": {"enabled": True}}, qdrant={"url": "http://192.0.2.10:6333"})
    qdrant.refusing = True

    service = _service()
    shared = service._share_query("retry budget", None)
    records, answered = service._docs_records("retry budget", REPO, shared)

    assert (shared.retriever, records, answered, embedder.calls) == (None, (), False, [])


def test_a_brain_read_that_meets_a_gateway_rate_limit_sends_one_request_and_does_not_wait(
    qdrant: Any, config: Callable[..., Any], web: WebFake, clock: ClockFake
) -> None:
    """The embedding call of a brain read stops at `roadmap.brain.embed_timeout_seconds`. So it
    does not wait for the rate-limit window of the gateway, and the search answers with no docs
    (#11229)."""
    config(
        ai={
            "provider": "gateway",
            "gateway_url": "http://127.0.0.1:4000/v1",
            "rag": {"enabled": True},
        },
        qdrant={"url": "http://192.0.2.10:6333"},
    )
    sent = serve(web, lambda _request: httpx2.Response(429, headers={"retry-after": "4"}))

    service = _service()
    shared = service._share_query("retry budget", None)
    records, answered = service._docs_records("retry budget", REPO, shared)

    assert (records, answered, len(sent), clock.waits) == ((), False, 1, [])


def test_search_brain_returns_unavailable_with_no_checkout_and_stores_down(
    brain: BrainIndex,
    valkey_server: FakeServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without a matching git checkout and with stores down, records stay empty and tier is `unavailable` (#8888)."""
    monkeypatch.chdir(tmp_path)
    valkey_server.connected = False

    found = _service().search_brain("roadmap.state.url", REPO)
    valkey_server.connected = True

    assert (found.records, found.tier) == ((), "unavailable")


def test_search_brain_digest_matches_command_pin_and_adr_and_falls_back_on_retriever_error(
    git_fake: GitFake,
) -> None:
    """Digest matches commands, pins, and ADRs; a raising retriever falls back to `checkout` (#8888)."""
    from devops_cli.ai.rag.embeddings import EmbeddingsError

    git_fake.answer(lambda call: "grep" in call.argv, ProcessAnswer(returncode=1))
    git_fake.answer(
        lambda call: "grep" in call.argv and "Project brain" in call.argv,
        ProcessAnswer(stdout="HEAD:docs/guide.md:3:Project brain\n"),
    )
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
        reranker = None

        def embed(self, _query: str) -> list[float]:
            raise EmbeddingsError("embedder down")

    fallback = _service().search_brain(
        "Project brain", "dan-petty/devops-cli", retriever=_RaisingRetriever()
    )
    assert any(record.source == "checkout" for record in fallback.records)


@pytest.fixture
def digest_builds(git_fake: GitFake, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The commit of each build of the project digest. The real build takes some seconds, so a
    digest with one setting stands in for it."""
    from devops_cli.ai import project_digest

    git_fake.answer(lambda call: "grep" in call.argv, ProcessAnswer(returncode=1))
    _next_process(monkeypatch)
    built: list[str] = []

    def build(_root: Path, commit: str) -> project_digest.ProjectDigest:
        built.append(commit)
        return project_digest.digest_of(
            {"settings": {"demo": [{"name": "demo.kept", "annotation": "str", "default": "x"}]}},
            commit,
        )

    monkeypatch.setattr(project_digest, "build_project_digest", build)
    return built


def _next_process(monkeypatch: pytest.MonkeyPatch) -> None:
    """Forget the digest of the process, as the start of the next command does."""
    monkeypatch.setattr(_service(), "_DIGEST_CACHE", {})


def _digest_texts() -> list[str]:
    found = _service().search_brain("demo.kept", "dan-petty/devops-cli")
    return [record.text for record in found.records if record.source == "digest"]


def _kept_files() -> list[Path]:
    from devops_cli.ai.project_digest import kept_digest_folder

    return sorted(kept_digest_folder().iterdir())


def test_a_second_search_in_a_new_process_reads_the_kept_digest(
    digest_builds: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each command is a process of its own, and the build takes many seconds (#11660)."""
    first = _digest_texts()
    _next_process(monkeypatch)
    second = _digest_texts()

    assert (digest_builds, len(first), second, len(_kept_files())) == (
        [GIT_REPO_COMMIT],
        1,
        first,
        1,
    )


def test_a_new_commit_a_new_release_and_a_changed_file_build_the_digest_again(
    digest_builds: list[str],
    git_fake: GitFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The digest holds the facts of the files and of the release that read them (#11660)."""
    from devops_cli.ai import project_digest

    _digest_texts()
    for change in (
        lambda: answer_head(git_fake, "b" * 40),
        lambda: monkeypatch.setattr(project_digest, "get_version", lambda: "999.0.0"),
        lambda: git_fake.answer(
            lambda call: "status" in call.argv, ProcessAnswer(stdout=" M pyproject.toml\0")
        ),
    ):
        change()
        for _ in range(2):
            _next_process(monkeypatch)
            _digest_texts()

    assert (digest_builds, len(_kept_files())) == ([GIT_REPO_COMMIT, *["b" * 40] * 3], 4)


def test_a_digest_is_not_kept_when_git_does_not_name_the_changed_files(
    digest_builds: list[str], git_fake: GitFake
) -> None:
    """With no list of the changed files, a kept digest could hide an edit (#11660)."""
    from devops_cli.ai.project_digest import kept_digest_folder

    git_fake.answer(lambda call: "status" in call.argv, ProcessAnswer(returncode=128))

    assert (len(_digest_texts()), len(_digest_texts()), len(digest_builds)) == (1, 1, 2)
    assert not kept_digest_folder().exists()


@pytest.mark.parametrize("damage", ["{", "{}", "[]", '{"settings": {}, "content_hash": "0"}'])
def test_a_damaged_digest_file_is_built_again(
    digest_builds: list[str], monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    """A damaged file stops no search, and the next process reads the new one (#11660)."""
    first = _digest_texts()
    _kept_files()[0].write_text(damage, encoding="utf-8")
    found = []
    for _ in range(2):
        _next_process(monkeypatch)
        found.append(_digest_texts())

    assert (found, len(digest_builds), len(_kept_files())) == ([first, first], 2, 1)


def test_a_cache_folder_that_cannot_be_written_stops_no_search(
    digest_builds: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The root file system of a pod can be read-only (#11660)."""
    (tmp_path / "a-file").touch()
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "a-file"))

    assert (len(_digest_texts()), digest_builds) == (1, [GIT_REPO_COMMIT])


def test_a_digest_of_a_checkout_that_moves_during_the_build_is_not_kept(
    digest_builds: list[str], git_fake: GitFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another command can pull while the build runs. The digest then mixes two commits (#11660)."""
    from devops_cli.ai import project_digest

    build = project_digest.build_project_digest

    def pull_during_the_build(root: Path, commit: str) -> Any:
        answer_head(git_fake, "b" * 40)
        return build(root, commit)

    monkeypatch.setattr(project_digest, "build_project_digest", pull_during_the_build)

    assert (len(_digest_texts()), digest_builds) == (1, [GIT_REPO_COMMIT])
    answer_head(git_fake)
    _next_process(monkeypatch)
    _digest_texts()
    assert digest_builds == [GIT_REPO_COMMIT, GIT_REPO_COMMIT]


def test_shared_records_refuses_private_repo_without_calling_brain_index_for(
    roadmap_state_valkey: ValkeyCacheTier,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A private repository outside the task scope returns None and never opens the Valkey index (#9678)."""
    from devops_cli.ai.rag import scope

    service = _service()
    BrainIndex(roadmap_state_valkey, RepoRef(PRIVATE)).write(_entry(7), Related())
    calls: list[str] = []
    monkeypatch.setattr(scope, "can_read_repository", lambda _repo: False, raising=False)
    monkeypatch.setattr(service, "brain_index_for", lambda repo: calls.append(repo) or None)

    assert (service._shared_records(PRIVATE), calls) == (None, [])


def test_shared_records_allows_private_task_repository(
    roadmap_state_valkey: ValkeyCacheTier,
    qdrant: Any,
    embedder: Any,
) -> None:
    """A private repository that is the task repository of the run returns its shared index entries (#9678)."""
    from devops_cli.telemetry.repo_context import repo_scope

    BrainIndex(roadmap_state_valkey, RepoRef(PRIVATE)).write(_entry(7), Related())
    _hold_doc(
        qdrant,
        embedder,
        "private note",
        "docs/private.md",
        "hand-written",
        project_name=PRIVATE,
        visibility="private",
    )

    with repo_scope(PRIVATE):
        records = _service()._shared_records(PRIVATE)

    assert records is not None
    assert [record.number for record in records] == [7]


def test_shared_records_allows_public_repository_from_another_task(
    roadmap_state_valkey: ValkeyCacheTier,
    qdrant: Any,
    embedder: Any,
) -> None:
    """A public repository stays readable from another task repository (#9678)."""
    from devops_cli.telemetry.repo_context import repo_scope

    BrainIndex(roadmap_state_valkey, RepoRef(REPO)).write(_entry(5), Related())
    _hold_doc(
        qdrant,
        embedder,
        "public note",
        "docs/public.md",
        "hand-written",
        project_name=REPO,
        visibility="public",
    )

    with repo_scope(PRIVATE):
        records = _service()._shared_records(REPO)

    assert records is not None
    assert [record.number for record in records] == [5]


def test_shared_records_fails_closed_when_visibility_lookup_raises_or_is_absent(
    roadmap_state_valkey: ValkeyCacheTier,
    qdrant: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed or absent visibility lookup reads as private and raises nothing (#9678)."""
    from devops_cli.ai.rag import scope

    service = _service()
    BrainIndex(roadmap_state_valkey, RepoRef(PRIVATE)).write(_entry(7), Related())

    # Absent visibility in Qdrant (no points for PRIVATE) and no task repository.
    assert service._shared_records(PRIVATE) is None

    # Qdrant client error fails closed.
    qdrant.refusing = True
    assert service._shared_records(PRIVATE) is None
    qdrant.refusing = False

    # Direct access-rule error fails closed without raising.
    def _boom(_repo: str) -> bool:
        raise RuntimeError("visibility lookup down")

    monkeypatch.setattr(scope, "can_read_repository", _boom, raising=False)
    assert service._shared_records(PRIVATE) is None


def test_search_brain_keeps_local_result_when_shared_index_read_is_refused(
    roadmap_state_valkey: ValkeyCacheTier,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When the access rule later refuses the repository, search_brain serves the remembered local result (#9678)."""
    from devops_cli.ai.rag import scope

    service = _service()
    BrainIndex(roadmap_state_valkey, RepoRef(REPO)).write(_entry(7), Related())
    monkeypatch.setattr(scope, "can_read_repository", lambda _repo: True, raising=False)
    first = service.search_brain("token budget", REPO)

    monkeypatch.setattr(scope, "can_read_repository", lambda _repo: False, raising=False)
    second = service.search_brain("token budget", REPO)

    assert (first.tier, [record.number for record in first.records]) == ("shared", [7])
    assert (second.tier, second.records) == ("local", first.records)


def test_read_brain_entry_refuses_private_repository_outside_task(
    roadmap_state_valkey: ValkeyCacheTier,
    qdrant: Any,
    embedder: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """read_brain_entry refuses a private repository outside the task scope and skips Valkey (#9678)."""
    from devops_cli.telemetry.repo_context import repo_scope

    service = _service()
    BrainIndex(roadmap_state_valkey, RepoRef(PRIVATE)).write(_entry(7), Related())
    _hold_doc(
        qdrant,
        embedder,
        "private note",
        "docs/private.md",
        "hand-written",
        project_name=PRIVATE,
        visibility="private",
    )
    calls: list[str] = []
    monkeypatch.setattr(service, "brain_index_for", lambda repo: calls.append(repo) or None)

    with repo_scope(REPO):
        assert (service.read_brain_entry("item:7", PRIVATE), calls) == (None, [])


GATEWAY_URL = "https://gateway.example.com"


def _rerank_route(
    web: WebFake, score: Callable[[int], int] = lambda position: position
) -> list[dict[str, Any]]:
    """Serve a rerank route that scores each document by `score` of its position, so by default it
    reverses the order of the documents; return the request bodies."""
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        bodies.append(body)
        count = len(body["documents"])
        results = [{"index": i, "relevance_score": score(i)} for i in range(count)]
        return httpx2.Response(200, json={"results": results})

    web.serve(handler)
    return bodies


def _gateway_reranker() -> Any:
    """The reranker client of the project, on a gateway that the web fake serves."""
    from types import SimpleNamespace

    from devops_cli.ai.rag.reranker import GatewayReranker

    return GatewayReranker(SimpleNamespace(gateway_base_url=GATEWAY_URL))


def test_search_brain_orders_the_docs_and_index_hits_by_the_rerank_route(
    brain: BrainIndex, web: WebFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One rerank call orders the docs hits and the top 25 index hits as one list, the search
    gives its first 10 records, each record keeps its source, and the search reads the brain index
    once and the retriever once for each class of passages, with one embedding (#10244, #9698)."""
    for number in range(1, 28):
        brain.write(_entry(number), Related())
    bodies = _rerank_route(web, lambda position: position + 100 if position < 2 else position)
    retriever = _FakeDocsRetriever(
        [
            _doc_result("docs/CLUSTER.md", doc_class="hand-written", text="first passage"),
            _doc_result("docs/DESIGN.md", doc_class="hand-written", text="second passage"),
        ],
        reranker=_gateway_reranker(),
    )
    index_reads: list[None] = []
    item_keys = BrainIndex.item_keys
    monkeypatch.setattr(
        BrainIndex, "item_keys", lambda index: index_reads.append(None) or item_keys(index)
    )

    found = _service().search_brain("token budget", REPO, retriever=retriever)

    assert [(record.source, record.number) for record in found.records] == [
        ("docs", None),
        ("docs", None),
        *(("index", number) for number in range(25, 17, -1)),
    ]
    assert [record.text for record in found.records[:2]] == ["second passage", "first passage"]
    assert [(body["query"], len(body["documents"]), body["top_n"]) for body in bodies] == [
        ("token budget", 27, 27)
    ]
    assert bodies[0]["documents"][:3] == [
        "first passage",
        "second passage",
        f"{TOOL_NAME} {TOOL_ID} {TOOL_URL} partly",
    ]
    assert (retriever.embedded, len(retriever.calls), len(index_reads)) == (["token budget"], 2, 1)


def test_search_brain_keeps_the_digest_hits_before_the_reranked_hits(web: WebFake) -> None:
    """The rerank route orders the docs hits, and the digest hits stay ahead of them (#10244)."""
    bodies = _rerank_route(web)
    retriever = _FakeDocsRetriever(
        [
            _doc_result("docs/CLUSTER.md", doc_class="hand-written", text="first passage"),
            _doc_result("docs/DESIGN.md", doc_class="hand-written", text="second passage"),
        ],
        reranker=_gateway_reranker(),
    )

    found = _service().search_brain(
        "roadmap.state.url", "dan-petty/devops-cli", retriever=retriever
    )

    assert [record.source for record in found.records][-3:] == ["digest", "docs", "docs"]
    assert found.records[0].source == "digest"
    assert [record.text for record in found.records[-2:]] == ["second passage", "first passage"]
    assert [body["documents"] for body in bodies] == [["first passage", "second passage"]]


def test_search_brain_gives_at_most_ten_ranked_hits_with_no_rerank_route(
    brain: BrainIndex,
) -> None:
    """Twelve index entries match and no retriever answers: the search gives the first 10 of the
    fused list, the limit of the digest and checkout lists (#10244)."""
    for number in range(1, 13):
        brain.write(_entry(number), Related())

    found = _service().search_brain("token budget", REPO)

    assert [record.number for record in found.records] == list(range(1, 11))


def test_search_brain_merges_by_reciprocal_rank_when_the_rerank_route_fails(
    brain: BrainIndex,
    web: WebFake,
    qdrant: Any,
    embedder: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """With the real retriever, a rerank route that answers HTTP 500 gives the reciprocal rank
    fusion of the docs hits and the index hits, the docs hit first on a tie, one request and one
    warning (#10244)."""
    from devops_cli.ai.rag.indexer import rag_collection_name
    from devops_cli.ai.rag.retriever import SemanticRetriever

    brain.write(_entry(7), Related())
    brain.write(_entry(9), Related())
    _hold_doc(qdrant, embedder, "token budget", "docs/first.md", "hand-written")
    _hold_doc(qdrant, embedder, "other notes", "docs/second.md", "hand-written")
    embedder.is_gateway = True
    embedder.gateway_base_url = GATEWAY_URL
    web.answer(f"{GATEWAY_URL}/v1/rerank", 500)
    retriever = SemanticRetriever(qdrant, embedder, collection=rag_collection_name())

    with caplog.at_level(logging.WARNING):
        found = _service().search_brain("token budget", REPO, retriever=retriever)

    assert [
        record.number if record.source == "index" else record.citation["path"]
        for record in found.records
    ] == ["docs/first.md", 7, "docs/second.md", 9]
    assert [record.getMessage() for record in caplog.records if record.levelno >= 30] == [
        "Gateway rerank returned HTTP 500; falling back to fused order"
    ]
    assert web.requested == [f"{GATEWAY_URL}/v1/rerank"]


def _durable_reader(**fields: Any) -> Any:
    from devops_cli.roadmap.brain_gate import GateOrigin
    from devops_cli.roadmap.brain_visibility import Reader

    base: dict[str, Any] = {
        "origin": GateOrigin.WORKSTATION,
        "client": "ws-1",
        "repo": REPO,
        "repo_public": False,
    }
    base.update(fields)
    return Reader(**base)


def _put_durable(tier: ValkeyCacheTier, identifier: str, body: str, **fields: Any) -> None:
    from devops_cli.roadmap.brain_store import entries_key, rev_key

    entry = {
        "identifier": identifier,
        "kind": "insight",
        "title": f"title {identifier}",
        "body": body,
        "scope": REPO,
        "visibility": "private",
        "review_state": "pending_review",
        "origin_class": "workstation",
        "state": "active",
        "marks": [],
        "links": [],
        "provenance": {"client": "ws-1", "harness": "claude-code"},
    }
    entry.update(fields)
    tier.client.execute("HSET", entries_key(REPO), identifier, json.dumps(entry))
    tier.client.execute("HINCRBY", rev_key(), REPO, 1)


def test_search_brain_gives_the_durable_entries_next_to_the_index_entries(
    brain: BrainIndex, roadmap_state_valkey: ValkeyCacheTier
) -> None:
    """The brain holds an index entry of the tool and a durable entry that names the same text. The
    search gives both, and the durable entry has the form `entry:<id>` and the source `entries`."""
    from devops_cli.telemetry.repo_context import repo_scope

    brain.write(_entry(7), Related())
    _put_durable(roadmap_state_valkey, "e1", "The token budget of a job is a hard limit.")

    with repo_scope(REPO):
        found = _service().search_brain("token budget", REPO, reader=_durable_reader())

    sources = {record.source for record in found.records}
    assert {"index", "entries"} <= sources
    (durable,) = [record for record in found.records if record.source == "entries"]
    assert durable.hit is not None
    assert durable.hit["id"] == "entry:e1"
    value = durable.value()
    assert value["source"] == "entries"
    assert value["id"] == "entry:e1"
    assert value["body"].startswith("```data origin=workstation")


def test_search_brain_gives_no_durable_entry_to_a_public_session(
    brain: BrainIndex, roadmap_state_valkey: ValkeyCacheTier
) -> None:
    from devops_cli.telemetry.repo_context import repo_scope

    _put_durable(roadmap_state_valkey, "e1", "token budget notes")

    with repo_scope(REPO):
        found = _service().search_brain(
            "token budget", REPO, reader=_durable_reader(repo_public=True)
        )

    assert [record for record in found.records if record.source == "entries"] == []


def test_search_brain_answers_when_the_entries_hash_cannot_be_read(
    brain: BrainIndex, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A store error in the entries tier does not fail the search: the index entries still come."""
    from devops_cli.exceptions.roadmap import BrainStoreError
    from devops_cli.roadmap import brain_durable
    from devops_cli.telemetry.repo_context import repo_scope

    def _fail(*_args: Any, **_kwargs: Any) -> Any:
        raise BrainStoreError("The brain store failed HGETALL: ValkeyError")

    monkeypatch.setattr(brain_durable, "search_entries", _fail)
    brain.write(_entry(7), Related())

    with repo_scope(REPO):
        found = _service().search_brain("token budget", REPO, reader=_durable_reader())

    assert [record.number for record in found.records if record.source == "index"] == [7]


class _StalledRetriever(_FakeDocsRetriever):
    """A docs retriever that waits until a test releases it, as a stalled Qdrant does."""

    def __init__(self, release: Any) -> None:
        super().__init__([])
        self._release = release

    def search(self, query: str, **kwargs: Any) -> list[Any]:
        self._release.wait(10)
        return []


def test_a_stalled_docs_tier_is_unavailable_and_the_call_returns_the_entries(
    brain: BrainIndex,
    roadmap_state_valkey: ValkeyCacheTier,
    config: Callable[..., Path],
) -> None:
    """The docs tier waits on a stalled Qdrant. The call stops at the budget of the server while the
    worker still waits, marks the docs tier unavailable and gives the durable entries and the index
    entries."""
    import threading

    from devops_cli.telemetry.repo_context import repo_scope

    config(
        roadmap={
            "brain": {
                "tier_timeout_seconds": 0.1,
                "embed_timeout_seconds": 0.1,
                "server_budget_seconds": 0.5,
            }
        }
    )
    brain.write(_entry(7), Related())
    _put_durable(roadmap_state_valkey, "e1", "The token budget of a job is a hard limit.")
    release = threading.Event()

    try:
        with repo_scope(REPO):
            found = _service().search_brain(
                "token budget",
                REPO,
                retriever=_StalledRetriever(release),
                reader=_durable_reader(),
            )
        released_before_return = release.is_set()
    finally:
        release.set()

    assert not released_before_return
    assert {record.source for record in found.records} >= {"index", "entries"}
    assert found.value()["unavailable"] == ["docs", "decisions"]


def test_the_tiers_of_a_read_run_in_parallel(
    brain: BrainIndex, config: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The docs tier and the index tier each wait for the other at a barrier. The barrier opens
    only when both run at the same time, so a serial read breaks it."""
    import threading

    from devops_cli.telemetry.repo_context import repo_scope

    config(roadmap={"brain": {"server_budget_seconds": 5.0}})
    service = _service()
    real_index = service._index_search
    barrier = threading.Barrier(2, timeout=3)

    class _Waiting(_FakeDocsRetriever):
        def search(self, query: str, **kwargs: Any) -> list[Any]:
            if not _asks_for_decisions(kwargs):
                barrier.wait()
            return []

    def _waiting_index(text: str, repo: str) -> Any:
        barrier.wait()
        return real_index(text, repo)

    monkeypatch.setattr(service, "_index_search", _waiting_index)

    with repo_scope(REPO):
        found = service.search_brain(
            "token budget", REPO, retriever=_Waiting([]), reader=_durable_reader()
        )

    assert not barrier.broken
    assert "unavailable" not in found.value()


def test_the_worker_of_a_tier_sees_the_repository_of_the_run(
    brain: BrainIndex, roadmap_state_valkey: ValkeyCacheTier
) -> None:
    """The scope of the run is a context variable. A tier that runs on a worker thread reads it, so
    a search of a private repository gives its entries with the run in scope and none without."""
    from devops_cli.telemetry.repo_context import repo_scope

    brain.write(_entry(7), Related())
    with repo_scope(REPO):
        found = _service().search_brain("token budget", REPO, reader=_durable_reader())

    assert [record.number for record in found.records if record.source == "index"] == [7]


def test_the_docs_retriever_of_a_read_holds_the_tier_limits(
    qdrant: Any, embedder: Any, config: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The settings that build the Qdrant client and the embedder of the docs tier carry the tier
    limit and the embedding limit, so the socket stops the call. The settings of the process are
    not changed."""
    from devops_cli.ai.rag import indexer
    from devops_cli.config.settings import load_settings

    config(
        qdrant={"url": "http://192.0.2.10:6333"},
        ai={"rag": {"enabled": True}},
        roadmap={"brain": {"tier_timeout_seconds": 1.5, "embed_timeout_seconds": 2.5}},
    )
    seen: list[Any] = []
    real = indexer.resolve_rag_components

    def _spy(settings: Any = None) -> Any:
        seen.append(settings)
        return real(settings)

    monkeypatch.setattr(indexer, "resolve_rag_components", _spy)

    retriever = _service()._open_retriever()

    assert retriever is not None
    (bounded,) = seen
    assert bounded.qdrant.timeout == 1.5
    assert bounded.ai.timeout == 2.5
    assert bounded.ai.tasks.embedding.timeout == 2.5
    assert load_settings().qdrant.timeout == 300.0


def test_a_store_outage_gives_a_partial_search_and_no_error(
    brain: BrainIndex,
    roadmap_state_valkey: ValkeyCacheTier,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The shared store fails while the search runs. The call returns the index entry, names the
    entries tier in `unavailable`, and raises no error."""
    from devops_cli.roadmap import brain_durable
    from devops_cli.roadmap.brain_store import BrainStoreError
    from devops_cli.telemetry.repo_context import repo_scope

    def fail(*args: Any, **kwargs: Any) -> Any:
        raise BrainStoreError("The store does not answer.")

    monkeypatch.setattr(brain_durable, "search_entries", fail)
    brain.write(_entry(7), Related())

    with repo_scope(REPO):
        found = _service().search_brain("token budget", REPO, reader=_durable_reader())

    assert {record.source for record in found.records} == {"index"}
    assert found.value()["unavailable"] == ["entries"]


# ── the three states of the docs tier (#11847) ────────────────────────────────────────────

_DOCS_QUERY = "token budget"
_DOCS_ON: dict[str, Any] = {
    "ai": {
        "provider": "gateway",
        "gateway_url": "http://127.0.0.1:4000/v1",
        "rag": {"enabled": True},
    },
    "qdrant": {"url": "http://192.0.2.10:6333"},
}


@pytest.fixture
def docs_warnings(caplog: pytest.LogCaptureFixture) -> Callable[[], list[str]]:
    """The warning lines of the brain service. It logs no text of the query, at any level."""
    name = "devops_cli.roadmap.brain_service"
    caplog.set_level(logging.DEBUG, logger=name)

    def lines() -> list[str]:
        own = [record for record in caplog.records if record.name == name]
        assert [each for each in own if _DOCS_QUERY in each.getMessage()] == []
        return [each.getMessage() for each in own if each.levelno == logging.WARNING]

    return lines


@pytest.fixture
def other_tiers(
    brain: BrainIndex, git_fake: GitFake, digest_builds: list[str]
) -> Callable[[], tuple[list[str], Any]]:
    """Search `REPO`, whose brain index and checkout each hold one hit. Give the sources of the hits
    and the `unavailable` of the answer, or None when the answer has no such key."""
    brain.write(_entry(7), Related())
    answer_origin(git_fake, REPO)
    git_fake.answer(
        lambda call: "grep" in call.argv and _DOCS_QUERY in call.argv,
        ProcessAnswer(stdout="HEAD:docs/guide.md:3:The token budget\n"),
    )

    def search() -> tuple[list[str], Any]:
        answer = _service().search_brain(_DOCS_QUERY, REPO).value()
        return [record["source"] for record in answer["records"]], answer.get("unavailable")

    return search


def _refuse_the_docs(served: Any, config: Callable[..., Any]) -> None:
    """Point the docs tier at `served`, which lists its collections and then answers 403 to each
    read of a collection, as Qdrant does for a token with no right to it."""
    config(**{**_DOCS_ON, "qdrant": {"url": served.url}})
    assert _service()._open_retriever() is not None
    served.error_statuses = [403] * 5


def test_a_refused_embedding_names_the_docs_tier_and_keeps_the_other_hits(
    qdrant: Any,
    config: Callable[..., Any],
    web: WebFake,
    clock: ClockFake,
    other_tiers: Callable[[], tuple[list[str], Any]],
    docs_warnings: Callable[[], list[str]],
) -> None:
    """The gateway answers 401 with the text of the query in its body. The search names the docs
    tier and the decisions tier, which share the one embedding, and keeps the hits of the index and
    of the checkout. It waits for nothing, so the failure does not use the limit of the tier."""
    config(**_DOCS_ON)
    sent = serve(web, lambda _request: httpx2.Response(401, text=f"no key for {_DOCS_QUERY}"))

    found = other_tiers()

    assert found == (["index", "checkout"], ["docs", "decisions"])
    embeddings = [each for each in sent if each.url.path.endswith("/embeddings")]
    assert (len(embeddings), clock.waits) == (1, [])
    assert "search_points" not in [name for name, _, _ in qdrant.calls]
    assert docs_warnings() == [
        "The docs and decisions tiers of the project brain failed: EmbeddingsError (HTTP 401)"
    ]


def test_a_refused_docs_collection_names_the_docs_tier_and_keeps_the_other_hits(
    embedder: Any,
    config: Callable[..., Any],
    clock: ClockFake,
    other_tiers: Callable[[], tuple[list[str], Any]],
    docs_warnings: Callable[[], list[str]],
) -> None:
    """Qdrant answers 403 for the collection. Neither tier tries again, because a new try has the
    same token, and each one logs its own query that failed."""
    with serving_qdrant() as served:
        _refuse_the_docs(served, config)

        found = other_tiers()

    assert found == (["index", "checkout"], ["docs", "decisions"])
    queries = [path for _, path, _ in served.requests if path.endswith("/points/query")]
    assert (len(queries), clock.waits) == (2, [])
    assert sorted(docs_warnings()) == [
        "The decisions tier of the project brain failed: QdrantClientError (HTTP 403)",
        "The docs tier of the project brain failed: QdrantClientError (HTTP 403)",
    ]


def test_a_store_that_does_not_answer_names_the_docs_tier(
    qdrant: Any,
    embedder: Any,
    config: Callable[..., Any],
    other_tiers: Callable[[], tuple[list[str], Any]],
    docs_warnings: Callable[[], list[str]],
) -> None:
    """Qdrant is down. The search sends no embedding request and names the docs tier."""
    config(**_DOCS_ON)
    qdrant.refusing = True

    assert other_tiers() == (["index", "checkout"], ["docs", "decisions"])
    assert embedder.calls == []
    assert docs_warnings() == [
        "The docs and decisions tiers of the project brain failed: Qdrant does not answer"
    ]


def test_a_store_with_no_docs_index_names_the_docs_tier(
    qdrant: Any,
    embedder: Any,
    config: Callable[..., Any],
    other_tiers: Callable[[], tuple[list[str], Any]],
    docs_warnings: Callable[[], list[str]],
) -> None:
    """The store answers and holds no collection. No document was searched, so the answer is no
    proof that the documents do not name the text."""
    config(**_DOCS_ON)

    assert other_tiers() == (["index", "checkout"], ["docs", "decisions"])
    assert ["QdrantCollectionNotFoundError" in each for each in docs_warnings()] == [True, True]


@pytest.mark.parametrize(
    "settings",
    [
        {**_DOCS_ON, "ai": {**_DOCS_ON["ai"], "rag": {"enabled": False}}},
        {**_DOCS_ON, "qdrant": {"url": None}},
    ],
    ids=["ai.rag.enabled is false", "no qdrant.url"],
)
def test_a_docs_tier_that_is_off_is_no_failure(
    qdrant: Any,
    embedder: Any,
    config: Callable[..., Any],
    other_tiers: Callable[[], tuple[list[str], Any]],
    docs_warnings: Callable[[], list[str]],
    settings: dict[str, Any],
) -> None:
    """A process with no docs tier asks nothing and names nothing. The checkout answers instead."""
    config(**settings)

    assert other_tiers() == (["index", "checkout"], None)
    assert "search_points" not in [name for name, _, _ in qdrant.calls]
    assert (embedder.calls, docs_warnings()) == ([], [])


def test_a_docs_tier_that_answers_with_no_hit_is_no_failure(
    qdrant: Any,
    embedder: Any,
    config: Callable[..., Any],
    other_tiers: Callable[[], tuple[list[str], Any]],
    docs_warnings: Callable[[], list[str]],
) -> None:
    """The collection holds no chunk of the repository. The tier answered, so the checkout is not
    asked and the answer has no key `unavailable`."""
    config(**_DOCS_ON)
    _hold_doc(
        qdrant, embedder, "a guide", "docs/guide.md", "hand-written", project_name="acme/other"
    )

    assert other_tiers() == (["index"], None)
    assert docs_warnings() == []


def test_a_failed_docs_tier_and_a_failed_entries_tier_are_each_named_once(
    qdrant: Any,
    embedder: Any,
    config: Callable[..., Any],
    other_tiers: Callable[[], tuple[list[str], Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two tiers fail in one search."""
    from devops_cli.roadmap import brain_durable

    def fail(*_args: Any, **_kwargs: Any) -> Any:
        raise BrainStoreError("The store does not answer.")

    monkeypatch.setattr(brain_durable, "search_entries", fail)
    config(**_DOCS_ON)
    qdrant.refusing = True

    assert other_tiers()[1] == ["docs", "decisions", "entries"]


# ── the decisions tier (#9698) ────────────────────────────────────────────────────────────

_CHANGE = "2026-01-01-1-example"


def _decision_result(number: int, *, folder: str = _CHANGE, text: str = "A decision.") -> Any:
    return _doc_result(
        f"openspec/changes/archive/{folder}/design.md",
        doc_class="decision",
        start=number,
        end=number + 1,
        text=text,
        default_excluded=True,
        section_path=("Design: example", "Decisions", f"{number}. One"),
    )


def test_the_decisions_tier_asks_for_the_archived_decisions_and_names_change_and_section() -> None:
    """A decision passage names its change folder and its section beside the citation, which has the
    fields of a docs passage and no other. The digest finds nothing for the text."""
    retriever = _FakeDocsRetriever(
        [_doc_result("docs/CLUSTER.md", doc_class="hand-written")],
        decisions=[_decision_result(1)],
    )

    found = _service().search_brain("completely_unmatched_digest_phrase", REPO, retriever=retriever)

    assert [call for call in retriever.calls if _asks_for_decisions(call)] == [
        {
            "query": "completely_unmatched_digest_phrase",
            "query_vector": _QUERY_VECTOR,
            "project": REPO,
            "category": "docs",
            "doc_classes": ["decision"],
            "include_excluded": True,
            "top_k": 3,
        }
    ]
    assert retriever.embedded == ["completely_unmatched_digest_phrase"]
    docs, decision = (record.value() for record in found.records)
    path = f"openspec/changes/archive/{_CHANGE}/design.md"
    link = f"https://github.com/{REPO}/blob/{'a' * 40}/{path}#L1-L2"
    assert decision == {
        "source": "decisions",
        "text": "A decision.",
        "citation": {
            "path": path,
            "lines": [1, 2],
            "commit": "a" * 40,
            "doc_class": "decision",
            "permalink": link,
        },
        "sources": [link],
        "folder": _CHANGE,
        "section": "Decisions > 1. One",
    }
    assert set(docs) == {"source", "text", "citation", "sources"}
    assert set(docs["citation"]) == set(decision["citation"])


def _hold_decision(qdrant: Any, embedder: Any, text: str, number: int, **payload: Any) -> None:
    _hold_doc(
        qdrant,
        embedder,
        text,
        f"openspec/changes/archive/2026-01-01-{number}-example/design.md",
        "decision",
        default_excluded=True,
        section_path=["Title", "Rejected Alternatives"],
        **payload,
    )


def _search_the_store(qdrant: Any, embedder: Any, text: str, repo: str) -> list[dict[str, Any]]:
    """The passages that a brain search for `repo` finds in the real RAG collection."""
    from devops_cli.ai.rag.indexer import rag_collection_name
    from devops_cli.ai.rag.retriever import SemanticRetriever

    retriever = SemanticRetriever(qdrant, embedder, collection=rag_collection_name())
    found = _service().search_brain(text, repo, retriever=retriever)
    return [record.value() for record in found.records if record.source in {"docs", "decisions"}]


@pytest.mark.parametrize(("brain_settings", "count"), [({}, 3), ({"decision_k": 1}, 1)])
def test_the_decisions_tier_gives_at_most_the_configured_count_of_passages(
    qdrant: Any,
    embedder: Any,
    config: Callable[..., Any],
    brain_settings: dict[str, int],
    count: int,
) -> None:
    """Five archived decisions match. The real retriever embeds the text once for both searches,
    and the docs tier still finds no archived text, not even one of class `record`."""
    config(roadmap={"brain": brain_settings})
    text = "retry budget"
    for number in range(5):
        _hold_decision(qdrant, embedder, text, number)
    _hold_doc(
        qdrant,
        embedder,
        text,
        f"openspec/changes/archive/{_CHANGE}/proposal.md",
        "record",
        default_excluded=True,
    )
    _hold_doc(qdrant, embedder, text, "docs/guide.md", "hand-written")
    embedder.calls.clear()

    found = _search_the_store(qdrant, embedder, text, REPO)

    assert [hit["citation"]["path"] for hit in found if hit["source"] == "docs"] == [
        "docs/guide.md"
    ]
    decisions = [hit for hit in found if hit["source"] == "decisions"]
    assert len(decisions) == count
    assert {hit["section"] for hit in decisions} == {"Rejected Alternatives"}
    assert embedder.calls == [([text], True)]


def test_a_private_decision_reaches_the_run_of_its_own_repository_only(
    qdrant: Any, embedder: Any
) -> None:
    """The access rule of a RAG search holds for the archived decisions too: the `repo` argument
    opens nothing, and neither does the run of another repository (#9636)."""
    from devops_cli.telemetry.repo_context import repo_scope

    text = "retry budget"
    _hold_decision(qdrant, embedder, text, 1, visibility="private", project_name=PRIVATE)
    _hold_decision(qdrant, embedder, text, 2, visibility="public", project_name=PRIVATE)

    def folders(repo: str) -> list[str]:
        return [hit["folder"] for hit in _search_the_store(qdrant, embedder, text, repo)]

    with_no_run = folders(PRIVATE)
    with repo_scope(REPO):
        with_another_run = (folders(PRIVATE), folders(REPO))
    with repo_scope(PRIVATE):
        own = folders(PRIVATE)

    assert with_no_run == ["2026-01-01-2-example"]
    assert with_another_run == (["2026-01-01-2-example"], [])
    assert sorted(own) == ["2026-01-01-1-example", "2026-01-01-2-example"]


@pytest.mark.parametrize("stalled", ["docs", "decisions"])
def test_a_stalled_search_names_its_own_tier_and_the_other_one_answers(
    brain: BrainIndex,
    config: Callable[..., Path],
    git_fake: GitFake,
    stalled: str,
) -> None:
    """One of the two Qdrant queries does not come back. The call ends at the budget of the server
    and gives the passages of the other query. The checkout answers for the docs tier only."""
    import threading

    limits = {"tier_timeout_seconds": 0.1, "embed_timeout_seconds": 0.1}
    config(roadmap={"brain": {**limits, "server_budget_seconds": 0.5}})
    brain.write(_entry(7), Related())
    answer_origin(git_fake, REPO)
    git_fake.answer(
        lambda call: "grep" in call.argv and _DOCS_QUERY in call.argv,
        ProcessAnswer(stdout="HEAD:docs/guide.md:3:The token budget\n"),
    )
    release = threading.Event()

    class _HalfStalled(_FakeDocsRetriever):
        def search(self, query: str, **kwargs: Any) -> list[Any]:
            if _asks_for_decisions(kwargs) == (stalled == "decisions"):
                release.wait(10)
            return super().search(query, **kwargs)

    retriever = _HalfStalled(
        [_doc_result("docs/CLUSTER.md", doc_class="hand-written")], decisions=[_decision_result(1)]
    )
    try:
        found = _service().search_brain(_DOCS_QUERY, REPO, retriever=retriever)
        released_before_return = release.is_set()
    finally:
        release.set()

    assert not released_before_return
    assert found.unavailable == (stalled,)
    assert [record.source for record in found.records] == (
        ["docs", "index"] if stalled == "decisions" else ["index", "decisions", "checkout"]
    )


def test_a_refused_decisions_query_names_its_own_tier_and_no_checkout_answers(
    other_tiers: Callable[[], tuple[list[str], Any]],
    docs_warnings: Callable[[], list[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from devops_cli.ai.rag.qdrant import QdrantClientError

    class _Refusing(_FakeDocsRetriever):
        def search(self, query: str, **kwargs: Any) -> list[Any]:
            if _asks_for_decisions(kwargs):
                raise QdrantClientError(f"no answer for {query}")
            return super().search(query, **kwargs)

    passage = _doc_result("docs/CLUSTER.md", doc_class="hand-written")
    monkeypatch.setattr(_service(), "_open_retriever", lambda: _Refusing([passage]))
    monkeypatch.setattr(_service(), "_has_docs_tier", lambda _settings: True)

    assert other_tiers() == (["docs", "index"], ["decisions"])
    assert docs_warnings() == ["The decisions tier of the project brain failed: QdrantClientError"]


def test_a_decision_passage_is_ranked_with_the_other_hits(brain: BrainIndex, web: WebFake) -> None:
    """One rerank call orders the docs passage, the index entry and the decision passage. The route
    puts the last document first."""
    brain.write(_entry(7), Related())
    bodies = _rerank_route(web)
    retriever = _FakeDocsRetriever(
        [_doc_result("docs/CLUSTER.md", doc_class="hand-written", text="a passage")],
        decisions=[_decision_result(1, text="a decision")],
        reranker=_gateway_reranker(),
    )

    found = _service().search_brain("token budget", REPO, retriever=retriever)

    assert [record.source for record in found.records] == ["decisions", "index", "docs"]
    assert [body["documents"][::2] for body in bodies] == [["a passage", "a decision"]]


def test_a_search_for_an_empty_text_asks_for_no_embedding() -> None:
    retriever = _FakeDocsRetriever([])

    found = _service().search_brain("  ", REPO, retriever=retriever)

    assert (found.unavailable, retriever.embedded, retriever.calls) == ((), [], [])
