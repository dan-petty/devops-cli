"""Tests for the ADRs that the alternatives check reads (#3505): what it keeps of an ADR file, which
files of `docs/adr/` are ADRs, which ADRs are in force, the order and the size of the ADRs, and when
a text names a tool.

The status of an ADR is its front matter (#5225): the keys of MADR 4 and the links between the
records. The roadmap is the in-memory store, which holds the files of the repository.
"""

from __future__ import annotations

import datetime
import logging
from pathlib import Path

import pytest

from devops_cli.ai.context_budget import count_tokens
from devops_cli.exceptions.validation import ValidationError
from devops_cli.roadmap.adr import (
    Adr,
    AdrBudget,
    AdrFrontMatter,
    AdrStatus,
    _lenient_adr_of,
    adr_of,
    adrs_in_force,
    fit_to_budget,
    names,
    read_adrs,
    rejects,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

ADR_DIRECTORY = "docs/adr"
FRONT_MATTER = """---
status: accepted
date: 2026-10-23
decision-makers: [owner]
issue: 1535
amends: ["0004"]
amended-by: ["0016"]
body-hash: 0f
---
"""
ADR = f"""{FRONT_MATTER}# Argo Workflows runs the jobs

The Service chose an engine.

## Considered Options

- **DBOS**: runner-up.
- **Temporal and Hatchet**: rejected. Each needs a new Postgres.

## Consequences

- Two Applications carry it.

## Status History

2026-10-28: Amended by ADR 0016, section Labels.
"""
OPTIONS = (
    "## Considered Options\n\n- **DBOS**: runner-up.\n"
    "- **Temporal and Hatchet**: rejected. Each needs a new Postgres."
)


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo="example/roadmap", is_private=False)


def _seed(store: InMemoryRoadmapStore, number: int, title: str, front_matter: str = "") -> None:
    """Commit the ADR `number` with the YAML `front_matter` (no front matter when it is empty),
    `title` and one option."""
    head = f"---\n{front_matter}\n---\n" if front_matter else ""
    store.seed_file(
        f"{ADR_DIRECTORY}/{number:04d}-decision.md",
        f"{head}# {title}\n\nThe text.\n\n## Considered Options\n\n- **Tool**: chosen.\n",
    )


def test_an_adr_keeps_its_number_its_title_its_front_matter_and_its_options_section_only() -> None:
    assert adr_of("docs/adr/0008-argo-workflows.md", ADR) == Adr(
        number=8,
        title="Argo Workflows runs the jobs",
        options=OPTIONS,
        front_matter=AdrFrontMatter(
            status=AdrStatus.ACCEPTED,
            date=datetime.date(2026, 10, 23),
            decision_makers=("owner",),
            issue=1535,
            amends=("0004",),
            amended_by=("0016",),
            body_hash="0f",
        ),
    )


def test_a_front_matter_with_kind_tool_keeps_the_kind_and_a_record_without_it_has_none() -> None:
    tool = adr_of("docs/adr/0052-tool.md", "---\nkind: tool\n---\n# A tool\n")
    plain = adr_of("docs/adr/0053-plain.md", "---\nstatus: proposed\n---\n# Plain\n")

    assert tool is not None
    assert tool.front_matter.kind == "tool"
    assert plain is not None
    assert plain.front_matter.kind is None


def test_an_adr_with_no_options_section_keeps_its_title_and_no_options() -> None:
    adr = adr_of(
        "docs/adr/0013-releases.md", "# Releases use release-please\n\n## Decision\n\nGo.\n"
    )

    assert adr == Adr(number=13, title="Releases use release-please", options="")


def test_an_adr_with_no_front_matter_has_no_status_and_is_in_force() -> None:
    adr = adr_of("docs/adr/0009-a.md", "# T\n\n[ADR 0015](0015-x.md) supersedes this ADR.\n")

    assert adr is not None
    assert (adr.front_matter, adr.in_force) == (AdrFrontMatter(), True)


@pytest.mark.parametrize(
    "front_matter",
    [
        pytest.param("status: accepted\nsuperseded_by: ['0012']", id="unknown-key"),
        pytest.param("status: superseded\nsuperseded-by: [0012]", id="a-number-not-a-string"),
        pytest.param("status: superseded\nsuperseded-by: ['12']", id="not-four-digits"),
        pytest.param("status: superseded by ADR-0021", id="unknown-status"),
        pytest.param("- accepted", id="not-a-mapping"),
        pytest.param("kind: library", id="unknown-kind"),
        pytest.param("status: accepted\ndecision-makers: Ann, Bob", id="free-text-decision-makers"),
        pytest.param("status: accepted\ntags: [a]", id="unknown-key-tags"),
        pytest.param("status: Accepted", id="status-without-case"),
        pytest.param("status: accepted\ndate: 2025-01", id="month-only-date"),
        pytest.param("status: accepted\nparent: ADR-0001\nnav_order: 3", id="parent-and-nav-order"),
        pytest.param("status: draft", id="draft"),
    ],
)
def test_a_front_matter_that_is_not_valid_stops_the_read_and_names_the_file(
    front_matter: str,
) -> None:
    with pytest.raises(ValidationError, match=r"docs/adr/0011-old\.md"):
        adr_of("docs/adr/0011-old.md", f"---\n{front_matter}\n---\n# Old\n")


