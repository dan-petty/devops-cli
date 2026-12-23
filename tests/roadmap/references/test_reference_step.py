"""The reference step of one item (#4672): its searches inside the bounds, the gates and the rank
of its candidates, the permalinks that it verifies at the head commit, its documentation links,
its modes, and how it fails soft.

The roadmap is the in-memory store, which answers the code search, the repository search, the
reference facts and the file of a candidate. deps.dev and the documentation pages answer at the
HTTP edge through `web`: deps.dev knows no project unless a test says so. The decision model is
the Jev fake.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

import pytest

from devops_cli.config.defaults import DEFAULT_DEPS_DEV_DEPENDENTS_URL, DEFAULT_DEPS_DEV_PROJECT_URL
from devops_cli.config.settings import Settings
from devops_cli.exceptions.git import GitHubOperationError, GitHubRateLimitError
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.inventory import Inventory, package_keys
from devops_cli.roadmap.job_result import job_lines_to_stderr
from devops_cli.roadmap.references.providers import (
    GitHubCodeSearch,
    GitHubRepositorySearch,
    Hit,
    HitKind,
    SearchKind,
    repositories_query,
)
from devops_cli.roadmap.references.relevance import relevance_of
from devops_cli.roadmap.references.step import (
    Reference,
    ReferenceRequest,
    References,
    ReferenceStep,
)
from devops_cli.roadmap.stores.store import CodeSearchHit, ReferenceFacts
from devops_cli.telemetry.instruments import BRAIN_REFERENCES_TOTAL, DECISION_POINT_TOTAL
from tests.support.fakes.github import github_json, quota_headers
from tests.support.fakes.reference_provider import FakeReferenceProvider
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

if TYPE_CHECKING:
    from devops_cli.config.defaults import RowMode
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.http import WebFake
    from tests.support.fakes.jev import JevFake
    from tests.support.fakes.otlp import FakeCollector

REPO = "example/roadmap"
NOW = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)
HEAD = "a" * 40
QUERY = "pydantic_ai"
TEXT = f"The job needs an agent. Use `{QUERY}`."
# A file of 30 lines whose third line holds the query.
FILE = "\n".join(["# An agent", "", "import pydantic_ai", *(f"line {n}" for n in range(4, 31))])
STEP_LOGGER = "devops_cli.roadmap.references.step"
LINKS_LOGGER = "devops_cli.roadmap.references.links"


def _facts(name: str, **changes: Any) -> ReferenceFacts:
    values: dict[str, Any] = {
        "full_name": name,
        "url": f"https://github.com/{name}",
        "private": False,
        "license": "MIT",
        "pushed_at": NOW - timedelta(days=5),
        "stars": 100,
        "head_sha": HEAD,
    }
    return ReferenceFacts(**{**values, **changes})


def _candidate(
    store: InMemoryRoadmapStore, name: str, path: str = "src/agent.py", **facts: Any
) -> CodeSearchHit:
    """Make the repository `name`, whose head holds `path`, and give the code hit of the file."""
    store.seed_reference_facts(_facts(name, **facts))
    store.seed_other_file(name, path, FILE, ref=HEAD)
    return CodeSearchHit(repository=name, path=path)


def _request(text: str = TEXT, **changes: Any) -> ReferenceRequest:
    values: dict[str, Any] = {"number": 7, "title": "Run an agent", "text": text, "repo": REPO}
    return ReferenceRequest(**{**values, "now": NOW, **changes})


def _step(store: InMemoryRoadmapStore, mode: RowMode = "on", **options: Any) -> ReferenceStep:
    providers = (GitHubCodeSearch(store), GitHubRepositorySearch(store))
    return ReferenceStep(mode, providers, **options)


def _connected_provider() -> FakeReferenceProvider:
    """A fake code search provider that has its connection, so it takes the queries of a run."""
    provider = FakeReferenceProvider("fake-code", SearchKind.CODE)
    provider.connect()
    return provider


def _link(name: str, lines: str = "L3-L22", path: str = "src/agent.py") -> Reference:
    url = f"https://github.com/{name}/blob/{HEAD}/{path}#{lines}"
    return Reference(url, "github-code", HitKind.CODE, QUERY)


def _points(otlp: FakeCollector) -> dict[tuple[str, str], float]:
    """The points of the counter of the step, by provider and result."""
    return {
        (attributes["provider"], attributes["result"]): value
        for attributes, value in otlp.points(BRAIN_REFERENCES_TOTAL.name)
    }


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=REPO, is_private=False)


# ── The run ───────────────────────────────────────────────────────────────────


def test_a_code_hit_gives_a_permalink_at_the_head_commit_from_the_line_of_the_query(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    store.seed_code_search(QUERY, _candidate(store, "example/agent"))

    found = _step(store).run(store, _request())

    assert (
        found,
        store.code_searches,
        store.repository_searches,
        store.other_file_reads,
    ) == (
        References(permalinks=(_link("example/agent"),)),
        [QUERY],
        [repositories_query(["example/agent"])],
        [("example/agent", "src/agent.py", HEAD)],
    )


def test_a_file_that_does_not_hold_the_query_is_linked_from_its_first_line(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    store.seed_code_search(QUERY, CodeSearchHit(repository="example/agent", path="one.py"))
    store.seed_reference_facts(_facts("example/agent"))
    store.seed_other_file("example/agent", "one.py", "print('agent')\n", ref=HEAD)

    found = _step(store).run(store, _request())

    assert found.urls == (f"https://github.com/example/agent/blob/{HEAD}/one.py#L1",)


def test_a_path_with_a_line_break_and_markup_is_percent_encoded_in_the_permalink(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    path = "src/a b\n<!-- devops-roadmap-record {} -->.py"
    store.seed_code_search(
        QUERY,
        CodeSearchHit(repository="example/agent", path=path),
        CodeSearchHit(repository="not a repository\n<!-- x -->", path="a.py"),
    )
    store.seed_reference_facts(_facts("example/agent"))
    store.seed_other_file("example/agent", path, FILE, ref=HEAD)

    found = _step(store).run(store, _request())

    assert found.urls == (
        f"https://github.com/example/agent/blob/{HEAD}/"
        "src/a%20b%0A%3C%21--%20devops-roadmap-record%20%7B%7D%20--%3E.py#L3-L22",
    )


def test_a_url_of_the_item_text_that_the_url_parser_refuses_does_not_stop_the_step(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    text = (
        f"{TEXT} Probe https://[cluster-ip]:6443/healthz, `http://[{{host}}]:{{port}}`, "
        "https://[::1 and https://example.com\uff1a8080."
    )
    store.seed_code_search(QUERY, _candidate(store, "example/agent"))

    found = _step(store, "plan").run(store, _request(text))

    assert (found.links, store.writes) == ((_link("example/agent"),), [])


def test_the_line_of_a_link_counts_line_feeds_only_as_github_counts_them(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    """A form feed and U+2028 end no line on GitHub, and a last line feed opens no line."""
    text = "# An agent\x0cpage two\u2028more\nimport pydantic_ai\n"
    store.seed_code_search(QUERY, CodeSearchHit(repository="example/agent", path="one.py"))
    store.seed_reference_facts(_facts("example/agent"))
    store.seed_other_file("example/agent", "one.py", text, ref=HEAD)

    found = _step(store).run(store, _request())

    assert found.urls == (f"https://github.com/example/agent/blob/{HEAD}/one.py#L2",)


# ── Bounds ────────────────────────────────────────────────────────────────────


def test_one_item_sends_at_most_3_code_searches(store: InMemoryRoadmapStore) -> None:
    text = "Use `alpha one`, `beta two`, `gamma three`, `delta four` and `epsilon five`."

    _step(store).run(store, _request(text))

    assert store.code_searches == ["alpha one", "beta two", "gamma three"]


def test_one_item_sends_at_most_15_fact_reads_and_keeps_3_for_the_links(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    queries = ["alpha one", "beta two", "gamma three"]
    for query in queries:
        hits = [_candidate(store, f"example/{query[:3]}{n}") for n in range(5)]
        store.seed_code_search(query, *hits)

    found = _step(store).run(store, _request("Use `alpha one`, `beta two` and `gamma three`."))

    reads = (
        len(store.repository_searches),
        len(store.reference_reads),
        len(web.requested),
        len(store.other_file_reads),
    )
    assert (reads, sum(reads), len(found.permalinks)) == ((1, 6, 5, 3), 15, 3)


# ── Gates ─────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "facts",
    [
        {"archived": True},
        {"fork": True},
        {"pushed_at": NOW - timedelta(days=366)},
        {"pushed_at": None},
        {"license": "CC0-1.0"},
        {"license": None},
        {"private": True},
    ],
    ids=["archived", "fork", "stale", "never-pushed", "no-osi-license", "no-license", "private"],
)
def test_a_hit_whose_repository_fails_a_gate_is_dropped_and_ranks_no_repository(
    store: InMemoryRoadmapStore, web: WebFake, facts: dict[str, Any]
) -> None:
    store.seed_code_search(
        QUERY, _candidate(store, "example/dropped", **facts), _candidate(store, "example/agent")
    )
    store.seed_repository_search(
        repositories_query(["example/dropped", "example/agent"]),
        _facts("example/dropped", **facts, head_sha=None),
        _facts("example/agent", head_sha=None),
    )

    found = _step(store).run(store, _request())

    assert (found.permalinks, store.reference_reads) == (
        (_link("example/agent"),),
        ["example/agent"],
    )


def test_the_head_facts_gate_a_repository_that_no_repository_search_answers(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    store.seed_code_search(QUERY, _candidate(store, "example/archived", archived=True))

    found = _step(store).run(store, _request())

    assert (found, store.reference_reads, store.other_file_reads) == (
        References(),
        ["example/archived"],
        [],
    )


def test_a_hit_of_this_repository_a_linked_repository_or_a_prose_file_costs_no_read(
    store: InMemoryRoadmapStore,
) -> None:
    store.seed_code_search(
        QUERY,
        _candidate(store, "Example/Roadmap"),
        _candidate(store, "example/linked"),
        _candidate(store, "example/prose", "docs/agent.md"),
    )
    text = f"{TEXT} See https://github.com/example/linked/tree/main/src."

    found = _step(store).run(store, _request(text))

    assert (found, store.repository_searches, store.reference_reads) == (References(), [], [])


@pytest.mark.parametrize(
    "path",
    ["NEWS", "README", "CHANGELOG", "LICENSE", "AUTHORS", "COPYING", "NOTICE", "docs/NEWS"],
)
def test_a_prose_file_with_no_suffix_costs_no_read(store: InMemoryRoadmapStore, path: str) -> None:
    """A file with no suffix that `identify` reads as plain text is prose, as `NEWS` of three
    repositories was linked as code (#6588)."""
    store.seed_code_search(QUERY, _candidate(store, "example/agent", path))

    found = _step(store).run(store, _request())

    assert (found, store.reference_reads) == (References(), [])


@pytest.mark.parametrize(
    "path",
    ["Dockerfile", "README.c", "src/README.c", "HISTORY", "TODO", "configure", "Jenkinsfile"],
)
def test_a_file_with_no_suffix_that_is_no_plain_text_stays_a_code_hit(
    store: InMemoryRoadmapStore, web: WebFake, path: str
) -> None:
    """A name that `identify` does not read as plain text, or a file with a suffix, stays code
    (#6588)."""
    store.seed_code_search(QUERY, _candidate(store, "example/agent", path))

    found = _step(store).run(store, _request())

    assert found.permalinks == (_link("example/agent", path=path),)


@pytest.mark.parametrize(
    "path", ["src/agent.c", "include/agent.h", "bin/run.pl", "run.bat", "run.ksh", "Makefile"]
)
def test_a_source_file_that_a_media_type_table_reads_as_plain_text_is_a_code_hit(
    store: InMemoryRoadmapStore, web: WebFake, path: str
) -> None:
    store.seed_code_search(QUERY, _candidate(store, "example/agent", path))

    found = _step(store).run(store, _request())

    assert found.permalinks == (_link("example/agent", path=path),)


@pytest.mark.parametrize(
    "path",
    [
        "README.md",
        "docs/agent.rst",
        "NOTES.TXT",
        "docs/agent.html",
        "src//agent.py",
        "./agent.py",
        "src/../agent.py",
        "/agent.py",
        "src/",
    ],
)
def test_a_prose_file_and_a_path_with_an_empty_or_a_dot_segment_cost_no_read(
    store: InMemoryRoadmapStore, path: str
) -> None:
    store.seed_code_search(QUERY, _candidate(store, "example/agent", path))

    found = _step(store).run(store, _request())

    assert (found, store.repository_searches, store.reference_reads, store.other_file_reads) == (
        References(),
        [],
        [],
        [],
    )


def test_a_repository_gives_one_link_for_its_first_file(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    first = _candidate(store, "example/agent")
    store.seed_code_search(QUERY, first, _candidate(store, "example/agent", "src/other.py"))

    assert _step(store).run(store, _request()).permalinks == (_link("example/agent"),)


# ── Rank ──────────────────────────────────────────────────────────────────────


def test_of_two_candidates_with_the_same_stars_the_one_with_tests_ranks_first(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    store.seed_code_search(
        QUERY,
        _candidate(store, "example/plain", stars=50),
        _candidate(store, "example/tested", stars=50, has_tests=True),
    )

    found = _step(store).run(store, _request())

    assert found.permalinks == (_link("example/tested"), _link("example/plain"))


def test_the_dependents_and_the_shared_packages_of_deps_dev_raise_the_rank(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    store.seed_code_search(
        QUERY,
        _candidate(store, "example/plain", stars=50),
        _candidate(store, "example/library", stars=50),
        _candidate(store, "example/popular", stars=50),
    )
    for name, package in (("example/library", "agentlib"), ("example/popular", "popular")):
        versions = [
            {
                "versionKey": {"system": "PYPI", "name": package, "version": version},
                "relationType": "SOURCE_REPO",
            }
            for version in ("1.0.0", "1.10.0", "1.9.0")
        ]
        project = quote(f"github.com/{name}", safe="")
        web.content(
            DEFAULT_DEPS_DEV_PROJECT_URL.format(project=project),
            json.dumps({"versions": versions}).encode(),
        )
    web.content(
        DEFAULT_DEPS_DEV_DEPENDENTS_URL.format(system="pypi", name="popular", version="1.10.0"),
        json.dumps({"dependentCount": 5000, "directDependentCount": 999}).encode(),
    )
    inventory = Inventory(package_keys(["pkg:pypi/agentlib@1.0.0"]))

    found = _step(store).run(store, _request(inventory=inventory))

    assert found.permalinks == (
        _link("example/popular"),
        _link("example/library"),
        _link("example/plain"),
    )


def test_a_failed_deps_dev_read_leaves_the_candidate_with_its_other_facts(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    store.seed_code_search(QUERY, _candidate(store, "example/agent"))
    project = quote("github.com/example/agent", safe="")
    web.answer(DEFAULT_DEPS_DEV_PROJECT_URL.format(project=project), 502)

    assert _step(store).run(store, _request()).permalinks == (_link("example/agent"),)


# ── Verification ──────────────────────────────────────────────────────────────


def test_a_path_that_the_head_commit_does_not_hold_is_dropped_and_the_others_are_kept(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    store.seed_reference_facts(_facts("example/moved", stars=900))
    store.seed_code_search(
        QUERY,
        CodeSearchHit(repository="example/moved", path="src/gone.py"),
        _candidate(store, "example/agent"),
    )

    found = _step(store).run(store, _request())

    assert (found.permalinks, store.other_file_reads) == (
        (_link("example/agent"),),
        [("example/moved", "src/gone.py", HEAD), ("example/agent", "src/agent.py", HEAD)],
    )


def test_the_step_keeps_at_most_3_permalinks(store: InMemoryRoadmapStore, web: WebFake) -> None:
    hits = [_candidate(store, f"example/agent{n}", stars=100 - n) for n in range(5)]
    store.seed_code_search(QUERY, *hits)

    found = _step(store).run(store, _request())

    assert found.permalinks == tuple(_link(f"example/agent{n}") for n in range(3))


# ── Modes ─────────────────────────────────────────────────────────────────────


def test_mode_plan_logs_and_counts_the_verified_permalinks_and_writes_nothing(
    store: InMemoryRoadmapStore,
    web: WebFake,
    otlp: FakeCollector,
    caplog: pytest.LogCaptureFixture,
) -> None:
    store.seed_code_search(
        QUERY, _candidate(store, "example/agent"), _candidate(store, "example/other")
    )

    with caplog.at_level(logging.INFO, logger=LINKS_LOGGER):
        found = _step(store, "plan").run(store, _request())

    logged = [record.getMessage() for record in caplog.records if "verified" in record.message]
    assert (len(found.permalinks), store.writes, _points(otlp)) == (
        2,
        [],
        {
            ("github-code", "hit"): 1.0,
            ("github-repository", "empty"): 1.0,
            ("github-code", "verified"): 2.0,
        },
    )
    assert [url in line for url, line in zip(found.urls, logged, strict=True)] == [True, True]


def test_a_job_pod_writes_the_verified_link_to_stderr_and_no_other_info_line_of_the_step(
    store: InMemoryRoadmapStore, web: WebFake, capsys: pytest.CaptureFixture[str]
) -> None:
    """Loki reads the stderr of an alternatives pod, which `job_lines_to_stderr` fills (#10261).
    The link line is on it, with the query that found the link: no other record holds the query, and a
    replay of `brain.reference_relevance` needs it (#10673). The line of a dropped path is not, because it holds the path of a file
    of another repository."""
    store.seed_reference_facts(_facts("example/moved", stars=900))
    store.seed_code_search(
        QUERY,
        CodeSearchHit(repository="example/moved", path="src/gone.py"),
        _candidate(store, "example/agent"),
    )

    with job_lines_to_stderr():
        found = _step(store, "plan").run(store, _request())

    records = [json.loads(line) for line in capsys.readouterr().err.splitlines()]
    assert [(record["level"], record["logger"], bool(record["time"])) for record in records] == [
        ("INFO", LINKS_LOGGER, True)
    ]
    assert [record["message"] for record in records] == [
        f"The reference step of #7 verified {found.urls[0]} (github-code, mode plan: not written)"
        f" for the query: {QUERY}."
    ]


def test_mode_on_counts_no_link_before_the_check_writes_it(
    store: InMemoryRoadmapStore, web: WebFake, otlp: FakeCollector
) -> None:
    store.seed_code_search(QUERY, _candidate(store, "example/agent"))

    found = _step(store, "on").run(store, _request())

    assert (len(found.permalinks), store.writes, _points(otlp)) == (
        1,
        [],
        {("github-code", "hit"): 1.0, ("github-repository", "empty"): 1.0},
    )


def test_mode_off_sends_no_search(store: InMemoryRoadmapStore) -> None:
    store.seed_code_search(QUERY, _candidate(store, "example/agent"))

    found = _step(store, "off").run(store, _request())

    assert (found, store.code_searches) == (References(complete=False), [])


# ── Documentation ─────────────────────────────────────────────────────────────


def test_a_documentation_hit_of_a_host_that_is_not_on_the_allowlist_is_dropped(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    official = "https://docs.python.org/3/library/ast.html"
    provider = _connected_provider()
    provider.answer(
        QUERY,
        Hit("fake-code", HitKind.DOCUMENTATION, QUERY, url="https://example.com/guide"),
        Hit("fake-code", HitKind.DOCUMENTATION, QUERY, url=official),
    )
    web.page(official, "<html>ast</html>")
    request = _request(
        sources=(
            "https://example.com/blog",
            "http://docs.python.org/3/",
            "https://docs.python.org/3/<!-- marker -->",
        )
    )

    found = ReferenceStep("on", (provider,)).run(store, request)

    assert (found, web.requested) == (
        References(documentation=(Reference(official, "fake-code", HitKind.DOCUMENTATION),)),
        [official],
    )


def test_a_source_of_the_check_on_the_allowlist_is_a_documentation_link_of_the_provider_web(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    official = "https://docs.github.com/en/rest/search/search"
    moved = "https://kubernetes.io/docs/moved"
    linked = "https://docs.python.org/3/library/ast.html"
    web.page(official, "<html>search</html>")
    web.page(linked, "<html>ast</html>")
    web.redirect(moved, "https://example.com/elsewhere")
    web.refuse("https://opentelemetry.io/docs/down")
    request = _request(
        f"{TEXT} See {linked}.",
        sources=(official, moved, "https://opentelemetry.io/docs/down", linked, official),
    )

    found = _step(store).run(store, request)

    assert (found.documentation, sorted(web.requested)) == (
        (Reference(official, "web", HitKind.DOCUMENTATION),),
        sorted([official, moved, "https://opentelemetry.io/docs/down"]),
    )


def test_a_documentation_page_is_requested_as_its_source_gave_it(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    """A page of a directory answers with its trailing slash only: without it the host answers a
    redirect, which the step follows for no host."""
    directory = "https://docs.python.org/3/library/"
    web.page(directory, "<html>library</html>")
    web.redirect(directory.rstrip("/"), directory)

    found = _step(store).run(store, _request(sources=(directory, directory.rstrip("/"))))

    assert (found.documentation, web.requested) == (
        (Reference(directory, "web", HitKind.DOCUMENTATION),),
        [directory],
    )


def test_the_step_reads_at_most_3_documentation_pages_and_keeps_its_other_fact_reads(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    pages = tuple(f"https://docs.python.org/3/missing/{n}.html" for n in range(6))
    store.seed_code_search(QUERY, _candidate(store, "example/agent"))

    found = _step(store).run(store, _request(sources=pages))

    read = [url for url in web.requested if url.startswith("https://docs.python.org/")]
    assert (read, found.documentation, found.permalinks) == (
        list(pages[:3]),
        (),
        (_link("example/agent"),),
    )


# ── The decision point ────────────────────────────────────────────────────────


def _shadow(jev: JevFake) -> Any:
    settings = Settings(
        ai={"decision_model": "typesafe/jev-1.14"},
        roadmap={"decisions": {"brain.reference_relevance": "shadow"}},
    )
    return relevance_of(settings, model=jev.model)


def test_a_review_band_in_shadow_keeps_the_rank_and_counts_the_decision(
    store: InMemoryRoadmapStore, web: WebFake, jev: JevFake, otlp: FakeCollector
) -> None:
    store.seed_code_search(
        QUERY,
        _candidate(store, "example/first", stars=900, description="An agent."),
        _candidate(store, "example/second", stars=10),
    )
    jev.picks["off_need"] = 0.6

    found = _step(store, relevance=_shadow(jev)).run(store, _request())

    states = [request["state"] for request in jev.requests]
    expected_snippet = "\n".join(FILE.split("\n")[2:22])
    assert (found.permalinks, states, otlp.points(DECISION_POINT_TOTAL.name)) == (
        (_link("example/first"), _link("example/second")),
        [
            {
                "need": "Run an agent",
                "path": "src/agent.py",
                "description": description,
                "license": "MIT",
                "matched_symbols": QUERY,
                "snippet": expected_snippet,
            }
            for description in ("An agent.", "")
        ],
        [
            (
                {
                    "point": "brain.reference_relevance",
                    "resolver": "model",
                    "band": "review",
                    "mode": "shadow",
                },
                2.0,
            )
        ],
    )


def test_the_decision_point_asks_nothing_for_a_private_repository(
    store: InMemoryRoadmapStore, web: WebFake, jev: JevFake
) -> None:
    store.seed_code_search(QUERY, _candidate(store, "example/agent"))

    found = _step(store, relevance=_shadow(jev)).run(store, _request(private=True))

    assert (len(found.permalinks), jev.requests) == (1, [])


# ── It fails soft ─────────────────────────────────────────────────────────────


def test_a_provider_that_does_not_answer_stops_the_step_at_its_bound(
    store: InMemoryRoadmapStore, otlp: FakeCollector, caplog: pytest.LogCaptureFixture
) -> None:
    """The provider holds each search until the test ends, so the work of the step cannot end
    before the bound, whenever its thread reaches the provider."""
    provider = _connected_provider()
    provider.hold()
    step = ReferenceStep("on", (provider, GitHubRepositorySearch(store)), seconds=0.05)

    try:
        with caplog.at_level(logging.WARNING, logger=STEP_LOGGER):
            found = step.run(store, _request("Use `alpha one` and `beta two`."))
    finally:
        provider.release()

    assert (found, _points(otlp)) == (References(complete=False), {("step", "timeout"): 1.0})
    assert "passed its bound" in caplog.text


def test_the_work_of_the_step_runs_in_a_daemon_thread_that_cannot_hold_the_interpreter(
    store: InMemoryRoadmapStore,
) -> None:
    provider = _connected_provider()

    found = ReferenceStep("on", (provider,)).run(store, _request())

    assert (found, [(thread.name, thread.daemon) for thread in provider.threads]) == (
        References(),
        [("devops-roadmap-references", True)],
    )


def test_an_error_of_the_work_that_is_no_project_error_gives_no_link_and_no_error(
    store: InMemoryRoadmapStore,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A provider breaks its contract and raises `TimeoutError`. The thread of the step reports
    the error, and the step gives no link: the error of the work is never read as the bound."""
    reported: list[type[BaseException]] = []
    monkeypatch.setattr(threading, "excepthook", lambda args: reported.append(args.exc_type))
    provider = _connected_provider()
    provider.fail(TimeoutError("The read timed out."))

    with caplog.at_level(logging.WARNING, logger=STEP_LOGGER):
        found = ReferenceStep("on", (provider,)).run(store, _request())

    assert (found, reported, _points(otlp)) == (
        References(complete=False),
        [TimeoutError],
        {("step", "failed"): 1.0},
    )
    assert "ended with an error" in caplog.text


def test_a_failed_search_gives_no_link_and_no_error(
    store: InMemoryRoadmapStore, otlp: FakeCollector
) -> None:
    store.fail_read("search_code", GitHubOperationError("HTTP 502", operation="roadmap.read"))

    found = _step(store).run(store, _request())

    assert (found, _points(otlp)) == (
        References(complete=False),
        {("github-code", "failed"): 1.0},
    )


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        pytest.param({"code": "custom"}, "Validation Failed: 'Cannot parse ('", id="custom"),
        pytest.param(
            {"code": "invalid"}, "Validation Failed for 'q': 'Cannot parse ('", id="invalid"
        ),
    ],
)
def test_the_warning_of_a_search_that_github_refuses_names_the_status_and_the_reason(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    caplog: pytest.LogCaptureFixture,
    error: dict[str, str],
    reason: str,
) -> None:
    """GitHub refuses a code search with HTTP 422 and gives its reason in `errors[].message`. The
    warning of the step names the class of the error, the status and the reason, also when
    gidgethub names only the field of an error with the code `invalid` (#9274)."""
    path = f"/search/code?q={QUERY}"
    errors = [{"resource": "Search", "field": "q", "message": "Cannot parse (", **error}]
    refusal = {"message": "Validation Failed", "errors": errors}
    quota = quota_headers(9, resource="code_search", limit=10)
    get_github_rate_limiter().update_quota(
        "code_search", remaining=10, limit=10, reset_epoch=time.time() + 60.0
    )
    github_api.route("GET", path, github_json(refusal, status=422, headers=quota))
    with pytest.raises(GitHubOperationError) as refused:
        get_github_session().rest("GET", path)
    store.fail_read("search_code", refused.value)

    with caplog.at_level(logging.WARNING, logger=STEP_LOGGER):
        found = _step(store).run(store, _request())

    warnings = [record.getMessage() for record in caplog.records if "github-code" in record.message]
    assert (found, warnings) == (
        References(complete=False),
        [
            "A search of the reference step of #7 failed at github-code (GitHubOperationError: "
            f"GitHub refused GET {path} (HTTP 422): {reason})."
        ],
    )


def test_a_spent_github_quota_stops_the_step_with_no_link_and_no_error(
    store: InMemoryRoadmapStore, web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    store.seed_code_search(QUERY, _candidate(store, "example/agent"))
    store.fail_read("reference_facts", GitHubRateLimitError("rate limit", operation="roadmap.read"))

    with caplog.at_level(logging.WARNING, logger=STEP_LOGGER):
        found = _step(store).run(store, _request())

    assert (found, store.other_file_reads) == (References(complete=False), [])
    assert "stopped with no link (GitHubRateLimitError)" in caplog.text


def test_a_failed_read_of_the_facts_of_one_repository_keeps_the_other_candidates(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    class _OneFails(InMemoryRoadmapStore):
        def reference_facts(self, full_name: str) -> Any:
            if full_name == "example/broken":
                raise GitHubOperationError("HTTP 502", operation="roadmap.read")
            return super().reference_facts(full_name)

    flaky = _OneFails(repo=REPO)
    flaky.seed_code_search(
        QUERY,
        CodeSearchHit(repository="example/broken", path="a.py"),
        _candidate(flaky, "example/agent"),
    )

    found = _step(flaky).run(flaky, _request())

    assert (found.permalinks, found.complete) == ((_link("example/agent"),), False)


def test_boilerplate_paths_are_dropped_and_code_lines_anchor_the_permalink(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    """Test/mock/template/UI hits are dropped by `Gate.BOILERPLATE`, and permalinks prefer
    non-comment, non-import implementation lines over header comments and imports (#10025)."""
    from devops_cli.roadmap.references.candidates import Gate, hit_gate

    for bad_path in (
        "tests/test_agent.py",
        "src/mock_client.py",
        "templates/8.1-valkey.conf.j2",
        "web/WorkflowTemplate.tsx",
    ):
        hit = Hit(
            provider="github-code",
            kind=HitKind.CODE,
            repository="example/other",
            path=bad_path,
            query=QUERY,
        )
        assert hit_gate(hit, own=REPO, linked=frozenset()) is Gate.BOILERPLATE

    impl_file = "\n".join(
        [
            "# pydantic_ai header comment",
            "import pydantic_ai",
            "",
            "def run_agent():",
            "    return pydantic_ai.Agent('ok')",
        ]
    )
    store.seed_reference_facts(_facts("example/real"))
    store.seed_other_file("example/real", "src/runner.py", impl_file, ref=HEAD)
    store.seed_code_search(
        QUERY,
        CodeSearchHit(repository="example/tests", path="tests/test_agent.py"),
        CodeSearchHit(repository="example/tmpl", path="8.1-valkey.conf.j2"),
        CodeSearchHit(repository="example/ui", path="src/WorkflowTemplate.tsx"),
        CodeSearchHit(repository="example/real", path="src/runner.py"),
    )

    found = _step(store).run(store, _request())

    assert found.urls == (f"https://github.com/example/real/blob/{HEAD}/src/runner.py#L5",)


def test_relevance_mode_on_drops_review_and_flag_candidates_while_keeping_continue(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    """When `brain.reference_relevance` runs in mode `on`, `review` and `flag` drop off-need hits
    while `continue` keeps relevant hits with their matched snippet (#10025)."""
    from dataclasses import dataclass

    from devops_cli.roadmap.decision_step import Band

    @dataclass
    class _StubDecision:
        band: Band

    class _OnChain:
        mode = "on"

        def __init__(self) -> None:
            self.cases: list[Any] = []

        def decide(self, case: Any, *, subject: str = "") -> _StubDecision:
            _ = subject
            self.cases.append(case)
            return _StubDecision(Band.REVIEW if "offneed" in case.path else Band.CONTINUE)

    store.seed_code_search(
        QUERY,
        _candidate(store, "example/offneed", path="src/offneed.py", stars=500),
        _candidate(store, "example/good", path="src/good.py", stars=100),
    )
    chain = _OnChain()

    found = _step(store, relevance=chain).run(store, _request())

    assert found.permalinks == (_link("example/good", path="src/good.py"),)
    assert len(chain.cases) == 2
    assert all(case.snippet for case in chain.cases)
