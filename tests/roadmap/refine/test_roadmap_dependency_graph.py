"""The declared dependencies of the open items as one graph, and the path back to each item that a
dependency leads back to (#6449).
"""

from __future__ import annotations

from itertools import pairwise
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from devops_cli.roadmap.refine.refine import DependencyGraph

from devops_cli.roadmap.stores.store import GitHubState, Item, JobRecord, RefineRecordKey


def _item(
    number: int,
    *,
    record: int | None = None,
    body: str = "",
    state: GitHubState = GitHubState.OPEN,
    parent: int | None = None,
    sub_issues: int = 0,
) -> Item:
    """An item that its job record names as blocked by `record`, with `body`, a sub-issue of
    `parent`, and with `sub_issues` sub-issues of its own."""
    record_block: JobRecord = {} if record is None else {RefineRecordKey.BLOCKED_BY: str(record)}
    return Item(
        number=number,
        title=f"Item {number}",
        url=f"https://example.com/{number}",
        body=body,
        state=state,
        job_record=record_block,
        parent=parent,
        sub_issues=sub_issues,
    )


def _depends_on(*numbers: int) -> str:
    """A body whose Dependencies section names each of `numbers`."""
    lines = "\n".join(f"- #{number}" for number in numbers)
    return f"## Dependencies\n\n{lines}\n"


def _names_cycle(graph: DependencyGraph, number: int) -> bool:
    """Whether the graph gives `number` a path that starts and ends at it and walks its edges."""
    path = graph.cycle_of(number)
    return (
        path is not None
        and path[0] == path[-1] == number
        and all(next_number in graph.edges[at] for at, next_number in pairwise(path))
    )


def test_each_item_of_a_cycle_gets_its_own_path() -> None:
    """The record of A names B and the Dependencies section of B names A: A gets the path back to
    A through B, B the path back to B through A, and the item that no dependency names gets
    none."""
    from devops_cli.roadmap.refine.refine import DependencyGraph

    a = _item(1, record=2)
    b = _item(2, body=_depends_on(1))
    lonely = _item(3)

    graph = DependencyGraph.of([a, b, lonely])

    assert (
        graph.cycle_of(1),
        graph.cycle_of(2),
        graph.cycle_of(3),
        [_names_cycle(graph, number) for number in (1, 2, 3)],
    ) == ((1, 2, 1), (2, 1, 2), None, [True, True, False])


def test_cycle_text_names_the_path_of_a_cycle() -> None:
    """A path reads as the numbers of its items, joined by an arrow."""
    from devops_cli.roadmap.refine.refine import cycle_text

    assert cycle_text((1, 2, 1)) == "#1 → #2 → #1"


def test_an_edge_to_an_issue_outside_the_sequence_is_dropped() -> None:
    """The graph is a function of the sequence it is given: a record that names #999, which the
    sequence does not hold, gives no edge and no path."""
    from devops_cli.roadmap.refine.refine import DependencyGraph

    a = _item(1, record=999)
    b = _item(2, record=999)

    graph = DependencyGraph.of([a, b])

    assert (graph.edges, graph.cycle_of(1), graph.cycle_of(2)) == ({1: (), 2: ()}, None, None)


def test_a_closed_dependency_gives_no_edge() -> None:
    """A closed issue holds nothing back, so it is no node and the open item that names it gets no
    edge and no path."""
    from devops_cli.roadmap.refine.refine import DependencyGraph

    open_item = _item(1, record=2)
    closed = _item(2, state=GitHubState.CLOSED)

    graph = DependencyGraph.of([open_item, closed])

    assert (graph.edges, graph.cycle_of(1)) == ({1: ()}, None)


def test_two_cycles_that_share_an_edge() -> None:
    """A → B → A and A → B → C → A share the edge A → B: each of A, B and C gets a path of its
    own, so the shared edge hides none of them."""
    from devops_cli.roadmap.refine.refine import DependencyGraph

    a = _item(1, record=2)
    b = _item(2, body=_depends_on(1, 3))
    c = _item(3, body=_depends_on(1))

    graph = DependencyGraph.of([a, b, c])

    assert [_names_cycle(graph, number) for number in (1, 2, 3)] == [True, True, True]