def test_an_adr_entry_gives_its_number_its_title_the_adrs_that_amend_it_and_its_options() -> None:
    adr = Adr(number=8, title="Argo Workflows", options="## Considered Options\n\n- A.")
    amended = Adr(
        number=9,
        title="Next",
        options="",
        front_matter=AdrFrontMatter(amended_by=("0010", "0021")),
    )

    assert (adr.entry, amended.entry, Adr(number=10, title="Last", options="").entry) == (
        "ADR 0008: Argo Workflows\n## Considered Options\n\n- A.",
        "ADR 0009: Next\nAmended by ADR 0010, ADR 0021.",
        "ADR 0010: Last",
    )


@pytest.mark.parametrize(
    ("path", "text"),
    [
        pytest.param("docs/adr/README.md", ADR, id="readme"),
        pytest.param("docs/adr/0001.md", ADR, id="no-name-after-the-number"),
        pytest.param("docs/adr/001-short.md", ADR, id="three-digits"),
        pytest.param("docs/adr/0001-notes.txt", ADR, id="not-markdown"),
        pytest.param(
            "docs/adr/0001-no-title.md", "No heading.\n\n## Considered Options\n", id="no-h1"
        ),
        pytest.param("docs/adr/0001-blank-title.md", "# \n\nThe text.\n", id="blank-h1"),
    ],
)
def test_a_file_that_is_no_adr_gives_none(path: str, text: str) -> None:
    assert adr_of(path, text) is None


def test_the_adrs_of_a_repository_come_newest_first_and_leave_out_a_file_that_is_no_adr(
    store: InMemoryRoadmapStore,
) -> None:
    store.seed_file(f"{ADR_DIRECTORY}/0007-first.md", "# First\n\n## Considered Options\n\n- A.\n")
    store.seed_file(f"{ADR_DIRECTORY}/0009-third.md", "# Third\n")
    store.seed_file(f"{ADR_DIRECTORY}/0008-second.md", "# Second\n")
    store.seed_file(f"{ADR_DIRECTORY}/README.md", "# Decisions\n")

    assert [(adr.number, adr.title) for adr in read_adrs(store)] == [
        (9, "Third"),
        (8, "Second"),
        (7, "First"),
    ]


def test_adrs_with_one_number_come_by_path_in_any_order_of_the_texts() -> None:
    """The hash of the ADRs in force reads this order, and `explain` gives the texts of a set
    (#11798)."""
    texts = {f"{ADR_DIRECTORY}/0007-{name}.md": f"# {name}\n" for name in ("b", "a", "c")}

    assert [adr.title for adr in adrs_in_force(texts)] == ["a", "b", "c"]


