"""How RAG lookups pause after repeated transient failures, and how one probe resumes them."""

from __future__ import annotations

import logging
import sys
import threading

# The pool models independent callers: a worker must not inherit the context of the test.
from concurrent.futures import ThreadPoolExecutor  # noqa: TID251
from typing import Any

import pytest

from devops_cli.ai.rag.embeddings import EmbeddingsError
from devops_cli.ai.rag.indexer import rag_collection_name
from devops_cli.ai.rag.investigator import clear_investigation_cache, investigate_rag_context
from devops_cli.config.settings import Settings
from devops_cli.lang import ERRORS
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.qdrant import seed_chunk
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until

pytestmark = pytest.mark.usefixtures("keyring_store")

LOOKUPS = 20


def _settings() -> Settings:
    settings = Settings()
    settings.ai.rag.enabled = True
    settings.qdrant.url = "http://192.0.2.10:6333"
    return settings


def _count_embeddings(embedder: Any) -> list[str]:
    """Record the text of each embedding request, before the fake answers or fails it."""
    requests: list[str] = []
    embedder.before_embed = lambda texts, is_query: requests.extend(texts)
    return requests


def _fail_with_a_value_error(embedder: Any, *queries: str) -> None:
    """Make the embedding request of each of `queries` raise a ValueError, a failure that is no
    embedding error and no missing index. The other requests answer."""

    def raise_for_listed(texts: list[str], is_query: bool) -> None:
        if texts[0] in queries:
            raise ValueError("Embedding payload is broken")

    embedder.before_embed = raise_for_listed


def _timeout(text: str) -> EmbeddingsError:
    return EmbeddingsError(f"Timeout embedding {text}", is_transient=True)


def _all_parked(threads: list[threading.Thread]) -> bool:
    """Whether every thread waits on a lock or an event, so none of them is about to send."""
    frames = sys._current_frames()
    return all(
        thread.ident in frames
        and frames[thread.ident].f_code.co_filename.endswith("threading.py")
        and frames[thread.ident].f_code.co_name in {"wait", "acquire"}
        for thread in threads
    )


def _run_concurrently(settings: Settings, queries: list[str]) -> list[Any]:
    with ThreadPoolExecutor(max_workers=len(queries)) as executor:
        futures = [executor.submit(investigate_rag_context, q, settings=settings) for q in queries]
        return [future.result() for future in futures]


def test_lookups_that_arrive_during_a_failing_probe_wait_and_then_skip(
    qdrant: Any, embedder: Any
) -> None:
    """One lookup probes; the 19 others wait for its outcome and send no request."""
    settings = _settings()
    requests: list[str] = []
    probe_started = threading.Event()
    release_probe = threading.Event()

    def hold_the_probe(texts: list[str], is_query: bool) -> None:
        requests.extend(texts)
        probe_started.set()
        release_probe.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)

    embedder.before_embed = hold_the_probe
    embedder.fail("Timeout hanging query", transient=True)
    results: list[Any] = []
    workers = [
        threading.Thread(
            target=lambda n=n: results.append(
                investigate_rag_context(f"query {n}", settings=settings)
            )
        )
        for n in range(LOOKUPS)
    ]
    workers[0].start()
    assert probe_started.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)
    for worker in workers[1:]:
        worker.start()
    # The probe holds in the embedder, and the others wait for it: all 20 threads are parked.
    assert wait_until(lambda: _all_parked(workers))
    release_probe.set()
    for worker in workers:
        worker.join(timeout=THREAD_HANDOFF_BOUND_SECONDS)

    assert (len(requests), results) == (1, [None] * LOOKUPS)


def test_lookups_against_a_healthy_store_all_get_context(qdrant: Any, embedder: Any) -> None:
    seed_chunk(qdrant, embedder, "def hello(): pass")

    results = _run_concurrently(_settings(), ["def hello(): pass"] * LOOKUPS)

    assert [result is not None for result in results] == [True] * LOOKUPS


def test_three_timeouts_pause_lookups_for_60_seconds_and_a_probe_resumes_them(
    qdrant: Any, embedder: Any, clock: ClockFake
) -> None:
    seed_chunk(qdrant, embedder, "def hello(): pass")
    settings = _settings()
    requests = _count_embeddings(embedder)
    embedder.fail("Timeout embedding", transient=True)

    failed = [investigate_rag_context(f"query {n}", settings=settings) for n in (1, 2, 3)]
    clock.shift(15.0)
    paused_first = investigate_rag_context("query 4", settings=settings)
    clock.shift(15.0)
    paused_second = investigate_rag_context("query 5", settings=settings)
    sent_while_paused = len(requests)
    clock.shift(40.0)
    embedder.recover()
    probe = investigate_rag_context("def hello(): pass", settings=settings)
    resumed = investigate_rag_context("def hello(): pass again", settings=settings)

    assert (failed, paused_first, paused_second, sent_while_paused) == ([None] * 3, None, None, 3)
    assert (probe is not None, resumed is not None) == (True, True)