def test_the_path_of_an_item_is_a_shortest_cycle() -> None:
    """A names B and C, B names A, C names D and D names A: the path of A is the shorter cycle
    `#A → #B → #A`, and not `#A → #C → #D → #A`. Each other item gets its own shortest cycle
    (#6516)."""
    from devops_cli.roadmap.refine.refine import DependencyGraph

    graph = DependencyGraph.of(
        [
            _item(1, body=_depends_on(2, 3)),
            _item(2, body=_depends_on(1)),
            _item(3, body=_depends_on(4)),
            _item(4, body=_depends_on(1)),
        ]
    )

    assert [graph.cycle_of(number) for number in (1, 2, 3, 4)] == [
        (1, 2, 1),
        (2, 1, 2),
        (3, 4, 1, 3),
        (4, 1, 3, 4),
    ]


def test_a_self_loop_a_lead_in_and_a_closed_link_give_their_paths() -> None:
    """An item that names itself gets no path: an item is no blocker of itself (#6450). An item
    that only leads into the cycle of two others gets no path, and each of the two gets its own. A
    closed item between two open items breaks their chain, so neither gets a path (#6516)."""
    from devops_cli.roadmap.refine.refine import DependencyGraph

    graph = DependencyGraph.of(
        [
            _item(5, record=5),
            _item(6, record=7),
            _item(7, record=8),
            _item(8, record=7),
            _item(9, record=10),
            _item(10, record=9, state=GitHubState.CLOSED),
        ]
    )

    assert [graph.cycle_of(number) for number in (5, 6, 7, 8, 9)] == [
        None,
        None,
        (7, 8, 7),
        (8, 7, 8),
        None,
    ]


def test_a_long_ring_gives_its_item_the_whole_ring() -> None:
    """In a ring of 20,000 items, each item names the next and the last names the first: the
    path of the first item is the whole ring back to it. The search keeps one parent for each item,
    so the ring ends in one pass and copies no path at each step (#6516)."""
    from devops_cli.roadmap.refine.refine import DependencyGraph

    size = 20_000
    ring = {number: (number % size + 1,) for number in range(1, size + 1)}

    assert DependencyGraph(edges=ring).cycle_of(1) == (*range(1, size + 1), 1)


def test_an_edge_to_the_parent_tracker_closes_no_cycle() -> None:
    """The record of item 2 names its open parent tracker 1, and the Dependencies section of the
    tracker names item 2: the parent tracker is no blocker of its sub-issue, so neither item gets a
    path (#6450)."""
    from devops_cli.roadmap.refine.refine import DependencyGraph

    graph = DependencyGraph.of(
        [
            _item(1, body=_depends_on(2), sub_issues=1),
            _item(2, record=1, parent=1),
        ]
    )

    assert [graph.cycle_of(number) for number in (1, 2)] == [None, None]


def test_an_edge_to_another_tracker_leads_through_its_open_sub_issues() -> None:
    """The record of item 1 names the open tracker 2, whose open sub-issue 3 names item 1: the
    edge of item 1 goes to the sub-issue, so the graph gives item 1 the path through it (#6450)."""
    from devops_cli.roadmap.refine.refine import DependencyGraph

    graph = DependencyGraph.of(
        [
            _item(1, record=2),
            _item(2, sub_issues=1),
            _item(3, record=1, parent=2),
        ]
    )

    assert graph.cycle_of(1) == (1, 3, 1)


# ── A blocker of another `service.repos` repository gives no edge (#6519) ─────────────────


def test_a_blocker_of_another_repository_gives_no_edge_and_sends_no_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The Dependencies section names the open `dan-petty/infra#7`, which is in `service.repos`:
    the graph holds no edge of the item, the item gets no path, and the round sends no store
    request for `dan-petty/infra` (#6519)."""
    from typing import Any

    from devops_cli.roadmap.refine.refine import DependencyGraph
    from devops_cli.roadmap.stores.store import install_roadmap_store, reset_roadmap_store

    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", '["example/roadmap", "dan-petty/infra"]')
    opened: list[str] = []

    def fake_store(repo_name: str, **_kwargs: Any) -> Any:
        opened.append(repo_name)
        raise AssertionError(f"unexpected store access for {repo_name}")

    install_roadmap_store(fake_store)
    item = _item(1, body="## Dependencies\n\n- dan-petty/infra#7\n")
    try:
        graph = DependencyGraph.of([item])
    finally:
        reset_roadmap_store()

    assert (graph.cycle_of(1), opened) == (None, [])