def test_all_adrs_come_from_one_read(
    store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One request for each record filled the request window of the Service (#11445)."""
    for number in range(1, 90):
        store.seed_file(f"{ADR_DIRECTORY}/{number:04d}-x.md", f"# Decision {number}\n")
    monkeypatch.setattr(store, "repository_file", pytest.fail)

    assert (len(read_adrs(store)), store.listed) == (89, [ADR_DIRECTORY])


def test_a_repository_with_no_adr_directory_has_no_adr(store: InMemoryRoadmapStore) -> None:
    store.seed_file("README.md", "# Project\n")

    assert read_adrs(store) == ()


def test_only_an_accepted_adr_or_one_with_no_status_is_in_force(
    store: InMemoryRoadmapStore,
) -> None:
    _seed(store, 1, "Quiet")
    _seed(store, 2, "Accepted", "status: accepted")
    _seed(store, 3, "Proposed", "status: proposed")
    _seed(store, 4, "Rejected", "status: rejected")
    _seed(store, 5, "Deprecated", "status: deprecated")
    _seed(store, 6, "Superseded", "status: superseded\nsuperseded-by: ['0002']")

    assert [adr.number for adr in read_adrs(store)] == [2, 1]


def test_an_adr_that_another_adr_supersedes_is_left_out_from_either_side(
    store: InMemoryRoadmapStore,
) -> None:
    # ADR 1 names its successor itself, and ADR 5 names the ADR that it replaces.
    _seed(store, 1, "Old", "status: accepted\nsuperseded-by: ['0002']")
    _seed(store, 2, "Middle", "status: accepted")
    _seed(store, 4, "Replaced", "status: accepted")
    _seed(store, 5, "Newest", "status: accepted\nsupersedes: ['0004']")

    assert [adr.number for adr in read_adrs(store)] == [5, 2]


def test_an_adr_that_another_adr_amends_stays_and_its_entry_names_the_amending_adrs(
    store: InMemoryRoadmapStore,
) -> None:
    _seed(store, 4, "Gate", "status: accepted\namended-by: ['0014']")
    _seed(store, 14, "Checks", "status: accepted\namends: ['0004']")

    first, second = read_adrs(store)

    assert (first.number, second.entry.splitlines()[:2]) == (
        14,
        ["ADR 0004: Gate", "Amended by ADR 0014."],
    )


def test_a_front_matter_with_keys_that_the_model_does_not_define_keeps_the_record(
    store: InMemoryRoadmapStore, caplog: pytest.LogCaptureFixture
) -> None:
    _seed(store, 2, "Middle", "status: accepted\ntags: [a]\nparent: ADR-0001\nnav_order: 3")

    with caplog.at_level(logging.WARNING):
        (adr,) = read_adrs(store)

    assert ((adr.number, adr.title), caplog.records) == ((2, "Middle"), [])


def test_a_free_text_decision_makers_is_one_item_and_a_list_is_one_item_for_each_value(
    store: InMemoryRoadmapStore, caplog: pytest.LogCaptureFixture
) -> None:
    _seed(store, 2, "Text", "status: accepted\ndecision-makers: Ann, Bob")
    _seed(store, 3, "List", "status: accepted\ndecision-makers: [Ann, Bob]")

    with caplog.at_level(logging.WARNING):
        listed, text = read_adrs(store)

    assert (
        text.front_matter.decision_makers,
        listed.front_matter.decision_makers,
        caplog.records,
    ) == (("Ann, Bob",), ("Ann", "Bob"), [])


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        pytest.param("Accepted", AdrStatus.ACCEPTED, id="without-case"),
        pytest.param("draft", AdrStatus.PROPOSED, id="draft"),
        pytest.param("superseded by ADR-0005", AdrStatus.SUPERSEDED, id="superseded-by-adr"),
    ],
)
def test_the_lenient_read_maps_the_status_of_a_record_and_logs_no_warning(
    store: InMemoryRoadmapStore,
    caplog: pytest.LogCaptureFixture,
    status: str,
    expected: AdrStatus,
) -> None:
    path = "docs/adr/0002-decision.md"
    _seed(store, 2, "Middle", f"status: {status}")

    with caplog.at_level(logging.WARNING):
        adr = _lenient_adr_of(path, store.repository_file(path))

    assert adr is not None
    assert (adr.front_matter.status, caplog.records) == (expected, [])


def test_an_accepted_record_reaches_the_request_and_a_draft_or_a_superseded_one_does_not(
    store: InMemoryRoadmapStore,
) -> None:
    _seed(store, 1, "Case", "status: Accepted")
    _seed(store, 2, "Draft", "status: draft")
    _seed(store, 3, "Superseded", "status: superseded by ADR-0005")

    assert [adr.number for adr in read_adrs(store)] == [1]


def test_a_month_only_date_is_no_date_and_a_full_iso_date_is_kept(
    store: InMemoryRoadmapStore, caplog: pytest.LogCaptureFixture
) -> None:
    _seed(store, 2, "Month", "status: accepted\ndate: 2025-01")
    _seed(store, 3, "Day", "status: accepted\ndate: 2025-01-15")
    _seed(store, 4, "Text", 'status: accepted\ndate: "2025-01-15"')

    with caplog.at_level(logging.WARNING):
        text, day, month = read_adrs(store)

    assert (
        month.front_matter.date,
        day.front_matter.date,
        text.front_matter.date,
        caplog.records,
    ) == (None, datetime.date(2025, 1, 15), datetime.date(2025, 1, 15), [])


def test_a_null_status_is_no_status_and_the_record_is_in_force(
    store: InMemoryRoadmapStore, caplog: pytest.LogCaptureFixture
) -> None:
    _seed(store, 2, "Middle", "status:")

    with caplog.at_level(logging.WARNING):
        (adr,) = read_adrs(store)

    assert (adr.front_matter.status, adr.in_force, caplog.records) == (None, True, [])


