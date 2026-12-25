"""The open issue that an item's Dependencies section names (#4009).

The stage job and the implement job read the same declaration: a blocker `#N` in the Dependencies
section of the body (#2654, #6451), a blocker `owner/name#N` of another `service.repos` repository
(#6519), or a quoted title of another item of a trusted account (#4803, #11483). A dependency that
is still open holds both jobs back, and the message is the same in both. An item that a dependency
leads back to gets the reason of its cycle, so the jobs name the cycle and not only the next open
issue (#6449). Each job builds the dependency graph at most once for each selection and gives it to
each item (#6516).

One rule decides which open dependency is a blocker, for refine, stage, implement and the
dependency graph (`open_blockers`, #6450). No job closes a tracker: it closes after its
sub-issues. So the parent tracker of an item, and each tracker above it, is no blocker of the
item, and an item waits on the open sub-issues of another tracker, not on the tracker.

A blocker of another repository holds the item back while its issue is open (#6519). One
`BlockerReads` answers the state of each such blocker for one selection, from the store of the
repository that the blocker belongs to, so a round reads each blocker one time.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field

from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import text_of_a_person
from devops_cli.roadmap.markdown import commonmark_parser
from devops_cli.roadmap.refine.refine import (
    BlockerRef,
    DependencyGraph,
    _allowed_wait_repos,
    _parse_issue_ref,
    body_dependencies,
    cycle_text,
    own_blockers,
    refs_text,
    title_dependencies,
)
from devops_cli.roadmap.stores.store import (
    GitHubState,
    Item,
    ItemTree,
    RoadmapStore,
    get_roadmap_store,
)

_ISSUE_REF_RE = re.compile(r"(?<![A-Za-z0-9_/])#([1-9]\d*)\b")


@dataclass
class BlockerReads:
    """The state of each blocker of another `service.repos` repository that one selection read
    (#6519). The first read of a blocker answers each later one, so a round reads it one time, and
    a reference to a repository outside `service.repos` sends no request."""

    service_repos: Collection[str] | None = None
    _allowed: dict[str, str] | None = field(default=None, repr=False, compare=False)
    _stores: dict[str, RoadmapStore] = field(default_factory=dict, repr=False, compare=False)
    _open: dict[tuple[str, int], bool] = field(default_factory=dict, repr=False, compare=False)

    def allowed(self) -> Mapping[str, str]:
        """The configured spelling of each `service.repos` repository, keyed in lower case."""
        if self._allowed is None:
            self._allowed = _allowed_wait_repos(self.service_repos)
        return self._allowed

    def store_for(self, repo: str) -> RoadmapStore | None:
        """The store of the `service.repos` repository `repo`, opened once for the selection, or
        None when `repo` is outside `service.repos`."""
        canonical = self.allowed().get(repo.casefold())
        if canonical is None:
            return None
        if canonical not in self._stores:
            self._stores[canonical] = get_roadmap_store(canonical)
        return self._stores[canonical]

    def is_open(self, ref: str) -> bool:
        """Whether `ref`, an `owner/name#<n>` reference, names an open issue of a `service.repos`
        repository. A bare number, and a reference to a repository outside `service.repos`, is no
        blocker of another repository, and sends no request."""
        parsed = _parse_issue_ref(ref)
        if parsed is None:
            return False
        repo, number = parsed
        if repo is None:
            return False
        store = self.store_for(repo)
        if store is None:
            return False
        key = (repo.casefold(), number)
        if key not in self._open:
            found = store.item(number)
            self._open[key] = found is not None and found.state is GitHubState.OPEN
        return self._open[key]


@dataclass(frozen=True)
class TrackerEntry:
    """One open sub-issue or open related issue of a tracker, with its open blocker numbers."""

    number: int
    title: str
    status: str | None = None
    blockers: tuple[int, ...] = ()


@dataclass(frozen=True)
class TrackerWork:
    """Open deliverable sub-issues and open related issues referenced by a tracker."""

    sub_issues: tuple[TrackerEntry, ...] = ()
    related: tuple[TrackerEntry, ...] = ()


def open_blockers(
    item: Item,
    numbers: Iterable[BlockerRef],
    found: Callable[[int], Item | None],
    tree: ItemTree,
    *,
    reads: BlockerReads | None = None,
) -> tuple[BlockerRef, ...]:
    """The open issues among the dependencies `numbers` of `item` that hold it back, in the order
    of `numbers` and then of the sub-issues, each once (#6450). `found` reads one dependency, and
    `tree` holds the sub-issue links of the read.

    The item itself and each of its ancestors, its parent tracker and each tracker above it, is no
    blocker. An open tracker gives its open sub-issues in its place, a sub-issue that is a tracker
    gives its own, and none is the item or an ancestor of it: a tracker with no open sub-issue
    holds nothing back. A closed issue and a number that `found` does not know hold nothing back.
    Any other open dependency is a blocker. A reference of another repository, `owner/name#<n>`,
    holds the item back while `reads` finds its issue open (#6519): a reference to a repository
    outside `service.repos`, and a reference that no `reads` answers, holds nothing back.
    """
    blockers: dict[BlockerRef, None] = {}
    expanded: set[int] = set()
    for ref in dict.fromkeys(numbers):
        if isinstance(ref, str):
            if reads is not None and reads.is_open(ref):
                blockers[ref] = None
            continue
        if ref in (item.number, item.parent):
            continue
        dependency = found(ref)
        if dependency is None or dependency.state is not GitHubState.OPEN:
            continue
        if not dependency.is_parent:
            blockers[ref] = None
            continue
        ancestors = tree.ancestors(item)
        if ref in ancestors:
            continue
        skipped = {item.number, *ancestors}
        blockers.update(dict.fromkeys(_open_work(ref, tree, skipped, expanded)))
    return tuple(blockers)


def _open_work(
    tracker: int, tree: ItemTree, skipped: set[int], expanded: set[int]
) -> Iterator[int]:
    """The open sub-issues that deliver `tracker`, lowest number first, each sub-issue that is a
    tracker replaced by its own. `skipped` holds the item and its ancestors, and `expanded` the
    trackers already read, so a tracker is read once."""
    if tracker in expanded:
        return
    expanded.add(tracker)
    for sub_issue in tree.open_sub_issues(tracker):
        if sub_issue.number in skipped:
            continue
        if sub_issue.is_parent:
            yield from _open_work(sub_issue.number, tree, skipped, expanded)
        else:
            yield sub_issue.number


def open_issue_dependencies(
    item: Item,
    numbers: Iterable[BlockerRef],
    open_numbers: Collection[int],
    items: Sequence[Item],
    *,
    reads: BlockerReads | None = None,
) -> str | None:
    """The reason that the open blockers among the dependencies `numbers` of `item` give
    (`open_blockers`, #6450), or None when no dependency holds the item back. `open_numbers` is the
    set of open item numbers, and `items` is the read whose sub-issue links the rule follows.
    `reads` gives the state of a blocker of another `service.repos` repository (#6519)."""
    tree = ItemTree.of(items)
    blockers = open_blockers(
        item,
        numbers,
        lambda n: tree.item(n) if n in open_numbers else None,
        tree,
        reads=reads,
    )
    if not blockers:
        return None
    return MESSAGES.roadmap.stage_left_dependency.format(issues=refs_text(blockers))


def open_dependency(
    item: Item,
    store: RoadmapStore,
    items: Sequence[Item],
    *,
    graph: Callable[[], DependencyGraph],
    reads: BlockerReads | None = None,
) -> str | None:
    """The reason that the open issue named by the Dependencies section of `item` gives, or None
    when every dependency is closed or the body names none. An item that a dependency leads back to
    gets the reason of its cycle (#6449). `graph` returns the dependency graph of the selection,
    and the call reads it only when a dependency is open, so a caller that builds the graph on its
    first call builds it at most once for each selection and builds none when no item has an open
    dependency (#6516). `reads` gives the state of a blocker of another `service.repos`
    repository, and without it such a reference names no blocker and sends no request (#6519)."""
    open_numbers = {it.number for it in items if it.state is GitHubState.OPEN}
    open_reason = open_issue_dependencies(
        item,
        [
            *body_dependencies(
                item.body, service_repos=() if reads is None else reads.service_repos
            ),
            *title_dependencies(item.body, items).numbers,
        ],
        open_numbers,
        items,
        reads=reads,
    )
    if open_reason is None:
        return None
    cycle = graph().cycle_of(item.number)
    if cycle is None:
        return open_reason
    return MESSAGES.roadmap.dependency_cycle.format(cycle=cycle_text(cycle))


def items_with_open_dependency(
    store: RoadmapStore,
    items: Sequence[Item],
    *,
    reads: BlockerReads | None = None,
) -> set[int]:
    """Return numbers of open items that currently have an open dependency (#10259).

    Reuses `open_dependency` with one lazy `DependencyGraph` built at most once per call.
    """
    open_items = [item for item in items if item.state is GitHubState.OPEN]
    cached_graph: DependencyGraph | None = None

    def _graph() -> DependencyGraph:
        nonlocal cached_graph
        if cached_graph is None:
            cached_graph = DependencyGraph.of(open_items)
        return cached_graph

    blocked: set[int] = set()
    for item in open_items:
        if open_dependency(item, store, open_items, graph=_graph, reads=reads) is not None:
            blocked.add(item.number)
    return blocked


def _tracker_entry(
    candidate: Item,
    open_items: Sequence[Item],
    open_by_number: dict[int, Item],
    tree: ItemTree,
) -> TrackerEntry:
    """Build a `TrackerEntry` with declared open blockers for `candidate`. A `TrackerEntry`
    describes the board of this repository, so a blocker of another repository names none."""
    deps = [
        *body_dependencies(candidate.body, service_repos=()),
        *title_dependencies(candidate.body, open_items).numbers,
    ]
    blockers = open_blockers(candidate, own_blockers(deps), open_by_number.get, tree)
    return TrackerEntry(
        number=candidate.number,
        title=candidate.title,
        status=candidate.status,
        blockers=own_blockers(blockers),
    )


def _sub_issue_numbers(item: Item, tree: ItemTree, skipped: set[int]) -> tuple[int, ...]:
    """Direct open sub-issues of `item`, expanding non-empty child trackers to their open leaves."""
    expanded: set[int] = set()
    numbers: list[int] = []
    for child in tree.open_sub_issues(item.number):
        if not child.is_parent:
            numbers.append(child.number)
            continue
        leaves = list(_open_work(child.number, tree, skipped, expanded))
        numbers.extend(leaves or [child.number])
    return tuple(dict.fromkeys(numbers))


def _related_numbers(body: str) -> tuple[int, ...]:
    """Issue `#N` references found in plain inline prose written by a person."""
    found: list[int] = []
    for token in commonmark_parser().parse(text_of_a_person(body)):
        if token.type != "inline":
            continue
        for child in token.children or ():
            if child.type == "text":
                found.extend(int(match.group(1)) for match in _ISSUE_REF_RE.finditer(child.content))
    return tuple(dict.fromkeys(found))


def tracker_work(item: Item, open_items: Sequence[Item]) -> TrackerWork:
    """Return open deliverable sub-issues and open related issues referenced by tracker `item`."""
    open_by_number = {each.number: each for each in open_items if each.state is GitHubState.OPEN}
    tree = ItemTree.of(list(open_by_number.values()))
    ancestors = tree.ancestors(item)
    skipped = {item.number, *ancestors}
    sub_entries = tuple(
        _tracker_entry(open_by_number[number], open_items, open_by_number, tree)
        for number in _sub_issue_numbers(item, tree, skipped)
        if number in open_by_number
    )
    excluded = {item.number, *ancestors, *(entry.number for entry in sub_entries)}
    related_entries = tuple(
        _tracker_entry(open_by_number[number], open_items, open_by_number, tree)
        for number in _related_numbers(item.body)
        if number not in excluded and number in open_by_number
    )
    return TrackerWork(sub_issues=sub_entries, related=related_entries)