def test_a_rate_limited_lookup_pauses_nothing_for_the_run(qdrant: Any, embedder: Any) -> None:
    """A 429 counts as transient: the lookup is skipped, and the next one goes on."""
    seed_chunk(qdrant, embedder, "def hello(): pass")
    settings = _settings()
    embedder.fail_next(EmbeddingsError("429 No deployments available", is_transient=True))

    skipped = investigate_rag_context("def hello(): pass", settings=settings)
    served = investigate_rag_context("def hello(): pass again", settings=settings)

    assert (skipped, served is not None) == (None, True)


def test_a_failed_probe_pauses_lookups_for_60_seconds_more(
    qdrant: Any, embedder: Any, clock: ClockFake, caplog: pytest.LogCaptureFixture
) -> None:
    """The probe after a pause times out, so lookups pause again; the next probe resumes them.

    Each pause warns once, with the error of the failure that started it.
    """
    seed_chunk(qdrant, embedder, "def hello(): pass")
    settings = _settings()
    requests = _count_embeddings(embedder)
    embedder.fail_next(*(_timeout(text) for text in ("query 1", "query 2", "query 3", "probe 1")))

    with caplog.at_level(logging.WARNING, logger="devops_cli.ai.rag.investigator"):
        failures = [investigate_rag_context(f"query {n}", settings=settings) for n in (1, 2, 3)]
        clock.shift(60.0)
        failed_probe = investigate_rag_context("probe 1", settings=settings)
        clock.shift(59.0)
        in_the_second_pause = investigate_rag_context("query 4", settings=settings)
        clock.shift(1.0)
        probe = investigate_rag_context("probe 2", settings=settings)
        resumed = investigate_rag_context("query 5", settings=settings)

    assert (failures, failed_probe, in_the_second_pause) == ([None, None, None], None, None)
    assert (probe is not None, resumed is not None) == (True, True)
    assert requests == ["query 1", "query 2", "query 3", "probe 1", "probe 2", "query 5"]
    assert [record.getMessage() for record in caplog.records] == [
        "RAG lookups paused for 60s after 3 failures: Timeout embedding query 3.",
        "RAG lookups paused for 60s after 3 failures: Timeout embedding probe 1.",
    ]


def _investigator_records(caplog: pytest.LogCaptureFixture, level: int) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == "devops_cli.ai.rag.investigator" and record.levelno == level
    ]


def test_a_missing_index_is_remembered_for_the_pause_time_and_then_tried_again(
    qdrant: Any, embedder: Any, clock: ClockFake
) -> None:
    """The lookup that finds no index sends one embedding request and one search. The lookups of the
    next 60 seconds send none. The first lookup after the pause tries the store again (#9636)."""
    settings = _settings()
    requests = _count_embeddings(embedder)

    first = investigate_rag_context("query 1", settings=settings)
    clock.shift(30.0)
    during = [investigate_rag_context(f"query {n}", settings=settings) for n in (2, 3, 4)]
    clock.shift(29.0)
    last_second = investigate_rag_context("query 5", settings=settings)
    sent_during_the_pause = len(requests)
    searches_during_the_pause = len([c for c in qdrant.calls if c[0] == "search_points"])
    clock.shift(1.0)
    after = investigate_rag_context("query 6", settings=settings)

    assert (first, during, last_second, after) == (None, [None] * 3, None, None)
    assert (sent_during_the_pause, searches_during_the_pause) == (1, 1)
    assert requests == ["query 1", "query 6"]


def test_a_missing_index_never_opens_the_breaker_and_warns_once_at_warning_level(
    qdrant: Any, embedder: Any, clock: ClockFake, caplog: pytest.LogCaptureFixture
) -> None:
    """Four lookups each find no index after a pause. The failure counter of the breaker stays at
    zero, so no lookup pause starts, and the run warns once. The later reports go to debug."""
    settings = _settings()

    with caplog.at_level(logging.DEBUG, logger="devops_cli.ai.rag.investigator"):
        for number in range(4):
            investigate_rag_context(f"query {number}", settings=settings)
            clock.shift(60.0)

    warnings = _investigator_records(caplog, logging.WARNING)
    debugs = _investigator_records(caplog, logging.DEBUG)
    assert [("devops ai rag index" in message, "paused" in message) for message in warnings] == [
        (True, False)
    ]
    assert len([message for message in debugs if "does not exist" in message]) == 3