def test_a_front_matter_that_is_not_yaml_is_left_out_with_a_warning_that_names_it(
    store: InMemoryRoadmapStore, caplog: pytest.LogCaptureFixture
) -> None:
    _seed(store, 1, "Valid", "status: accepted")
    _seed(store, 2, "Broken", "tags: [a")

    with caplog.at_level(logging.WARNING):
        adrs = read_adrs(store)

    assert [adr.number for adr in adrs] == [1]
    assert ["docs/adr/0002-decision.md" in record.getMessage() for record in caplog.records] == [
        True
    ]


def test_a_link_number_that_yaml_reads_as_an_integer_is_left_out_with_a_warning_that_names_it(
    store: InMemoryRoadmapStore, caplog: pytest.LogCaptureFixture
) -> None:
    _seed(store, 2, "Link", "status: superseded\nsuperseded-by: [0012]")

    with caplog.at_level(logging.WARNING):
        adrs = read_adrs(store)

    assert adrs == ()
    assert ["docs/adr/0002-decision.md" in record.getMessage() for record in caplog.records] == [
        True
    ]


@pytest.mark.parametrize(
    "front_matter",
    [
        pytest.param("- accepted", id="not-a-mapping"),
        pytest.param("decision-makers: {Ann: 1}", id="decision-makers-not-a-text-or-a-list"),
        pytest.param("status: accepted\nsuperseded-by: ['12']", id="link-number-not-four-digits"),
    ],
)
def test_a_record_whose_front_matter_is_still_not_valid_is_left_out_with_a_warning(
    store: InMemoryRoadmapStore, caplog: pytest.LogCaptureFixture, front_matter: str
) -> None:
    _seed(store, 2, "Broken", front_matter)

    with caplog.at_level(logging.WARNING):
        adrs = read_adrs(store)

    assert adrs == ()
    assert ["docs/adr/0002-decision.md" in record.getMessage() for record in caplog.records] == [
        True
    ]


def _entries(count: int, options: str) -> tuple[Adr, ...]:
    """`count` ADRs, the newest first, each with the same `options`."""
    return tuple(
        Adr(number=number, title=f"Decision {number}", options=options)
        for number in range(count, 0, -1)
    )


def test_adrs_that_fit_the_cap_are_all_kept_and_log_nothing(
    caplog: pytest.LogCaptureFixture,
) -> None:
    adrs = _entries(3, "- **Tool**: chosen.")

    with caplog.at_level(logging.WARNING):
        kept = fit_to_budget(adrs, max_tokens=500)

    assert (kept, caplog.records) == (AdrBudget(full=adrs, indexed=()), [])


def test_adrs_over_the_cap_keep_newest_full_and_index_the_rest_with_no_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    options = "\n".join(f"- **Tool {n}**: rejected, for a reason." for n in range(12))
    adrs = _entries(5, options)
    cap = 500

    with caplog.at_level(logging.WARNING, logger="devops_cli.roadmap.adr"):
        kept = fit_to_budget(adrs, max_tokens=cap)

    assert [adr.number for adr in kept.full] + [adr.number for adr in kept.indexed] == [
        5,
        4,
        3,
        2,
        1,
    ]
    assert len(kept.full) >= 1
    assert len(kept.indexed) >= 1
    assert count_tokens(kept.text) <= cap
    for adr in kept.indexed:
        assert f"ADR {adr.number:04d}: {adr.title}" in kept.text.splitlines()
    assert [r for r in caplog.records if r.name == "devops_cli.roadmap.adr"] == []


def test_an_entry_that_is_over_the_cap_alone_is_indexed_and_a_smaller_older_one_stays(
    caplog: pytest.LogCaptureFixture,
) -> None:
    huge = Adr(number=9, title="Huge", options="\n".join(f"- **T{n}**: no." for n in range(900)))
    small = Adr(number=8, title="Small", options="- **Tool**: chosen.")

    with caplog.at_level(logging.WARNING, logger="devops_cli.roadmap.adr"):
        kept = fit_to_budget((huge, small), max_tokens=200)

    assert ([adr.number for adr in kept.full], [adr.number for adr in kept.indexed]) == ([8], [9])
    assert count_tokens(kept.text) <= 200
    assert "ADR 0009: Huge" in kept.text
    assert [r for r in caplog.records if r.name == "devops_cli.roadmap.adr"] == []