def test_a_lookup_after_the_pause_finds_an_index_that_was_built_meanwhile(
    qdrant: Any, embedder: Any, clock: ClockFake
) -> None:
    investigate_rag_context("def hello(): pass", settings=_settings())
    seed_chunk(qdrant, embedder, "def hello(): pass")
    clock.shift(60.0)

    found = investigate_rag_context("def hello(): pass", settings=_settings())

    assert found is not None
    assert found.has_results


def test_clearing_the_investigation_cache_forgets_a_missing_index(
    qdrant: Any, embedder: Any
) -> None:
    requests = _count_embeddings(embedder)
    settings = _settings()
    investigate_rag_context("query 1", settings=settings)

    clear_investigation_cache()
    investigate_rag_context("query 2", settings=settings)

    assert requests == ["query 1", "query 2"]


def test_a_missing_index_warns_with_the_whole_text_after_another_failure(
    qdrant: Any, embedder: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """A lookup fails with a ValueError, and the next lookup finds no index. Each one warns once.
    The warning of the missing index names `devops ai rag index` and ends with the hint about
    `qdrant.url`: the log line does not cut that text (#9636)."""
    settings = _settings()
    _fail_with_a_value_error(embedder, "query 1")
    whole_text = ERRORS.rag.collection_not_found.format(collection=rag_collection_name())

    with caplog.at_level(logging.DEBUG, logger="devops_cli.ai.rag.investigator"):
        investigate_rag_context("query 1", settings=settings)
        investigate_rag_context("query 2", settings=settings)

    warnings = _investigator_records(caplog, logging.WARNING)
    assert len(warnings) == 2
    assert "Embedding payload is broken" in warnings[0]
    assert whole_text in warnings[1]
    assert "devops ai rag index" in warnings[1]
    assert "read the setting `qdrant.url`." in warnings[1]


def test_a_failure_after_a_missing_index_warning_still_warns_once(
    qdrant: Any, embedder: Any, clock: ClockFake, caplog: pytest.LogCaptureFixture
) -> None:
    """The warning of a missing index does not use up the warning of a failure of another kind:
    that failure warns once, and a second failure of that kind logs at debug level (#9636)."""
    settings = _settings()
    _fail_with_a_value_error(embedder, "query 2", "query 3")

    with caplog.at_level(logging.DEBUG, logger="devops_cli.ai.rag.investigator"):
        investigate_rag_context("query 1", settings=settings)
        clock.shift(60.0)
        investigate_rag_context("query 2", settings=settings)
        investigate_rag_context("query 3", settings=settings)

    warnings = _investigator_records(caplog, logging.WARNING)
    assert [("devops ai rag index" in message, "broken" in message) for message in warnings] == [
        (True, False),
        (False, True),
    ]
    assert len([m for m in _investigator_records(caplog, logging.DEBUG) if "broken" in m]) == 1


def test_two_missing_index_errors_warn_once_with_the_whole_text(
    qdrant: Any, embedder: Any, clock: ClockFake, caplog: pytest.LogCaptureFixture
) -> None:
    settings = _settings()
    whole_text = ERRORS.rag.collection_not_found.format(collection=rag_collection_name())

    with caplog.at_level(logging.DEBUG, logger="devops_cli.ai.rag.investigator"):
        investigate_rag_context("query 1", settings=settings)
        clock.shift(60.0)
        investigate_rag_context("query 2", settings=settings)

    warnings = _investigator_records(caplog, logging.WARNING)
    assert len(warnings) == 1
    assert whole_text in warnings[0]
    assert "read the setting `qdrant.url`." in warnings[0]


def test_clearing_the_investigation_cache_lets_a_missing_index_warn_again(
    qdrant: Any, embedder: Any, caplog: pytest.LogCaptureFixture
) -> None:
    settings = _settings()

    with caplog.at_level(logging.WARNING, logger="devops_cli.ai.rag.investigator"):
        investigate_rag_context("query 1", settings=settings)
        clear_investigation_cache()
        investigate_rag_context("query 2", settings=settings)

    assert len(_investigator_records(caplog, logging.WARNING)) == 2