def test_fit_to_budget_empty_and_tiny_cap_index_overflow_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Empty input returns empty budget; a cap smaller than all index lines drops trailing index lines with warning (#8544)."""
    assert fit_to_budget((), max_tokens=100) == AdrBudget(full=(), indexed=())
    adrs = _entries(3, "- **Tool**: chosen.")
    tiny_cap = count_tokens(adrs[0].index_line) + 1

    with caplog.at_level(logging.WARNING, logger="devops_cli.roadmap.adr"):
        kept = fit_to_budget(adrs, max_tokens=tiny_cap)

    assert kept == AdrBudget(full=(), indexed=(adrs[0],))
    messages = [r.getMessage() for r in caplog.records if r.name == "devops_cli.roadmap.adr"]
    assert len(messages) == 1
    assert "ADR 0002, ADR 0001" in messages[0]


@pytest.mark.parametrize(
    ("text", "tool_names", "named"),
    [
        pytest.param("The dashboard shows Grafana panels", ("grafana/grafana",), False, id="bare"),
        pytest.param("The `grafana` panels", ("grafana/grafana",), True, id="code-span"),
        pytest.param("see [Grafana](https://x.test/g)", ("grafana/grafana",), True, id="link-text"),
        pytest.param("see [docs](https://x.test/grafana)", ("grafana",), True, id="link-target"),
        pytest.param(
            "- **Temporal and Hatchet**: rejected.", ("temporalio/temporal",), True, id="bold"
        ),
        pytest.param(
            "Temporal and Hatchet: rejected.", ("temporalio/temporal",), False, id="plain"
        ),
        pytest.param(
            "the Argo Workflows controller", ("argoproj/argo-workflows",), True, id="words"
        ),
        pytest.param("it uses argo_workflows here", ("argo-workflows",), True, id="underscore"),
        pytest.param(
            "DBOS Transact in-process", ("dbos-inc/dbos-transact-py",), False, id="suffix"
        ),
        pytest.param(
            "DBOS Transact in-process",
            ("dbos-inc/dbos-transact-py", "DBOS Transact"),
            True,
            id="display-name",
        ),
        pytest.param("use release-please", ("googleapis/release-please",), True, id="two-words"),
        pytest.param("Run example/scanner now.", ("example/scanner",), True, id="owner-name"),
        pytest.param(
            "see https://github.com/example/scanner.", ("example/scanner",), True, id="url"
        ),
        pytest.param("Run the scanner now.", ("example/scanner",), False, id="bare-name-of-a-repo"),
        pytest.param("add pytest-cov", ("pytest-dev/pytest",), False, id="longer-name"),
        pytest.param("add `pytest-cov`", ("pytest-dev/pytest",), False, id="longer-name-in-code"),
        pytest.param("the `scanners` run", ("example/scanner",), False, id="part-of-a-word"),
        pytest.param("a `rescanner`", ("scanner",), False, id="end-of-a-word"),
        pytest.param("```\njust build\n```", ("casey/just",), False, id="fence-is-bare"),
        pytest.param("A line\n![logo](x.png) and `scanner`", ("scanner",), True, id="line-image"),
        pytest.param("nothing here", ("example/scanner",), False, id="absent"),
        pytest.param("anything", ("",), False, id="empty-name"),
        pytest.param("The `scanner` runs", (), False, id="no-name"),
    ],
)
def test_a_text_names_a_tool_by_its_names_in_the_forms_that_say_so(
    text: str, tool_names: tuple[str, ...], named: bool
) -> None:
    assert names(text, *tool_names) is named


@pytest.mark.parametrize(
    ("text", "tool"),
    [
        pytest.param("This task adds a check.", "go-task/task", id="task"),
        pytest.param("just add it", "casey/just", id="just"),
        pytest.param("Send requests to the API", "psf/requests", id="requests"),
        pytest.param("build the image", "pypa/build", id="build"),
        pytest.param("a rich comment", "Textualize/rich", id="rich"),
        pytest.param("act on it", "nektos/act", id="act"),
    ],
)
def test_a_common_word_in_plain_prose_does_not_name_a_tool_of_that_name(
    text: str, tool: str
) -> None:
    assert names(text, tool) is False


@pytest.mark.parametrize(
    ("text", "tool"),
    [
        pytest.param("Run `just` for the build.", "casey/just", id="code-span"),
        pytest.param("Use [just](https://just.systems) here.", "casey/just", id="link"),
        pytest.param("Use casey/just here.", "casey/just", id="owner-name"),
    ],
)
def test_a_common_word_in_a_code_span_a_link_or_the_owner_name_form_names_the_tool(
    text: str, tool: str
) -> None:
    assert names(text, tool) is True


# The options of ADR 0010 as the repository holds them: the chosen option and three rejected ones
# name OpenSpec (#3258, #4661).
OPENSPEC_OPTIONS = (
    "## Considered Options\n\n"
    "- **Adopt OpenSpec and delete the task files** (chosen): one planning format.\n"
    "- **Adopt OpenSpec beside the task files**: rejected. Two sources of truth.\n"
    "- **Keep the task files**: rejected. Planning stays a format every agent must learn.\n"
    "- **A forked schema with a `feasibility` artifact**: rejected. It drifts."
)


@pytest.mark.parametrize(
    ("adr", "tool_names", "rejected"),
    [
        pytest.param(
            Adr(8, "Argo Workflows runs the jobs", OPTIONS),
            ("temporalio/temporal", "Temporal"),
            True,
            id="rejected-option",
        ),
        pytest.param(
            Adr(8, "Argo Workflows runs the jobs", OPTIONS),
            ("dbos-inc/dbos-transact-py", "DBOS"),
            True,
            id="runner-up-option",
        ),
        pytest.param(
            Adr(10, "OpenSpec is the spec and change proposal layer", OPENSPEC_OPTIONS),
            ("Fission-AI/OpenSpec", "OpenSpec"),
            False,
            id="chosen-option-names-it-too",
        ),
        pytest.param(
            Adr(
                9,
                "Use **Temporal** for the jobs",
                "## Considered Options\n\n- **Temporal**: rejected for now.",
            ),
            ("temporalio/temporal", "Temporal"),
            False,
            id="title-names-it",
        ),
        pytest.param(
            Adr(
                11,
                "Releases",
                "## Considered Options\n\n- **Celery, Dramatiq and Huey**: not chosen, after a "
                "comparison.",
            ),
            ("celery/celery", "Celery"),
            True,
            id="not-chosen",
        ),
        pytest.param(
            Adr(12, "Temporal is out", "The ADR has no options."),
            ("temporalio/temporal", "Temporal"),
            False,
            id="no-option",
        ),
    ],
)
def test_an_adr_rejects_a_tool_when_no_chosen_or_adopted_option_names_it(
    adr: Adr, tool_names: tuple[str, ...], rejected: bool
) -> None:
    assert rejects(adr, *tool_names) is rejected


@pytest.mark.parametrize(
    ("option", "rejected"),
    [
        ("**Changie**: chosen, although changie was not chosen for the tags.", False),
        ("**Changie**: not chosen, after a comparison.", True),
        ("**Changie**: adopted, then not adopted for the next release.", False),
    ],
    ids=["chosen-and-not-chosen", "only-not-chosen", "adopted-and-not-adopted"],
)
def test_a_chosen_marker_wins_over_a_not_chosen_phrase(option: str, rejected: bool) -> None:
    adr = Adr(11, "Releases", f"## Considered Options\n\n- {option}")
    assert rejects(adr, "changie") is rejected


def _real_adr(number: int) -> Adr:
    path = next(Path(ADR_DIRECTORY).glob(f"{number:04d}-*.md"))
    adr = adr_of(f"{ADR_DIRECTORY}/{path.name}", path.read_text(encoding="utf-8"))
    assert adr is not None
    return adr


@pytest.mark.parametrize(
    ("number", "tool_names", "rejected"),
    [
        (61, ("google/gvisor", "gVisor"), False),
        (61, ("containers/bubblewrap", "bubblewrap"), True),
        (61, ("kubernetes-sigs/agent-sandbox",), False),
        (24, ("IBM Carbon",), True),
        (24, ("GitHub Primer", "Primer"), True),
        (52, ("APScheduler",), True),
        (49, ("argoproj/argo-events", "Argo Events"), True),
        (5, ("github/codeql", "CodeQL"), False),
        (62, ("Fission-AI/OpenSpec", "OpenSpec"), False),
        (51, ("hynek/stamina", "stamina"), True),
        (51, ("jd/tenacity", "tenacity"), False),
        (51, ("agronholm/anyio", "anyio"), False),
        (51, ("subprocess",), False),
        (60, ("argoproj-labs/argocd-image-updater", "Argo CD Image Updater"), True),
        (60, ("dependabot/dependabot-core", "Dependabot"), True),
        (60, ("renovatebot/renovate", "Renovate"), False),
        (60, ("renovate", "Renovate Helm chart"), False),
    ],
    ids=[
        "gvisor",
        "bubblewrap",
        "deferred-agent-sandbox",
        "ibm-carbon",
        "github-primer",
        "apscheduler",
        "adr-0049-argo-events",
        "codeql",
        "openspec-chosen",
        "stamina",
        "tenacity-chosen",
        "anyio-side-note",
        "subprocess-chosen",
        "image-updater",
        "dependabot",
        "renovate-chosen",
        "renovate-helm-chart",
    ],
)
def test_the_census_rejections_replay(
    number: int, tool_names: tuple[str, ...], rejected: bool
) -> None:
    assert rejects(_real_adr(number), *tool_names) is rejected


# The tools that the chosen option of ADR 0071 or ADR 0072 uses, and the tools in use that the
# reason of a rejected option names (#9643). "MCP server" keeps the subject of the option that
# rejects the brain role in the existing server off the tool.
_NEW_RECORD_TOOLS: dict[int, tuple[str, ...]] = {
    71: (
        "Valkey",
        "valkey-devops",
        "valkey-roadmap",
        "gidgethub",
        "deps.dev",
        "SPDX",
        "git",
        "Argo Workflows",
    ),
    72: (
        "valkey-roadmap",
        "Valkey",
        "MCP",
        "MCP server",
        "FastMCP",
        "Qdrant",
        "k8up",
        "restic",
        "gitleaks",
        "LiteLLM",
        "Open WebUI",
        "Argo CD",
        "Grafana",
    ),
}


@pytest.mark.parametrize(
    ("number", "tool"),
    [(number, tool) for number, tools in _NEW_RECORD_TOOLS.items() for tool in tools],
)
def test_new_records_reject_no_tool_that_a_chosen_option_uses(number: int, tool: str) -> None:
    """ADR 0071 and ADR 0072 refuse no tool that their chosen option uses (#9643)."""
    assert not rejects(_real_adr(number), tool)


@pytest.mark.parametrize(
    ("adr", "tool_names", "rejected"),
    [
        pytest.param(
            _real_adr(41),
            ("Mastercard/restapi", "restapi"),
            False,
            id="adr-0041-deferred-until",
        ),
        pytest.param(
            Adr(
                41,
                "Deferred option check",
                "## Considered Options\n\n"
                "- **Tool A**: deferred until another component is ready.\n"
                "- **Tool B**: rejected, because it lacks an audit log.",
            ),
            ("Tool A",),
            False,
            id="synthetic-deferred-until",
        ),
        pytest.param(
            Adr(
                41,
                "Deferred option check",
                "## Considered Options\n\n"
                "- **Tool A**: deferred until another component is ready.\n"
                "- **Tool B**: rejected, because it lacks an audit log.",
            ),
            ("Tool B",),
            True,
            id="synthetic-rejected",
        ),
    ],
)
def test_deferred_until_option_is_not_counted_as_rejection(
    adr: Adr, tool_names: tuple[str, ...], rejected: bool
) -> None:
    """An option stating `deferred until <condition>.` refuses no tool (#8529)."""
    assert rejects(adr, *tool_names) is rejected


@pytest.mark.parametrize(
    ("adr", "tool_names", "rejected"),
    [
        pytest.param(
            _real_adr(14),
            ("dan-petty/devops-cli", "devops-cli"),
            False,
            id="adr-0014-link-target",
        ),
        pytest.param(
            Adr(
                14,
                "Checks",
                "## Considered Options\n\n"
                "- **See [#2086](https://github.com/example/devops-cli/issues/2086)**: rejected.",
            ),
            ("example/devops-cli", "devops-cli"),
            False,
            id="link-target-inside-option-title",
        ),
        pytest.param(
            _real_adr(21),
            ("kubernetes/kubernetes", "kubernetes"),
            False,
            id="adr-0021-kubernetes-lease",
        ),
        pytest.param(
            _real_adr(22),
            ("kubernetes/kubernetes", "kubernetes"),
            False,
            id="adr-0022-kubernetes-field",
        ),
        pytest.param(
            _real_adr(6),
            ("cli/cli", "gh"),
            False,
            id="adr-0006-through-gh-cli",
        ),
        pytest.param(
            Adr(
                6,
                "Requests",
                "## Considered Options\n\n- **Using the `gh` CLI**: rejected.",
            ),
            ("cli/cli", "gh"),
            False,
            id="gh-cli-qualifier-without-preposition",
        ),
        pytest.param(
            _real_adr(5),
            ("github/codeql", "CodeQL"),
            False,
            id="adr-0005-bundling-codeql-cli",
        ),
        pytest.param(
            Adr(
                5,
                "Findings",
                "## Considered Options\n\n- **Bundling CodeQL**: rejected by licence.",
            ),
            ("github/codeql", "CodeQL"),
            False,
            id="bundling-method-without-cli",
        ),
        pytest.param(
            _real_adr(52),
            ("dbos-inc/dbos-transact-py", "DBOS Transact"),
            True,
            id="adr-0052-dbos-transact-in-process",
        ),
        pytest.param(
            _real_adr(52),
            ("valkey-io/valkey", "valkey"),
            False,
            id="adr-0052-valkey-after-on",
        ),
        pytest.param(
            _real_adr(21),
            ("astral-sh/uv", "uv"),
            False,
            id="adr-0021-uv-cache",
        ),
        pytest.param(
            _real_adr(21),
            ("valkey-io/valkey", "valkey"),
            False,
            id="adr-0021-valkey",
        ),
        pytest.param(
            _real_adr(22),
            ("dan-petty/devops-cli", "devops-cli"),
            False,
            id="adr-0022-devops-cli-paren",
        ),
        pytest.param(
            Adr(
                14,
                "Checks",
                "## Considered Options\n\n- **Use example/devops-cli for this**: rejected.",
            ),
            ("example/devops-cli", "devops-cli"),
            True,
            id="explicit-owner-name-in-title",
        ),
    ],
)
def test_rejects_matches_option_subject_and_ignores_links_qualifiers_and_methods(
    adr: Adr, tool_names: tuple[str, ...], rejected: bool
) -> None:
    assert rejects(adr, *tool_names) is rejected


def _in_force_repo_adrs() -> list[Adr]:
    """Load and filter all ADRs in force from `docs/adr/` (#5049)."""
    from tests.support.paths import REPO_ROOT

    adrs = [
        adr_of(path.as_posix(), path.read_text(encoding="utf-8"))
        for path in sorted((REPO_ROOT / "docs" / "adr").glob("[0-9][0-9][0-9][0-9]-*.md"))
    ]
    superseded = {s for item in adrs for s in item.front_matter.supersedes}
    return [
        item
        for item in adrs
        if item.front_matter.status in (None, AdrStatus.ACCEPTED)
        and f"{item.number:04d}" not in superseded
    ]


def assert_adr_budget_headroom(adrs: list[Adr], *, cap: int, margin: int = 1000) -> tuple[int, int]:
    """Fail when the newest ADR entry keeps less than `margin` tokens under `cap` (#5049, #8544)."""
    if not adrs:
        return 0, cap
    newest = max(adrs, key=lambda item: item.number)
    newest_tokens = count_tokens(newest.entry)
    headroom = cap - newest_tokens
    if headroom < margin:
        raise AssertionError(
            f"Newest ADR {newest.number:04d} uses {newest_tokens} of {cap} tokens "
            f"(headroom {headroom} < {margin})"
        )
    return newest_tokens, headroom


def _parse_adr_cap_comment(constants_source: str) -> tuple[int, int, int]:
    """Extract (adr_count, newest_tokens, margin_tokens) from the constant comment (#5049, #8544)."""
    import re

    match = re.search(
        r"# The (?P<count>\d+) ADRs in force keep newest ADR \d{4} at (?P<tokens>\d+) tokens[^\n]*?"
        r"(?P<margin>\d+)-token margin.*?\nCONST_ROADMAP_ADR_DIRECTORY",
        constants_source,
        re.DOTALL,
    )
    if match is None:
        raise AssertionError(
            "CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS comment must state '<N> ADRs in force "
            "keep newest ADR <NNNN> at <T> tokens ... <M>-token margin'"
        )
    return int(match.group("count")), int(match.group("tokens")), int(match.group("margin"))


def test_adrs_in_force_keep_headroom_and_matching_constant_comment() -> None:
    """`CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` keeps >= 1,000 tokens headroom above newest ADR (#5049, #8544)."""
    from devops_cli.config.constants import CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS
    from tests.support.paths import REPO_ROOT

    in_force = _in_force_repo_adrs()
    newest_tokens, headroom = assert_adr_budget_headroom(
        in_force, cap=CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS
    )
    assert headroom >= 1000

    constants_text = (REPO_ROOT / "src" / "devops_cli" / "config" / "constants.py").read_text(
        encoding="utf-8"
    )
    commented_count, commented_tokens, commented_margin = _parse_adr_cap_comment(constants_text)
    assert (commented_count, commented_tokens, commented_margin) == (
        len(in_force),
        newest_tokens,
        1000,
    )


def test_adr_budget_headroom_guard_fails_naming_newest_adr() -> None:
    """The headroom helper fails and names the newest ADR when its entry leaves under 1,000 tokens (#8544)."""
    options = "\n".join(f"- **Tool {n}**: chosen." for n in range(120))
    adrs = list(_entries(2, options))
    newest = max(adrs, key=lambda item: item.number)
    newest_tokens = count_tokens(newest.entry)
    with pytest.raises(AssertionError, match=r"ADR 0002"):
        assert_adr_budget_headroom(adrs, cap=newest_tokens + 900, margin=1000)


def test_adr_constant_comment_mismatch_fails_guard() -> None:
    """Stale count/token comments are rejected by `_parse_adr_cap_comment` (#5049)."""
    with pytest.raises(AssertionError, match="comment must state"):
        _parse_adr_cap_comment(
            "# The 17 ADRs hold about 6,000 tokens.\nCONST_ROADMAP_ADR_DIRECTORY"
        )
